// A return URL locates a private subscription receipt; it never authorizes a payment.
const invalid = {kind:'invalid'};
const positive = n => Number.isSafeInteger(n) && n > 0;
const timestamp = s => typeof s === 'string' && Number.isFinite(Date.parse(s));
export function readSubscriptionReturn(href) {
  const p = new URL(href).searchParams;
  if (!p.has('subscription_transaction')) return null;
  if (['pago','orden','subscription_transaction'].some(k => p.getAll(k).length !== 1) || p.get('pago') !== 'exito') return invalid;
  const id = p.get('subscription_transaction'), reference = p.get('orden');
  if (!/^[1-9][0-9]{0,9}$/.test(id ?? '') || Number(id)>2147483647 || !reference || reference.length>50 || reference.trim()!==reference) return invalid;
  return {kind:'subscription', transactionId:Number(id), reference};
}
const failure = () => ({receipt:null, notice:'No pudimos verificar la contratación Webpay. Consulta tu historial antes de volver a pagar.'});
export async function resolveSubscriptionReturn(input, synchronize, getReceipt, signal) {
  try {
    signal?.throwIfAborted();
    const synced = await synchronize();
    signal?.throwIfAborted();
    if (input.kind !== 'subscription' || !positive(input.transactionId) || typeof input.reference!=='string' || !input.reference) return failure();
    const owner = synced?.userId;
    if (typeof owner!=='string' || !/^[1-9][0-9]{0,19}$/.test(owner)) return failure();
    const data = await getReceipt(owner,input.transactionId,signal);
    signal?.throwIfAborted();
    const r = data?.receipt, p = r?.period;
    if (data?.owner_id!==owner || data.receipt_type!=='subscription_contract' || data.tax_invoice!==false ||
        r?.transaction_id!==input.transactionId || r.reference!==input.reference || !positive(r.subscription_id) ||
        r.state!=='active' || r.can_recover!==false || !positive(r.amount_clp) || !timestamp(r.fulfilled_at) ||
        p?.active!==true || !timestamp(p.starts_at) || !timestamp(p.expires_at) ||
        Date.parse(p.starts_at)!==Date.parse(r.fulfilled_at) || Date.parse(p.expires_at)<=Date.parse(p.starts_at) ||
        !positive(p.duration_count) || !['meses','anios'].includes(p.duration_unit)) return failure();
    return {receipt:{ownerId:owner,transactionId:r.transaction_id,reference:r.reference,amount:r.amount_clp,date:r.fulfilled_at},notice:null};
  } catch { return failure(); }
}
