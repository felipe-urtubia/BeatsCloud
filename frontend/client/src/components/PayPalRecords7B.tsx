import { useEffect, useState } from 'react';
import { getRecords } from '../paypalRecords7b.mjs';
import { PayPalFine } from './PayPalFine7B2';
import type { Kind, History, Obligations, Receipt, Status } from '../paypalRecords7b.mjs';
const clp=(n:number)=>new Intl.NumberFormat('es-CL',{maximumFractionDigits:0}).format(n)+' CLP';
const usd=(n:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(n/100)+' USD';
const date=(s:string)=>new Date(s).toLocaleString('es-CL');
const labels:Record<Status,string>={PENDING:'Pendiente',PROCESSING:'En procesamiento',REVIEW_REQUIRED:'Requiere revisión',CONFIRMED:'Confirmado por el proveedor'};
const button='rounded-lg border border-zinc-600 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40';
function InternalReceipt({receipt}:{receipt:Receipt}){
  return <details className="rounded-lg border border-zinc-700 p-3"><summary className="cursor-pointer font-semibold">Comprobante interno PayPal</summary><p className="mt-2 break-all">Referencia: {receipt.reference}</p><p>{clp(receipt.amount_clp)} / {usd(receipt.amount_minor)}</p>{receipt.rate_clp_per_usd && <p>Tasa: {receipt.rate_clp_per_usd} CLP/USD</p>}<p>Confirmación: {date(receipt.confirmed_at)}</p><p className="text-zinc-400">Confirmación interna del proveedor. No acredita abono bancario ni constituye documento tributario.</p></details>;
}
function RecordPage({owner,kind,page,onPage}:{owner:string;kind:Kind;page:number;onPage:(p:number)=>void}){
  const [data,setData]=useState<History|Obligations|null>(null);
  const [error,setError]=useState(false);const [revision,setRevision]=useState(0);
  useEffect(()=>{const controller=new AbortController();setData(null);setError(false);void getRecords(owner,kind,page,{signal:controller.signal}).then(x=>{if(!controller.signal.aborted)setData(x);}).catch(()=>{if(!controller.signal.aborted)setError(true);});return()=>controller.abort();},[owner,kind,page,revision]);
  const next=data?('results' in data?data.has_next:data.has_more):false;
  return <>
    {error?<p role="alert">No fue posible verificar los registros PayPal. <button type="button" className={button} onClick={()=>setRevision(v=>v+1)}>Reintentar consulta</button></p>:!data?<p role="status">Consultando registros privados...</p>:null}
    {data && 'results' in data && <>{data.results.length===0 && <p>No hay suscripciones PayPal en esta página.</p>}{data.results.map(r=><article key={r.order_id} className="rounded-xl border border-zinc-800 p-4 space-y-2"><h4 className="font-semibold text-white break-words">{r.contract.detalle}</h4><p>{clp(r.amount_clp)} / {usd(r.amount_minor)}</p><p>{r.refund_confirmed?'Devolución confirmada':r.contract_eligible?'Dentro del período contractual, sin devolución confirmada':'Fuera del período contractual'}</p><p>Inicio: {date(r.starts_at)} · Vencimiento: {date(r.expires_at)}</p><details className="rounded-lg border border-zinc-700 p-3"><summary className="cursor-pointer font-semibold">Comprobante interno de suscripción</summary><p className="mt-2 break-all">Referencia: {r.receipt_id}</p><p>Captura: {date(r.captured_at)}</p><p>Tasa original: {r.exchange_rate_clp_per_usd} CLP/USD</p><p className="break-words">{r.contract.descripcion}</p><p>Duración: {r.contract.duracion_cantidad} {r.contract.duracion_unidad==='anios'?'años':'meses'}</p>{r.contract.beneficios.map((b,i)=><p key={i} className="break-words">{b}</p>)}{r.refund_confirmed_at && <p>Devolución: {date(r.refund_confirmed_at)}</p>}<p className="text-zinc-400">Registro interno; no constituye documento tributario.</p></details></article>)}</>}
    {data && 'obligations' in data && <>{data.obligations.length===0 && <p>No hay obligaciones PayPal en esta página.</p>}{data.obligations.map(r=><article key={r.obligation_id} className="rounded-xl border border-zinc-800 p-4 space-y-2"><h4 className="font-semibold text-white break-words">{r.title}</h4><p>Reporte #{r.report_id} · Obligación #{r.obligation_id}</p><p>Devolución: {labels[r.refund_status]} · {clp(r.refund_amount_clp)} / {usd(r.refund_amount_minor)}</p>{r.refund_confirmed_at && <p>Confirmación: {date(r.refund_confirmed_at)}</p>}{kind==='producer' && r.fine_status && r.fine_amount_clp!==undefined && <p>Multa: {labels[r.fine_status]} · {clp(r.fine_amount_clp)}</p>}{kind==='producer' && r.fine_amount_clp!==undefined && r.fine_status!=='CONFIRMED' && <PayPalFine key={`${owner}:${r.obligation_id}`} owner={owner} id={r.obligation_id} amount={r.fine_amount_clp} onConfirmed={()=>setRevision(v=>v+1)}/>}{kind==='producer' && r.fine_receipt && <InternalReceipt receipt={r.fine_receipt}/>}{kind==='artist' && r.refund_receipt && <InternalReceipt receipt={r.refund_receipt}/>}</article>)}</>}
    <div className="flex flex-wrap items-center gap-2"><button type="button" className={button} disabled={page===1} onClick={()=>onPage(page-1)}>Anterior</button><span>Página {page}</span><button type="button" className={button} disabled={!next||page>=10000} onClick={()=>onPage(page+1)}>Siguiente</button></div>
  </>;
}
function ScopedRecords({owner,kind}:{owner:string;kind:Kind}){
  const [page,setPage]=useState(1);
  return <section aria-label={kind==='history'?'Historial PayPal':'Obligaciones PayPal'} className="rounded-2xl border border-zinc-700 bg-zinc-900/50 p-4 space-y-3 text-sm text-zinc-300"><h3 className="font-bold text-white">{kind==='history'?'Historial de suscripciones PayPal':'Obligaciones económicas PayPal'}</h3><RecordPage key={page} owner={owner} kind={kind} page={page} onPage={setPage}/></section>;
}
export function PayPalRecords({ownerId,kind}:{ownerId:string;kind:Kind}){
  if(!/^[1-9][0-9]{0,18}$/.test(ownerId))return null;
  return <ScopedRecords key={`${ownerId}:${kind}`} owner={ownerId} kind={kind}/>;
}
