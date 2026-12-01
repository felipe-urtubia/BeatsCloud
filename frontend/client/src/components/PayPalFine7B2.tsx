import {useEffect,useRef,useState} from 'react';
import {fineAPI,state,quote,accepted,actions,startResult,complete} from '../paypalFine7b2.mjs';
import type {FineState,Quote,Terms} from '../paypalFine7b2.mjs';
const button='rounded-lg border border-zinc-600 px-3 py-2 text-sm font-semibold disabled:opacity-40';
function Amount({t}:{t:Terms}){return <p>{t.amount_clp.toLocaleString('es-CL')} CLP / {(t.amount_minor/100).toFixed(2)} USD · Tasa {t.rate_clp_per_usd} CLP/USD</p>;}
function Fine({owner,id,amount,onConfirmed}:{owner:string;id:number;amount:number;onConfirmed:()=>void}){
 const [s,setS]=useState<FineState|null>(null),[q,setQ]=useState<Quote|null>(null),[link,setLink]=useState<string|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(false),[now,setNow]=useState(Date.now());
 const controller=useRef<AbortController|null>(null),lock=useRef(false);
 useEffect(()=>{const c=new AbortController();controller.current=c;void fineAPI(owner,{signal:c.signal}).state(id).then(x=>{if(!c.signal.aborted)setS(state(x,owner,id,amount));}).catch(()=>{if(!c.signal.aborted)setError(true);});return()=>{c.abort();controller.current=null;};},[owner,id,amount]);
 useEffect(()=>{if(!q)return;const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);},[q]);
 const a=actions(s);
 async function run(kind:'refresh'|'quote'|'accept'|'start'|'confirm'|'recover'){
  const c=controller.current;if(!c||c.signal.aborted||lock.current)return;
  lock.current=true;setBusy(true);setError(false);setLink(null);
  const api=fineAPI(owner,{signal:c.signal});
  try{
   const fresh=state(await api.state(id),owner,id,amount);c.signal.throwIfAborted();setS(fresh);
   const allowed=actions(fresh);let nextLink:string|null=null;let orderId:number|null=null;
   if(kind==='quote'&&allowed.quote){const started=Date.now(),value=await api.quote(id,amount);if((value as {accepted?:boolean})?.accepted!==true){const quoted=quote(value,amount,started);c.signal.throwIfAborted();setNow(Date.now());setQ(quoted);}else setQ(null);}
   else if(kind==='accept'&&allowed.quote&&q&&q.reservation_id===fresh.reservation_id&&Date.now()<q.deadline){accepted(await api.accept(q.reservation_id,q.quote_token),q);setQ(null);}
   else if(kind==='start'&&allowed.start&&fresh.intent){if(!s?.intent||s.intent.intent_id!==fresh.intent.intent_id||s.intent.amount_minor!==fresh.intent.amount_minor||s.intent.rate_clp_per_usd!==fresh.intent.rate_clp_per_usd)throw new Error('changed');const result=startResult(await api.start(fresh.intent.intent_id),fresh.order?.order_id??null);nextLink=result.approval_url;orderId=result.order_id;}
   else if(kind==='confirm'&&allowed.confirm&&fresh.order&&s?.order?.order_id===fresh.order.order_id){complete(await api.confirm(fresh.order.order_id),fresh.order.order_id);}
   else if(kind==='recover'&&allowed.recover&&fresh.order&&s?.order?.order_id===fresh.order.order_id){complete(await api.recover(fresh.order.order_id),fresh.order.order_id);}
   else if(kind!=='refresh')throw new Error('changed');
   const updated=state(await api.state(id),owner,id,amount);c.signal.throwIfAborted();setS(updated);
   if(updated.intent||!updated.enabled)setQ(null);
   if(nextLink&&updated.enabled&&updated.order&&updated.order.order_id===orderId&&updated.order.status==='PENDING'&&updated.order.capture_status===null)setLink(nextLink);
  }catch{if(!c.signal.aborted){setS(null);setQ(null);setError(true);}}finally{lock.current=false;if(!c.signal.aborted)setBusy(false);}
 }
 return <section aria-label="Pago multa PayPal" className="space-y-2 rounded-lg border border-zinc-700 p-3">
  {error&&<p role="alert">No se pudo verificar el resultado. Consulta el estado antes de repetir una acción.</p>}
  {!s&&!error&&<p role="status">Consultando estado privado...</p>}
  {s&&!s.enabled&&<p>Pagos de multas PayPal deshabilitados.</p>}
  {s?.intent&&<><p>Importe aceptado:</p><Amount t={s.intent}/></>}
  {s?.order&&<p>Orden interna #{s.order.order_id} · Estado: {s.order.capture_status??s.order.status}</p>}
  {a.quote&&<button type="button" className={button} disabled={busy} onClick={()=>void run('quote')}>Cotizar multa en USD</button>}
  {a.quote&&q&&<><Amount t={q}/><p>La cotización vence en {Math.max(0,Math.ceil((q.deadline-now)/1000))} s.</p><button type="button" className={button} disabled={busy||now>=q.deadline} onClick={()=>void run('accept')}>Aceptar importe USD</button></>}
  {a.start&&<button type="button" className={button} disabled={busy} onClick={()=>void run('start')}>{s?.order?'Consultar enlace de aprobación':'Iniciar pago PayPal'}</button>}
  {link&&!busy&&<a href={link} rel="noreferrer" className="block text-amber-300 underline">Abrir PayPal para aprobar el pago</a>}
  {a.confirm&&<button type="button" className={button} disabled={busy} onClick={()=>void run('confirm')}>Ya aprobé en PayPal: confirmar cobro</button>}
  {a.recover&&<button type="button" className={button} disabled={busy} onClick={()=>void run('recover')}>Conciliar pago sin nuevo cobro</button>}
  {s?.order?.capture_status==='CONFIRMED'&&<button type="button" className={button} onClick={onConfirmed}>Actualizar comprobante</button>}
  {s?.order?.status==='REVIEW_REQUIRED'&&<p>La creación requiere revisión administrativa. No se iniciará otra orden.</p>}
  <button type="button" className={button} disabled={busy} onClick={()=>void run('refresh')}>Consultar estado</button>
 </section>;
}
export function PayPalFine({owner,id,amount,onConfirmed}:{owner:string;id:number;amount:number;onConfirmed:()=>void}){
 const [open,setOpen]=useState(false);return <><button type="button" className={button} onClick={()=>setOpen(x=>!x)}>{open?'Cerrar gestión de multa':'Gestionar multa PayPal'}</button>{open&&<Fine key={`${owner}:${id}:${amount}`} owner={owner} id={id} amount={amount} onConfirmed={onConfirmed}/>}</>;
}
