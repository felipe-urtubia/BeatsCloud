import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Award, Download, Printer, X } from 'lucide-react';
import { membershipReceiptView, membershipReceiptText } from '../api/membershipReceiptView';
import type { MembershipReceiptSource } from '../api/membershipReceiptView';
import { downloadReceipt, printReceipt } from '../api/receiptFormatting';
export function MembershipReceiptModal({source,onClose}:{source:MembershipReceiptSource;onClose:()=>void}) {
  const v = membershipReceiptView(source);
  const title = 'Comprobante de contratación - BeatsCloud';
  useEffect(()=>{const close=(e:KeyboardEvent)=>{if(e.key==='Escape')onClose();};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close);},[onClose]);
  return createPortal(<div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 backdrop-blur-md p-3 sm:p-6">
    <section role="dialog" aria-modal="true" aria-label="Comprobante de contratación" className="w-full max-w-3xl max-h-[92vh] overflow-y-auto rounded-3xl border border-[#232a3d] bg-[#0c0e15] text-zinc-200 shadow-2xl">
      <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-2 border-b border-[#1b2030] bg-[#0e111a] px-5 py-4">
        <h3 className="text-xs font-mono font-black uppercase">Comprobante de contratación{v.academic?' TEST':''} · BeatsCloud</h3>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="flex items-center gap-2 rounded-xl bg-zinc-800 px-3 py-2 text-xs font-bold" onClick={()=>printReceipt(title,membershipReceiptText(v))}><Printer className="h-4 w-4"/> Imprimir PDF</button>
          <button type="button" className="flex items-center gap-2 rounded-xl bg-amber-400 px-3 py-2 text-xs font-bold text-zinc-950" onClick={()=>downloadReceipt(membershipReceiptText(v),'BeatsCloud_Membresia_'+v.reference.replace(/[^A-Za-z0-9_-]/g,'_')+'.txt')}><Download className="h-4 w-4"/> Descargar comprobante</button>
          <button type="button" aria-label="Cerrar comprobante" autoFocus onClick={onClose} className="rounded-full bg-zinc-800 p-2"><X className="h-4 w-4"/></button>
        </div>
      </header>
      <div className="p-6 sm:p-8 space-y-5">
        <div className="rounded-2xl border border-[#262e45] bg-gradient-to-br from-[#121624] to-[#0c0e16] p-5 space-y-4">
          <div className="flex items-start gap-4"><Award className="h-10 w-10 text-amber-400 shrink-0"/><div className="min-w-0"><p className="text-xs font-bold text-amber-300">{v.provider}</p><h2 className="text-xl sm:text-2xl font-black text-white">COMPROBANTE DE CONTRATACIÓN</h2><p className="mt-2 text-sm text-zinc-400">{v.notice}</p></div></div>
          <div className="rounded-xl border border-amber-400/30 bg-[#08090e] p-3"><p className="text-xs text-zinc-400">Referencia de contratación</p><p className="break-all font-mono text-sm font-bold text-amber-300">{v.reference}</p></div>
        </div>
        <div className="rounded-2xl border border-[#1e2436] bg-[#10131e] p-5 space-y-3"><div className="flex flex-wrap justify-between gap-2"><h3 className="font-bold text-white break-words">{v.title}</h3><span className={v.state==='Vigente'?'text-emerald-300':v.refund?'text-red-300':'text-amber-300'}>{v.state}</span></div><p className="text-xl font-bold text-amber-400">{v.amount}</p>{v.usd&&<p>Total USD: {v.usd}</p>}{v.refund&&<p className="text-red-300">{v.refund}</p>}</div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-2xl border border-[#1e2436] bg-[#10131e] p-5 text-sm">{[['Operación',v.operation],['Duración',v.duration],['Inicio',v.starts],['Vencimiento original',v.expires]].map(([label,value])=><div key={label}><dt className="text-xs text-zinc-400">{label}</dt><dd className="mt-1">{value}</dd></div>)}</dl>
        <div className="rounded-2xl border border-[#1e2436] bg-[#10131e] p-5 text-sm space-y-2"><h4 className="font-bold text-white">Condiciones registradas disponibles</h4>{v.description&&<p className="whitespace-pre-wrap break-words">{v.description}</p>}{v.benefits.length>0&&<ul className="list-disc pl-5">{v.benefits.map((b,i)=><li key={i} className="break-words">{b}</li>)}</ul>}{!v.description&&!v.benefits.length&&<p className="text-zinc-400">No hay condiciones adicionales disponibles en este registro.</p>}</div>
        <p className="text-xs text-zinc-400">{v.notice} El comprobante no modifica la vigencia ni los derechos de la contratación.</p>
      </div>
    </section>
  </div>,document.body);
}
