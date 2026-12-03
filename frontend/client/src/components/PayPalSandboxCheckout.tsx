import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useApp } from '../context/AppContext';
import { RECEIPT_EVENT } from '../paypalDemoReceipts.mjs';
import { clearJournal, JOURNAL_EVENT, makeCheckoutAPI, readJournal, reserveAndQuote, refreshReservedQuote, startQuoted, validateOrder, validateCapture, validateCompletion } from '../paypalSandboxDemo.mjs';
import type { Journal, Order, PreparedQuote, SubscriptionInput } from '../paypalSandboxDemo.mjs';
import { rememberPayPalStart, readPayPalReturn, claimPayPalReturn, finishPayPalReturn, claimPayPalCancellation, cancelPayPalOrder } from '../paypalAutoReturn.mjs';

const errorText = 'No fue posible verificar la operación. No repitas el pago; revisa la orden pendiente.';
const buttonClass = 'rounded-xl border border-zinc-600 px-4 py-2 text-sm font-bold text-zinc-100 disabled:opacity-40';
const clp = (n: number) => new Intl.NumberFormat('es-CL', { style:'currency', currency:'CLP', maximumFractionDigits:0 }).format(n);
const usd = (n: number) => new Intl.NumberFormat('en-US', { style:'currency', currency:'USD' }).format(n/100);
function cleanCancelURL() {
  const url=new URL(window.location.href);
  if(url.searchParams.get('paypal_demo')!=='cancel')return;
  for(const key of ['paypal_demo','token','PayerID'])url.searchParams.delete(key);
  window.history.replaceState(window.history.state,'',`${url.pathname}${url.search}${url.hash}`);
}
function CancellationNotice({onClose}: {onClose:()=>void}) {
  return <div role="status" className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-400/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
    <div><p className="font-bold">Pedido PayPal cancelado</p><p>No se registró ninguna compra ni contratación por esta orden.</p></div>
    <button type="button" className={buttonClass} onClick={onClose} aria-label="Cerrar confirmación de cancelación">Cerrar</button>
  </div>;
}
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

export function PayPalCheckoutPanel({owner,kind,amount,allowed,allowReserved=allowed,subscription}: {owner:string;kind:'CART'|'SUBSCRIPTION';amount:number;allowed:boolean;allowReserved?:boolean;subscription?:SubscriptionInput}) {
  const scope=useScope(); const busyRef=useRef(false);
  const [busy,setBusy]=useState(false); const [message,setMessage]=useState('');
  const [prepared,setPrepared]=useState<PreparedQuote|null>(null);
  const [cancelled,setCancelled]=useState(false);
  const [accepted,setAccepted]=useState(false); const [now,setNow]=useState(Date.now);
  const journal=usePayPalJournal(owner);
  // Internal expiry only: no visible countdown and no automatic network requests.
  useEffect(()=>{
    if(!prepared)return;
    const deadline=prepared.quote.deadline;
    const expire=()=>{setNow(Date.now());setAccepted(false);};
    const timer=window.setTimeout(expire,Math.max(0,deadline-Date.now())+1);
    const check=()=>{if(Date.now()>=deadline)expire();};
    window.addEventListener('focus',check);
    document.addEventListener('visibilitychange',check);
    return()=>{window.clearTimeout(timer);window.removeEventListener('focus',check);document.removeEventListener('visibilitychange',check);};
  },[prepared]);
  const ownPrepared=!!prepared && prepared.entry.order_id===journal.entry?.order_id && prepared.entry.amount_clp===amount;
  const reserve=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !allowed || busyRef.current || journal.pending || !Number.isSafeInteger(amount) || amount<=0)return;
    busyRef.current=true;setBusy(true);setMessage('');setCancelled(false);
    try{ const result=await reserveAndQuote(makeCheckoutAPI(owner,{signal}),{owner,kind,amount_clp:amount,order_id:null},subscription);signal.throwIfAborted();setPrepared(result);setAccepted(false);setNow(Date.now()); }
    catch{if(!signal.aborted)setMessage(errorText);}
    finally{busyRef.current=false;if(!signal.aborted)setBusy(false);}
  };
  const expired=!!prepared && now>=prepared.quote.deadline;
  const refresh=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !allowReserved || !prepared || !ownPrepared || busyRef.current)return;
    busyRef.current=true;setBusy(true);setMessage('');setAccepted(false);
    try{
      const result=await refreshReservedQuote(makeCheckoutAPI(owner,{signal}),prepared.entry,window.localStorage,signal);
      signal.throwIfAborted();setPrepared(result);setNow(Date.now());
    }catch{if(!signal.aborted)setMessage('No fue posible actualizar la cotización. Verifica la orden pendiente o cancélala antes de intentar otro pago.');}
    finally{busyRef.current=false;if(!signal.aborted)setBusy(false);}
  };
  const start=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !allowReserved || !prepared || !ownPrepared || !accepted || busyRef.current)return;
    if(Date.now()>=prepared.quote.deadline){setNow(Date.now());setAccepted(false);return;}
    busyRef.current=true;setBusy(true);setMessage('');setAccepted(false);
    try {
      const result=await startQuoted(makeCheckoutAPI(owner,{signal}),prepared.entry,prepared.quote);
      signal.throwIfAborted();
      // If browser storage is unavailable, retain the existing manual recovery path.
      try { await rememberPayPalStart(prepared.entry,result,window.sessionStorage,signal); }
      catch { signal.throwIfAborted(); }
      signal.throwIfAborted();window.location.assign(result.approval_url);
    }
    catch{if(!signal.aborted){
      // An uncertain start is never retried automatically. A new quote must
      // prove that the same order is still OPEN and has no payment attempt.
      setPrepared({...prepared,quote:{...prepared.quote,deadline:0}});
      setNow(Date.now());setAccepted(false);setMessage(errorText);setBusy(false);busyRef.current=false;
    }}
  };
  const cancelPrepared=async()=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !prepared || !ownPrepared || busyRef.current || !prepared.entry.order_id)return;
    busyRef.current=true;setBusy(true);setMessage('');
    try{
      const api=makeCheckoutAPI(owner,{signal});
      const checked=validateOrder(await api.cancel(prepared.entry.order_id),prepared.entry);
      if(checked.status!=='CANCELLED')throw new Error(errorText);
      const final=validateOrder(await api.status(prepared.entry.order_id),prepared.entry);
      signal.throwIfAborted();
      if(final.status!=='CANCELLED'||final.attempt!==null)throw new Error(errorText);
      clearJournal(prepared.entry);setPrepared(null);setAccepted(false);setCancelled(true);cleanCancelURL();
    }catch{if(!signal.aborted)setMessage(errorText);}
    finally{busyRef.current=false;if(!signal.aborted)setBusy(false);}
  };
  return <section aria-label="Pago PayPal" className="rounded-xl border border-zinc-700 bg-zinc-900/60 p-4 space-y-3 text-sm text-zinc-300">
    {cancelled && <CancellationNotice onClose={()=>setCancelled(false)} />}
    <h4 className="font-bold text-white">Pagar con PayPal Sandbox</h4><p>El importe se convierte a USD mediante una cotización de prueba del servidor. No entrega derechos comerciales.</p>
    {!prepared && !journal.pending && <button type="button" className={buttonClass} disabled={!allowed||busy||amount<=0} onClick={()=>void reserve()}>{busy?'Preparando cotización...':'Consultar importe en USD'}</button>}
    {ownPrepared && prepared && <>
      <p>Total de la orden: {clp(prepared.quote.amount_clp)} CLP</p>
      <p className="text-xl font-bold text-white">{usd(prepared.quote.amount_minor)} USD</p>
      <p>Tasa de prueba: {prepared.quote.rate} CLP/USD.</p>
      {expired ? <div className="space-y-2">
        <p role="status" className="text-amber-300">Actualiza la cotización para continuar.</p>
        <button type="button" className={buttonClass} disabled={busy||!allowReserved} onClick={()=>void refresh()}>{busy?'Actualizando...':'Actualizar cotización'}</button>
      </div> : <>
        <label className="flex items-start gap-2"><input type="checkbox" checked={accepted} disabled={busy||!allowReserved} onChange={e=>setAccepted(e.target.checked)}/>Acepto el importe en USD de esta orden.</label>
        <button type="button" className={buttonClass} disabled={!allowReserved||busy||!accepted} onClick={()=>void start()}>{busy?'Procesando...':`Pagar ${usd(prepared.quote.amount_minor)} con PayPal`}</button>
      </>}
      <button type="button" className={buttonClass} disabled={busy} onClick={()=>void cancelPrepared()}>Cancelar pedido</button>
    </>}
    {journal.pending && !expired && <p role="status">{ownPrepared && prepared && now < prepared.quote.deadline && !busy
      ? 'Orden reservada. Acepta el importe y continúa con PayPal Sandbox. No inicies otro pago.'
      : 'Existe una orden en revisión o pendiente. Si sales de esta pantalla, consulta el panel de orden pendiente. No inicies otro pago.'}</p>}
    {message && <p role="alert" className="text-amber-300">{message}</p>}
  </section>;
}

export type ConfirmedSandboxPayment = { ownerId: string; kind: 'CART' | 'SUBSCRIPTION'; orderId: string; amountClp: number };

function PendingOrder({owner,onComplete}: {owner:string;onComplete?: (payment: ConfirmedSandboxPayment) => void}) {
  const scope=useScope(); const journal=usePayPalJournal(owner);
  const [order,setOrder]=useState<Order|null>(null); const [message,setMessage]=useState(''); const [busy,setBusy]=useState(false);
  const busyRef=useRef(false);
  const [automatic,setAutomatic]=useState(false);
  const [cancelling,setCancelling]=useState(false);
  const [cancelled,setCancelled]=useState(false);
  const entry=journal.entry;
  useEffect(()=>{if(entry?.order_id)setCancelled(false);},[entry?.order_id]);
  const action=async (mode:'status'|'cancel'|'confirm'|'recover'|'complete'|'return'|'cancel-return')=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !entry?.order_id || busyRef.current)return;
    busyRef.current=true;setBusy(true);setMessage('');setCancelled(false);setAutomatic(mode==='return'||mode==='cancel-return');setCancelling(mode==='cancel'||mode==='cancel-return');
    try{
      const api=makeCheckoutAPI(owner,{signal});
      const claim=mode==='return' ? await claimPayPalReturn(entry,window.location.href,window.sessionStorage,signal) : null;
      if(mode==='return' && !claim) {
        setMessage('No pudimos asociar el retorno a un intento iniciado en esta pestaña. Consulta el estado de tu orden; no vuelvas a pagar.');
        return;
      }
      const cancelClaim=mode==='cancel-return' ? await claimPayPalCancellation(entry,window.location.href,window.sessionStorage,signal) : null;
      if(mode==='cancel-return' && !cancelClaim){
        setMessage('No se pudo asociar este retorno. Usa Cancelar pedido para verificar la orden con PayPal.');
        return;
      }
      let checked=mode==='cancel'||mode==='cancel-return'
        ? await cancelPayPalOrder(api,entry,{claim:cancelClaim??undefined,signal})
        : claim ? await finishPayPalReturn(api,entry,claim,{signal}) : validateOrder(await api.status(entry.order_id),entry);
      if(mode==='confirm'  && checked.attempt?.status==='PENDING') {
        validateCapture(await api.confirm(checked.attempt.attempt_id),checked.attempt);
        checked=validateOrder(await api.status(entry.order_id),entry);
      } else if(mode==='recover' && checked.attempt?.status==='REVIEW_REQUIRED') {
        validateCapture(await api.recover(checked.attempt.attempt_id),checked.attempt);
        checked=validateOrder(await api.status(entry.order_id),entry);
      } else if(mode==='complete' && checked.status==='REVIEW_REQUIRED' && checked.attempt?.status==='CAPTURED') {
        validateCompletion(await api.complete(checked.attempt.attempt_id),entry,checked.attempt);
        checked=validateOrder(await api.status(entry.order_id),entry);
      }
      signal.throwIfAborted();setOrder(checked);
      if(checked.test_completed){
        setMessage('Pago Sandbox confirmado. Sin dinero real ni entrega comercial.');
        window.dispatchEvent(new Event(RECEIPT_EVENT));
        if(onComplete && checked.status==='TEST_COMPLETED' && checked.environment==='TEST' && checked.kind===entry.kind && checked.amount_clp===entry.amount_clp){
          clearJournal(entry);setMessage('');setOrder(null);
          onComplete({ownerId:owner,kind:checked.kind,orderId:checked.order_id,amountClp:checked.amount_clp});
        }
      }
      else if(checked.status==='CANCELLED'){clearJournal(entry);setOrder(null);setMessage('');setCancelled(true);cleanCancelURL();}
      else setMessage('La orden aún no está completada. No repitas el pago.');
    }catch{if(!signal.aborted){setOrder(null);setMessage(mode==='cancel'||mode==='cancel-return'?'No se pudo confirmar la cancelación. Consulta el estado; no repitas el pago.':errorText);}}
    finally{busyRef.current=false;if(!signal.aborted){setBusy(false);setAutomatic(false);setCancelling(false);}}
  };
  useEffect(()=>{
    if(!entry?.order_id)return;
    const returned=readPayPalReturn(window.location.href);
    if(returned?.kind==='cancel'){
      const timer=window.setTimeout(()=>void action('cancel-return'),0);
      return ()=>window.clearTimeout(timer);
    }
    if(returned?.kind!=='return')return;
    // Defer until layout effects and account-scoped journal hydration settle.
    // Cleanup also prevents a duplicate automatic action in React StrictMode.
    const timer=window.setTimeout(()=>void action('return'),0);
    return ()=>window.clearTimeout(timer);
  },[owner,entry?.order_id]);
  const current=order?.order_id===entry?.order_id ? order : null;
  const finish=()=>{if(entry && current?.test_completed && current.status==='TEST_COMPLETED' && current.environment==='TEST' && current.kind===entry.kind && current.amount_clp===entry.amount_clp){try{
    clearJournal(entry);setMessage('');setOrder(null);
    if(onComplete) onComplete({ownerId:owner,kind:current.kind,orderId:current.order_id,amountClp:current.amount_clp});
    else window.location.reload();
  }catch{setMessage(errorText);}}};
  if(!journal.pending && cancelled)return <CancellationNotice onClose={()=>setCancelled(false)} />;
  if(!journal.pending && !message)return null;
  return <section aria-label="Estado de orden PayPal Sandbox" className="mb-4 rounded-xl border border-amber-400/40 bg-zinc-900 p-4 space-y-2 text-sm text-zinc-200">
    <h3 className="font-bold">{automatic?(cancelling?'Verificando cancelación PayPal...':'Verificando tu pago PayPal...'):current?.test_completed ? 'Orden PayPal Sandbox completada' : 'Orden PayPal Sandbox pendiente'}</h3>
    {automatic && <div role="status" aria-live="polite" className="flex items-center gap-3 rounded-xl bg-amber-400/10 p-3 text-amber-200">
      <span aria-hidden="true" className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-amber-400/30 border-t-amber-400" />
      <div><p className="font-bold">{cancelling?'Comprobando que no se haya aprobado el pago':'Retorno recibido · verificando con PayPal'}</p><p className="text-xs">{cancelling?'Solo liberaremos la orden cuando el servidor confirme la cancelación.':'Registraremos tu compra o membresía cuando el servidor confirme el pago. No cierres esta página ni inicies otro pago.'}</p></div>
    </div>}
    {entry && <p>{entry.kind==='CART'?'Carrito':'Suscripción'} · {clp(entry.amount_clp)} CLP</p>}
    {!entry?.order_id && journal.pending && <p role="alert">No se dispone de una referencia verificable. Solicita revisión al soporte antes de volver a pagar.</p>}
    {entry?.order_id && !automatic && <div className="flex flex-wrap gap-2">
      <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('status')}>Consultar estado</button>
      {(!current || (current.status==='OPEN' && (!current.attempt || current.attempt.status==='PENDING'))) && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('cancel')}>Cancelar pedido</button>}
      {current?.attempt?.status==='PENDING' && !current.test_completed && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('confirm')}>Confirmar pago aprobado en PayPal</button>}
      {current?.attempt && current.attempt.status==='REVIEW_REQUIRED' && !current.test_completed && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('recover')}>Recuperar pago</button>}
      {current?.status==='REVIEW_REQUIRED' && current.attempt?.status==='CAPTURED' && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('complete')}>Registrar comprobante Sandbox</button>}
      {current?.test_completed && <p role="status">Pago de prueba registrado: {usd(current.attempt!.amount_minor)} USD. No se emitió licencia comercial.</p>}
      {current?.test_completed && <button type="button" className={buttonClass} disabled={busy} onClick={finish}>Ir a mis compras o membresías</button>}
    </div>}
    {message && <p role="status">{message}</p>}
  </section>;
}

export function PayPalPendingOrder({onComplete}: {onComplete?: (payment: ConfirmedSandboxPayment) => void} = {}){
  const {currentUser,configuredMode,isSwitchingAccount}=useApp();
  if(configuredMode!=='hybrid'||isSwitchingAccount||currentUser?.role!=='artista'||currentUser.hasProfile!==true)return null;
  return <PendingOrder key={currentUser.id} owner={currentUser.id} onComplete={onComplete}/>;
}
