const ROOT='/api/payments/paypal/demo/receipts/';
export const RECEIPT_EVENT='beatscloud-demo-receipts-changed';
const ensure=ok=>{if(!ok)throw new Error('Comprobante DEMO no verificable.');};
const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const ownerOK=x=>typeof x==='string'&&/^[1-9][0-9]{0,19}$/.test(x);
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(x);
const positive=x=>Number.isSafeInteger(x)&&x>0;
export function validateReceipts(x,owner){
  ensure(ownerOK(owner)&&record(x)&&x.environment==='TEST'&&x.owner_id===owner&&Array.isArray(x.receipts)&&x.receipts.length<=50);
  const seen=new Set();
  return x.receipts.map(r=>{
    ensure(record(r)&&uuid(r.order_id)&&!seen.has(r.order_id)&&r.status==='TEST_COMPLETED'&&r.environment==='TEST'&&r.provider==='PAYPAL'&&r.commercial_entitlements_granted===false&&r.currency==='USD'&&r.amount_clp===1190&&positive(r.amount_minor)&&positive(r.track_id)&&r.title==='Beat DEMO Sandbox'&&typeof r.completed_at==='string'&&/^\d{4}-\d{2}-\d{2}T/.test(r.completed_at)&&Number.isFinite(Date.parse(r.completed_at)));
    seen.add(r.order_id);
    return {order_id:r.order_id,track_id:r.track_id,title:r.title,amount_clp:r.amount_clp,amount_minor:r.amount_minor,completed_at:r.completed_at};
  });
}
export function validateSubscriptions(x,owner){
  ensure(ownerOK(owner)&&record(x)&&x.environment==='TEST'&&x.owner_id===owner&&Array.isArray(x.subscriptions)&&x.subscriptions.length<=50);
  const seen=new Set();
  return x.subscriptions.map(r=>{
    ensure(record(r)&&uuid(r.order_id)&&!seen.has(r.order_id)&&r.status==='TEST_COMPLETED'&&r.environment==='TEST'&&r.provider==='PAYPAL'&&r.commercial_entitlements_granted===false&&r.currency==='USD'&&r.amount_clp===5000&&r.amount_minor===500&&r.title==='Plan DEMO Sandbox'&&r.duration_count===1&&r.duration_unit==='meses'&&typeof r.active==='boolean'&&typeof r.completed_at==='string'&&typeof r.expires_at==='string'&&Number.isFinite(Date.parse(r.completed_at))&&Number.isFinite(Date.parse(r.expires_at))&&Date.parse(r.expires_at)>Date.parse(r.completed_at));
    ensure(r.active?r.demo_content==='Contenido de prueba: acceso ficticio al plan mensual.':r.demo_content===null);
    seen.add(r.order_id);return {order_id:r.order_id,title:r.title,amount_clp:r.amount_clp,amount_minor:r.amount_minor,completed_at:r.completed_at,expires_at:r.expires_at,active:r.active,demo_content:r.demo_content};
  });
}
export function makeDemoReceiptsAPI(owner,{fetchImpl=globalThis.fetch,signal}={}){
  ensure(ownerOK(owner));
  async function get(path,accept){
    signal?.throwIfAborted();
    const response=await fetchImpl(ROOT+path,{method:'GET',credentials:'same-origin',redirect:'error',cache:'no-store',signal,headers:{Accept:accept,'X-BeatsCloud-Owner':owner}});
    signal?.throwIfAborted();ensure(response.status===200&&!response.redirected);return response;
  }
  return {
    async list(){const r=await get('','application/json');ensure(/^application\/json(?:;|$)/i.test(r.headers.get('content-type')||''));const x=validateReceipts(await r.json(),owner);signal?.throwIfAborted();return x;},
    async listAll(){const r=await get('','application/json');ensure(/^application\/json(?:;|$)/i.test(r.headers.get('content-type')||''));const body=await r.json();const x={receipts:validateReceipts(body,owner),subscriptions:validateSubscriptions(body,owner)};signal?.throwIfAborted();return x;},
    async download(row){ensure(record(row)&&uuid(row.order_id)&&positive(row.track_id));const r=await get(`${row.order_id}/tracks/${row.track_id}/download/`,'audio/wav');ensure(/^audio\/wav(?:;|$)/i.test(r.headers.get('content-type')||'')&&/^attachment(?:;|$)/i.test(r.headers.get('content-disposition')||'')&&/\bno-store\b/i.test(r.headers.get('cache-control')||''));const blob=await r.blob();ensure(blob.size>=44&&blob.size<=2_000_000);const b=new Uint8Array(await blob.slice(0,12).arrayBuffer());ensure(String.fromCharCode(...b.slice(0,4))==='RIFF'&&String.fromCharCode(...b.slice(8,12))==='WAVE');signal?.throwIfAborted();return blob;}
  };
}
