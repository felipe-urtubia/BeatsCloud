import { approvalURL } from './paypalCheckout73.mjs';
const root='/api/payments/paypal/live/economics/fines/';
const ensure=x=>{if(!x)throw new Error('No se pudo verificar la multa PayPal. Consulta su estado antes de continuar.');};
const obj=x=>!!x&&typeof x==='object'&&!Array.isArray(x);
const pos=x=>Number.isSafeInteger(x)&&x>0;
const ownerOK=x=>typeof x==='string'&&/^[1-9][0-9]{0,18}$/.test(x);
const token=x=>typeof x==='string'&&x.length>0&&x.length<=4096;
export function terms(x,amount){
  ensure(obj(x)&&pos(x.reservation_id)&&pos(amount)&&amount<=99999999&&x.amount_clp===amount&&x.currency==='USD'&&pos(x.amount_minor)&&x.amount_minor<=999999999999&&typeof x.rate_clp_per_usd==='string'&&/^\d{1,6}(?:\.\d{1,6})?$/.test(x.rate_clp_per_usd));
  const [w,f='']=x.rate_clp_per_usd.split('.'),s=10n**BigInt(f.length),r=BigInt(w+f);
  ensure(r>=s&&r<=100000n*s&&(2n*BigInt(amount)*100n*s+r)/(2n*r)===BigInt(x.amount_minor));return x;
}
export function state(x,owner,id,amount){
  ensure(obj(x)&&ownerOK(owner)&&x.owner_id===owner&&x.provider==='PAYPAL'&&x.environment==='LIVE'&&pos(id)&&x.obligation_id===id&&pos(amount)&&x.amount_clp===amount&&typeof x.enabled==='boolean'&&(x.reservation_id===null||pos(x.reservation_id)));
  if(x.intent!==null){terms(x.intent,amount);ensure(pos(x.intent.intent_id)&&x.reservation_id===x.intent.reservation_id);}
  if(x.order!==null){const o=x.order;ensure(x.intent!==null&&obj(o)&&pos(o.order_id)&&['STARTING','PENDING','REVIEW_REQUIRED'].includes(o.status)&&(o.capture_status===null||(o.status==='PENDING'&&['PROCESSING','REVIEW_REQUIRED','CONFIRMED'].includes(o.capture_status))));}
  return x;
}
export function quote(x,amount,started){terms(x,amount);ensure(x.accepted===false&&token(x.quote_token)&&pos(x.expires_in_seconds)&&x.expires_in_seconds<=300&&Number.isFinite(started));return {...x,deadline:started+x.expires_in_seconds*1000};}
export function accepted(x,q){terms(x,q.amount_clp);ensure(pos(x.intent_id)&&x.reservation_id===q.reservation_id&&x.amount_minor===q.amount_minor&&Number(x.rate_clp_per_usd)===Number(q.rate_clp_per_usd));return x;}
export function actions(s){
 const none={quote:false,start:false,confirm:false,recover:false};if(!s?.enabled)return none;
 if(!s.intent)return {...none,quote:true};if(!s.order)return {...none,start:true};
 if(s.order.status!=='PENDING')return none;
 if(s.order.capture_status===null)return {...none,start:true,confirm:true};
 if(['PROCESSING','REVIEW_REQUIRED'].includes(s.order.capture_status))return {...none,recover:true};return none;
}
export function startResult(x,existing){ensure(obj(x)&&pos(x.order_id)&&(existing===null||existing===x.order_id)&&['STARTING','PENDING','REVIEW_REQUIRED','PROCESSING','CONFIRMED'].includes(x.status));if(x.approval_url!==null){ensure(x.status==='PENDING');return {...x,approval_url:approvalURL(x.approval_url)};}return x;}
export function complete(x,id){ensure(obj(x)&&x.order_id===id&&['PROCESSING','REVIEW_REQUIRED','CONFIRMED'].includes(x.status)&&x.confirmed===(x.status==='CONFIRMED'));return x;}
export function fineAPI(owner,{fetchImpl=globalThis.fetch,signal}={}){
 ensure(ownerOK(owner));const path=(kind,id,action)=>{ensure(pos(id));return `${kind}/${id}/${action}/`;};
 async function json(url,options){signal?.throwIfAborted();const r=await fetchImpl(url,{credentials:'same-origin',cache:'no-store',redirect:'error',signal,...options});ensure(r.ok&&!r.redirected&&/^application\/json(?:\s*;|$)/i.test(r.headers.get('content-type')||''));const x=await r.json();signal?.throwIfAborted();return x;}
 async function request(p,body){const headers={Accept:'application/json','X-Report-Owner':owner};if(body===undefined)return json(root+p,{method:'GET',headers});const c=await json('/api/csrf/',{method:'GET',headers:{Accept:'application/json'}});ensure(obj(c)&&typeof c.detail==='string'&&/^[A-Za-z0-9]{32,64}$/.test(c.detail));return json(root+p,{method:'POST',headers:{...headers,'X-CSRFToken':c.detail,'Content-Type':'application/json'},body:JSON.stringify(body)});}
 return {state:id=>request(path('obligations',id,'state')),quote:(id,amount)=>{ensure(pos(amount)&&amount<=99999999);return request(path('obligations',id,'quote'),{expected_amount_clp:amount});},accept:(id,t)=>{ensure(token(t));return request(path('reservations',id,'accept'),{quote_token:t});},start:id=>request(path('intents',id,'start'),{}),confirm:id=>request(path('orders',id,'confirm'),{}),recover:id=>request(path('orders',id,'recover'),{})};
}
