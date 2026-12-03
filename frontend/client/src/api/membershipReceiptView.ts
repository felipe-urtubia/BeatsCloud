import type { SubscriptionPayment } from './subscriptionPayments';
import type { AcademicSubscription } from '../paypalAcademicReceipts.mjs';
import { receiptDate } from './receiptFormatting';
export type MembershipReceiptSource = {kind:'standard';row:SubscriptionPayment} | {kind:'academic';row:AcademicSubscription};
const clp = (n: number | null) => n === null ? 'No disponible' : new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP'}).format(n)+' CLP';
const duration = (n: number | undefined, unit: string | undefined) => !n || !unit ? 'No disponible' : `${n} ${unit === 'meses' ? n === 1 ? 'mes' : 'meses' : unit === 'anios' ? n === 1 ? 'año' : 'años' : unit === 'dias' ? n === 1 ? 'día' : 'días' : unit}`;
export function membershipReceiptView(source: MembershipReceiptSource) {
  const academic = source.kind === 'academic';
  if (source.kind === 'academic') {
    const r = source.row;
    const state = r.revoked ? 'Revocada' : r.active && Date.parse(r.expires_at)>Date.now() ? 'Vigente' : 'Vencida';
    return {academic,test:true,provider:'PayPal Sandbox',reference:'PP-TEST-'+r.order_id,title:r.title,state,amount:clp(r.amount_clp),usd:typeof r.amount_minor === 'number' ? new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(r.amount_minor/100)+' USD' : null,operation:receiptDate(r.completed_at),starts:receiptDate(r.completed_at),expires:receiptDate(r.expires_at),duration:duration(r.duration_count,r.duration_unit),description:r.description??'',benefits:r.benefits??[],notice:'Registro académico TEST. Sin dinero real ni validez comercial.',refund:r.revoked?'Devolución académica simulada confirmada. Beneficios revocados.':null};
  }
  const r = source.row;
  const test = r.payment_environment === 'TEST';
  const states: Record<SubscriptionPayment['state'],string> = {active:'Vigente',expired:'Vencida',refunded:'Reembolsada',pending:'Pendiente',cancelled:'Cancelada',review:'Requiere revisión'};
  return {academic,test,provider:test?'Webpay Plus · TEST':'Webpay (Transbank)',reference:r.reference,title:r.snapshot?.detalle??'Plan #'+r.subscription_id,state:states[r.state],amount:clp(r.amount_clp),usd:null,operation:receiptDate(r.created_at),starts:receiptDate(r.period?.starts_at),expires:receiptDate(r.period?.expires_at),duration:duration(r.period?.duration_count,r.period?.duration_unit),description:r.snapshot?.descripcion??'',benefits:r.snapshot?.beneficios??[],notice:test?'Registro académico TEST. Sin dinero real ni validez comercial.':r.payment_environment==='LIVE'?'Comprobante interno de contratación; no constituye una factura tributaria.':'Comprobante interno de contratación. Ambiente de pago no informado; no constituye una factura tributaria.',refund:r.state==='refunded'?'Devolución confirmada. Beneficios no vigentes.':null};
}
export function membershipReceiptText(v: ReturnType<typeof membershipReceiptView>) {
  return ['COMPROBANTE DE CONTRATACIÓN'+(v.test?' TEST':'')+' - BEATSCLOUD',`Método de pago: ${v.provider}`,`Plan: ${v.title}`,`Estado: ${v.state}`,`Referencia: ${v.reference}`,`Importe: ${v.amount}`,...(v.usd?[`Total USD: ${v.usd}`]:[]),`Operación: ${v.operation}`,`Inicio: ${v.starts}`,`Vencimiento original: ${v.expires}`,`Duración: ${v.duration}`,...(v.description?[v.description]:[]),...v.benefits,...(v.refund?[v.refund]:[]),v.notice].join('\n');
}
