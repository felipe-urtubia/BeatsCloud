export interface PendingWebpayOrder {
  id: number; buy_order: string; amount: string;
  status: 'PENDING' | 'AUTHORIZED'; kind: 'CART' | 'SUBSCRIPTION'; created_at: string;
}
export function validatePendingWebpay(data: unknown, owner: string) {
  if (!/^[1-9][0-9]{0,19}$/.test(owner) || !data || typeof data !== 'object') throw new Error('Respuesta inválida.');
  const x = data as {owner_id?: unknown; orders?: unknown; has_more?: unknown};
  if (x.owner_id !== owner || !Array.isArray(x.orders) || x.orders.length > 50 || typeof x.has_more !== 'boolean') throw new Error('Cuenta o respuesta incorrecta.');
  const seen = new Set<number>();
  for (const o of x.orders) {
    if (!o || !Number.isSafeInteger(o.id) || o.id <= 0 || seen.has(o.id) ||
        typeof o.buy_order !== 'string' || !o.buy_order || o.buy_order.length > 50 ||
        typeof o.amount !== 'string' || !/^\d+(\.\d{1,2})?$/.test(o.amount) || !Number.isFinite(Number(o.amount)) ||
        !['PENDING','AUTHORIZED'].includes(o.status) || !['CART','SUBSCRIPTION'].includes(o.kind) ||
        typeof o.created_at !== 'string' || !Number.isFinite(Date.parse(o.created_at))) throw new Error('Orden inválida.');
    seen.add(o.id);
  }
  return {orders: x.orders as PendingWebpayOrder[], hasMore: x.has_more};
}
export async function fetchPendingWebpay(owner: string, signal: AbortSignal, fetchImpl = globalThis.fetch) {
  signal.throwIfAborted();
  const r = await fetchImpl('/api/pago/pendientes/', {credentials:'same-origin', cache:'no-store', redirect:'error', signal,
    headers:{Accept:'application/json','X-BeatsCloud-Owner':owner}});
  if (!r.ok) throw new Error('No se pudo consultar el estado de Webpay.');
  const data = validatePendingWebpay(await r.json(),owner);
  signal.throwIfAborted();
  return data;
}
export async function verifyPendingWebpay(owner: string, order: PendingWebpayOrder, signal: AbortSignal, fetchImpl = globalThis.fetch) {
  if (!/^[1-9][0-9]{0,19}$/.test(owner) || !Number.isSafeInteger(order.id) || order.id <= 0 || order.status !== 'PENDING') throw new Error('Orden no conciliable.');
  signal.throwIfAborted();
  const csrf = await fetchImpl('/api/csrf/', {credentials:'same-origin', cache:'no-store', redirect:'error', signal});
  if (!csrf.ok) throw new Error('No se pudo verificar la sesión.');
  const {detail} = await csrf.json();
  if (typeof detail !== 'string' || !detail) throw new Error('CSRF no disponible.');
  signal.throwIfAborted();
  const r = await fetchImpl(`/api/pago/cancelar/${order.id}/`, {method:'POST', credentials:'same-origin', cache:'no-store', redirect:'error', signal,
    headers:{'X-CSRFToken':detail,'X-BeatsCloud-Owner':owner,Accept:'application/json','Content-Type':'application/json'},body:'{}'});
  const data = await r.json();
  signal.throwIfAborted();
  if (r.ok && data.ok === true && data.status === 'CANCELLED') return 'Orden cancelada de forma segura. Puedes revisar tu carrito.';
  if (r.status === 409) return 'Webpay mantiene la operación en revisión. Consulta el estado actualizado; no repitas el pago.';
  throw new Error('No se pudo verificar el pago pendiente. No repitas el pago.');
}
