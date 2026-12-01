import test from 'node:test';
import assert from 'node:assert/strict';
import { getPayPalLiveAvailability, parsePayPalLiveAvailability, PAYPAL_LIVE_AVAILABILITY_PATH } from '../src/paypalLiveAvailability.mjs';
const closed = { cart: false, subscription: false };
const active = { provider: 'PAYPAL', environment: 'LIVE', available: true,
  cart_available: true, subscription_available: true, fulfillment_available: true };
const reply = (value = active, overrides = {}) => ({ ok: true, status: 200, redirected: false,
  headers: { get: () => 'application/json; charset=utf-8' }, json: async () => value, ...overrides });
test('LIVE fully enabled', () => assert.deepEqual(parsePayPalLiveAvailability(active), { cart: true, subscription: true }));
test('cart only', () => assert.deepEqual(parsePayPalLiveAvailability({...active, subscription_available: false}), {cart:true, subscription:false}));
test('all disabled', () => assert.deepEqual(parsePayPalLiveAvailability({...active, available:false, cart_available:false, subscription_available:false, fulfillment_available:false}), closed));
test('invalid environment and provider', () => { for (const bad of [{environment:'TEST'}, {provider:'WEBPAY'}]) assert.deepEqual(parsePayPalLiveAvailability({...active,...bad}),closed); });
test('malformed and inconsistent response fails closed', () => { for (const bad of [null, [], {}, {...active, available:'true'}, {...active, fulfillment_available:false}, {...active,cart_available:false}]) assert.deepEqual(parsePayPalLiveAvailability(bad),closed); });
test('only private same-origin GET, never POST', async () => { let calls=0; const result=await getPayPalLiveAvailability({fetchImpl:async (path,opts)=>{calls++; assert.equal(path,PAYPAL_LIVE_AVAILABILITY_PATH); assert.equal(opts.method,'GET'); assert.equal(opts.credentials,'same-origin'); assert.equal(opts.cache,'no-store'); assert.equal(opts.redirect,'error'); assert.equal(opts.body,undefined); return reply();}}); assert.equal(calls,1); assert.deepEqual(result,{cart:true,subscription:true}); });
test('authentication, disabled and server errors', async () => { for (const status of [401,403,503,500,404]) assert.deepEqual(await getPayPalLiveAvailability({fetchImpl:async()=>reply(active,{ok:false,status})}),closed); });
test('network failure and invalid JSON', async () => { for (const fetchImpl of [async()=>{throw Error('network');},async()=>reply(active,{json:async()=>{throw Error('bad JSON');}})]) assert.deepEqual(await getPayPalLiveAvailability({fetchImpl}),closed); });
test('HTML or redirect does not enable payment', async () => { for(const overrides of [{redirected:true},{headers:{get:()=> 'text/html'}}]) assert.deepEqual(await getPayPalLiveAvailability({fetchImpl:async()=>reply(active,overrides)}),closed); });
test('aborted or stale request cannot enable payment', async () => { const controller=new AbortController(); let calls=0; const result=await getPayPalLiveAvailability({signal:controller.signal,fetchImpl:async()=>{calls++;controller.abort();return reply();}}); assert.deepEqual(result,closed); assert.deepEqual(await getPayPalLiveAvailability({signal:controller.signal,fetchImpl:async()=>{calls++;return reply();}}),closed); assert.equal(calls,1); });
