export type RefundState = 'PENDING' | 'PROCESSING' | 'REVIEW_REQUIRED' | 'CONFIRMED';
export type FineState = 'PENDING' | 'REVIEW_REQUIRED' | 'CONFIRMED';
export interface ObligationRow {
  resolution_id?: number; report_id: number; transaction_id: number; title: string;
  refund_amount_clp: number; refund_status: RefundState; refund_confirmed_at: string | null;
  fine_amount_clp?: number; fine_status?: FineState; fine_confirmed_at?: string | null;
}
export interface ObligationsResponse { owner_id: string; role: 'artist' | 'producer'; page: number; has_more: boolean; obligations: ObligationRow[]; }
export function validateObligations(data: ObligationsResponse, producer: boolean, page: number): ObligationsResponse {
  const positive = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n > 0;
  const date = (s: unknown, confirmed: boolean) => confirmed ? typeof s === 'string' && Number.isFinite(Date.parse(s)) : s === null;
  if (!data || data.role !== (producer ? 'producer' : 'artist') || data.page !== page || typeof data.has_more !== 'boolean' || !Array.isArray(data.obligations) || data.obligations.length > 20) throw new Error('Respuesta económica inválida.');
  for (const r of data.obligations) {
    if (!r || (r.resolution_id !== undefined && !positive(r.resolution_id)) || !positive(r.report_id) || !positive(r.transaction_id) || typeof r.title !== 'string' || !positive(r.refund_amount_clp) || !['PENDING','PROCESSING','REVIEW_REQUIRED','CONFIRMED'].includes(r.refund_status) || !date(r.refund_confirmed_at, r.refund_status === 'CONFIRMED')) throw new Error('Devolución inválida.');
    if (producer ? (!positive(r.fine_amount_clp) || !['PENDING','REVIEW_REQUIRED','CONFIRMED'].includes(r.fine_status ?? '') || !date(r.fine_confirmed_at, r.fine_status === 'CONFIRMED')) : ('fine_amount_clp' in r || 'fine_status' in r || 'fine_confirmed_at' in r)) throw new Error('Datos de multa inválidos.');
  }
  return data;
}
