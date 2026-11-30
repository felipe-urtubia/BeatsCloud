import React, { useLayoutEffect, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import { SubscriptionEconomicEvidence } from './SubscriptionEconomicEvidence';
import type { ObligationsResponse } from '../api/subscriptionObligations';
const clp = new Intl.NumberFormat('es-CL', { style:'currency', currency:'CLP', maximumFractionDigits:0 });
const refundLabels = {PENDING:'Devolución pendiente', PROCESSING:'Devolución en procesamiento', REVIEW_REQUIRED:'Devolución en revisión', CONFIRMED:'Devolución confirmada'};
const fineLabels = {PENDING:'Multa pendiente de cobro', REVIEW_REQUIRED:'Multa en revisión', CONFIRMED:'Cobro de multa confirmado'};
const button = 'rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40';
export function SubscriptionObligations({ownerId, producer=false}: {ownerId:string; producer?:boolean}) {
  const [data,setData] = useState<ObligationsResponse|null>(null);
  const [page,setPage] = useState(1);
  const [revision,setRevision] = useState(0);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState('');
  useLayoutEffect(() => {
    const scope = new AbortController();
    setData(null); setError(''); setLoading(true);
    void DjangoApi.subscriptionObligations(ownerId, producer, page, scope.signal).then(result => {
      if (!scope.signal.aborted) setData(result);
    }).catch(cause => { if (!scope.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar las operaciones.'); }).finally(() => { if (!scope.signal.aborted) setLoading(false); });
    return () => scope.abort();
  },[ownerId,producer,page,revision]);
  return <section aria-label="Seguimiento económico de reportes" className="col-span-full min-w-0 rounded-2xl border border-zinc-800 bg-[#14151f] p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-lg font-bold text-white">{producer ? 'Multas y devoluciones' : 'Seguimiento de devoluciones'}</h3><button type="button" className={button} disabled={loading} onClick={()=>setRevision(v=>v+1)}>Actualizar operaciones</button></div>
    <p className="text-sm text-zinc-400">Los importes pendientes no acreditan movimientos de dinero. Una devolución confirmada por el proveedor no garantiza que el abono bancario ya sea visible.</p>
    {loading && <p role="status">Cargando operaciones...</p>}{error && <p role="alert" className="text-rose-300">{error}</p>}
    {data && data.obligations.length===0 && <p className="text-zinc-400">No hay obligaciones registradas.</p>}
    {data?.obligations.map(r=><article key={r.report_id} className="rounded-xl border border-zinc-800 p-4 space-y-2 text-sm text-zinc-300"><h4 className="font-semibold text-white break-words">{r.title}</h4><p>Reporte #{r.report_id} · Contratación #{r.transaction_id}</p><p>{refundLabels[r.refund_status]}: <strong>{clp.format(r.refund_amount_clp)} CLP</strong></p>{r.refund_confirmed_at && <p>Confirmación: {new Date(r.refund_confirmed_at).toLocaleString('es-CL')}</p>}{producer && r.fine_status && r.fine_amount_clp!==undefined && <><p>{fineLabels[r.fine_status]}: <strong>{clp.format(r.fine_amount_clp)} CLP</strong></p>{r.fine_confirmed_at && <p>Confirmación de multa: {new Date(r.fine_confirmed_at).toLocaleString('es-CL')}</p>}</>}{r.resolution_id !== undefined && (!producer || r.fine_amount_clp !== undefined) && <SubscriptionEconomicEvidence key={`${ownerId}-${r.resolution_id}`} ownerId={ownerId} resolutionId={r.resolution_id} amount={producer ? r.fine_amount_clp! : r.refund_amount_clp} producer={producer} />}</article>)}
    <div className="flex justify-between items-center"><button type="button" className={button} disabled={loading || page<=1} onClick={()=>setPage(v=>v-1)}>Anterior</button><span className="text-sm text-zinc-400">Página {page}</span><button type="button" className={button} disabled={loading || !data?.has_more || page>=1000} onClick={()=>setPage(v=>v+1)}>Siguiente</button></div>
  </section>;
}
