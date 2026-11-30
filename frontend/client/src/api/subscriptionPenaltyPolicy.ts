export interface PenaltyPolicy {
  version: string;
  text: string;
  fine_amount_clp: number;
  currency: 'CLP';
  refund_percent: 100;
  digest: string;
}
export interface PenaltyPolicyResponse {
  owner_id: string;
  enabled: boolean;
  policy: PenaltyPolicy | null;
  accepted: boolean;
  version_conflict: boolean;
  accepted_at: string | null;
}
export function validatePenaltyPolicy(data: PenaltyPolicyResponse): PenaltyPolicyResponse {
  const invalid = () => { throw new Error('Condiciones comerciales inválidas.'); };
  if (!data || typeof data.enabled !== 'boolean' || typeof data.accepted !== 'boolean' || typeof data.version_conflict !== 'boolean') invalid();
  if (!data.enabled) {
    if (data.policy !== null || data.accepted || data.version_conflict || data.accepted_at !== null) invalid();
    return data;
  }
  const p = data.policy;
  if (!p || typeof p.version !== 'string' || !/^[A-Za-z0-9._-]{1,80}$/.test(p.version) || typeof p.digest !== 'string' || !/^[a-f0-9]{64}$/.test(p.digest) || typeof p.text !== 'string' || p.text.trim().length < 20 || p.text.length > 10000 || !Number.isSafeInteger(p.fine_amount_clp) || p.fine_amount_clp < 1 || p.fine_amount_clp > 99999999 || p.currency !== 'CLP' || p.refund_percent !== 100) invalid();
  if (data.accepted ? (data.version_conflict || typeof data.accepted_at !== 'string' || !Number.isFinite(Date.parse(data.accepted_at))) : data.accepted_at !== null) invalid();
  return data;
}
