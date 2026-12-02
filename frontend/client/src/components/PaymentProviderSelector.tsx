import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { sandboxAvailable } from '../paypalSandboxDemo.mjs';

type Provider = 'webpay' | 'paypal';
export function PaymentProviderSelector({owner,locked,webpay,paypal}:{owner:string|null;locked:boolean;webpay:ReactNode;paypal:ReactNode}){
  const [method,setMethod]=useState<Provider>('webpay');
  const [availability,setAvailability]=useState<'loading'|'ready'|'unavailable'>(owner?'loading':'unavailable');
  useEffect(()=>{
    const scope=new AbortController();
    setMethod('webpay');setAvailability(owner?'loading':'unavailable');
    if(owner)void sandboxAvailable(owner,{signal:scope.signal}).then(ready=>{if(!scope.signal.aborted)setAvailability(ready?'ready':'unavailable');});
    return ()=>scope.abort();
  },[owner]);
  const select=(value:Provider)=>{if(!locked&&(value==='webpay'||availability==='ready'))setMethod(value);};
  return <section aria-label="Seleccionar medio de pago" className="space-y-3">
    <p className="text-xs font-bold uppercase tracking-wide text-zinc-400">Métodos de pago disponibles</p>
    <div role="group" aria-label="Medio de pago" className="grid gap-2 sm:grid-cols-2">
      <button type="button" aria-pressed={method==='webpay'} disabled={locked} onClick={()=>select('webpay')} className={`flex min-w-0 flex-col items-start gap-1 rounded-xl border p-3 text-left disabled:opacity-60 ${method==='webpay'?'border-amber-400 bg-amber-400/10':'border-zinc-700 bg-zinc-900'}`}>
        <span className="rounded-md bg-white px-3 py-1 font-black italic text-[#74216d]">webpay.</span><span className="font-bold text-white">Webpay Plus</span><span className="text-xs text-zinc-400">Crédito, débito y prepago</span>
      </button>
      <button type="button" aria-pressed={method==='paypal'} disabled={locked||availability!=='ready'} onClick={()=>select('paypal')} className={`flex min-w-0 flex-col items-start gap-1 rounded-xl border p-3 text-left disabled:opacity-60 ${method==='paypal'?'border-amber-400 bg-amber-400/10':'border-zinc-700 bg-zinc-900'}`}>
        <span className="rounded-md bg-white px-3 py-1 font-black italic text-[#003087]">Pay<span className="text-[#009cde]">Pal</span></span><span className="font-bold text-white">PayPal Sandbox</span><span className="text-xs text-zinc-400">{availability==='loading'?'Verificando disponibilidad…':availability==='ready'?'Saldo PayPal o tarjeta compatible':'No disponible'}</span>
      </button>
    </div>
    <p className="text-xs text-zinc-400">Pago académico de prueba. Utiliza datos ficticios; no se mueve dinero real.</p>
    {method==='paypal'&&availability==='ready'?paypal:webpay}
  </section>;
}
