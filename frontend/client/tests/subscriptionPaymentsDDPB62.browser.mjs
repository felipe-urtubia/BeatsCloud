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
async function scenario(name, active, wrongOwner, run) {
  const ctx=await browser.newContext({serviceWorkers:'block',locale:'es-CL',viewport:{width:1440,height:1000}});
  const page=await ctx.newPage(); page.setDefaultTimeout(15000);
  const errors=[]; const mutations=[]; const requests=[]; let recovered=false;
  page.on('pageerror', e=>errors.push(e.message));
  await ctx.route('**/*', async route=>{
    const req=route.request(); const url=new URL(req.url()); const p=url.pathname; const method=req.method();
    if(url.origin!==origin) return route.abort();
    const json=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
    if(p.startsWith('/api/')) {
      const owner=String(active.id); const header=req.headers()['x-subscription-owner'];
      const envelope={owner_id:wrongOwner?'999':owner,page:1,page_size:20,has_more:false};
      if(p.startsWith('/api/subscription-payments/') || p==='/api/subscription-contracts/received/') {
        requests.push({path:p,method,query:Object.fromEntries(url.searchParams),owner:header});
        if(header!==owner) return json({detail:'Wrong owner'},409);
        if(p.endsWith('/history/') && method==='GET') return json({...envelope,payments:[delivered,recovered?{...pending,state:'active',fulfilled_at:start,period,can_recover:false}:pending]});
        if(p.endsWith('/receipt/') && method==='GET' && url.searchParams.get('transaction_id')==='501') return json({owner_id:owner,receipt_type:'subscription_contract',tax_invoice:false,receipt:delivered});
        if(p.endsWith('/recover/') && method==='POST') {
          mutations.push({path:p,body:req.postDataJSON(),csrf:req.headers()['x-csrftoken']});
          if(req.postDataJSON().transaction_id!==502 || req.headers()['x-csrftoken']!=='ddpb62-test-csrf') return json({detail:'Invalid recovery'},400);
          recovered=true; return json({owner_id:owner,code:'fulfilled',transaction_id:502,subscription_id:71,fulfilled_at:start});
        }
        if(p.endsWith('/received/') && method==='GET') return json({...envelope,contracts:url.searchParams.get('status')==='expired'?[]:[{...delivered,buyer_id:'42',buyer_username:artist.username}]});
      }
      if(method!=='GET') { mutations.push({path:p,method}); return json({detail:'Blocked mutation'},405); }
      if(p==='/api/csrf/') return json({detail:'ddpb62-test-csrf'});
      if(p==='/api/session/') return json(active);
      if(p==='/api/usuarios/') return json([active.id===artist.id?active:artist,active.id===producer.id?active:producer]);
      if(p==='/api/auth/accounts/') return json({active_user_id:active.id,accounts:[{id:active.id,username:active.username,is_current:true}]});
      if(p==='/api/catalogo/') return json({page_size:6,tracks:[],total_resultados:0,pagina_actual:1,total_paginas:1,tracks_comprados:[],generos:[]});
      if(p==='/api/carrito/') return json({items:[],subtotal:0,iva:0,total:0});
      if(p==='/api/subscription-reports/') return json({owner_id:owner,reports:[]});
      if(p==='/api/suscripciones/' && active.id===43) return json([{id_sus:71,detalle:'Plan publicado DDPB62',precio:15000,descripcion:'Plan de prueba',beneficios:['Mezcla'],activo:true,duracion_cantidad:1,duracion_unidad:'meses',user:producer}]);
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
} finally { await browser.close(); }
console.log(`DDPB62 BROWSER: ${4-failures}/4 PASS`);
if(failures) process.exitCode=1;
