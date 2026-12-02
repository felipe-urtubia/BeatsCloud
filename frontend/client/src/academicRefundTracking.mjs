const ensure = ok => {if (!ok) throw new Error('Registro académico no verificable.');};
const positive = n => Number.isSafeInteger(n) && n > 0;
const date = s => typeof s === 'string' && Number.isFinite(Date.parse(s));
export function validateAcademicRefunds(x, owner, role, page) {
  ensure(x && x.owner_id===owner && x.role===role && x.provider==='PAYPAL' && x.environment==='TEST' && x.simulation===true && x.page===page && typeof x.has_more==='boolean' && Array.isArray(x.refunds) && x.refunds.length<=20 && (!x.has_more || x.refunds.length===20));
  const seen=new Set();
  for(const r of x.refunds){
    ensure(r && positive(r.request_id) && positive(r.report_id) && !seen.has(r.request_id) && typeof r.order_id==='string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(r.order_id) && typeof r.title==='string' && r.title.trim() && positive(r.amount_clp) && positive(r.amount_minor) && r.currency==='USD' && date(r.requested_at));
    ensure(r.status==='PENDING' ? r.confirmed_at===null : r.status==='SIMULATED_CONFIRMED' && date(r.confirmed_at) && Date.parse(r.confirmed_at)>=Date.parse(r.requested_at));
    seen.add(r.request_id);
  }
  return x;
}
export async function getAcademicRefunds(owner, role, page, {signal,fetchImpl=globalThis.fetch}={}) {
  ensure(typeof owner==='string' && /^[1-9][0-9]{0,18}$/.test(owner) && ['artist','producer'].includes(role) && positive(page) && page<=10000);
  signal?.throwIfAborted();
  const res=await fetchImpl(`/api/payments/paypal/academic/refunds/?role=${role}&page=${page}`,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json','X-Report-Owner':owner},signal});
  ensure(res.ok && res.status===200 && !res.redirected && /^application\/json(?:\s*;|$)/i.test(res.headers.get('content-type')||''));
  const data=await res.json(); signal?.throwIfAborted(); return validateAcademicRefunds(data,owner,role,page);
}
