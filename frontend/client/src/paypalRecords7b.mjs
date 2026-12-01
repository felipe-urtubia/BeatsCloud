// Private historical records; no payment mutations or provider calls.
const ensure = ok => { if (!ok) throw new Error('Respuesta PayPal no verificable.'); };
const record = x => !!x && typeof x === 'object' && !Array.isArray(x);
const pos = x => Number.isSafeInteger(x) && x > 0;
const ownerOK = x => typeof x === 'string' && /^[1-9][0-9]{0,18}$/.test(x);
const uuid = x => typeof x === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(x);
const date = x => typeof x === 'string' && /^\d{4}-\d\d-\d\dT/.test(x) && Number.isFinite(Date.parse(x));
const text = x => typeof x === 'string';
const state = x => ['PENDING','PROCESSING','REVIEW_REQUIRED','CONFIRMED'].includes(x);
const confirmation = (s,d) => s === 'CONFIRMED' ? date(d) : d === null;
function matchesRate(clp,minor,rate) {
  if (!pos(clp) || !pos(minor) || typeof rate !== 'string' || !/^\d{1,6}(?:\.\d{1,6})?$/.test(rate)) return false;
  const [w,f='']=rate.split('.'); const scale=10n**BigInt(f.length), r=BigInt(w+f);
  if (r<scale || r>100000n*scale) return false;
  return (2n*BigInt(clp)*100n*scale+r)/(2n*r)===BigInt(minor);
}
export function validateSubscription(x,owner) {
  ensure(record(x) && ownerOK(owner) && x.owner_id===owner && x.provider==='PAYPAL' && x.environment==='LIVE' && x.status==='FULFILLED' && x.receipt_type==='INTERNAL_PAYMENT_RECORD' && uuid(x.order_id) && x.receipt_id==='PP-'+x.order_id && pos(x.subscription_id) && x.currency==='USD' && matchesRate(x.amount_clp,x.amount_minor,x.exchange_rate_clp_per_usd));
  ensure(x.amount_usd===`${Math.floor(x.amount_minor/100)}.${String(x.amount_minor%100).padStart(2,'0')}` && date(x.captured_at) && date(x.starts_at) && date(x.expires_at) && Date.parse(x.captured_at)<=Date.parse(x.starts_at) && Date.parse(x.starts_at)<Date.parse(x.expires_at));
  ensure(typeof x.within_contract_period==='boolean' && typeof x.refund_confirmed==='boolean' && (x.refund_confirmed ? date(x.refund_confirmed_at) && Date.parse(x.refund_confirmed_at)>=Date.parse(x.starts_at) : x.refund_confirmed_at===null) && x.contract_eligible===(x.within_contract_period&&!x.refund_confirmed));
  const c=x.contract; ensure(record(c) && text(c.detalle) && c.detalle.trim() && text(c.descripcion) && Array.isArray(c.beneficios) && c.beneficios.every(text) && pos(c.precio) && pos(c.duracion_cantidad) && ['meses','anios'].includes(c.duracion_unidad));
  return x;
}
export function validateHistory(x,owner,page) {
  ensure(record(x) && ownerOK(owner) && x.owner_id===owner && x.provider==='PAYPAL' && pos(page) && x.page===page && x.page_size===50 && typeof x.has_next==='boolean' && Array.isArray(x.results) && x.results.length<=50 && (!x.has_next || x.results.length===50));
  x.results.forEach(r=>validateSubscription(r,owner)); ensure(new Set(x.results.map(r=>r.order_id)).size===x.results.length); return x;
}
function receipt(r,x,kind) {
  const fine=kind==='fine'; const s=fine?x.fine_status:x.refund_status;
  if(s!=='CONFIRMED') {ensure(r===null);return;}
  ensure(record(r) && r.provider==='PAYPAL' && typeof r.reference==='string' && new RegExp(`^BC-PAYPAL-${kind.toUpperCase()}-[1-9][0-9]*$`).test(r.reference) && r.obligation_id===x.obligation_id && r.report_id===x.report_id && r.amount_clp===(fine?x.fine_amount_clp:x.refund_amount_clp) && pos(r.amount_minor) && r.currency==='USD' && r.confirmed_at===(fine?x.fine_confirmed_at:x.refund_confirmed_at) && r.evidence_type==='INTERNAL_PROVIDER_CONFIRMATION' && r.bank_settlement_verified===false && (fine?matchesRate(r.amount_clp,r.amount_minor,r.rate_clp_per_usd):r.amount_minor===x.refund_amount_minor));
}
export function validateObligations(x,owner,producer,page) {
  ensure(record(x) && ownerOK(owner) && x.owner_id===owner && x.provider==='PAYPAL' && x.role===(producer?'producer':'artist') && pos(page) && x.page===page && typeof x.has_more==='boolean' && Array.isArray(x.obligations) && x.obligations.length<=20 && (!x.has_more || x.obligations.length===20));
  for(const r of x.obligations){
    ensure(record(r) && r.provider==='PAYPAL' && pos(r.obligation_id) && pos(r.report_id) && uuid(r.order_id) && text(r.title) && r.title.trim() && pos(r.refund_amount_clp) && pos(r.refund_amount_minor) && r.refund_currency==='USD' && state(r.refund_status) && confirmation(r.refund_status,r.refund_confirmed_at));
    if(producer){ensure(!('refund_receipt' in r) && pos(r.fine_amount_clp) && state(r.fine_status) && confirmation(r.fine_status,r.fine_confirmed_at));receipt(r.fine_receipt,r,'fine');}
    else {ensure(!['fine_amount_clp','fine_status','fine_confirmed_at','fine_receipt'].some(k=>k in r));receipt(r.refund_receipt,r,'refund');}
  }
  ensure(new Set(x.obligations.map(r=>r.obligation_id)).size===x.obligations.length); return x;
}
export async function getRecords(owner,kind,page,{fetchImpl=globalThis.fetch,signal}={}) {
  ensure(ownerOK(owner) && ['history','artist','producer'].includes(kind) && pos(page) && page<=10000); signal?.throwIfAborted();
  const path=kind==='history'?`/api/payments/paypal/subscriptions/history/?page=${page}`:`/api/subscription-obligations/?provider=paypal&page=${page}`;
  const res=await fetchImpl(path,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json','X-Report-Owner':owner},signal});
  ensure(res.ok && res.status===200 && !res.redirected && /^application\/json(?:\s*;|$)/i.test(res.headers.get('content-type')||''));
  const x=await res.json(); signal?.throwIfAborted(); return kind==='history'?validateHistory(x,owner,page):validateObligations(x,owner,kind==='producer',page);
}
