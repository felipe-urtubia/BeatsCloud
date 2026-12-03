import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {receiptGenre,receiptDate} from '../src/api/receiptFormatting.ts';
import ts from 'typescript';
import {createRequire} from 'node:module';
import {runInNewContext} from 'node:vm';
const source=readFileSync(new URL('../src/api/membershipReceiptView.ts',import.meta.url),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const require=createRequire(import.meta.url);
const context={exports:{},require:id=>id==='./receiptFormatting'?{receiptDate}:require(id)};
runInNewContext(compiled,context);
const {membershipReceiptView,membershipReceiptText}=context.exports;
const row={order_id:'123',subscription_id:1,title:'Plan A',amount_clp:5000,amount_minor:500,completed_at:'2026-12-02T23:17:10Z',expires_at:'2027-01-02T23:17:10Z',active:true,duration_count:1,duration_unit:'meses',benefits:['Contenido']};
test('genre maps model choices, not foreign key; preserves textual genres',()=>{assert.equal(receiptGenre('1'),'Pop');assert.equal(receiptGenre(3),'Hip-Hop');assert.equal(receiptGenre('Trap'),'Trap');assert.equal(receiptGenre('99'),'No informado');assert.equal(receiptGenre(null),'No informado');});
test('date in Chile, invalid date not invented',()=>{assert.equal(receiptDate(row.completed_at),'02/12/2026 - 20:17:10 (Chile)');assert.equal(receiptDate('invalid'),'No disponible');});
test('academic receipt preserves exact amounts and origin without commercial signature',()=>{const v=membershipReceiptView({kind:'academic',row});assert.equal(v.reference,'PP-TEST-123');assert.equal(v.usd,'$5.00 USD');assert.match(membershipReceiptText(v),/Sin dinero real/);assert.doesNotMatch(membershipReceiptText(v),/HMAC|Licencia comercial verificada/);});
test('revoked academic record never presented as active or commercial refund',()=>{const v=membershipReceiptView({kind:'academic',row:{...row,active:false,revoked:true,benefits:[]}});assert.equal(v.state,'Revocada');assert.match(v.refund,/simulada/);assert.equal(v.benefits.length,0);});
test('standard receipt keeps original period and terms',()=>{const v=membershipReceiptView({kind:'standard',row:{subscription_id:2,reference:'WP-1',amount_clp:6000,state:'refunded',created_at:row.completed_at,period:{starts_at:row.completed_at,expires_at:row.expires_at,duration_count:1,duration_unit:'meses'},snapshot:{detalle:'Original',descripcion:'Original terms',beneficios:['Original']}}});assert.equal(v.provider,'Webpay (Transbank)');assert.equal(v.reference,'WP-1');assert.equal(v.state,'Reembolsada');assert.equal(v.usd,null);assert.match(membershipReceiptText(v),/Original terms/);});
test('both providers share modal and printing is isolated',()=>{const h=readFileSync(new URL('../src/components/SubscriptionHistoryDDPB62.tsx',import.meta.url),'utf8');assert.match(h,/source:\{kind:'standard'/);assert.match(h,/source:\{kind:'academic'/);assert.match(h,/receipt.owner===ownerId && !isSwitchingAccount/);assert.match(h,/<MembershipReceiptModal/);const b=readFileSync(new URL('../src/api/receiptFormatting.ts',import.meta.url),'utf8');assert.match(b,/body.textContent = text/);assert.match(b,/win.print\(\)/);});

test('Webpay receipt uses persisted TEST, LIVE or unknown origin without changing terms',()=>{
  const original={subscription_id:2,reference:'WP-1',amount_clp:6000,state:'active',created_at:row.completed_at,period:{starts_at:row.completed_at,expires_at:row.expires_at,duration_count:1,duration_unit:'meses'},snapshot:{detalle:'Original',descripcion:'Original terms',beneficios:['Original']}};
  for(const environment of ['TEST','LIVE','UNKNOWN',undefined]){
    const v=membershipReceiptView({kind:'standard',row:{...original,payment_environment:environment}});
    assert.equal(v.test,environment==='TEST');assert.equal(v.reference,'WP-1');assert.equal(v.usd,null);assert.equal(v.state,'Vigente');
    assert.match(membershipReceiptText(v),/Original terms/);
    if(environment==='TEST'){assert.match(v.provider,/Webpay Plus.*TEST/);assert.match(v.notice,/Sin dinero real/);}
    else {assert.doesNotMatch(v.provider,/TEST/);if(environment!=='LIVE')assert.match(v.notice,/no informado/);}
  }
});
