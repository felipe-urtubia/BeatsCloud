import test from 'node:test';
import assert from 'node:assert/strict';
import {validateOrder,validateQuote,validateStart,validateCapture,validateCompletion,approvalURL,sandboxAvailable,makeCheckoutAPI,reserveAndQuote,readJournal,refreshReservedQuote,saveJournal} from '../src/paypalSandboxDemo.mjs';
const id='00000000-0000-4000-8000-000000000001', aid='00000000-0000-4000-8000-000000000002';
const entry={owner:'41',kind:'CART',amount_clp:1190,order_id:id};
const order={order_id:id,kind:'CART',amount_clp:1190,currency:'CLP',environment:'TEST',status:'OPEN',fulfilled:false};
const quote={order:id,amount_clp:1190,amount_minor:119,currency:'USD',rate:'1000',environment:'TEST',quote_token:'fake',expires_in:300};
const attempt={attempt_id:aid,provider:'PAYPAL',environment:'TEST',fulfilled:false,currency:'USD',amount_minor:119,status:'CAPTURED'};
const completion={order_id:id,attempt_id:aid,status:'TEST_COMPLETED',environment:'TEST',amount_clp:1190,amount_minor:119,currency:'USD',test_completed:true,fulfilled:false,commercial_entitlements_granted:false,completed_at:'2026-12-01T00:00:00Z'};
const json=x=>new Response(JSON.stringify(x),{headers:{'content-type':'application/json'}});
test('Sandbox reservation not delivery',()=>{assert.equal(validateOrder(order,entry).test_completed,false);for(const diff of [{environment:'LIVE'},{fulfilled:true},{status:'FULFILLED'},{amount_clp:1}])assert.throws(()=>validateOrder({...order,...diff},entry));});
test('exact signed order USD quote',()=>{assert.equal(validateQuote(quote,entry,1000).deadline,301000);for(const diff of [{order:aid},{amount_minor:120},{environment:'LIVE'},{expires_in:301}])assert.throws(()=>validateQuote({...quote,...diff},entry,1000));});
test('Sandbox approval host only',()=>{for(const host of ['www.sandbox.paypal.com','sandbox.paypal.com'])assert.equal(approvalURL(`https://${host}/checkoutnow?token=ABC`),`https://${host}/checkoutnow?token=ABC`);for(const u of ['https://www.paypal.com/checkoutnow?token=ABC','https://www.sandbox.paypal.com.evil.test/checkoutnow?token=ABC','https://sandbox.paypal.com/checkoutnow?token=A&token=B','https://sandbox.paypal.com/checkoutnow?token=A&x=B'])assert.throws(()=>approvalURL(u));});
test('start does not prove capture',()=>{const s={attempt_id:aid,approval_url:'https://www.sandbox.paypal.com/checkoutnow?token=A',environment:'TEST',currency:'USD',amount_minor:119};assert.equal(validateStart(s,quote).attempt_id,aid);assert.throws(()=>validateStart({...s,environment:'LIVE'},quote));assert.throws(()=>validateStart({...s,fulfilled:true},quote));});
test('capture and completion bound to exact attempt',()=>{validateCapture(attempt,attempt);validateCompletion(completion,entry,attempt);for(const diff of [{attempt_id:id},{commercial_entitlements_granted:true},{fulfilled:true},{amount_minor:1},{environment:'LIVE'}])assert.throws(()=>validateCompletion({...completion,...diff},entry,attempt));});
test('completed status requires verified TEST attempt',()=>{const done={...order,status:'TEST_COMPLETED',attempts:[attempt],test_completed:true,commercial_entitlements_granted:false,completed_at:completion.completed_at};assert.equal(validateOrder(done,entry).test_completed,true);assert.throws(()=>validateOrder({...done,attempts:[]},entry));assert.throws(()=>validateOrder({...done,attempts:[{...attempt,environment:'LIVE'}]},entry));});
test('availability fails closed',async()=>{const a={provider:'PAYPAL',environment:'TEST',available:true,fulfillment_available:false};assert.equal(await sandboxAvailable('41',{fetchImpl:async()=>json(a)}),true);for(const diff of [{environment:'LIVE'},{available:false},{fulfillment_available:true}])assert.equal(await sandboxAvailable('41',{fetchImpl:async()=>json({...a,...diff})}),false);});
test('private requests only Sandbox endpoint with owner and CSRF',async()=>{const calls=[];const api=makeCheckoutAPI('41',{fetchImpl:async(p,o)=>{calls.push([p,o]);return json(p==='/api/csrf/'?{detail:'a'.repeat(32)}:{});}});await api.status(id);await api.complete(aid);assert.deepEqual(calls.map(x=>x[0]),['/api/payments/paypal/orders/'+id+'/','/api/csrf/','/api/payments/paypal/attempts/'+aid+'/complete/']);assert.equal(calls[2][1].headers['X-BeatsCloud-Owner'],'41');assert.equal(calls[2][1].headers['X-CSRFToken'],'a'.repeat(32));});
test('uncertain reservation journal blocks retry',async()=>{const map=new Map();const storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};const seed={...entry,order_id:null};let count=0;const api={reserve:async()=>{count++;throw Error('network');}};await assert.rejects(reserveAndQuote(api,seed,undefined,storage));await assert.rejects(reserveAndQuote(api,seed,undefined,storage));assert.equal(count,1);assert.deepEqual(readJournal('41',storage),seed);assert.equal(readJournal('42',storage),null);});

function quoteStorage(e=entry){const map=new Map();const storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};saveJournal(e,storage);return storage;}
function quoteApi(e=entry, overrides={}){
  const calls=[];
  return {calls,status:async id=>{calls.push(['status',id]);return {...order,kind:e.kind};},quote:async id=>{calls.push(['quote',id]);return {...quote,quote_token:'fresh'};},reserve:async()=>assert.fail('Unexpected reserve'),start:async()=>assert.fail('Unexpected start'),confirm:async()=>assert.fail('Unexpected capture'),...overrides};
}
test('refreshes original cart or subscription reservation without creating another order',async()=>{
  for(const kind of ['CART','SUBSCRIPTION']){
    const e={...entry,kind},storage=quoteStorage(e),api=quoteApi(e);
    const result=await refreshReservedQuote(api,e,storage);
    assert.deepEqual(result.entry,e);assert.equal(result.quote.quote_token,'fresh');assert.ok(result.quote.deadline>Date.now());
    assert.deepEqual(api.calls,[['status',id],['quote',id]]);assert.deepEqual(readJournal(e.owner,storage),e);
  }
});
test('refresh accepts changed conversion only as a new quote, never initiates payment',async()=>{
  const storage=quoteStorage(),api=quoteApi(entry,{quote:async()=>({...quote,rate:'2000',amount_minor:60,quote_token:'changed'})});
  assert.equal((await refreshReservedQuote(api,entry,storage)).quote.amount_minor,60);
});
test('refresh rejects attempts, cancellation, wrong scope and uncertain payment states',async()=>{
  for(const status of [
    {...order,status:'CANCELLED'},
    {...order,status:'OPEN',attempts:[{...attempt,status:'PENDING'}],test_completed:false,completed_at:null,commercial_entitlements_granted:false},
    {...order,status:'OPEN',attempts:[{...attempt,status:'STARTING'}],test_completed:false,completed_at:null,commercial_entitlements_granted:false},
    {...order,status:'REVIEW_REQUIRED',attempts:[{...attempt,status:'REVIEW_REQUIRED'}],test_completed:false,completed_at:null,commercial_entitlements_granted:false},
    {...order,order_id:aid},{...order,amount_clp:1},{...order,environment:'LIVE'}]){
    const api=quoteApi(entry,{status:async()=>status,quote:async()=>assert.fail('Unexpected quote')});
    await assert.rejects(refreshReservedQuote(api,entry,quoteStorage()));
  }
});
test('refresh aborts on account switch or changed local reservation',async()=>{
  const storage=quoteStorage(),c=new AbortController();
  const api=quoteApi(entry,{status:async()=>{c.abort();return order;},quote:async()=>assert.fail('Unexpected quote')});
  await assert.rejects(refreshReservedQuote(api,entry,storage,c.signal),{name:'AbortError'});
  const changed=quoteApi(entry,{status:async()=>{saveJournal({...entry,order_id:aid},storage);return order;},quote:async()=>assert.fail('Unexpected quote')});
  await assert.rejects(refreshReservedQuote(changed,entry,storage));
});
test('invalid or failed renewal preserves reservation and never retries',async()=>{
  for(const data of [{...quote,order:aid},{...quote,amount_minor:1},null]){
    const storage=quoteStorage();let calls=0;
    const api=quoteApi(entry,{quote:async()=>{calls++;if(!data)throw Error('network');return data;}});
    await assert.rejects(refreshReservedQuote(api,entry,storage));assert.equal(calls,1);assert.deepEqual(readJournal(entry.owner,storage),entry);
  }
});
