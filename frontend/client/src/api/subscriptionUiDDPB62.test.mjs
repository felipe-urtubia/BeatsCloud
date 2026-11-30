import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

async function load(name) {
  const source = readFileSync(new URL(name, import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
  return import('data:text/javascript;base64,' + Buffer.from(outputText).toString('base64'));
}
const { subscriptionPlanId, quoteDeadline, quoteMatchesScope, canConfirmQuote } = await load('./subscriptionUiDDPB62.ts');
const { assertSubscriptionQuote, assertSubscriptionOwner } = await load('./subscriptionPayments.ts');
const quote = { owner_id: '11', buyer_id: 11, subscription_id: 2, producer_user_id: 22, producer_id: 3, version: 1, title: 'Plan', description: '', benefits: ['Mezcla'], amount_clp: 15000, currency: 'CLP', duration_count: 1, duration_unit: 'meses', quote_token: 'test-only', expires_in: 600 };

test('identificador de plan estricto', () => {
  assert.equal(subscriptionPlanId('sus-2'), 2);
  for (const id of ['2', 'sus-0', 'sus-02', 'sus-1.5', 'sus-2147483648', 'sus-1e2']) assert.throws(() => subscriptionPlanId(id));
});
test('cotizacion vinculada a comprador, productor y plan', () => {
  assert.equal(quoteMatchesScope(quote, '11', '22', 2), true);
  assert.equal(quoteMatchesScope(quote, '12', '22', 2), false);
  assert.equal(quoteMatchesScope(quote, '11', '23', 2), false);
  assert.equal(quoteMatchesScope(quote, '11', '22', 3), false);
});
test('vigencia conservadora desde inicio de solicitud', () => assert.equal(quoteDeadline(quote, 1000), 601000));
test('no permite pagar al vencer la cotizacion', () => {
  assert.equal(canConfirmQuote(601000, 600999, true, false), true);
  assert.equal(canConfirmQuote(601000, 601000, true, false), false);
  assert.equal(canConfirmQuote(NaN, 1, true, false), false);
});
test('requiere aceptacion y no permite doble inicio', () => {
  assert.equal(canConfirmQuote(100, 1, false, false), false);
  assert.equal(canConfirmQuote(100, 1, true, true), false);
});
test('rechaza respuestas de otra cuenta', () => assert.throws(() => assertSubscriptionOwner({ owner_id: '12' }, '11')));
const penaltyPolicy = { version: 'test-v1', text: 'Condiciones ficticias de responsabilidad.', fine_amount_clp: 1234, currency: 'CLP', refund_percent: 100, digest: 'a'.repeat(64), acceptance_id: 1, producer_id: 3, accepted_at: '2026-01-01T00:00:00Z' };
test('acepta condiciones de responsabilidad completas', () => {
  const data = { ...quote, penalty_policy: penaltyPolicy };
  assert.equal(assertSubscriptionQuote(data, '11', 2), data);
});
test('rechaza condiciones de responsabilidad invalidas', () => {
  for (const policy of [null, {}, ...[{ version: '' }, { text: '' }, { fine_amount_clp: 0 }, { refund_percent: 50 }, { currency: 'USD' }, { digest: 'bad' }, { acceptance_id: 0 }, { producer_id: 4 }, { accepted_at: 'bad' }].map(x => ({ ...penaltyPolicy, ...x }))]) {
    assert.throws(() => assertSubscriptionQuote({ ...quote, penalty_policy: policy }, '11', 2));
  }
});
test('valida condiciones de cotizacion', () => {
  assert.equal(assertSubscriptionQuote(quote, '11', 2), quote);
  for (const invalid of [{ amount_clp: 0 }, { currency: 'USD' }, { duration_count: 0 }, { expires_in: 601 }, { quote_token: '' }, { benefits: [123] }]) assert.throws(() => assertSubscriptionQuote({ ...quote, ...invalid }, '11', 2));
});
