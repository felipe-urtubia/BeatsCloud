import {test} from 'node:test';
import assert from 'node:assert/strict';
import {collectObligations,paginateObligations} from '../src/artistMembershipObligations.mjs';
const r=(key,reportId)=>({key,reportId});
test('provider identities remain separate and pagination is deterministic',()=>{
 const rows=[r('standard:1',1),r('paypal:1',1),r('standard:2',2)];
 assert.deepEqual(paginateObligations(rows,1,2),{rows:[rows[2],rows[1]],more:true});
 assert.deepEqual(paginateObligations(rows,2,2),{rows:[rows[0]],more:false});
 assert.equal(rows[0].key,'standard:1');
});
test('collects every page',async()=>{
 const rows=await collectObligations(async p=>({rows:[r(`standard:${p}`,p)],more:p<3}));
 assert.equal(rows.length,3);
});
test('rejects duplicate identities across pages',async()=>{
 await assert.rejects(collectObligations(async p=>({rows:[r('paypal:1',1)],more:p===1})));
 assert.throws(()=>paginateObligations([r('standard:1',1),r('standard:1',1)],1));
});
test('rejects incomplete pages, invalid report IDs and page limit',async()=>{
 await assert.rejects(collectObligations(async()=>({rows:[],more:true})));
 await assert.rejects(collectObligations(async()=>({rows:[r('standard:1',0)],more:false})));
 await assert.rejects(collectObligations(async()=>({rows:[r('standard:1',1)],more:true}),undefined,1));
});
test('aborted request never publishes collected rows',async()=>{
 const controller=new AbortController();
 await assert.rejects(collectObligations(async()=>{controller.abort();return {rows:[r('standard:1',1)],more:false};},controller.signal));
});
test('failed source never returns partial records',async()=>{
 await assert.rejects(collectObligations(async p=>{if(p===2)throw Error('network');return {rows:[r('paypal:1',1)],more:true};}));
});
