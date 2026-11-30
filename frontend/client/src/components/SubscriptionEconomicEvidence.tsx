import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { EconomicEvidence, FineAvailability } from '../api/subscriptionEconomicEvidence';
import {canStartFine,canRecoverFine,fineResultMessage} from '../api/subscriptionFinePaymentUi';
import {submitWebpayForm} from '../api/webpayCheckout.mjs';
const money = new Intl.NumberFormat('es-CL', { style:'currency', currency:'CLP', maximumFractionDigits:0 });
export function SubscriptionEconomicEvidence({ownerId,resolutionId,amount,producer}: {ownerId:string;resolutionId:number;amount:number;producer:boolean}) {
  const active = useRef<AbortController | null>(null);
  const [evidence,setEvidence] = useState<EconomicEvidence|null>(null);
  const [availability,setAvailability] = useState<FineAvailability|null>(null);
  const [loading,setLoading] = useState(false);
  const [error,setError] = useState('');
  const [accept,setAccept] = useState(false);
  const [message,setMessage] = useState('');
  useLayoutEffect(()=>{
    setEvidence(null); setAvailability(null); setError(''); setLoading(false); setAccept(false);setMessage('');
    return ()=>{ active.current?.abort(); active.current=null; };
  },[ownerId,resolutionId,amount,producer]);
  async function consult() {
    if (active.current) return;
    const controller = new AbortController(); active.current=controller;
    setLoading(true); setError(''); setEvidence(null); setAvailability(null); setAccept(false);setMessage('');
    try {
      const result = await DjangoApi.subscriptionEconomicEvidence(ownerId,resolutionId,amount,producer?'fine':'refund',controller.signal);
      if (controller.signal.aborted) return;
      setEvidence(result);
      if (producer) {
        const status = await DjangoApi.subscriptionFineAvailability(ownerId,resolutionId,amount,controller.signal);
        if (!controller.signal.aborted) setAvailability(status);
      }
    } catch {
      if (!controller.signal.aborted) setError('No fue posible verificar la operacion. Actualiza e intenta nuevamente.');
    } finally {
      if (active.current===controller) { active.current=null; setLoading(false); }
    }
  }
  async function operate(kind:'start'|'recover') {
    if (!producer || active.current || (kind==='start' ? !accept || !canStartFine(availability) : !canRecoverFine(availability))) return;
    const previous=availability;
    const controller=new AbortController();active.current=controller;setLoading(true);setAccept(false);setError('');setMessage('');setAvailability(null);setEvidence(null);
    try {
      const fresh=await DjangoApi.subscriptionFineAvailability(ownerId,resolutionId,amount,controller.signal);
      if (controller.signal.aborted) return;
      if (fresh.environment !== previous?.environment || (fresh.environment !== 'TEST' && fresh.environment !== 'LIVE')) throw new Error('Entorno cambiado');
      if (kind==='start') {
        if (!canStartFine(fresh) || fresh.attempt_id!==previous?.attempt_id || fresh.status!==previous?.status) throw new Error('Estado cambiado');
        const result=await DjangoApi.startSubscriptionFine(ownerId,resolutionId,amount,fresh.environment,controller.signal);
        if (controller.signal.aborted) return;
        if (result.url && result.token) {submitWebpayForm(result.url,result.token);return;}
        setMessage(fineResultMessage(result.status,result.environment));
      } else {
        if (!canRecoverFine(fresh) || fresh.attempt_id!==previous?.attempt_id || fresh.attempt_id===null) throw new Error('Estado cambiado');
        const result=await DjangoApi.recoverSubscriptionFine(ownerId,fresh.attempt_id,fresh.environment,controller.signal);
        if (controller.signal.aborted) return;
        setMessage(fineResultMessage(result.status,result.environment));
      }
      // A later explicit consultation refreshes the evidence. No retry here.
    } catch {if (!controller.signal.aborted) setError('Operacion no verificable. Consulta el estado antes de intentar otra operacion.');}
    finally {if(active.current===controller){active.current=null;setLoading(false);}}
  }
  return <div className="border-t border-zinc-800 pt-3 space-y-2" aria-label="Evidencia economica">
    <button type="button" disabled={loading} onClick={()=>void consult()} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm disabled:opacity-40">{producer?'Consultar pago de multa':'Consultar comprobante de devolucion'}</button>
    {loading && <p role="status">Verificando operacion...</p>}
    {error && <p role="alert" className="text-rose-300">{error}</p>}
    {evidence && <div className="space-y-1">
      <p>Entorno: <strong>{evidence.environment==='UNKNOWN'?'Origen desconocido':evidence.environment}</strong></p>
      {evidence.environment==='TEST' && <p className="text-amber-300">Operacion de prueba. No acredita dinero real.</p>}
      {evidence.status==='REVIEW_REQUIRED' && <p>Operacion requiere revision. No hay comprobante verificable.</p>}
      {evidence.status!=='REVIEW_REQUIRED' && !evidence.receipt && <p>Sin confirmacion financiera verificable.</p>}
      {evidence.receipt && <div className="rounded-lg border border-zinc-700 p-3 space-y-1">
        <p className="font-semibold">Comprobante interno {evidence.receipt.reference}</p>
        <p>Importe: {money.format(evidence.receipt.amount_clp)} CLP</p>
        <p>Confirmacion: {new Date(evidence.receipt.confirmed_at).toLocaleString('es-CL')}</p>
        <p>No es documento tributario ni acredita abono bancario.</p>
      </div>}
    </div>}
    {message && <p role="status">{message}</p>}
    {producer && availability && <p>{availability.enabled?(availability.environment==='LIVE'?'Servicio LIVE habilitado: implica dinero real.':'Servicio de prueba disponible.'):'Servicio de cobro no habilitado.'}{availability.status && ' Estado del intento: '+availability.status+'.'}</p>}
    {producer && canStartFine(availability) && <div className="space-y-2">
      <label className="flex items-start gap-2"><input type="checkbox" checked={accept} disabled={loading} onChange={e=>setAccept(e.target.checked)} />Acepto iniciar voluntariamente el pago {availability?.environment==='LIVE'?'real (LIVE)':'de prueba (TEST)'} de {money.format(amount)} CLP.</label>
      <button type="button" disabled={loading || !accept} onClick={()=>void operate('start')} className="rounded-lg bg-amber-400 text-zinc-950 px-3 py-2 font-bold disabled:opacity-40">Pagar multa ({availability?.environment})</button>
    </div>}
    {producer && canRecoverFine(availability) && <button type="button" disabled={loading} onClick={()=>void operate('recover')} className="rounded-lg border border-zinc-700 px-3 py-2 disabled:opacity-40">Consultar estado del pago (sin repetir cobro)</button>}
  </div>;
}
