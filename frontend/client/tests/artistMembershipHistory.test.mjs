import { test } from 'node:test';
import assert from 'node:assert/strict';
import { collectHistoryPages, paginateHistory } from '../src/artistMembershipHistory.mjs';
const row = (key, day) => ({key,time:`2026-12-${day}T00:00:00Z`});
test('providers merge before pagination without mutating input', () => {
  const rows = [row('standard:1','01'),row('academic:1','03'),row('paypal-history:1','02')];
  assert.deepEqual(paginateHistory(rows,1,2).rows.map(r=>r.key),['academic:1','paypal-history:1']);
  assert.equal(paginateHistory(rows,1,2).more,true);
  assert.deepEqual(paginateHistory(rows,2,2).rows.map(r=>r.key),['standard:1']);
  assert.equal(rows[0].key,'standard:1');
});
test('ties are deterministic and distinct renewals survive', () => {
  const rows = [row('standard:2','01'),row('standard:1','01')];
  assert.deepEqual(paginateHistory(rows,1).rows.map(r=>r.key),['standard:1','standard:2']);
});
test('rejects duplicate identity and invalid date', () => {
  const x=row('academic:1','01');
  assert.throws(()=>paginateHistory([x,x],1));
  assert.throws(()=>paginateHistory([{key:'x',time:'invalid'}],1));
});
test('collects all pages before merge', async () => {
  const rows = await collectHistoryPages(async p=>({rows:[row(`standard:${p}`,'01')],more:p<3}));
  assert.equal(rows.length,3);
});
test('rejects partial or repeated pages', async () => {
  await assert.rejects(collectHistoryPages(async ()=>({rows:[],more:true})));
  await assert.rejects(collectHistoryPages(async ()=>({rows:[row('a','01')],more:true})));
  await assert.rejects(collectHistoryPages(async p=>({rows:[row(`a:${p}`,'01')],more:true}),undefined,2));
});
test('aborted request cannot return data', async () => {
  const c=new AbortController();
  await assert.rejects(collectHistoryPages(async ()=>{c.abort();return {rows:[row('a','01')],more:false};},c.signal));
});
