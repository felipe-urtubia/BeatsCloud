import type { FineAvailability, AttemptStatus } from './subscriptionEconomicEvidence';
export interface FineResult { owner_id: string; attempt_id: number; status: AttemptStatus; environment: 'TEST'|'LIVE'; url?: string; token?: string }
const states = ['STARTING','PENDING','REVIEW_REQUIRED','AUTHORIZED','CANCELLED'];
const positive = (x: unknown): x is number => typeof x === 'number' && Number.isSafeInteger(x) && x > 0;
const endpoints = {TEST:'https://webpay3gint.transbank.cl/webpayserver/initTransaction',LIVE:'https://webpay3g.transbank.cl/webpayserver/initTransaction'};
export function canStartFine(value: FineAvailability | null): boolean {
  return !!value && value.enabled && (value.environment === 'TEST' || value.environment === 'LIVE') && value.fine_status === 'PENDING' && (value.status === null || value.status === 'CANCELLED');
}
export function canRecoverFine(value: FineAvailability | null): boolean {
  return !!value && value.enabled && (value.environment === 'TEST' || value.environment === 'LIVE') && positive(value.attempt_id) && (value.status === 'PENDING' || value.status === 'REVIEW_REQUIRED');
}
export function validateFineResult(value: unknown, owner: string, operation: 'start'|'confirm'|'recover', attempt?: number, environment?: 'TEST'|'LIVE'): FineResult {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Respuesta de pago invalida.');
  const x = value as Record<string,unknown>;
  if ((x.environment !== 'TEST' && x.environment !== 'LIVE') || (environment !== undefined && x.environment !== environment) || x.owner_id !== owner || !positive(x.attempt_id) || (attempt !== undefined && x.attempt_id !== attempt) || typeof x.status !== 'string' || !states.includes(x.status)) throw new Error('Pago no verificable.');
  if ('url' in x || 'token' in x) {
    if (operation !== 'start' || x.status !== 'PENDING' || x.url !== endpoints[x.environment] || typeof x.token !== 'string' || !/^[A-Za-z0-9_-]{1,255}$/.test(x.token)) throw new Error('Redireccion Webpay no verificable.');
  }
  return x as unknown as FineResult;
}
export type FineReturn = {kind:'confirm'; ticket:string} | {kind:'review'};
export function readFineReturn(search:string): FineReturn|null {
  const p = new URLSearchParams(search);
  if (!p.has('fine_return') && !p.has('fine_ticket')) return null;
  const ticket = p.get('fine_ticket');
  if (p.getAll('fine_return').length===1 && p.get('fine_return')==='confirm' && p.getAll('fine_ticket').length===1 && ticket && /^[A-Za-z0-9_:.-]{1,2048}$/.test(ticket)) return {kind:'confirm',ticket};
  return {kind:'review'};
}
export function cleanFineReturn(href:string):string {
  const url = new URL(href);
  url.searchParams.delete('fine_return'); url.searchParams.delete('fine_ticket');
  return url.pathname + url.search + url.hash;
}
export function fineResultMessage(status:AttemptStatus, environment: 'TEST'|'LIVE'):string {
  if (status==='AUTHORIZED') return environment==='TEST' ? 'Pago de prueba autorizado por el servidor. Consulta el comprobante interno en tu perfil.' : 'Pago LIVE autorizado por el servidor. Consulta el comprobante interno en tu perfil.';
  if (status==='CANCELLED') return 'Intento cancelado. Consulta su disponibilidad antes de iniciar otro pago.';
  return 'Pago sin confirmacion definitiva. Consulta el estado en tu perfil; no repitas el cobro.';
}
