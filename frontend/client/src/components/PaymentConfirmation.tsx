import { useEffect, useRef } from 'react';
import { CheckCircle, X } from 'lucide-react';

type Props = { provider: string; reference: string; amount: number; date?: string; test?: boolean; membership?: boolean; onClose: () => void };
export function PaymentConfirmation({provider,reference,amount,date,test=false,membership=false,onClose}: Props) {
  const card = useRef<HTMLElement | null>(null);
  useEffect(() => { card.current?.scrollIntoView({block:'start',behavior:'auto'}); }, [reference]);
  const money = new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0}).format(amount);
  const dateLabel = date && Number.isFinite(Date.parse(date)) ? new Date(date).toLocaleString('es-CL') : null;
  return <section ref={card} aria-label={membership ? "Comprobante de contratación" : "Comprobante de compra"} role="status" className="relative scroll-mt-4 rounded-2xl border border-emerald-500/50 bg-[#101e19] p-4 sm:p-5 text-zinc-100">
    <button type="button" onClick={onClose} aria-label="Cerrar aviso de pago" className="absolute right-3 top-3 rounded p-1 text-zinc-300 hover:bg-white/10"><X className="h-4 w-4" /></button>
    <div className="grid gap-4 pr-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] lg:items-center">
      <div className="flex items-center gap-3"><span className="rounded-full bg-emerald-500/15 p-3 text-emerald-400"><CheckCircle className="h-8 w-8" /></span><div><h2 className="text-lg font-black text-emerald-400">{test ? 'Pago de prueba registrado' : 'Pago aprobado'}</h2><p className="mt-1 text-sm text-zinc-300">{test ? (membership ? 'Consulta tu contratación de prueba en Membresías VIP.' : 'Consulta tu compra de prueba en la biblioteca.') : (membership ? 'Tu contratación fue confirmada. Consulta tus Membresías VIP.' : 'Tu compra fue confirmada y puedes consultar tus descargas.')}</p>{test && <p className="mt-1 text-xs text-zinc-400">Sin dinero real ni validez comercial.</p>}</div></div>
      <dl className="grid gap-2 text-xs sm:text-sm lg:border-l lg:border-emerald-500/20 lg:pl-5">
        <div className="flex flex-wrap justify-between gap-2"><dt className="text-zinc-400">Método de pago</dt><dd>{provider}</dd></div>
        <div className="flex flex-wrap justify-between gap-2"><dt className="text-zinc-400">Número de orden</dt><dd className="min-w-0 break-all font-mono">{reference}</dd></div>
        <div className="flex justify-between gap-2"><dt className="text-zinc-400">Importe pagado</dt><dd className="font-bold">{money} CLP</dd></div>
        {dateLabel && <div className="flex flex-wrap justify-between gap-2"><dt className="text-zinc-400">Fecha de entrega</dt><dd>{dateLabel}</dd></div>}
      </dl>
      <span className="w-fit rounded-xl border border-emerald-500/50 px-3 py-2 text-xs font-bold text-emerald-300">{test ? 'Confirmado TEST' : 'Autorizado'}</span>
    </div>
  </section>;
}
