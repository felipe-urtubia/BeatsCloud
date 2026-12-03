import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('../src/utils/subscriptionPlanPrice.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { MAX_PLAN_PRICE, parseSubscriptionPlanPrice } = await import('data:text/javascript;base64,' + Buffer.from(outputText).toString('base64'));

test('DDPB-59: accepts inclusive limits and integer CLP prices', () => {
  assert.equal(MAX_PLAN_PRICE, 250000);
  for (const value of ['1', '45000', '249999', '250000']) assert.equal(parseSubscriptionPlanPrice(value), Number(value));
});
test('DDPB-59: rejects empty, excessive, fractional and malformed prices', () => {
  for (const value of ['', '0', '-1', '250001', '99999999', '1.5', '2.5e5', '250.000', ' 1', '1\n', 'Infinity', '١', true, null, 1]) assert.equal(parseSubscriptionPlanPrice(value), null);
});
test('DDPB-59: producer form uses the shared price rule and visible limit', () => {
  const page = readFileSync(new URL('../src/components/ProducerProfilePage.tsx', import.meta.url), 'utf8');
  assert.match(page, /parseSubscriptionPlanPrice\(newPlanPrice\)/);
  assert.match(page, /max=\{MAX_PLAN_PRICE\}/);
  assert.match(page, /price === null/);
  assert.ok(page.includes('$250.000 CLP'));
  assert.ok(!page.includes('99999999'));
});
