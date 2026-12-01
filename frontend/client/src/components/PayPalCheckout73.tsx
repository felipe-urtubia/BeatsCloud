import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useApp } from '../context/AppContext';
import { clearJournal, JOURNAL_EVENT, makeCheckoutAPI, readJournal, reserveAndQuote, startQuoted, validateOrder } from '../paypalCheckout73.mjs';
import type { Journal, Order, PreparedQuote, SubscriptionInput } from '../paypalCheckout73.mjs';

const errorText = 'No fue posible verificar la operación. No repitas el pago; revisa la orden pendiente.';
const buttonClass = 'rounded-xl border border-zinc-600 px-4 py-2 text-sm font-bold text-zinc-100 disabled:opacity-40';
const clp = (n: number) => new Intl.NumberFormat('es-CL', { style:'currency', currency:'CLP', maximumFractionDigits:0 }).format(n);
const usd = (n: number) => new Intl.NumberFormat('en-US', { style:'currency', currency:'USD' }).format(n/100);
function useScope() {
  const ref = useRef<AbortController | null>(null);
  useLayoutEffect(() => { const scope = new AbortController(); ref.current=scope; return () => {scope.abort(); ref.current=null;}; }, []);
  return ref;
}

export function usePayPalJournal(owner: string | null) {
  const [value,setValue]=useState<{owner:string|null; pending:boolean; entry:Journal|null}>({owner:null,pending:false,entry:null});
  useLayoutEffect(() => {
    const refresh=()=>{ if(!owner){setValue({owner,pending:false,entry:null});return;} try {const entry=readJournal(owner); setValue({owner,pending:entry!==null,entry});}catch{setValue({owner,pending:true,entry:null});} };
    refresh(); window.addEventListener(JOURNAL_EVENT,refresh); window.addEventListener('storage',refresh);
    return ()=>{window.removeEventListener(JOURNAL_EVENT,refresh);window.removeEventListener('storage',refresh);};
  },[owner]);
  return value.owner===owner ? value : {owner,pending:!!owner,entry:null};
}

export function PayPalCheckoutPanel({owner,kind,amount,allowed,subscription}: {owner:string;kind:'CART'|'SUBSCRIPTION';amount:number;allowed:boolean;subscription?:SubscriptionInput}) {
  const scope=useScope(); const busyRef=useRef(false);
  const [busy,setBusy]=useState(false); const [message,setMessage]=useState('');
  const [prepared,setPrepared]=useState<PreparedQuote|null>(null);
  const [accepted,setAccepted]=useState(false); const [now,setNow]=useState(Date.now);
  const journal=usePayPalJournal(owner);
  useEffect(()=>{const t=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(t);},[]);
  const ownPrepared=!!prepared && prepared.entry.order_id===journal.entry?.order_id && prepared.entry.amount_clp===amount;
  const reserve=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !allowed || busyRef.current || journal.pending || !Number.isSafeInteger(amount) || amount<=0)return;
    busyRef.current=true;setBusy(true);setMessage('');
    try{ const result=await reserveAndQuote(makeCheckoutAPI(owner,{signal}),{owner,kind,amount_clp:amount,order_id:null},subscription);signal.throwIfAborted();setPrepared(result);setAccepted(false);setNow(Date.now()); }
    catch{if(!signal.aborted)setMessage(errorText);}
    finally{busyRef.current=false;if(!signal.aborted)setBusy(false);}
  };
  const start=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !allowed || !prepared || !ownPrepared || !accepted || busyRef.current || Date.now()>=prepared.quote.deadline)return;
    busyRef.current=true;setBusy(true);setMessage('');setAccepted(false);
    try {const result=await startQuoted(makeCheckoutAPI(owner,{signal}),prepared.entry,prepared.quote);signal.throwIfAborted();window.location.assign(result.approval_url);}
    catch{if(!signal.aborted){setPrepared(null);setMessage(errorText);setBusy(false);busyRef.current=false;}}
  };
  return <section aria-label="Pago PayPal" className="rounded-xl border border-zinc-700 bg-zinc-900/60 p-4 space-y-3 text-sm text-zinc-300">
    <h4 className="font-bold text-white">PayPal</h4>
    {!prepared && !journal.pending && <button type="button" className={buttonClass} disabled={!allowed||busy||amount<=0} onClick={()=>void reserve()}>Cotizar en PayPal</button>}
    {ownPrepared && prepared && <>
      <p>Total de la orden: {clp(prepared.quote.amount_clp)} CLP</p>
      <p className="text-xl font-bold text-white">{usd(prepared.quote.amount_minor)} USD</p>
      <p>Tasa de conversión: {prepared.quote.rate} CLP/USD. PayPal puede aplicar sus propias condiciones de conversión.</p>
      <p>Vigencia: {Math.max(0,Math.ceil((prepared.quote.deadline-now)/1000))} segundos.</p>
      <label className="flex items-start gap-2"><input type="checkbox" checked={accepted} disabled={busy||now>=prepared.quote.deadline||!allowed} onChange={e=>setAccepted(e.target.checked)}/>Acepto el importe en USD de esta orden.</label>
      <button type="button" className={buttonClass} disabled={!allowed||busy||!accepted||now>=prepared.quote.deadline} onClick={()=>void start()}>Continuar a PayPal</button>
    </>}
    {journal.pending && <p role="status">Existe una orden en revisión o pendiente. Si sales de esta pantalla, consulta el panel de orden pendiente. No inicies otro pago.</p>}
    {message && <p role="alert" className="text-amber-300">{message}</p>}
  </section>;
}

function PendingOrder({owner}: {owner:string}) {
  const scope=useScope(); const journal=usePayPalJournal(owner);
  const [order,setOrder]=useState<Order|null>(null); const [message,setMessage]=useState(''); const [busy,setBusy]=useState(false);
  const busyRef=useRef(false);
  const entry=journal.entry;
  const action=async (mode:'status'|'cancel'|'confirm'|'recover')=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !entry?.order_id || busyRef.current)return;
    busyRef.current=true;setBusy(true);setMessage('');
    try{
      const api=makeCheckoutAPI(owner,{signal});
      let checked=validateOrder(await api.status(entry.order_id),entry);
      if(mode==='cancel' && checked.status==='OPEN' && checked.attempt===null) checked=validateOrder(await api.cancel(entry.order_id),entry);
      else if(mode==='confirm' && checked.attempt?.status==='PENDING') checked=validateOrder(await api.confirm(checked.attempt.attempt_id),entry);
      else if(mode==='recover' && checked.attempt && ['REVIEW_REQUIRED','CAPTURED','PENDING'].includes(checked.attempt.status)) checked=validateOrder(await api.recover(checked.attempt.attempt_id),entry);
      signal.throwIfAborted();setOrder(checked);
      if(checked.fulfilled){setMessage('Pago confirmado y entrega registrada por el servidor. Actualiza la página para consultar tus compras.');}
      else if(checked.status==='CANCELLED'){clearJournal(entry);setMessage('Orden cancelada por el servidor.');}
      else setMessage('La orden aún no está completada. No repitas el pago.');
    }catch{if(!signal.aborted){setOrder(null);setMessage(errorText);}}
    finally{busyRef.current=false;if(!signal.aborted)setBusy(false);}
  };
  const current=order?.order_id===entry?.order_id ? order : null;
  const finish=()=>{if(entry && current?.fulfilled){try{clearJournal(entry);window.location.reload();}catch{setMessage(errorText);}}};
  if(!journal.pending && !message)return null;
  return <section aria-label="Orden PayPal pendiente" className="mb-4 rounded-xl border border-amber-400/40 bg-zinc-900 p-4 space-y-2 text-sm text-zinc-200">
    <h3 className="font-bold">Orden PayPal pendiente</h3>
    {entry && <p>{entry.kind==='CART'?'Carrito':'Suscripción'} · {clp(entry.amount_clp)} CLP</p>}
    {!entry?.order_id && journal.pending && <p role="alert">No se dispone de una referencia verificable. Solicita revisión al soporte antes de volver a pagar.</p>}
    {entry?.order_id && <div className="flex flex-wrap gap-2">
      <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('status')}>Consultar estado</button>
      {current?.status==='OPEN' && current.attempt===null && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('cancel')}>Cancelar orden sin iniciar</button>}
      {current?.attempt?.status==='PENDING' && !current.fulfilled && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('confirm')}>Confirmar pago aprobado en PayPal</button>}
      {current?.attempt && ['REVIEW_REQUIRED','CAPTURED','PENDING'].includes(current.attempt.status) && !current.fulfilled && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('recover')}>Recuperar pago</button>}
      {current?.fulfilled && <button type="button" className={buttonClass} disabled={busy} onClick={finish}>Actualizar mis compras</button>}
    </div>}
    {message && <p role="status">{message}</p>}
  </section>;
}

export function PayPalPendingOrder(){
  const {currentUser,configuredMode,isSwitchingAccount}=useApp();
  if(configuredMode!=='hybrid'||isSwitchingAccount||currentUser?.role!=='artista'||currentUser.hasProfile!==true)return null;
  return <PendingOrder key={currentUser.id} owner={currentUser.id}/>;
}
