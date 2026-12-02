const root='/api/payments/paypal/academic/';
const requireOK=x=>{if(!x)throw new Error('Comprobante academico invalido.');};
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const pos=x=>Number.isSafeInteger(x)&&x>0;
const nonneg=x=>Number.isSafeInteger(x)&&x>=0;
const date=x=>typeof x==='string'&&Number.isFinite(Date.parse(x));
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(x);
export function validateAcademicPage(x,owner,page,producer=false){
  requireOK(typeof owner==='string'&&/^[1-9][0-9]{0,19}$/.test(owner)&&obj(x)&&x.owner_id===owner&&x.environment==='TEST'&&x.page===page&&x.page_size===20&&typeof x.has_more==='boolean');
  const purchases=producer?x.sales:x.purchases;
  requireOK(Array.isArray(purchases)&&Array.isArray(x.subscriptions));
  const seen=new Set();
  const check=(r,id)=>{
    requireOK(obj(r)&&uuid(r.order_id)&&pos(id)&&typeof r.title==='string'&&r.title.trim()&&r.environment==='TEST'&&r.provider==='PAYPAL'&&r.status==='TEST_COMPLETED'&&date(r.completed_at)&&nonneg(r.amount_clp));
    requireOK(producer?r.commercial_validity===false&&typeof r.buyer_username==='string'&&r.buyer_username.trim().length>0:r.commercial_entitlements_granted===false&&r.currency==='USD'&&pos(r.amount_minor)&&pos(r.amount_clp));
  };
  for(const r of purchases){check(r,r?.track_id);const key=`${r.order_id}:${r.track_id}`;requireOK(!seen.has(key));seen.add(key);
    if(!producer){const d=r.document;requireOK(nonneg(r.line_amount_clp)&&r.line_amount_clp<=r.amount_clp&&typeof r.download_available==='boolean'&&obj(d)&&d.track_id===r.track_id&&d.amount_clp===r.line_amount_clp&&d.record_type==='academic_test_receipt'&&d.verified===true&&d.commercial_validity===false&&typeof d.license_code==='string'&&/^TEST-[A-F0-9]{24}$/.test(d.license_code)&&typeof d.verification_hash==='string'&&/^[a-f0-9]{64}$/.test(d.verification_hash)&&d.purchase_reference==='PP-TEST-'+r.order_id&&d.issue_date===r.completed_at);}}
  for(const r of x.subscriptions){check(r,r?.subscription_id);const key=r.order_id;requireOK(!seen.has(key));seen.add(key);requireOK(r.commercial_validity===false&&date(r.expires_at)&&Date.parse(r.expires_at)>Date.parse(r.completed_at)&&typeof r.active==='boolean');
    requireOK(r.revoked===undefined || (typeof r.revoked==='boolean' && !(r.revoked && r.active)));
    requireOK(pos(r.duration_count)&&['meses','anios'].includes(r.duration_unit)&&Array.isArray(r.benefits)&&r.benefits.every(b=>typeof b==='string')&&(producer?typeof r.description==='string':r.active||r.benefits.length===0));}
  return {purchases,subscriptions:x.subscriptions,has_more:x.has_more};
}
export async function fetchAcademicPage(owner,page,producer,{signal,fetchImpl=globalThis.fetch}={}){
  requireOK(typeof owner==='string'&&/^[1-9][0-9]{0,19}$/.test(owner)&&pos(page)&&page<=1000);
  signal?.throwIfAborted();
  const r=await fetchImpl(root+(producer?'producer-receipts/':'receipts/')+'?page='+page,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{Accept:'application/json','X-BeatsCloud-Owner':owner}});
  signal?.throwIfAborted();
  if(r.status===503)return null;
  requireOK(r.status===200&&!r.redirected&&/^application\/json(?:;|$)/i.test(r.headers.get('content-type')||''));
  const data=validateAcademicPage(await r.json(),owner,page,producer);signal?.throwIfAborted();return data;
}


export async function findAcademicReceipt(
  owner, trackId, reference,
  {signal,fetchImpl=globalThis.fetch}={}
){
  requireOK(pos(trackId));
  requireOK(reference===undefined ||
    (typeof reference==='string' &&
      reference.startsWith('PP-TEST-') &&
      uuid(reference.slice(8))));

  const matches=[];

  for(let page=1;page<=1000;page+=1){
    const data=await fetchAcademicPage(
      owner,page,false,{signal,fetchImpl}
    );

    signal?.throwIfAborted();
    requireOK(data!==null);

    matches.push(...data.purchases.filter(row=>
      row.track_id===trackId &&
      (!reference ||
        row.document?.purchase_reference===reference)
    ));

    requireOK(matches.length<=1);

    if(!data.has_more){
      requireOK(matches.length===1 && !!matches[0].document);
      signal?.throwIfAborted();
      return matches[0];
    }
  }

  throw new Error('Consulta incompleta.');
}
