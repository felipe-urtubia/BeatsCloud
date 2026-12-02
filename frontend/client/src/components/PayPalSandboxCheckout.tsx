import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useApp } from '../context/AppContext';
import { RECEIPT_EVENT } from '../paypalDemoReceipts.mjs';
import { clearJournal, JOURNAL_EVENT, makeCheckoutAPI, readJournal, reserveAndQuote, startQuoted, validateOrder, validateCapture, validateCompletion } from '../paypalSandboxDemo.mjs';
import type { Journal, Order, PreparedQuote, SubscriptionInput } from '../paypalSandboxDemo.mjs';
import { rememberPayPalStart, readPayPalReturn, claimPayPalReturn, finishPayPalReturn } from '../paypalAutoReturn.mjs';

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
    try {
      const result=await startQuoted(makeCheckoutAPI(owner,{signal}),prepared.entry,prepared.quote);
      signal.throwIfAborted();
      // If browser storage is unavailable, retain the existing manual recovery path.
      try { await rememberPayPalStart(prepared.entry,result,window.sessionStorage,signal); }
      catch { signal.throwIfAborted(); }
      signal.throwIfAborted();window.location.assign(result.approval_url);
    }
    catch{if(!signal.aborted){setPrepared(null);setMessage(errorText);setBusy(false);busyRef.current=false;}}
  };
  return <section aria-label="Pago PayPal" className="rounded-xl border border-zinc-700 bg-zinc-900/60 p-4 space-y-3 text-sm text-zinc-300">
    <h4 className="font-bold text-white">Pagar con PayPal Sandbox</h4><p>El importe se convierte a USD mediante una cotización de prueba del servidor. No entrega derechos comerciales.</p>
    {!prepared && !journal.pending && <button type="button" className={buttonClass} disabled={!allowed||busy||amount<=0} onClick={()=>void reserve()}>{busy?'Preparando cotización...':'Consultar importe en USD'}</button>}
    {ownPrepared && prepared && <>
      <p>Total de la orden: {clp(prepared.quote.amount_clp)} CLP</p>
      <p className="text-xl font-bold text-white">{usd(prepared.quote.amount_minor)} USD</p>
      <p>Tasa de prueba: {prepared.quote.rate} CLP/USD.</p>
      <p>Vigencia: {Math.max(0,Math.ceil((prepared.quote.deadline-now)/1000))} segundos.</p>
      <label className="flex items-start gap-2"><input type="checkbox" checked={accepted} disabled={busy||now>=prepared.quote.deadline||!allowed} onChange={e=>setAccepted(e.target.checked)}/>Acepto el importe en USD de esta orden.</label>
      <button type="button" className={buttonClass} disabled={!allowed||busy||!accepted||now>=prepared.quote.deadline} onClick={()=>void start()}>{busy?'Conectando con PayPal...':`Pagar ${usd(prepared.quote.amount_minor)} con PayPal`}</button>
    </>}
    {journal.pending && <p role="status">{ownPrepared && prepared && now < prepared.quote.deadline && !busy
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
  const entry=journal.entry;
  const action=async (mode:'status'|'cancel'|'confirm'|'recover'|'complete'|'return')=>{
    const signal=scope.current?.signal;
    if(!signal || signal.aborted || !entry?.order_id || busyRef.current)return;
    busyRef.current=true;setBusy(true);setMessage('');setAutomatic(mode==='return');
    try{
      const api=makeCheckoutAPI(owner,{signal});
      const claim=mode==='return' ? await claimPayPalReturn(entry,window.location.href,window.sessionStorage,signal) : null;
      if(mode==='return' && !claim) {
        setMessage('No pudimos asociar el retorno a un intento iniciado en esta pestaña. Consulta el estado de tu orden; no vuelvas a pagar.');
        return;
      }
      let checked=claim ? await finishPayPalReturn(api,entry,claim,{signal}) : validateOrder(await api.status(entry.order_id),entry);
      if(mode==='cancel' && checked.status==='OPEN' && checked.attempt===null) checked=validateOrder(await api.cancel(entry.order_id),entry);
      else if(mode==='confirm' && checked.attempt?.status==='PENDING') {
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
      else if(checked.status==='CANCELLED'){clearJournal(entry);setMessage('Orden cancelada por el servidor.');}
      else setMessage('La orden aún no está completada. No repitas el pago.');
    }catch{if(!signal.aborted){setOrder(null);setMessage(errorText);}}
    finally{busyRef.current=false;if(!signal.aborted){setBusy(false);setAutomatic(false);}}
  };
  useEffect(()=>{
    if(!entry?.order_id)return;
    const returned=readPayPalReturn(window.location.href);
    if(returned?.kind==='cancel'){
      setMessage('Regresaste desde PayPal sin confirmar el pago en BeatsCloud. Consulta el estado de la orden antes de intentar otro pago.');
      return;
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
  if(!journal.pending && !message)return null;
  return <section aria-label="Estado de orden PayPal Sandbox" className="mb-4 rounded-xl border border-amber-400/40 bg-zinc-900 p-4 space-y-2 text-sm text-zinc-200">
    <h3 className="font-bold">{automatic?'Verificando tu pago PayPal...':current?.test_completed ? 'Orden PayPal Sandbox completada' : 'Orden PayPal Sandbox pendiente'}</h3>
    {automatic && <div role="status" aria-live="polite" className="flex items-center gap-3 rounded-xl bg-amber-400/10 p-3 text-amber-200">
      <span aria-hidden="true" className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-amber-400/30 border-t-amber-400" />
      <div><p className="font-bold">Retorno recibido · verificando con PayPal</p><p className="text-xs">Registraremos tu compra o membresía cuando el servidor confirme el pago. No cierres esta página ni inicies otro pago.</p></div>
    </div>}
    {entry && <p>{entry.kind==='CART'?'Carrito':'Suscripción'} · {clp(entry.amount_clp)} CLP</p>}
    {!entry?.order_id && journal.pending && <p role="alert">No se dispone de una referencia verificable. Solicita revisión al soporte antes de volver a pagar.</p>}
    {entry?.order_id && !automatic && <div className="flex flex-wrap gap-2">
      <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('status')}>Consultar estado</button>
      {current?.status==='OPEN' && current.attempt===null && <button type="button" className={buttonClass} disabled={busy} onClick={()=>void action('cancel')}>Cancelar orden sin iniciar</button>}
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
