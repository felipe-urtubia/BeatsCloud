import { useEffect, useRef, useState } from 'react';
import { fetchPendingWebpay, verifyPendingWebpay } from '../api/webpayPending';
import type { PendingWebpayOrder } from '../api/webpayPending';

export function WebpayPendingPanel({owner}: {owner: string}) {
  const scope = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const [orders, setOrders] = useState<PendingWebpayOrder[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');
  const refresh = async (signal: AbortSignal) => {
    const data = await fetchPendingWebpay(owner,signal);
    signal.throwIfAborted();
    setOrders(data.orders); setHasMore(data.hasMore);
  };
  useEffect(() => {
    const c = new AbortController(); scope.current = c;
    busy.current = true; setLoading(true);
    void refresh(c.signal).catch(() => {
      if (!c.signal.aborted) setNotice('No se pudo consultar Webpay. Actualiza el estado antes de pagar si tienes una operación pendiente.');
    }).finally(() => {if (!c.signal.aborted) {busy.current=false; setLoading(false);}});
    return () => {c.abort();};
  }, [owner]);
  const action = async (order?: PendingWebpayOrder) => {
    const signal = scope.current?.signal;
    if (!signal || signal.aborted || busy.current) return;
    busy.current=true; setLoading(true); setNotice('');
    try {
      if (order) setNotice(await verifyPendingWebpay(owner,order,signal));
      await refresh(signal);
    } catch (e) {
      if (!signal.aborted) setNotice('No se pudo verificar el estado actualizado. No repitas un pago pendiente.');
    } finally {if (!signal.aborted) {busy.current=false; setLoading(false);}}
  };
  // The server's checkout exclusion remains the authoritative guard.
  const cls = 'rounded-lg border border-amber-400/40 px-3 py-2 font-bold text-amber-300 disabled:opacity-50';
  return <section aria-label="Estado de pagos Webpay" className="rounded-xl border border-amber-400/30 bg-zinc-900 p-4 text-sm text-zinc-200 space-y-3">
    <h3 className="font-bold">Estado de pagos Webpay</h3>
    {loading && <p role="status">Consultando...</p>}
    {orders.map(order => <div key={order.id} className="rounded-lg border border-zinc-700 p-3 space-y-2">
      <p>{order.kind === 'CART' ? 'Compra de beats' : 'Membresía'} · ${Number(order.amount).toLocaleString('es-CL')} CLP</p>
      <p className="text-xs break-all">Orden {order.buy_order}</p>
      {order.status === 'PENDING' ? <button type="button" disabled={loading} className={cls} onClick={()=>void action(order)}>Verificar pago pendiente</button> :
        <p className="text-amber-300">Pago autorizado, entrega en revisión. Contacta al administrador antes de repetir el pago.</p>}
    </div>)}
    {hasMore && <p>Existen más órdenes. Solicita revisión administrativa.</p>}
    {notice && <p role="status">{notice}</p>}
    {!orders.length && !loading && !notice && <p className="text-xs text-zinc-400">No hay pagos Webpay pendientes de resolución.</p>}
    <button type="button" disabled={loading} onClick={()=>void action()} className={cls}>{orders.length ? 'Actualizar estado' : 'Verificar pago pendiente'}</button>
  </section>;
}
