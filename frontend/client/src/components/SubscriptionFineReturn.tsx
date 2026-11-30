import React, {useLayoutEffect,useRef,useState} from 'react';
import {DjangoApi} from '../api/django.service';
import {readFineReturn,cleanFineReturn,fineResultMessage} from '../api/subscriptionFinePaymentUi';
export function SubscriptionFineReturn({ownerId,onLogin,onProfile}:{ownerId:string|null;onLogin:()=>void;onProfile:()=>void}) {
  const [notice,setNotice] = useState(()=>readFineReturn(window.location.search));
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const active = useRef<AbortController|null>(null);
  const prior = useRef<string|null>(null);
  useLayoutEffect(()=>{
    if (readFineReturn(window.location.search)) window.history.replaceState(window.history.state,'',cleanFineReturn(window.location.href));
  },[]);
  useLayoutEffect(()=>{
    if (prior.current!==null && prior.current!==ownerId) {setNotice(null);setMessage('');}
    prior.current=ownerId; setBusy(false);
    return ()=>{active.current?.abort();active.current=null;};
  },[ownerId]);
  async function confirm() {
    if (!ownerId || notice?.kind!=='confirm' || active.current) return;
    const controller=new AbortController(); active.current=controller; setBusy(true);setMessage('');
    const ticket=notice.ticket;
    // One explicit attempt; failure is resolved from the private history.
    setNotice({kind:'review'});
    try {
      const result=await DjangoApi.confirmSubscriptionFine(ownerId,ticket,controller.signal);
      if (!controller.signal.aborted) setMessage(fineResultMessage(result.status,result.environment));
    } catch {if (!controller.signal.aborted) setMessage('No se pudo confirmar el pago. Consulta el estado desde tu perfil.');}
    finally {if(active.current===controller){active.current=null;setBusy(false);}}
  }
  if(!notice) return null;
  const button='rounded-lg border border-zinc-600 px-3 py-2 disabled:opacity-40';
  return <section aria-label="Retorno de penalizacion Webpay" className="mb-4 rounded-xl border border-amber-400/30 bg-zinc-900 p-4 text-sm space-y-3">
    <h3 className="font-bold">Retorno de pago de penalizacion Webpay</h3>
    <p role="status">{message || (busy?'Verificando pago...':notice.kind==='confirm'?'Webpay ha devuelto el control a BeatsCloud. Confirma con tu cuenta de productor.':'No existe confirmacion definitiva. Revisa el estado desde tu perfil.')}</p>
    {ownerId && notice.kind==='confirm' && <button type="button" className={button} disabled={busy} onClick={()=>void confirm()}>Confirmar pago de multa</button>}
    {!ownerId && <button type="button" className={button} onClick={onLogin}>Iniciar sesion como productor</button>}
    {ownerId && <button type="button" className={button} disabled={busy} onClick={()=>{setNotice(null);setMessage('');onProfile();}}>Ir a mi perfil</button>}
    <button type="button" className={button} disabled={busy} onClick={()=>{setNotice(null);setMessage('');}}>Cerrar aviso</button>
  </section>;
}
