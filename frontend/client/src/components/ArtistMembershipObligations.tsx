import { useLayoutEffect, useState } from 'react';
import { AcademicRefundCard } from './AcademicRefundTracking';
import { getAcademicRefunds } from '../academicRefundTracking.mjs';
import type { AcademicRefund } from '../academicRefundTracking.mjs';
import { DjangoApi, subscribeToSessionInvalidation } from '../api/django.service';
import { SubscriptionEconomicEvidence } from './SubscriptionEconomicEvidence';
import type { ObligationsResponse } from '../api/subscriptionObligations';
import { getRecords } from '../paypalRecords7b.mjs';
import type { Obligations, Receipt } from '../paypalRecords7b.mjs';
import { collectObligations, paginateObligations } from '../artistMembershipObligations.mjs';

type Row =
  | { kind: 'academic'; key: string; reportId: number; row: AcademicRefund }
  | { kind: 'standard'; key: string; reportId: number; row: ObligationsResponse['obligations'][number] }
  | { kind: 'paypal'; key: string; reportId: number; row: Obligations['obligations'][number] };
const clp = (n: number) => new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0}).format(n) + ' CLP';
const usd = (n: number) => new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(n/100) + ' USD';
const date = (s: string) => Number.isFinite(Date.parse(s)) ? new Date(s).toLocaleString('es-CL') : 'No disponible';
const labels = {PENDING:'Devolución pendiente',PROCESSING:'Devolución en procesamiento',REVIEW_REQUIRED:'Devolución en revisión',CONFIRMED:'Devolución confirmada'};
const button = 'rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-400';
function PayPalReceipt({receipt}: {receipt: Receipt}) {
  return <details className="rounded-lg border border-zinc-700 p-3"><summary className="cursor-pointer font-semibold">Comprobante interno PayPal</summary><p className="mt-2 break-all">Referencia: {receipt.reference}</p><p>{clp(receipt.amount_clp)} / {usd(receipt.amount_minor)}</p>{receipt.rate_clp_per_usd && <p>Tasa: {receipt.rate_clp_per_usd} CLP/USD</p>}<p>Confirmación: {date(receipt.confirmed_at)}</p><p className="text-zinc-400">Confirmación interna del proveedor. No acredita abono bancario ni constituye documento tributario.</p></details>;
}
function PrivateObligations({ownerId}: {ownerId:string}) {
  const [rows,setRows] = useState<Row[]>([]);
  const [errors,setErrors] = useState<string[]>([]);
  const [loading,setLoading] = useState(true);
  const [invalidated,setInvalidated] = useState(false);
  const [revision,setRevision] = useState(0);
  const [page,setPage] = useState(1);
  useLayoutEffect(()=>{
    const controller = new AbortController();
    const signal = controller.signal;
    setRows([]); setErrors([]); setLoading(true); setPage(1);
    const unsubscribe = subscribeToSessionInvalidation(()=>{
      controller.abort(); setRows([]); setErrors([]); setInvalidated(true); setLoading(false);
    });
    void (async()=>{
      try {
        const results = await Promise.allSettled([
          collectObligations<Row>(async p=>{
            const data = await DjangoApi.subscriptionObligations(ownerId,false,p,signal);
            return {rows:data.obligations.map(row=>({kind:'standard' as const,key:`standard:${row.report_id}`,reportId:row.report_id,row})),more:data.has_more};
          },signal),
          collectObligations<Row>(async p=>{
            const data = await getRecords(ownerId,'artist',p,{signal});
            if (!('obligations' in data)) throw new Error('Respuesta no verificable');
            return {rows:data.obligations.map(row=>({kind:'paypal' as const,key:`paypal:${row.obligation_id}`,reportId:row.report_id,row})),more:data.has_more};
          },signal),
          collectObligations<Row>(async p=>{
            const data=await getAcademicRefunds(ownerId,'artist',p,{signal});
            return {rows:data.refunds.map(row=>({kind:'academic' as const,key:`academic:${row.request_id}`,reportId:row.report_id,row})),more:data.has_more};
          },signal)
        ]);
        signal.throwIfAborted();
        const next:Row[] = [], warnings:string[] = [];
        results.forEach((result,index)=>{
          if(result.status==='fulfilled') next.push(...result.value);
          else warnings.push(index===0?'No fue posible verificar las devoluciones estándar.':index===1?'No fue posible verificar las obligaciones PayPal.':'No fue posible verificar las devoluciones académicas.');
        });
        setRows(next); setErrors(warnings);
      } catch { if(!signal.aborted) setErrors(['No fue posible verificar las operaciones.']); }
      finally { if(!signal.aborted) setLoading(false); }
    })();
    return ()=>{unsubscribe();controller.abort();};
  },[ownerId,revision]);
  const visible = paginateObligations(rows,page);
  return <section aria-label="Seguimiento económico de reportes" className="min-w-0 space-y-4 text-sm text-zinc-300">
    <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs text-zinc-400">Registros estándar, PayPal y PayPal TEST académico, ordenados por número de reporte.</p><button type="button" className={button} disabled={loading||invalidated} onClick={()=>setRevision(v=>v+1)}>Actualizar operaciones</button></div>
    <p className="text-xs text-zinc-400">Los importes pendientes no acreditan movimientos de dinero. Una devolución confirmada por el proveedor no garantiza que el abono bancario ya sea visible. Los registros de prueba no representan dinero real.</p>
    {loading && <p role="status">Cargando operaciones...</p>}
    {invalidated && <p role="alert" className="text-rose-300">Tu sesión ya no está disponible. Vuelve a iniciar sesión.</p>}
    {errors.map(message=><p role="alert" key={message} className="text-rose-300">{message}</p>)}
    {!loading && !invalidated && errors.length===0 && rows.length===0 && <p className="text-zinc-400">No hay obligaciones registradas en las fuentes consultadas.</p>}
    {!loading && !invalidated && errors.length>0 && rows.length>0 && <p className="text-amber-300">Listado parcial: una fuente no está disponible.</p>}
    {!loading && !invalidated && visible.rows.map(item=>item.kind==='academic' ? <AcademicRefundCard key={item.key} row={item.row}/> : item.kind==='standard' ? (
      <article key={item.key} className="rounded-xl border border-zinc-800 p-4 space-y-2">
        <p className="text-xs text-zinc-400">Registro estándar</p><h4 className="font-semibold text-white break-words">{item.row.title}</h4>
        <p>Reporte #{item.row.report_id} · Contratación #{item.row.transaction_id}</p>
        <p>{labels[item.row.refund_status]}: <strong>{clp(item.row.refund_amount_clp)}</strong></p>
        {item.row.refund_confirmed_at && <p>Confirmación: {date(item.row.refund_confirmed_at)}</p>}
        {item.row.resolution_id !== undefined && <SubscriptionEconomicEvidence key={`${ownerId}-${item.row.resolution_id}`} ownerId={ownerId} resolutionId={item.row.resolution_id} amount={item.row.refund_amount_clp} producer={false}/>}
      </article>
    ) : (
      <article key={item.key} className="rounded-xl border border-zinc-800 p-4 space-y-2">
        <p className="text-xs text-zinc-400">Registro PayPal</p><h4 className="font-semibold text-white break-words">{item.row.title}</h4>
        <p>Reporte #{item.row.report_id} · Obligación #{item.row.obligation_id}</p>
        <p>{labels[item.row.refund_status]}: <strong>{clp(item.row.refund_amount_clp)} / {usd(item.row.refund_amount_minor)}</strong></p>
        {item.row.refund_confirmed_at && <p>Confirmación: {date(item.row.refund_confirmed_at)}</p>}
        {item.row.refund_receipt && <PayPalReceipt receipt={item.row.refund_receipt}/>}
      </article>
    ))}
    {!loading && !invalidated && rows.length>0 && <div className="flex flex-wrap items-center justify-between gap-2"><button type="button" className={button} disabled={page<=1} onClick={()=>setPage(v=>v-1)}>Anterior</button><span className="text-zinc-400">Página {page}</span><button type="button" className={button} disabled={!visible.more} onClick={()=>setPage(v=>v+1)}>Siguiente</button></div>}
  </section>;
}
export function ArtistMembershipObligations({ownerId}: {ownerId:string}) {
  return <PrivateObligations key={ownerId} ownerId={ownerId}/>;
}
