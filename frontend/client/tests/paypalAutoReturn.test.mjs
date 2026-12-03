import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {rememberPayPalStart,readPayPalReturn,claimPayPalReturn,finishPayPalReturn,claimPayPalCancellation,cancelPayPalOrder} from '../src/paypalAutoReturn.mjs';
const oid='aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee', aid='11111111-2222-4333-8444-555555555555';
const entry={owner:'3',kind:'CART',amount_clp:21420,order_id:oid};
const token='SAMPLE-ORDER-ABC123';
const start={attempt_id:aid,approval_url:`https://www.sandbox.paypal.com/checkoutnow?token=${token}`,amount_minor:2142,environment:'TEST',currency:'USD'};
const returned=`https://beats-cloud.vercel.app/?tab=carrito&paypal_demo=return&token=${token}&PayerID=TESTBUYER`;
const claim={attempt_id:aid,amount_minor:2142};
const store=()=>{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k),values:()=>[...m.values()]};};
const date='2026-12-02T22:14:03Z';
function order(status='OPEN',attempt='PENDING',kind='CART'){
  return {order_id:oid,kind,status,environment:'TEST',currency:'CLP',amount_clp:21420,fulfilled:false,
    test_completed:status==='TEST_COMPLETED',completed_at:status==='TEST_COMPLETED'?date:null,commercial_entitlements_granted:false,
    attempts:[{attempt_id:aid,provider:'PAYPAL',environment:'TEST',fulfilled:false,status:attempt,currency:'USD',amount_minor:2142}]};
}
const capture={attempt_id:aid,status:'CAPTURED',environment:'TEST',currency:'USD',amount_minor:2142,fulfilled:false};
const completed={...capture,order_id:oid,status:'TEST_COMPLETED',test_completed:true,commercial_entitlements_granted:false,amount_clp:21420,completed_at:date};
function mock(orders){const calls=[];let index=0;return {calls,status:async id=>{calls.push(['status',id]);assert.ok(index<orders.length);return orders[index++];},confirm:async id=>{calls.push(['confirm',id]);return capture;},complete:async id=>{calls.push(['complete',id]);return completed;},recover:async()=>assert.fail('Unexpected recovery'),reserve:async()=>assert.fail('Unexpected reservation'),start:async()=>assert.fail('Unexpected new payment')};}

test('return parser rejects cancellation, missing and duplicate tokens for automation',()=>{
  assert.deepEqual(readPayPalReturn(returned),{kind:'return',token});
  assert.deepEqual(readPayPalReturn(returned.replace('=return','=cancel')),{kind:'cancel'});
  for(const url of [returned+'&token=OTHER',returned+'&paypal_demo=return',returned.replace(`&token=${token}`,''),returned.replace('=return','=other'),returned+'&PayerID=OTHER'])assert.equal(readPayPalReturn(url),null);
});
test('start marker stores a digest, never raw PayPal token or payer identity',async()=>{
  const storage=store();await rememberPayPalStart(entry,start,storage);
  const raw=storage.values()[0];assert.ok(!raw.includes(token));assert.ok(!raw.includes('TESTBUYER'));assert.match(JSON.parse(raw).digest,/^[a-f0-9]{64}$/);
  assert.deepEqual(await claimPayPalReturn(entry,returned,storage),claim);
  assert.equal(await claimPayPalReturn(entry,returned,storage),null);
});
test('unrelated order, account, amount, token and cancel do not consume marker',async()=>{
  const storage=store();await rememberPayPalStart(entry,start,storage);
  assert.equal(await claimPayPalReturn({...entry,owner:'4'},returned,storage),null);
  assert.equal(await claimPayPalReturn({...entry,order_id:aid},returned,storage),null);
  assert.equal(await claimPayPalReturn({...entry,amount_clp:1},returned,storage),null);
  assert.equal(await claimPayPalReturn(entry,returned.replace(token,'OTHER'),storage),null);
  assert.equal(await claimPayPalReturn(entry,returned.replace('=return','=cancel'),storage),null);
  assert.deepEqual(await claimPayPalReturn(entry,returned,storage),claim);
});
test('parallel callbacks in same tab only consume marker once',async()=>{
  const storage=store();await rememberPayPalStart(entry,start,storage);
  const results=await Promise.all([claimPayPalReturn(entry,returned,storage),claimPayPalReturn(entry,returned,storage)]);
  assert.equal(results.filter(Boolean).length,1);
});
test('aborted account scope does not consume marker',async()=>{
  const storage=store();await rememberPayPalStart(entry,start,storage);
  const c=new AbortController();c.abort();await assert.rejects(claimPayPalReturn(entry,returned,storage,c.signal),{name:'AbortError'});
  assert.deepEqual(await claimPayPalReturn(entry,returned,storage),claim);
});
test('cart return verifies exact attempt, captures once, completes and reads final evidence',async()=>{
  const api=mock([order(),order('REVIEW_REQUIRED','CAPTURED'),order('TEST_COMPLETED','CAPTURED')]);
  assert.equal((await finishPayPalReturn(api,entry,claim)).test_completed,true);
  assert.deepEqual(api.calls,[['status',oid],['confirm',aid],['status',oid],['complete',aid],['status',oid]]);
});
test('membership return uses the original subscription order',async()=>{
  const api=mock([order('OPEN','PENDING','SUBSCRIPTION'),order('REVIEW_REQUIRED','CAPTURED','SUBSCRIPTION'),order('TEST_COMPLETED','CAPTURED','SUBSCRIPTION')]);
  assert.equal((await finishPayPalReturn(api,{...entry,kind:'SUBSCRIPTION'},claim)).kind,'SUBSCRIPTION');
  assert.equal(api.calls.filter(([m])=>m==='confirm').length,1);
});
test('completed order is read only and captured incomplete order is never recaptured',async()=>{
  const a=mock([order('TEST_COMPLETED','CAPTURED')]);await finishPayPalReturn(a,entry,claim);assert.deepEqual(a.calls,[['status',oid]]);
  const b=mock([order('REVIEW_REQUIRED','CAPTURED'),order('TEST_COMPLETED','CAPTURED')]);await finishPayPalReturn(b,entry,claim);assert.deepEqual(b.calls,[['status',oid],['complete',aid],['status',oid]]);
});
test('uncertain and starting attempts remain for manual recovery',async()=>{
  for(const o of [order('REVIEW_REQUIRED','REVIEW_REQUIRED'),order('OPEN','STARTING')]){
    const api=mock([o]);assert.equal((await finishPayPalReturn(api,entry,claim)).test_completed,false);assert.deepEqual(api.calls,[['status',oid]]);
  }
});
test('wrong attempt or currency amount cannot trigger capture',async()=>{
  for(const a of [{attempt_id:oid},{amount_minor:1}]){const o=order();Object.assign(o.attempts[0],a);const api=mock([o]);await assert.rejects(finishPayPalReturn(api,entry,claim));assert.deepEqual(api.calls,[['status',oid]]);}
});
test('failed confirmation never retries capture or completes',async()=>{
  const api=mock([order()]);api.confirm=async id=>{api.calls.push(['confirm',id]);throw new Error('network uncertain');};
  await assert.rejects(finishPayPalReturn(api,entry,claim));assert.deepEqual(api.calls,[['status',oid],['confirm',aid]]);
});
test('account switch after status prevents mutation',async()=>{
  const c=new AbortController(),api=mock([]);api.status=async id=>{api.calls.push(['status',id]);c.abort();return order();};
  await assert.rejects(finishPayPalReturn(api,entry,claim,{signal:c.signal}),{name:'AbortError'});assert.deepEqual(api.calls,[['status',oid]]);
});
test('shared selector retains both provider scopes and automatic return is wired',()=>{
  const read=name=>readFileSync(new URL('../src/'+name,import.meta.url),'utf8');
  const cart=read('components/CartPage.tsx'),sub=read('components/SubscriptionCheckoutDDPB62.tsx'),panel=read('components/PayPalSandboxCheckout.tsx');
  for(const x of [cart,sub]){assert.match(x,/<PaymentProviderSelector/);assert.match(x,/paypalJournal\.pending/);assert.match(x,/<PayPalCheckoutPanel/);}
  assert.match(sub,/policy_acceptance_digest/);assert.match(sub,/canConfirmQuote/);
  assert.match(panel,/rememberPayPalStart\(prepared\.entry,result/);assert.match(panel,/action\('return'\)/);assert.match(panel,/Confirmar pago aprobado en PayPal/);
});

test('cancel return must match the original tab token and consumes only once',async()=>{
  const s=store();await rememberPayPalStart(entry,start,s);
  const url=returned.replace('=return','=cancel');
  assert.equal(await claimPayPalCancellation(entry,url.replace(token,'WRONG'),s),null);
  assert.equal(await claimPayPalCancellation(entry,url+'&token=X',s),null);
  assert.deepEqual(await claimPayPalCancellation(entry,url,s),claim);
  assert.equal(await claimPayPalCancellation(entry,url,s),null);
});
test('cancel pending is confirmed by server, with exact attempt and no capture',async()=>{
  const cancelled=order('CANCELLED','CANCELLED');
  const api=mock([order(),cancelled]);
  api.cancel=async(id,attempt)=>{api.calls.push(['cancel',id,attempt]);return cancelled;};
  assert.equal((await cancelPayPalOrder(api,entry,{claim})).status,'CANCELLED');
  assert.deepEqual(api.calls,[['status',oid],['cancel',oid,aid],['status',oid]]);
});
test('cancel does not release starting, captured, review or wrong attempts',async()=>{
  for(const o of [order('OPEN','STARTING'),order('REVIEW_REQUIRED','CAPTURED'),order('REVIEW_REQUIRED','REVIEW_REQUIRED'),order('TEST_COMPLETED','CAPTURED'),{...order(),attempts:[{...order().attempts[0],attempt_id:oid}]}]){
    const api=mock([o]);api.cancel=async()=>assert.fail('Unexpected cancel');
    await assert.rejects(cancelPayPalOrder(api,entry,{claim}));
    assert.deepEqual(api.calls,[['status',oid]]);
  }
});
test('cancel failure does not retry or claim success',async()=>{
  const api=mock([order()]);api.cancel=async()=>{throw Error('uncertain');};
  await assert.rejects(cancelPayPalOrder(api,entry,{claim}));
  assert.deepEqual(api.calls,[['status',oid]]);
});
test('cancellation UI is dismissible and empty Webpay panel is hidden',()=>{
  const read=name=>readFileSync(new URL('../src/'+name,import.meta.url),'utf8');
  const ui=read('components/PayPalSandboxCheckout.tsx');
  assert.match(ui,/Cancelar pedido/);assert.match(ui,/Pedido PayPal cancelado/);assert.match(ui,/onClose=\{\(\)=>setCancelled\(false\)\}/);assert.match(ui,/action\('cancel-return'\)/);
  assert.match(read('components/WebpayPendingPanel.tsx'),/if \(!orders.length && !hasMore && !notice\) return null/);
});

test('checkout hides both countdowns, requires a fresh acceptance and preserves cancellation',()=>{
  const read=name=>readFileSync(new URL('../src/'+name,import.meta.url),'utf8');
  const panel=read('components/PayPalSandboxCheckout.tsx'),sub=read('components/SubscriptionCheckoutDDPB62.tsx');
  assert.doesNotMatch(panel,/Vigencia:.*segundos/);assert.doesNotMatch(sub,/Cotizaci.n v.lida por/);
  assert.match(panel,/Actualizar cotizaci.n/);assert.match(panel,/setAccepted\(false\)/);
  assert.match(panel,/refreshReservedQuote\(makeCheckoutAPI/);assert.match(panel,/Date.now\(\)>=prepared.quote.deadline/);
  assert.match(panel,/Cancelar pedido/);assert.match(sub,/allowReserved=\{accepted && !busy/);
  assert.match(sub,/!paypalJournal.pending && \(!quote \|\| expired\)/);
});
