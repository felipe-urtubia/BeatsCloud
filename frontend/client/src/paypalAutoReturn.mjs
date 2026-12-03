import { approvalURL, validateJournal, validateOrder, validateCapture, validateCompletion } from './paypalSandboxDemo.mjs';
const PREFIX='beatscloud:paypal:return:v1:';
const uuid=x=>typeof x==='string' && /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(x);
const validToken=x=>typeof x==='string' && /^[A-Za-z0-9_-]{1,64}$/.test(x);
const requireOK=ok=>{if(!ok) throw new Error('Retorno PayPal no verificable.');};
const hash=async token=>Array.from(new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',new TextEncoder().encode(token))),b=>b.toString(16).padStart(2,'0')).join('');

// Never store the raw provider token, payer identifier or credentials.
export async function rememberPayPalStart(entry,start,storage=globalThis.sessionStorage,signal){
  const clean=validateJournal(entry,entry.owner);
  requireOK(uuid(clean.order_id)&&uuid(start.attempt_id)&&start.environment==='TEST'&&start.currency==='USD'&&Number.isSafeInteger(start.amount_minor)&&start.amount_minor>0);
  const token=new URL(approvalURL(start.approval_url)).searchParams.get('token');
  requireOK(validToken(token));
  const digest=await hash(token);
  signal?.throwIfAborted();
  storage.setItem(PREFIX+clean.owner,JSON.stringify({entry:clean,attempt_id:start.attempt_id,amount_minor:start.amount_minor,digest}));
}

export function readPayPalReturn(href){
  const p=new URL(href).searchParams;
  if(p.getAll('paypal_demo').length!==1)return null;
  if(p.get('paypal_demo')==='cancel')return {kind:'cancel'};
  if(p.get('paypal_demo')!=='return'||p.getAll('token').length!==1||p.getAll('PayerID').length>1||!validToken(p.get('token')))return null;
  return {kind:'return',token:p.get('token')};
}

// Consume the tab-bound marker before any network call. A reload or ambiguous
// response must not automatically capture a second time.
export async function claimPayPalReturn(entry,href,storage=globalThis.sessionStorage,signal){
  const clean=validateJournal(entry,entry.owner);
  const returned=readPayPalReturn(href);
  if(returned?.kind!=='return'||!clean.order_id)return null;
  signal?.throwIfAborted();
  const key=PREFIX+clean.owner, raw=storage.getItem(key);
  if(!raw)return null;
  let marker;
  try{marker=JSON.parse(raw);const stored=validateJournal(marker.entry,clean.owner);
    if(stored.order_id!==clean.order_id||stored.kind!==clean.kind||stored.amount_clp!==clean.amount_clp||!uuid(marker.attempt_id)||!Number.isSafeInteger(marker.amount_minor)||marker.amount_minor<=0||!/^[a-f0-9]{64}$/.test(marker.digest))return null;
  }catch{return null;}
  if(await hash(returned.token)!==marker.digest)return null;
  signal?.throwIfAborted();
  if(storage.getItem(key)!==raw)return null;
  storage.removeItem(key);
  return {attempt_id:marker.attempt_id,amount_minor:marker.amount_minor};
}

export async function finishPayPalReturn(api,entry,claim,{signal}={}){
  const check=async()=>{
    signal?.throwIfAborted();
    const order=validateOrder(await api.status(entry.order_id),entry);
    signal?.throwIfAborted();
    requireOK(order.attempt?.attempt_id===claim.attempt_id&&order.attempt.amount_minor===claim.amount_minor);
    return order;
  };
  let order=await check();
  if(order.test_completed)return order;
  if(order.status==='OPEN'&&order.attempt.status==='PENDING'){
    signal?.throwIfAborted();
    // The backend checks the provider approval before attempting capture.
    validateCapture(await api.confirm(order.attempt.attempt_id),order.attempt);
    order=await check();
  }
  if(!order.test_completed&&order.status==='REVIEW_REQUIRED'&&order.attempt.status==='CAPTURED'){
    signal?.throwIfAborted();
    validateCompletion(await api.complete(order.attempt.attempt_id),entry,order.attempt);
    order=await check();
  }
  // No automatic recovery or capture retry in ambiguous states.
  return order;
}

// A cancel URL is not payment evidence. Match the exact tab-bound token first.
export async function claimPayPalCancellation(entry,href,storage=globalThis.sessionStorage,signal){
  if(readPayPalReturn(href)?.kind!=='cancel')return null;
  const url=new URL(href);
  if(url.searchParams.getAll('token').length!==1||!validToken(url.searchParams.get('token')))return null;
  url.searchParams.set('paypal_demo','return');
  return claimPayPalReturn(entry,url.href,storage,signal);
}

export async function cancelPayPalOrder(api,entry,{claim,signal}={}){
  requireOK(!!entry.order_id);
  const check=async()=>{
    signal?.throwIfAborted();
    const order=validateOrder(await api.status(entry.order_id),entry);
    signal?.throwIfAborted();
    if(claim)requireOK(order.attempt?.attempt_id===claim.attempt_id&&order.attempt.amount_minor===claim.amount_minor);
    return order;
  };
  let order=await check();
  if(order.status==='CANCELLED')return order;
  requireOK(order.status==='OPEN' && (order.attempt===null||order.attempt.status==='PENDING'));
  const attemptId=order.attempt?.attempt_id;
  signal?.throwIfAborted();
  const result=validateOrder(await api.cancel(entry.order_id,attemptId),entry);
  requireOK(result.status==='CANCELLED');
  order=await check();
  requireOK(order.status==='CANCELLED' && (attemptId ? order.attempt?.attempt_id===attemptId && order.attempt.status==='CANCELLED' : order.attempt===null));
  return order;
}
