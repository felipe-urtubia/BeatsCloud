// Browser orchestration. No provider credentials, automatic retries or inferred approval.
const ROOT = '/api/payments/paypal/';
const PREFIX = 'beatscloud:paypal:demo:v1:';
export const JOURNAL_EVENT = 'beatscloud-paypal-demo-journal';
const ensure = (ok) => { if (!ok) throw new Error('Respuesta PayPal no verificable. Revisa la orden antes de repetir el pago.'); };
const record = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const ownerOK = x => typeof x === 'string' && /^[1-9][0-9]{0,19}$/.test(x);
const uuid = x => typeof x === 'string' && /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(x);
const amount = x => Number.isSafeInteger(x) && x > 0 && x <= 99999999;
const minor = x => Number.isSafeInteger(x) && x > 0 && x <= 999999999999;
const token = x => typeof x === 'string' && x.length > 0 && x.length <= 4096;
const kindOK = x => x === 'CART' || x === 'SUBSCRIPTION';
export function validateJournal(x, owner) {
  ensure(ownerOK(owner) && record(x) && x.owner === owner && kindOK(x.kind) && amount(x.amount_clp) && (x.order_id === null || uuid(x.order_id)));
  return {owner, kind:x.kind, amount_clp:x.amount_clp, order_id:x.order_id};
}
export function readJournal(owner, storage = globalThis.localStorage) {
  ensure(ownerOK(owner)); const value = storage.getItem(PREFIX + owner);
  return value === null ? null : validateJournal(JSON.parse(value), owner);
}
export function saveJournal(entry, storage = globalThis.localStorage) {
  const clean = validateJournal(entry, entry.owner);
  storage.setItem(PREFIX + clean.owner, JSON.stringify(clean));
  if (typeof window !== 'undefined' && storage === window.localStorage) window.dispatchEvent(new Event(JOURNAL_EVENT));
  return clean;
}
export function clearJournal(entry, storage = globalThis.localStorage) {
  const current = readJournal(entry.owner, storage);
  ensure(current && current.order_id === entry.order_id && current.kind === entry.kind && current.amount_clp === entry.amount_clp);
  storage.removeItem(PREFIX + entry.owner);
  if (typeof window !== 'undefined' && storage === window.localStorage) window.dispatchEvent(new Event(JOURNAL_EVENT));
}
export function hasJournal(owner) {
  if (!ownerOK(owner)) return false;
  try { return readJournal(owner) !== null; } catch { return true; }
}
export function validateOrder(x, entry) {
  ensure(record(x) && x.environment === 'TEST' && x.currency === 'CLP' && x.kind === entry.kind && x.amount_clp === entry.amount_clp && uuid(x.order_id) && (entry.order_id === null || x.order_id === entry.order_id) && ['OPEN','REVIEW_REQUIRED','CANCELLED','TEST_COMPLETED'].includes(x.status) && x.fulfilled === false);
  const attempts = x.attempts === undefined ? [] : x.attempts;
  ensure(Array.isArray(attempts) && attempts.length <= 1);
  const a = attempts[0] ?? null;
  if(a !== null) ensure(record(a) && a.provider === 'PAYPAL' && a.environment === 'TEST' && a.fulfilled === false && uuid(a.attempt_id) && ['STARTING','PENDING','REVIEW_REQUIRED','CAPTURED','CANCELLED'].includes(a.status) && a.currency === 'USD' && minor(a.amount_minor));
  const done = x.status === 'TEST_COMPLETED';
  if (x.attempts !== undefined) ensure(x.test_completed === done && x.commercial_entitlements_granted === false && (done ? typeof x.completed_at === 'string' && Number.isFinite(Date.parse(x.completed_at)) && a?.status === 'CAPTURED' : x.completed_at === null));
  else ensure(!done && (x.status === 'OPEN' || x.status === 'CANCELLED'));
  if(x.status === 'CANCELLED') ensure(a === null || a.status === 'CANCELLED');
  if(x.status === 'REVIEW_REQUIRED') ensure(a && ['REVIEW_REQUIRED','CAPTURED'].includes(a.status));
  if(x.status === 'OPEN' && a) ensure(['STARTING','PENDING'].includes(a.status));
  return {...x,attempt:a,test_completed:done};
}
export function validateCapture(x, attempt) {
  ensure(record(x) && x.environment === 'TEST' && x.status === 'CAPTURED' && x.fulfilled === false && x.attempt_id === attempt.attempt_id && x.currency === 'USD' && x.amount_minor === attempt.amount_minor);
  return x;
}
export function validateCompletion(x, entry, attempt) {
  ensure(record(x) && x.environment === 'TEST' && x.status === 'TEST_COMPLETED' && x.test_completed === true && x.fulfilled === false && x.commercial_entitlements_granted === false && x.order_id === entry.order_id && x.attempt_id === attempt.attempt_id && x.currency === 'USD' && x.amount_clp === entry.amount_clp && x.amount_minor === attempt.amount_minor && typeof x.completed_at === 'string' && Number.isFinite(Date.parse(x.completed_at)));
  return x;
}
export function validateQuote(x, entry, started) {
  ensure(record(x) && x.order === entry.order_id && x.amount_clp === entry.amount_clp && x.currency === 'USD' && x.environment === 'TEST' && minor(x.amount_minor) && token(x.quote_token) && Number.isSafeInteger(x.expires_in) && x.expires_in > 0 && x.expires_in <= 300 && typeof x.rate === 'string' && /^[0-9]{1,6}(?:\.[0-9]{1,6})?$/.test(x.rate) && Number.isFinite(started));
  const [whole, fraction = ''] = x.rate.split('.'); const scale = 10n ** BigInt(fraction.length); const r = BigInt(whole + fraction);
  ensure(r >= scale && r <= 100000n * scale);
  const n = BigInt(entry.amount_clp) * 100n * scale;
  ensure((2n*n+r)/(2n*r) === BigInt(x.amount_minor));
  return {...x, deadline: started + x.expires_in * 1000};
}
export function approvalURL(value) {
  ensure(typeof value === 'string' && /^https:\/\/(?:www\.)?sandbox\.paypal\.com\/checkoutnow\?/.test(value) && /^[\x21-\x7e]+$/.test(value) && !value.includes('\\'));
  const u = new URL(value);
  ensure(['https://www.sandbox.paypal.com','https://sandbox.paypal.com'].includes(u.origin) && u.pathname === '/checkoutnow' && !u.username && !u.password && !u.hash && u.searchParams.getAll('token').length === 1 && /^[A-Za-z0-9_-]{1,64}$/.test(u.searchParams.get('token')) && [...u.searchParams.keys()].every(k => k === 'token'));
  return u.href;
}
export function validateStart(x, quote) {
  ensure(record(x) && uuid(x.attempt_id) && x.environment === 'TEST' && x.currency === 'USD' && x.amount_minor === quote.amount_minor && !('fulfilled' in x) && !('status' in x));
  return {...x, approval_url:approvalURL(x.approval_url)};
}
export function makeCheckoutAPI(owner, {fetchImpl=globalThis.fetch, signal}={}) {
  ensure(ownerOK(owner));
  async function request(path, method='GET', payload) {
    signal?.throwIfAborted();
    const headers = {'Accept':'application/json','X-BeatsCloud-Owner':owner};
    if (method === 'POST') {
      const csrf = await fetchImpl('/api/csrf/', {method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{Accept:'application/json'}});
      ensure(csrf.ok && !csrf.redirected && /^application\/json(?:;|$)/i.test(csrf.headers.get('content-type') || ''));
      const d = await csrf.json(); ensure(record(d) && typeof d.detail === 'string' && /^[A-Za-z0-9]{32,64}$/.test(d.detail));
      headers['X-CSRFToken']=d.detail; headers['Content-Type']='application/json';
    }
    signal?.throwIfAborted();
    const res = await fetchImpl(ROOT+path,{method,headers,credentials:'same-origin',redirect:'error',cache:'no-store',signal,...(method==='POST'?{body:JSON.stringify(payload)}:{})});
    ensure(res.ok && !res.redirected && /^application\/json(?:;|$)/i.test(res.headers.get('content-type') || ''));
    const data=await res.json(); signal?.throwIfAborted(); return data;
  }
  const orderPath = id => {ensure(uuid(id));return 'orders/'+id+'/';};
  const attemptPath = id => {ensure(uuid(id));return 'attempts/'+id+'/';};
  return {
    reserve: (entry, subscription) => {
      ensure(entry.owner === owner && entry.order_id === null && kindOK(entry.kind) && amount(entry.amount_clp));
      if (entry.kind === 'CART') return request('orders/','POST',{kind:'CART',expected_amount_clp:entry.amount_clp});
      ensure(record(subscription) && Number.isSafeInteger(subscription.subscription_id) && subscription.subscription_id > 0 && token(subscription.quote_token) && (!('policy_acceptance_digest' in subscription) || /^[a-f0-9]{64}$/.test(subscription.policy_acceptance_digest)));
      return request('orders/','POST',{kind:'SUBSCRIPTION',subscription_id:subscription.subscription_id,quote_token:subscription.quote_token,...(subscription.policy_acceptance_digest?{policy_acceptance_digest:subscription.policy_acceptance_digest}:{})});
    },
    status: id => request(orderPath(id)),
    quote: id => request(orderPath(id)+'quote/','POST',{}),
    start: (id,q) => {ensure(token(q.quote_token)&&Number.isFinite(q.deadline)&&Date.now()<q.deadline);return request(orderPath(id)+'start/','POST',{quote_token:q.quote_token});},
    cancel: (id, attemptId) => { if(attemptId !== undefined) ensure(uuid(attemptId)); return request(orderPath(id)+'cancel/','POST',attemptId === undefined ? {} : {attempt_id:attemptId}); },
    confirm: id => request(attemptPath(id)+'confirm/','POST',{}),
    recover: id => request(attemptPath(id)+'recover/','POST',{}),
    complete: id => request(attemptPath(id)+'complete/','POST',{})
  };
}
export async function reserveAndQuote(api, entry, subscription, storage=globalThis.localStorage) {
  ensure(readJournal(entry.owner,storage) === null && entry.order_id === null);
  saveJournal(entry,storage); // Before reserve: a lost response must never trigger another reserve automatically.
  const order=validateOrder(await api.reserve(entry,subscription),entry);
  ensure(order.status==='OPEN' && order.attempt===null && !order.fulfilled);
  const saved=saveJournal({...entry,order_id:order.order_id},storage);
  const started=Date.now(); const quote=validateQuote(await api.quote(saved.order_id),saved,started);
  return {entry:saved,quote};
}
// Refresh only an existing, unstarted reservation. Never reserve, start or capture here.
export async function refreshReservedQuote(api, entry, storage=globalThis.localStorage, signal) {
  const clean=validateJournal(entry,entry.owner);
  const checkJournal=()=>{
    signal?.throwIfAborted();
    const current=readJournal(clean.owner,storage);
    ensure(uuid(clean.order_id) && current && current.order_id===clean.order_id && current.kind===clean.kind && current.amount_clp===clean.amount_clp);
  };
  checkJournal();
  const order=validateOrder(await api.status(clean.order_id),clean);
  checkJournal();
  ensure(order.status==='OPEN' && order.attempt===null && !order.fulfilled);
  const started=Date.now();
  const quote=validateQuote(await api.quote(clean.order_id),clean,started);
  checkJournal();
  ensure(Date.now()<quote.deadline);
  return {entry:clean,quote};
}

export async function startQuoted(api, entry, quote, storage=globalThis.localStorage) {
  const current=readJournal(entry.owner,storage);
  ensure(current && uuid(entry.order_id) && current.order_id===entry.order_id && current.kind===entry.kind && current.amount_clp===entry.amount_clp && quote.amount_clp===entry.amount_clp && Date.now()<quote.deadline);
  const order=validateOrder(await api.status(entry.order_id),entry);
  ensure(order.status==='OPEN' && order.attempt===null && !order.fulfilled);
  return validateStart(await api.start(entry.order_id,quote),quote);
}

export async function sandboxAvailable(owner,{fetchImpl=globalThis.fetch,signal}={}) {
  try {
    ensure(ownerOK(owner)); signal?.throwIfAborted();
    const r=await fetchImpl(ROOT+'availability/',{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{Accept:'application/json','X-BeatsCloud-Owner':owner}});
    ensure(r.status===200 && !r.redirected && /^application\/json(?:;|$)/i.test(r.headers.get('content-type')||''));
    const x=await r.json();signal?.throwIfAborted();
    return record(x)&&x.provider==='PAYPAL'&&x.environment==='TEST'&&x.available===true&&x.fulfillment_available===false;
  }catch{return false;}
}
