import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { academicReceiptView } from '../src/api/academicReceiptView.ts';
import { validatePendingWebpay, fetchPendingWebpay, verifyPendingWebpay } from '../src/api/webpayPending.ts';
const read = path=>readFileSync(new URL('../src/'+path,import.meta.url),'utf8');
const order = {id:20,buy_order:'test-order',amount:'21420.00',status:'PENDING',kind:'CART',created_at:'2026-12-02T22:00:00Z'};
const page = {owner_id:'3',has_more:false,orders:[order]};
const resp = (x,status=200)=>new Response(JSON.stringify(x),{status,headers:{'content-type':'application/json'}});
test('same template for academic receipt and traditional receipt',()=>{
  assert.match(read('components/AcademicReceiptModal.tsx'),/<LicenseCertificateModal/);
  assert.match(read('components/LicenseCertificateModal.tsx'),/PayPal Sandbox/);
  assert.match(read('components/LicenseCertificateModal.tsx'),/No otorga licencia comercial/);
  assert.match(read('components/LicenseCertificateModal.tsx'),/Descargar comprobante/);
});
test('academic view preserves server amounts, reference and signature without inventing rights',()=>{
  const row={title:'Beat',track_id:10,line_amount_clp:1200,amount_clp:21420,amount_minor:2142,completed_at:'2026-12-02T22:00:00Z',document:{license_code:'TEST-X',verification_hash:'sig',purchase_reference:'PP-TEST-example'}};
  const result=academicReceiptView(row,{name:'Artista',username:'artist'},null);
  assert.equal(result.amountClp,1200);assert.equal(result.orderAmountClp,21420);assert.equal(result.amountMinor,2142);assert.equal(result.verificationHash,'sig');assert.equal(result.buyOrder,'PP-TEST-example');assert.equal(result.producerName,'No disponible');assert.equal('licenseType' in result,false);
  assert.throws(()=>academicReceiptView({...row,document:null},{name:'A',username:'a'},null));
});
test('pending list validates exact owner and status',()=>{
  assert.equal(validatePendingWebpay(page,'3').orders.length,1);
  assert.throws(()=>validatePendingWebpay(page,'4'));
  assert.throws(()=>validatePendingWebpay({...page,orders:[order,order]},'3'));
  assert.throws(()=>validatePendingWebpay({...page,orders:[{...order,status:'CANCELLED'}]},'3'));
});
test('listing does not create or reconcile payments',async()=>{
  const signal=new AbortController().signal;
  const r=await fetchPendingWebpay('3',signal,async(url,opts)=>{
    assert.equal(url,'/api/pago/pendientes/');assert.equal(opts.method,undefined);assert.equal(opts.headers['X-BeatsCloud-Owner'],'3');return resp(page);
  });assert.equal(r.orders[0].id,20);
});
test('verification uses CSRF, owner and exact existing order; never initiates checkout',async()=>{
  let calls=0;const signal=new AbortController().signal;
  const msg=await verifyPendingWebpay('3',order,signal,async(url,opts)=>{
    calls++;if(calls===1){assert.equal(url,'/api/csrf/');return resp({detail:'test-csrf'});}
    assert.equal(url,'/api/pago/cancelar/20/');assert.equal(opts.method,'POST');assert.equal(opts.headers['X-CSRFToken'],'test-csrf');assert.equal(opts.headers['X-BeatsCloud-Owner'],'3');return resp({ok:true,status:'CANCELLED'});
  });assert.equal(calls,2);assert.match(msg,/cancelada/);
});
test('authorized and ambiguous outcomes do not release payment',async()=>{
  const signal=new AbortController().signal;let calls=0;
  await assert.rejects(verifyPendingWebpay('3',{...order,status:'AUTHORIZED'},signal,async()=>{throw new Error('unexpected');}));
  const msg=await verifyPendingWebpay('3',order,signal,async()=>++calls===1?resp({detail:'csrf'}):resp({detail:'review'},409));assert.match(msg,/revisión/);
});
test('account switch aborts before reconciliation',async()=>{
  const c=new AbortController();let calls=0;
  await assert.rejects(verifyPendingWebpay('3',order,c.signal,async()=>{calls++;c.abort();return resp({detail:'csrf'});}),{name:'AbortError'});assert.equal(calls,1);
});
test('requested banners removed but test warnings and pending panel preserved',()=>{
  assert.doesNotMatch(read('App.tsx'),/BEATSCLOUD DEMO - entorno de prueba/);
  assert.doesNotMatch(read('components/DiscoverPage.tsx'),/EN VIVO · BEATSCLOUD STUDIO/);
  assert.match(read('components/PaymentMethodsNotice.tsx'),/datos de prueba/);
  assert.match(read('components/CartPage.tsx'),/proveedor seleccionado/);
  assert.match(read('components/CartPage.tsx'),/<WebpayPendingPanel/);
  assert.match(read('components/PayPalSandboxCheckout.tsx'),/Orden reservada/);
});
