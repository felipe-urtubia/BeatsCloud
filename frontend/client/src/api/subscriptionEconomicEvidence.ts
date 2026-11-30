export type EconomicStatus = 'PENDING' | 'PROCESSING' | 'REVIEW_REQUIRED' | 'CONFIRMED';
export type EconomicEnvironment = 'TEST' | 'LIVE' | 'UNKNOWN';
export type AttemptStatus = 'STARTING' | 'PENDING' | 'REVIEW_REQUIRED' | 'AUTHORIZED' | 'CANCELLED';
export interface EconomicReceipt {
  reference: string; kind: 'fine' | 'refund'; resolution_id: number; amount_clp: number;
  currency: 'CLP'; environment: 'TEST' | 'LIVE'; confirmed_at: string;
  evidence_type: 'INTERNAL_PROVIDER_CONFIRMATION'; bank_settlement_verified: false;
}
export interface EconomicEvidence {
  owner_id: string; resolution_id: number; kind: 'fine' | 'refund'; amount_clp: number;
  currency: 'CLP'; environment: EconomicEnvironment; status: EconomicStatus; receipt: EconomicReceipt | null;
}
export interface FineAvailability {
  owner_id: string; resolution_id: number; amount_clp: number;
  fine_status: 'PENDING' | 'REVIEW_REQUIRED' | 'CONFIRMED'; enabled: boolean;
  environment: EconomicEnvironment; attempt_id: number | null; status: AttemptStatus | null;
}
const positive = (x: unknown): x is number => typeof x === 'number' && Number.isSafeInteger(x) && x > 0;
const record = (x: unknown): Record<string, unknown> => {
  if (!x || typeof x !== 'object' || Array.isArray(x)) throw new Error('Respuesta economica invalida.');
  return x as Record<string, unknown>;
};
const env = (x: unknown) => x === 'TEST' || x === 'LIVE' || x === 'UNKNOWN';
function scope(x: Record<string, unknown>, owner: string, resolution: number, amount: number) {
  if (x.owner_id !== owner || !positive(resolution) || x.resolution_id !== resolution || !positive(amount) || x.amount_clp !== amount || !env(x.environment)) throw new Error('Operacion economica no verificable.');
}
export function validateEconomicEvidence(value: unknown, owner: string, resolution: number, amount: number, kind: 'fine' | 'refund'): EconomicEvidence {
  const x = record(value);
  scope(x, owner, resolution, amount);
  if (x.kind !== kind || x.currency !== 'CLP' || (typeof x.status !== 'string' || !['PENDING','PROCESSING','REVIEW_REQUIRED','CONFIRMED'].includes(x.status))) throw new Error('Evidencia invalida.');
  if (x.status === 'CONFIRMED') {
    const r = record(x.receipt);
    if (r.reference !== `BC-${kind.toUpperCase()}-${resolution}` || r.kind !== kind || r.resolution_id !== resolution || r.amount_clp !== amount || r.currency !== 'CLP' || r.environment !== x.environment || (r.environment !== 'TEST' && r.environment !== 'LIVE') || typeof r.confirmed_at !== 'string' || !Number.isFinite(Date.parse(r.confirmed_at)) || r.evidence_type !== 'INTERNAL_PROVIDER_CONFIRMATION' || r.bank_settlement_verified !== false) throw new Error('Comprobante no verificable.');
  } else if (x.receipt !== null) throw new Error('Comprobante no autorizado.');
  return x as unknown as EconomicEvidence;
}
export function validateFineAvailability(value: unknown, owner: string, resolution: number, amount: number): FineAvailability {
  const x = record(value);
  scope(x, owner, resolution, amount);
  if ((typeof x.fine_status !== 'string' || !['PENDING','REVIEW_REQUIRED','CONFIRMED'].includes(x.fine_status)) || typeof x.enabled !== 'boolean' || (x.enabled && x.environment !== 'TEST' && x.environment !== 'LIVE')) throw new Error('Disponibilidad invalida.');
  if (x.attempt_id === null ? x.status !== null : !positive(x.attempt_id) || (typeof x.status !== 'string' || !['STARTING','PENDING','REVIEW_REQUIRED','AUTHORIZED','CANCELLED'].includes(x.status))) throw new Error('Intento no verificable.');
  return x as unknown as FineAvailability;
}
