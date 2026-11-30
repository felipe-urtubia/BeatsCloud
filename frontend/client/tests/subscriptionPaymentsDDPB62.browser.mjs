import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve, join, extname, sep } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(join(process.env.REPORTS_PLAYWRIGHT_DIR, 'package.json'))('playwright-core');
const origin = 'http://127.0.0.1:4318';
const dist = resolve(fileURLToPath(new URL('../dist/', import.meta.url)));
const mime = {'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2'};
const start = new Date(Date.now()-86400000).toISOString();
const end = new Date(Date.now()+86400000*30).toISOString();
const snapshot = {detalle:'Plan original DDPB62',descripcion:'Condiciones originales de prueba',beneficios:['Mezcla de prueba'],precio:15000};
const period = {starts_at:start,expires_at:end,active:true,duration_count:1,duration_unit:'meses'};
const base = {first_name:'Usuario',last_name:'Prueba',descripcion:'',foto_perfil:null,foto_fondo:null,spotify:null,youtube:null,instagram:null,liked_track_ids:[],subscription_ids:[],subscription_periods:{}};
const artist = {...base,id:42,username:'ddpb62_artist',nombre_artistico:'Artista DDPB62',email:'artist@example.test',tipo_usu:1,foto_fondo:'/media/banner-ui-test.svg'};
const producer = {...base,id:43,username:'ddpb62_producer',nombre_artistico:'Productor DDPB62',email:'producer@example.test',tipo_usu:2};
const delivered = {transaction_id:501,subscription_id:71,reference:'DDPB62-501',amount_clp:15000,state:'active',created_at:start,fulfilled_at:start,snapshot,snapshot_available:true,can_recover:false,period};
const pending = {...delivered,transaction_id:502,reference:'DDPB62-502',state:'pending',fulfilled_at:null,can_recover:true,period:null};
let browser;
for (const channel of ['msedge','chrome']) { try { browser=await chromium.launch({channel,headless:true}); break; } catch {} }
if (!browser) throw new Error('Edge or Chrome required');
let failures=0;
async function scenario(name, active, wrongOwner, run, refundedMode = false, defenseMode = 'none', policyMode = 'disabled', obligationMode = 'empty', checkoutMode = 'none', fineMode = 'disabled') {
  let policyAccepted=false;
  let defenseReport = {id:901,subscription_title:'Reporte privado de prueba',reason:'MISSING_BENEFITS',reason_label:'Beneficios no entregados',description:'Reporte original de prueba',status:defenseMode==='closed'?'RESOLVED':'IN_REVIEW',status_label:defenseMode==='closed'?'Resuelto':'En revisión',resolution:'',created_at:start,can_submit_defense:defenseMode!=='closed',defense:null};
  const paymentRow = refundedMode ? {...delivered,state:'refunded',period:{...period,active:false},can_recover:false} : delivered;
  const ctx=await browser.newContext({serviceWorkers:'block',locale:'es-CL',viewport:{width:1440,height:1000}});
  const page=await ctx.newPage(); page.setDefaultTimeout(15000);
  const errors=[]; const mutations=[]; const requests=[]; let recovered=false;
  page.on('pageerror', e=>errors.push(e.message));
  await ctx.route('**/*', async route=>{
    const req=route.request(); const url=new URL(req.url()); const p=url.pathname; const method=req.method();
    if(url.origin!==origin) {
      const target = fineMode === 'live' ? 'https://webpay3g.transbank.cl/webpayserver/initTransaction' : 'https://webpay3gint.transbank.cl/webpayserver/initTransaction';
      if (['live','test'].includes(fineMode) && req.url()===target && method==='POST') {
        mutations.push({path:'mock-webpay',body:Object.fromEntries(new URLSearchParams(req.postData()||''))});
        return route.fulfill({status:200,contentType:'text/html',body:'<html><body>Proveedor simulado sin dinero real</body></html>'});
      }
      return route.abort();
    }
    const json=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
    if(p.startsWith('/api/')) {
      const owner=String(active.id); const header=req.headers()['x-subscription-owner'];
      const envelope={owner_id:wrongOwner?'999':owner,page:1,page_size:20,has_more:false};
      if (checkoutMode !== 'none' && p === '/api/subscription-payments/quote/' && method === 'GET') {
        if (header !== owner || url.searchParams.get('subscription_id') !== '71') return json({detail:'Wrong quote scope'},409);
        return json({owner_id:owner,version:1,buyer_id:42,subscription_id:71,producer_id:73,producer_user_id:43,title:'Plan publicado DDPB62',description:'Servicios simulados',benefits:['Mezcla'],amount_clp:15000,currency:'CLP',duration_count:1,duration_unit:'meses',quote_token:'test-quote-only',expires_in:600,penalty_policy:{version:'checkout-test-v1',text:'Condiciones de responsabilidad exclusivamente simuladas.',fine_amount_clp:1000,currency:'CLP',refund_percent:100,digest:checkoutMode==='invalid'?'invalid':'b'.repeat(64),acceptance_id:1,producer_id:73,accepted_at:start}});
      }
      if (checkoutMode !== 'none' && p === '/api/pago/' && method === 'POST') {
        mutations.push({path:p,body:req.postDataJSON(),csrf:req.headers()['x-csrftoken'],owner:header});
        return json({detail:'Inicio simulado bloqueado deliberadamente'},409);
      }
      if(p.startsWith('/api/subscription-payments/') || p==='/api/subscription-contracts/received/') {
        requests.push({path:p,method,query:Object.fromEntries(url.searchParams),owner:header});
        if(header!==owner) return json({detail:'Wrong owner'},409);
        if(p.endsWith('/history/') && method==='GET') return json({...envelope,payments:[paymentRow,recovered?{...pending,state:'active',fulfilled_at:start,period,can_recover:false}:pending]});
        if(p.endsWith('/receipt/') && method==='GET' && url.searchParams.get('transaction_id')==='501') return json({owner_id:owner,receipt_type:'subscription_contract',tax_invoice:false,receipt:paymentRow});
        if(p.endsWith('/recover/') && method==='POST') {
          mutations.push({path:p,body:req.postDataJSON(),csrf:req.headers()['x-csrftoken']});
          if(req.postDataJSON().transaction_id!==502 || req.headers()['x-csrftoken']!=='ddpb62-test-csrf') return json({detail:'Invalid recovery'},400);
          recovered=true; return json({owner_id:owner,code:'fulfilled',transaction_id:502,subscription_id:71,fulfilled_at:start});
        }
        if(p.endsWith('/received/') && method==='GET') return json({...envelope,contracts:(['all',paymentRow.state].includes(url.searchParams.get('status') || 'all'))?[{...paymentRow,buyer_id:'42',buyer_username:artist.username}]:[]});
      }
      if(p==='/api/subscription-economic-evidence/') {
        if(method!=='GET' || req.headers()['x-report-owner']!==owner || url.searchParams.get('resolution_id')!=='91') return json({detail:'Invalid evidence scope'},409);
        const kind=active.id===43?'fine':'refund';
        const amount=kind==='fine'?1000:15000;
        const environment=fineMode==='live'?'LIVE':'TEST';
        const confirmed=fineMode==='receipt';
        return json({owner_id:owner,resolution_id:91,kind,amount_clp:amount,currency:'CLP',environment,status:confirmed?'CONFIRMED':'PENDING',receipt:confirmed?{reference:'BC-'+kind.toUpperCase()+'-91',kind,resolution_id:91,amount_clp:amount,currency:'CLP',environment,confirmed_at:start,evidence_type:'INTERNAL_PROVIDER_CONFIRMATION',bank_settlement_verified:false}:null});
      }
      if(p.startsWith('/api/subscription-fine-payments/')) {
        if(active.id!==43 || req.headers()['x-report-owner']!==owner) return json({detail:'Wrong owner'},409);
        const environment=fineMode==='live'?'LIVE':'TEST';
        const enabled=['live','test','recover'].includes(fineMode);
        if(method==='GET' && p==='/api/subscription-fine-payments/' && url.searchParams.get('resolution_id')==='91') return json({owner_id:owner,resolution_id:91,amount_clp:1000,fine_status:fineMode==='recover'?'REVIEW_REQUIRED':'PENDING',environment,enabled,attempt_id:fineMode==='recover'?701:null,status:fineMode==='recover'?'REVIEW_REQUIRED':null});
        if(method!=='POST' || req.headers()['x-csrftoken']!=='ddpb62-test-csrf' || !enabled) return json({detail:'Blocked'},409);
        const body=req.postDataJSON(); mutations.push({path:p,body,csrf:req.headers()['x-csrftoken']});
        if(p==='/api/subscription-fine-payments/' && ['live','test'].includes(fineMode)) {
          assert.deepEqual(body,{resolution_id:91,accept:true,environment,amount_clp:1000});
          return json({owner_id:owner,attempt_id:701,status:'PENDING',environment,url:environment==='LIVE'?'https://webpay3g.transbank.cl/webpayserver/initTransaction':'https://webpay3gint.transbank.cl/webpayserver/initTransaction',token:'fake-fine-token'});
        }
        if(p==='/api/subscription-fine-payments/confirm/' && ['live','test'].includes(fineMode)) {
          assert.deepEqual(body,{ticket:'fake-ticket:abc'});
          return json({owner_id:owner,attempt_id:701,status:'AUTHORIZED',environment});
        }
        if(p==='/api/subscription-fine-payments/recover/' && fineMode==='recover') {
          assert.deepEqual(body,{attempt_id:701});
          return json({owner_id:owner,attempt_id:701,status:'REVIEW_REQUIRED',environment});
        }
        return json({detail:'Blocked'},409);
      }
      if(p==='/api/subscription-obligations/') {
        if(method!=='GET' || req.headers()['x-report-owner']!==owner) return json({detail:'Blocked'},409);
        const row={resolution_id:91,report_id:82,transaction_id:501,title:'Obligación de prueba',refund_amount_clp:15000,refund_status:'PENDING',refund_confirmed_at:null};
        const obligations=obligationMode==='empty'?[]:[active.id===43?{...row,fine_amount_clp:1000,fine_status:'PENDING',fine_confirmed_at:null}:row];
        return json({owner_id:obligationMode==='wrong'?'999':owner,role:active.id===43?'producer':'artist',page:Number(url.searchParams.get('page')),has_more:false,obligations});
      }
      if(p==='/api/subscription-penalty-policy/') {
        if(req.headers()['x-report-owner']!==owner || active.id!==43) return json({detail:'Wrong owner'},409);
        const policy={version:'test-v1',text:'Condiciones comerciales simuladas para pruebas.',fine_amount_clp:1000,currency:'CLP',refund_percent:100,digest:'a'.repeat(64)};
        const enabled=policyMode!=='disabled';
        const envelope={owner_id:policyMode==='wrong'?'999':owner,enabled,policy:enabled?policy:null,accepted:policyAccepted,version_conflict:policyMode==='conflict',accepted_at:policyAccepted?start:null};
        if(method==='GET') return json(envelope);
        if(method==='POST') {
          mutations.push({path:p,body:req.postDataJSON(),csrf:req.headers()['x-csrftoken']});
          assert.equal(req.headers()['x-csrftoken'],'ddpb62-test-csrf');
          assert.deepEqual(req.postDataJSON(),{version:'test-v1',digest:'a'.repeat(64),accept:true});
          if(policyMode==='stale') return json({detail:'Las condiciones cambiaron.'},409);
          if(!enabled || policyMode==='conflict' || policyMode==='wrong') return json({detail:'Blocked'},409);
          policyAccepted=true; return json({...envelope,accepted:true,accepted_at:start},201);
        }
        return json({detail:'Method denied'},405);
      }
      if(p==='/api/subscription-defenses/') {
        const expected=String(active.id);
        if(req.headers()['x-report-owner']!==expected || active.id!==43) return json({detail:'Wrong owner'},409);
        if(method==='GET') return json({owner_id:defenseMode==='wrong'?'999':expected,reports:defenseMode==='none'?[]:[defenseReport]});
        if(method==='POST') {
          mutations.push({path:p,body:req.postDataJSON(),csrf:req.headers()['x-csrftoken']});
          assert.equal(req.headers()['x-csrftoken'],'ddpb62-test-csrf');
          assert.deepEqual(req.postDataJSON(),{report_id:901,description:'El servicio fue entregado conforme al acuerdo.'});
          if(defenseMode==='failure') return json({detail:'No fue posible verificar el envío.'},409);
          defenseReport={...defenseReport,can_submit_defense:false,defense:{description:req.postDataJSON().description,created_at:start}};
          return json({owner_id:expected,report:defenseReport},201);
        }
        return json({detail:'Method denied'},405);
      }
      if(method!=='GET') { mutations.push({path:p,method}); return json({detail:'Blocked mutation'},405); }
      if(p==='/api/csrf/') return json({detail:'ddpb62-test-csrf'});
      if(p==='/api/session/') return json(active);
      if(p==='/api/usuarios/') return json([active.id===artist.id?active:artist,active.id===producer.id?active:producer]);
      if(p==='/api/auth/accounts/') return json({active_user_id:active.id,accounts:[{id:active.id,username:active.username,is_current:true}]});
      if(p==='/api/catalogo/') return json({page_size:6,tracks:[],total_resultados:0,pagina_actual:1,total_paginas:1,tracks_comprados:[],generos:[]});
      if(p==='/api/carrito/') return json({items:[],subtotal:0,iva:0,total:0});
      if(p==='/api/subscription-reports/') return json({owner_id:owner,reports:[]});
      if(p==='/api/suscripciones/' && (active.id===43 || checkoutMode!=='none')) return json([{id_sus:71,detalle:'Plan publicado DDPB62',precio:15000,descripcion:'Plan de prueba',beneficios:['Mezcla'],activo:true,duracion_cantidad:1,duracion_unidad:'meses',user:producer}]);
      if(['/api/suscripciones/','/api/mis-compras/','/api/mis-compras/confirmadas/','/api/mis-ventas/'].includes(p)) return json([]);
      return json({detail:'Unknown test endpoint'},404);
    }
    if(p==='/media/banner-ui-test.svg') return route.fulfill({status:200,contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="420"><rect width="1440" height="420" fill="#55aaff"/></svg>'});
    const file=resolve(dist,p==='/'?'index.html':'.'+p);
    if(!file.startsWith(dist+sep)) return route.abort();
    try { return route.fulfill({status:200,contentType:mime[extname(file)]||'application/octet-stream',body:await readFile(file)}); } catch { return route.fulfill({status:404,body:''}); }
  });
  try {
    await page.goto(origin+'/?tab=perfil',{waitUntil:'domcontentloaded'});
    await page.waitForFunction((custom)=>{
      const img=document.querySelector('[data-profile-banner="true"]');
      if(!img?.complete || img.naturalWidth===0) return false;
      const src=img.getAttribute('src')||'';
      return custom ? new URL(img.src).pathname==='/media/banner-ui-test.svg' : (src.startsWith('data:image/svg+xml')||src.includes('default-profile-banner'));
    }, active.foto_fondo==='/media/banner-ui-test.svg');
    await page.getByRole('button',{name:/MEMBRES.AS VIP/i}).click();
    const section=page.getByRole('region',{name:active.id===43?'Contrataciones recibidas':'Historial de pagos de membresías',exact:true});
    await section.waitFor();
    await run({page,section,requests,mutations});
    assert.deepEqual(errors,[]); console.log('PASS:',name);
  } catch(e) { failures++; console.error('FAIL:',name,e.message); } finally { await ctx.close(); }
}
try {
  await scenario('artist history and receipt',artist,false,async ({section,mutations})=>{
    await section.getByText('Referencia: DDPB62-501',{exact:true}).waitFor();
    await section.getByRole('button',{name:'Ver comprobante',exact:true}).click();
    const receipt=section.getByRole('region',{name:'Comprobante de contratación',exact:true});
    await receipt.getByText('Comprobante interno; no es una factura tributaria.').waitFor();
    await receipt.getByText(snapshot.detalle,{exact:true}).waitFor();
    await receipt.getByRole('button',{name:'Cerrar comprobante'}).click();
    assert.equal(await receipt.count(),0); assert.equal(mutations.length,0);
  });
  await scenario('recovery without new charge and broken banner fallback',{...artist,foto_fondo:'/media/missing-banner-ui-test.svg'},false,async ({section,mutations})=>{
    await section.getByRole('button',{name:'Recuperar pago',exact:true}).click();
    await section.getByText(/Pago recuperado/).waitFor();
    assert.equal(mutations.length,1); assert.equal(mutations[0].path,'/api/subscription-payments/recover/'); assert.deepEqual(mutations[0].body,{transaction_id:502});
  });
  await scenario('reject wrong account history',artist,true,async ({section,mutations})=>{
    await section.getByRole('alert').waitFor();
    assert.equal(await section.getByText(snapshot.detalle,{exact:true}).count(),0); assert.equal(mutations.length,0);
  });
  await scenario('producer layout, responsive filters and search',producer,false,async ({page,section,requests,mutations})=>{
    await section.getByText('Artista: '+artist.username,{exact:true}).waitFor();
    const form=page.locator('#subscription-plan-form');
    const plan=page.getByRole('heading',{name:'Plan publicado DDPB62',exact:true});
    await form.waitFor(); await plan.waitFor();
    assert.ok(await form.evaluate(el=>Boolean(el.compareDocumentPosition(document.querySelector('[aria-label="Contrataciones recibidas"]')) & Node.DOCUMENT_POSITION_FOLLOWING)));
    assert.ok(await plan.evaluate(el=>Boolean(el.compareDocumentPosition(document.querySelector('[aria-label="Contrataciones recibidas"]')) & Node.DOCUMENT_POSITION_FOLLOWING)));
    await page.setViewportSize({width:390,height:844});
    assert.ok(await section.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'Producer history overflows on mobile');
    await section.getByRole('combobox').selectOption('expired');
    await section.getByText('No hay operaciones para mostrar.').waitFor();
    await section.getByRole('combobox').selectOption('active');
    await section.getByText('Artista: '+artist.username,{exact:true}).waitFor();
    await section.getByRole('textbox',{name:'Buscar contrataciones'}).fill('Plan original');
    await section.getByRole('button',{name:'Buscar',exact:true}).click();
    await section.getByText('Artista: '+artist.username,{exact:true}).waitFor();
    assert.ok(requests.some(r=>r.query.status==='expired')); assert.ok(requests.some(r=>r.query.q==='Plan original')); assert.equal(mutations.length,0);
  });
  await scenario('artist refunded contract and receipt',artist,false,async ({section,mutations})=>{
    const card=section.locator('article').filter({hasText:'DDPB62-501'});
    await card.getByText('Reembolsada',{exact:true}).waitFor();
    await card.getByText(/Devolución confirmada/).waitFor();
    assert.equal(await card.getByRole('button',{name:'Recuperar pago'}).count(),0);
    await card.getByRole('button',{name:'Ver comprobante'}).click();
    const receipt=section.getByRole('region',{name:'Comprobante de contratación',exact:true});
    await receipt.getByText('Reembolsada',{exact:true}).waitFor();
    await receipt.getByText(snapshot.detalle,{exact:true}).waitFor();
    await receipt.getByText(/Devolución confirmada/).waitFor();
    assert.equal(mutations.length,0);
  },true);
  await scenario('producer refunded filter',producer,false,async ({section,requests,mutations})=>{
    await section.getByText('Reembolsada',{exact:true}).waitFor();
    await section.getByRole('combobox').selectOption('active');
    await section.getByText('No hay operaciones para mostrar.').waitFor();
    await section.getByRole('combobox').selectOption('expired');
    await section.getByText('No hay operaciones para mostrar.').waitFor();
    await section.getByRole('combobox').selectOption('refunded');
    await section.getByText('Reembolsada',{exact:true}).waitFor();
    await section.getByText(/Devolución confirmada/).waitFor();
    assert.ok(requests.some(r=>r.query.status==='refunded'));
    assert.equal(mutations.length,0);
  },true);
  await scenario('producer submits defense once',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Reportes y descargos recibidos'});
    await panel.getByRole('button',{name:'Presentar descargo'}).click();
    const send=panel.getByRole('button',{name:'Enviar descargo'});
    assert.equal(await send.isEnabled(),false);
    await panel.getByRole('textbox',{name:'Descripción del descargo'}).fill('El servicio fue entregado conforme al acuerdo.');
    assert.equal(await send.isEnabled(),false);
    await panel.getByRole('checkbox').check();
    const responsePromise=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/subscription-defenses/' && r.request().method()==='POST');
    await send.click();
    const response=await responsePromise;
    assert.equal(response.status(),201);
    assert.equal((await response.json()).owner_id,'43');
    await panel.getByText('Descargo registrado correctamente.',{exact:true}).waitFor();
    await panel.getByText('El servicio fue entregado conforme al acuerdo.',{exact:true}).waitFor();
    assert.equal(await panel.getByRole('button',{name:'Presentar descargo'}).count(),0);
    assert.equal(mutations.length,1);
    await panel.getByRole('button',{name:'Actualizar reportes recibidos'}).click();
    await panel.getByText('Descargo registrado',{exact:true}).waitFor();
    assert.equal(mutations.length,1);
  },false,'open');
  await scenario('producer terminal report cannot submit',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Reportes y descargos recibidos'});
    await panel.getByText('No es posible presentar un descargo en el estado actual.').waitFor();
    assert.equal(await panel.getByRole('button',{name:'Presentar descargo'}).count(),0);
    assert.equal(mutations.length,0);
  },false,'closed');
  await scenario('producer rejects foreign defense response',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Reportes y descargos recibidos'});
    await panel.getByRole('alert').waitFor();
    assert.equal(await panel.getByText('Reporte privado de prueba',{exact:true}).count(),0);
    assert.equal(mutations.length,0);
  },false,'wrong');
  await scenario('producer requires refresh after failed defense',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Reportes y descargos recibidos'});
    await panel.getByRole('button',{name:'Presentar descargo'}).click();
    await panel.getByRole('textbox',{name:'Descripción del descargo'}).fill('El servicio fue entregado conforme al acuerdo.');
    await panel.getByRole('checkbox').check();
    const send=panel.getByRole('button',{name:'Enviar descargo'});
    const responsePromise=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/subscription-defenses/' && r.request().method()==='POST');
    await send.click();
    const response=await responsePromise;
    assert.equal(response.status(),409);
    assert.equal((await response.json()).detail,'No fue posible verificar el envío.');
    await panel.getByRole('alert').waitFor();
    assert.equal(await send.isEnabled(),false); assert.equal(mutations.length,1);
    assert.deepEqual(mutations[0],{path:'/api/subscription-defenses/',body:{report_id:901,description:'El servicio fue entregado conforme al acuerdo.'},csrf:'ddpb62-test-csrf'});
    await panel.getByRole('button',{name:'Actualizar reportes recibidos'}).click();
    await panel.getByRole('button',{name:'Presentar descargo'}).waitFor();
    assert.equal(mutations.length,1);
  },false,'failure');
  await scenario('producer explicit policy acceptance',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Condiciones de responsabilidad'});
    const accept=panel.getByRole('button',{name:'Aceptar condiciones',exact:true});
    await accept.waitFor(); assert.equal(await accept.isEnabled(),false);
    await panel.getByText('Condiciones comerciales simuladas para pruebas.',{exact:true}).waitFor();
    await panel.getByRole('checkbox').check();
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/subscription-penalty-policy/' && r.request().method()==='POST');
    await accept.click(); assert.equal((await response).status(),201);
    await panel.getByText('Aceptación registrada correctamente.',{exact:true}).waitFor();
    assert.equal(await accept.count(),0); assert.equal(mutations.length,1);
    await panel.getByRole('button',{name:'Actualizar condiciones'}).click();
    await panel.getByText(/Condiciones aceptadas:/).waitFor(); assert.equal(mutations.length,1);
  },false,'none','enabled');
  await scenario('disabled policy cannot be accepted',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Condiciones de responsabilidad'});
    await panel.getByText('La política comercial no está habilitada.').waitFor();
    assert.equal(await panel.getByRole('button',{name:'Aceptar condiciones',exact:true}).count(),0); assert.equal(mutations.length,0);
  });
  await scenario('stale policy requires fresh review',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Condiciones de responsabilidad'});
    await panel.getByRole('checkbox').check();
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/subscription-penalty-policy/' && r.request().method()==='POST');
    await panel.getByRole('button',{name:'Aceptar condiciones',exact:true}).click(); assert.equal((await response).status(),409);
    await panel.getByRole('alert').waitFor(); assert.equal(await panel.getByRole('checkbox').count(),0);
    await panel.getByRole('button',{name:'Actualizar condiciones'}).click(); await panel.getByRole('checkbox').waitFor();
    assert.equal(await panel.getByRole('checkbox').isChecked(),false); assert.equal(mutations.length,1);
  },false,'none','stale');
  await scenario('foreign policy response rejected',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Condiciones de responsabilidad'});
    await panel.getByRole('alert').waitFor(); assert.equal(await panel.getByRole('checkbox').count(),0); assert.equal(mutations.length,0);
  },false,'none','wrong');
  await scenario('policy version conflict cannot be accepted',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Condiciones de responsabilidad'});
    await panel.getByText(/La versión tiene condiciones incompatibles/).waitFor(); assert.equal(await panel.getByRole('checkbox').count(),0); assert.equal(mutations.length,0);
  },false,'none','conflict');
  await scenario('disabled fine cannot initiate',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento econ\u00f3mico de reportes'});
    await panel.getByRole('button',{name:'Consultar pago de multa'}).click();
    await panel.getByText('Servicio de cobro no habilitado.',{exact:true}).waitFor();
    assert.equal(await panel.getByRole('button',{name:/Pagar multa/}).count(),0);
    assert.equal(mutations.length,0);
  },false,'none','disabled','pending','none','disabled');
  for (const mode of ['test','live']) {
    await scenario('fine '+mode+' voluntary checkout and return',producer,false,async ({page,mutations})=>{
      const panel=page.getByRole('region',{name:'Seguimiento econ\u00f3mico de reportes'});
      await panel.getByRole('button',{name:'Consultar pago de multa'}).click();
      const pay=panel.getByRole('button',{name:'Pagar multa ('+mode.toUpperCase()+')',exact:true});
      await pay.waitFor(); assert.equal(await pay.isEnabled(),false);
      await panel.getByRole('checkbox').check();
      await pay.click();
      await page.getByText('Proveedor simulado sin dinero real',{exact:true}).waitFor();
      assert.equal(mutations.length,2);
      assert.equal(mutations[0].path,'/api/subscription-fine-payments/');
      assert.deepEqual(mutations[1],{path:'mock-webpay',body:{token_ws:'fake-fine-token'}});
      await page.goto(origin+'/?fine_return=confirm&fine_ticket=fake-ticket%3Aabc',{waitUntil:'domcontentloaded'});
      const notice=page.getByRole('region',{name:'Retorno de penalizacion Webpay'});
      const confirm=notice.getByRole('button',{name:'Confirmar pago de multa'});
      await confirm.waitFor();
      assert.equal(new URL(page.url()).searchParams.has('fine_ticket'),false);
      assert.equal(mutations.length,2);
      await confirm.click();
      await notice.getByText(mode==='live'?/Pago LIVE autorizado por el servidor/:/Pago de prueba autorizado por el servidor/).waitFor();
      assert.equal(mutations.length,3);
      assert.equal(mutations[2].path,'/api/subscription-fine-payments/confirm/');
      assert.equal(await confirm.count(),0);
    },false,'none','disabled','pending','none',mode);
  }
  await scenario('uncertain fine recovery only',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento econ\u00f3mico de reportes'});
    await panel.getByRole('button',{name:'Consultar pago de multa'}).click();
    await panel.getByRole('button',{name:'Consultar estado del pago (sin repetir cobro)'}).click();
    await panel.getByText(/Pago sin confirmacion definitiva/).waitFor();
    assert.equal(mutations.length,1); assert.equal(mutations[0].path,'/api/subscription-fine-payments/recover/');
    assert.equal(await panel.getByRole('button',{name:/Pagar multa/}).count(),0);
  },false,'none','disabled','pending','none','recover');
  await scenario('artist private refund evidence',artist,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento econ\u00f3mico de reportes'});
    await panel.getByRole('button',{name:'Consultar comprobante de devolucion'}).click();
    await panel.getByText('Comprobante interno BC-REFUND-91',{exact:true}).waitFor();
    await panel.getByText('No es documento tributario ni acredita abono bancario.',{exact:true}).waitFor();
    assert.equal(mutations.length,0); assert.equal(await panel.getByRole('button',{name:/Pagar multa/}).count(),0);
  },false,'none','disabled','pending','none','receipt');
  await scenario('artist sees own refund only',artist,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento económico de reportes'});
    await panel.getByText(/Devolución pendiente:/).waitFor();
    assert.equal(await panel.getByText(/Multa pendiente de cobro/).count(),0);
    assert.equal(mutations.length,0);
  },false,'none','disabled','pending');
  await scenario('producer sees pending fine and refund',producer,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento económico de reportes'});
    await panel.getByText(/Multa pendiente de cobro:/).waitFor();
    await panel.getByText(/Devolución pendiente:/).waitFor();
    assert.equal(mutations.length,0);
  },false,'none','disabled','pending');
  await scenario('foreign financial response rejected',artist,false,async ({page,mutations})=>{
    const panel=page.getByRole('region',{name:'Seguimiento económico de reportes'});
    await panel.getByRole('alert').waitFor();
    assert.equal(await panel.getByText(/Obligación de prueba/).count(),0);
    assert.equal(mutations.length,0);
  },false,'none','disabled','wrong');
  await scenario('artist checkout displays policy and sends accepted digest',artist,false,async ({page,mutations})=>{
    await page.goto(origin+'/?profile='+producer.username,{waitUntil:'domcontentloaded'});
    await page.getByRole('button',{name:/MEMBRES.AS VIP/i}).click();
    await page.getByRole('button',{name:'Contratar servicio',exact:true}).click();
    const panel=page.getByRole('region',{name:'Confirmar contratación',exact:true});
    const terms=panel.getByRole('region',{name:'Condiciones de responsabilidad',exact:true});
    await terms.getByText('Condiciones de responsabilidad exclusivamente simuladas.',{exact:true}).waitFor();
    await terms.getByText(/checkout-test-v1/).waitFor();
    await terms.getByText(/100% del pago original/).waitFor();
    const pay=panel.getByRole('button',{name:'Confirmar y pagar con Webpay',exact:true});
    assert.equal(await pay.isDisabled(),true);
    assert.equal(mutations.length,0);
    await panel.getByRole('checkbox').check();
    assert.equal(await pay.isEnabled(),true);
    const response=page.waitForResponse(res=>new URL(res.url()).pathname==='/api/pago/' && res.request().method()==='POST');
    await pay.click();
    assert.equal((await response).status(),409);
    await panel.getByRole('alert').waitFor();
    assert.equal(mutations.length,1);
    assert.deepEqual(mutations[0].body,{subscription_id:71,quote_token:'test-quote-only',policy_acceptance_digest:'b'.repeat(64)});
    assert.equal(mutations[0].owner,'42');
    assert.equal(mutations[0].csrf,'ddpb62-test-csrf');
  },false,'none','disabled','empty','valid');
  await scenario('artist checkout rejects malformed policy',artist,false,async ({page,mutations})=>{
    await page.goto(origin+'/?profile='+producer.username,{waitUntil:'domcontentloaded'});
    await page.getByRole('button',{name:/MEMBRES.AS VIP/i}).click();
    await page.getByRole('button',{name:'Contratar servicio',exact:true}).click();
    const panel=page.getByRole('region',{name:'Confirmar contratación',exact:true});
    await panel.getByRole('alert').waitFor();
    assert.equal(await panel.getByRole('checkbox').count(),0);
    assert.equal(await panel.getByRole('button',{name:'Confirmar y pagar con Webpay',exact:true}).count(),0);
    assert.equal(mutations.length,0);
  },false,'none','disabled','empty','invalid');
} finally { await browser.close(); }
console.log(`DDPB62 BROWSER: ${25-failures}/25 PASS`);
if(failures) process.exitCode=1;
