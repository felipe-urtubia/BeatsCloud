import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readSubscriptionReturn,resolveSubscriptionReturn} from '../src/api/subscriptionReturn.mjs';
import {cleanPaymentReturnUrl,readPaymentReturn} from '../src/api/webpayReturn.mjs';
const url='https://example.invalid/?pago=exito&orden=TEST-1&subscription_transaction=17&tab=perfil&profile_section=membresias';
const input=readSubscriptionReturn(url);
const sync=async()=>({userId:'12',purchasesSynced:true,orders:[]});
const receipt=()=>({owner_id:'12',receipt_type:'subscription_contract',tax_invoice:false,receipt:{transaction_id:17,subscription_id:8,reference:'TEST-1',state:'active',can_recover:false,amount_clp:15000,fulfilled_at:'2026-11-26T10:00:00Z',period:{active:true,starts_at:'2026-11-26T10:00:00Z',expires_at:'2026-12-26T10:00:00Z',duration_count:1,duration_unit:'meses'}}});
test('subscription locator is separate from normal cart returns and cleanup preserves section',()=>{
 assert.deepEqual(input,{kind:'subscription',transactionId:17,reference:'TEST-1'});
 assert.equal(readSubscriptionReturn('https://example.invalid/?pago=exito&orden=CART'),null);
 assert.deepEqual(readPaymentReturn('https://example.invalid/?pago=exito&orden=CART'),{kind:'approved',order:'CART'});
 assert.equal(cleanPaymentReturnUrl(url),'/?tab=perfil&profile_section=membresias');
});
test('invalid and repeated locators never verify a receipt',async()=>{
 for(const suffix of ['&orden=OTHER','&subscription_transaction=18','&pago=fracaso']){
  const bad=readSubscriptionReturn(url+suffix);assert.equal(bad.kind,'invalid');
  let called=false;const result=await resolveSubscriptionReturn(bad,sync,async()=>{called=true;return receipt()});assert.equal(called,false);assert.equal(result.receipt,null);
 }
 for(const bad of ['0','-1','01','2147483648','abc'])assert.equal(readSubscriptionReturn(url.replace('=17','='+bad)).kind,'invalid');
});
test('verifies exact owner, transaction and reference through private receipt',async()=>{
 const r=await resolveSubscriptionReturn(input,sync,async(owner,id)=>{assert.equal(owner,'12');assert.equal(id,17);return receipt()});
 assert.deepEqual(r.receipt,{ownerId:'12',transactionId:17,reference:'TEST-1',amount:15000,date:'2026-11-26T10:00:00Z'});assert.equal(r.notice,null);
});
test('wrong owner, transaction, reference and other receipt type fail closed',async()=>{
 for(const change of [x=>x.owner_id='13',x=>x.receipt.transaction_id=18,x=>x.receipt.reference='OTHER',x=>x.receipt_type='cart',x=>x.tax_invoice=true]){const x=receipt();change(x);assert.equal((await resolveSubscriptionReturn(input,sync,async()=>x)).receipt,null)}
});
test('pending, refunded, expired, review and malformed delivery cannot be confirmed',async()=>{
 for(const state of ['pending','cancelled','refunded','expired','review']){const x=receipt();x.receipt.state=state;assert.equal((await resolveSubscriptionReturn(input,sync,async()=>x)).receipt,null)}
 for(const change of [x=>x.receipt.period=null,x=>x.receipt.period.active=false,x=>x.receipt.amount_clp=0,x=>x.receipt.fulfilled_at='invalid',x=>x.receipt.period.expires_at=x.receipt.period.starts_at,x=>x.receipt.can_recover=true]){const x=receipt();change(x);assert.equal((await resolveSubscriptionReturn(input,sync,async()=>x)).receipt,null)}
});
test('missing session and failed synchronization never request a receipt',async()=>{
 for(const s of [async()=>undefined,async()=>({userId:null}),async()=>{throw Error('offline')}]){let called=false;const r=await resolveSubscriptionReturn(input,s,async()=>{called=true;return receipt()});assert.equal(called,false);assert.equal(r.receipt,null)}
});
test('failed and aborted receipt requests never publish confirmation',async()=>{
 assert.equal((await resolveSubscriptionReturn(input,sync,async()=>{throw Error('offline')})).receipt,null);
 const c=new AbortController();const r=await resolveSubscriptionReturn(input,sync,async()=>{c.abort();return receipt()},c.signal);assert.equal(r.receipt,null);
});
