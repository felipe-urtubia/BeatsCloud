import { useLayoutEffect, useState } from 'react';
import { subscribeToSessionInvalidation } from '../api/django.service';
import { getAcademicRefunds } from '../academicRefundTracking.mjs';
import type { AcademicRefund, AcademicRefundPage } from '../academicRefundTracking.mjs';
const clp=(n:number)=>new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0}).format(n)+' CLP';
const usd=(n:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(n/100)+' USD';
const date=(s:string)=>new Date(s).toLocaleString('es-CL');
const buttonClass='rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40';
export function AcademicRefundCard({row}:{row:AcademicRefund}){
  return <article className="rounded-xl border border-zinc-800 p-4 space-y-2 text-sm text-zinc-300">
    <p className="text-xs text-amber-300">PayPal TEST · Simulación académica</p>
    <h4 className="font-semibold text-white break-words">{row.title}</h4>
    <p>Reporte #{row.report_id} · Solicitud #{row.request_id}</p>
    <p>{row.status==='PENDING'?'Devolución simulada pendiente':'Devolución simulada confirmada'}: <strong>{clp(row.amount_clp)} / {usd(row.amount_minor)}</strong></p>
    <p>Solicitud: {date(row.requested_at)}</p>
    {row.confirmed_at && <p>Confirmación administrativa: {date(row.confirmed_at)}</p>}
    <p className="text-xs text-zinc-400">Sin dinero real. No constituye reembolso de PayPal ni abono bancario.</p>
  </article>;
}
function PrivateProducerRefunds({ownerId}:{ownerId:string}){
  const [page,setPage]=useState(1), [revision,setRevision]=useState(0);
  const [data,setData]=useState<AcademicRefundPage|null>(null), [error,setError]=useState(false), [invalidated,setInvalidated]=useState(false);
  useLayoutEffect(()=>{
    const controller=new AbortController(); setData(null); setError(false);
    const unsubscribe=subscribeToSessionInvalidation(()=>{controller.abort();setData(null);setError(false);setInvalidated(true);});
    void getAcademicRefunds(ownerId,'producer',page,{signal:controller.signal}).then(x=>{if(!controller.signal.aborted)setData(x);}).catch(()=>{if(!controller.signal.aborted)setError(true);});
    return ()=>{controller.abort();unsubscribe();};
  },[ownerId,page,revision]);
  return <section aria-label="Devoluciones académicas PayPal" className="col-span-full w-full rounded-2xl border border-zinc-700 bg-zinc-900/50 p-5 space-y-3 text-sm text-zinc-300">
    <h3 className="text-lg font-bold text-white">Devoluciones académicas PayPal TEST</h3>
    <p className="text-xs text-zinc-400">Operaciones de simulación independientes de las obligaciones comerciales.</p>
    {invalidated?<p role="alert">Sesión no disponible.</p>:error?<p role="alert">No fue posible verificar las devoluciones académicas.</p>:!data?<p role="status">Consultando devoluciones académicas...</p>:data.refunds.length===0?<p>No hay devoluciones académicas registradas.</p>:data.refunds.map(row=><AcademicRefundCard key={row.request_id} row={row}/>)}
    {!invalidated && <div className="flex flex-wrap items-center justify-between gap-2"><button type="button" className={buttonClass} disabled={page<=1 || !data} onClick={()=>setPage(v=>v-1)}>Anterior</button><span className="text-zinc-400">Página {page}</span><button type="button" className={buttonClass} disabled={!data?.has_more} onClick={()=>setPage(v=>v+1)}>Siguiente</button><button type="button" className={buttonClass} onClick={()=>setRevision(v=>v+1)}>Actualizar</button></div>}
  </section>;
}
export function ProducerAcademicRefunds({ownerId}:{ownerId:string}){return <PrivateProducerRefunds key={ownerId} ownerId={ownerId}/>;}
