import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';
const require = createRequire(import.meta.url);
const source = readFileSync(new URL('./PayPalAvailabilityNotice.tsx', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, { compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 }, reportDiagnostics: true });
assert.equal(compiled.diagnostics.filter(x => x.category === ts.DiagnosticCategory.Error).length, 0);
let requests = 0;
const context = { exports: {}, require: name => name === '../paypalLiveAvailability.mjs' ? { getPayPalLiveAvailability: async () => { requests++; return {cart: true, subscription: true}; } } : require(name) };
runInNewContext(compiled.outputText, context);
const { PayPalAvailabilityNotice, PayPalAvailabilityStatus } = context.exports;
const render = (Component, props) => renderToStaticMarkup(React.createElement(Component, props));
test('pending unavailable and server-ready states never offer a payment button', () => {
  for (const [state, text] of [['checking', /Consultando disponibilidad/], ['unavailable', /no está disponible/], ['server-ready', /integración del pago aún está pendiente/]]) {
    const html = render(PayPalAvailabilityStatus, {state});
    assert.match(html, text); assert.match(html, /No habilitado para pagar/);
    assert.doesNotMatch(html, /<button|<a |<form/);
  }
});
test('anonymous or invalid scope renders nothing', () => {
  assert.equal(render(PayPalAvailabilityNotice, {ownerId:null,kind:'cart'}), '');
  assert.equal(render(PayPalAvailabilityNotice, {ownerId:'12',kind:'other'}), '');
  assert.equal(requests,0);
});
test('eligible account starts closed while availability is loading', () => {
  for (const kind of ['cart','subscription']) assert.match(render(PayPalAvailabilityNotice,{ownerId:'12',kind}), /No habilitado para pagar/);
  assert.equal(requests,0);
});
test('account or kind switch creates a distinct scoped component', () => {
  const a = PayPalAvailabilityNotice({ownerId:'12',kind:'cart'});
  assert.notEqual(a.key,PayPalAvailabilityNotice({ownerId:'13',kind:'cart'}).key);
  assert.notEqual(a.key,PayPalAvailabilityNotice({ownerId:'12',kind:'subscription'}).key);
});
test('unmount aborts the availability request and stale results are ignored', async () => {
  let effect, resolve, signal, updates=[];
  const ctx = {exports:{}, AbortController, require: name => name === 'react' ? {useState: initial => [initial, x => updates.push(x)], useEffect: fn => {effect=fn;}} : name === '../paypalLiveAvailability.mjs' ? {getPayPalLiveAvailability: options => {signal=options.signal; return new Promise(r => resolve=r);}} : require(name)};
  runInNewContext(compiled.outputText,ctx);
  const element=ctx.exports.PayPalAvailabilityNotice({ownerId:'12',kind:'cart'});
  element.type(element.props);
  const cleanup=effect(); cleanup(); assert.equal(signal.aborted,true);
  resolve({cart:true,subscription:true}); await Promise.resolve(); await Promise.resolve();
  assert.deepEqual(updates,[]);
});
test('availability is operation-specific', async () => {
  for (const kind of ['cart','subscription']) {
    let effect, updates=[];
    const ctx={exports:{},AbortController,require: name=>name==='react'?{useState:initial=>[initial,x=>updates.push(x)],useEffect:fn=>{effect=fn;}}:name==='../paypalLiveAvailability.mjs'?{getPayPalLiveAvailability:async()=>({cart:true,subscription:false})}:require(name)};
    runInNewContext(compiled.outputText,ctx);
    const element=ctx.exports.PayPalAvailabilityNotice({ownerId:'12',kind}); element.type(element.props);
    const cleanup=effect(); await Promise.resolve(); await Promise.resolve(); cleanup();
    assert.deepEqual(updates,[kind==='cart'?'server-ready':'unavailable']);
  }
});
test('cart and subscription confirmations preserve Webpay and gate account switches', () => {
  const cart=readFileSync(new URL('./CartPage.tsx',import.meta.url),'utf8');
  const sub=readFileSync(new URL('./SubscriptionCheckoutDDPB62.tsx',import.meta.url),'utf8');
  assert.match(cart, /<PaymentMethodsNotice \/>/); assert.match(cart, /<PayPalAvailabilityNotice ownerId=\{paypalOwnerId\} kind="cart"/);
  assert.match(cart,/onClick=\{handleStartCheckout\}/);
  assert.match(sub, /<PayPalAvailabilityNotice ownerId=\{paypalOwnerId\} kind="subscription"/); assert.match(sub,/purchaseSubscription\(quote, signal\)/);
  for(const s of [cart,sub]) {assert.match(s,/!isSwitchingAccount/); assert.match(s,/configuredMode === 'hybrid'/);}
});
