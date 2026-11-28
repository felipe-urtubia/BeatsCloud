import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve, join, extname, sep } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
let input=''; for await(const chunk of process.stdin) input+=chunk;
const cfg=JSON.parse(input); const origin=cfg.origin;
assert.ok(/^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(origin));
const {chromium}=createRequire(join(process.env.REPORTS_PLAYWRIGHT_DIR,'package.json'))('playwright-core');
const dist=resolve(fileURLToPath(new URL('../dist/',import.meta.url)));
const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.woff2':'font/woff2'};
let browser; for(const channel of ['msedge','chrome']){try{browser=await chromium.launch({channel,headless:true,args:['--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1']});break;}catch{}}
if(!browser)throw Error('Edge or Chrome required');
const errors=[];const mutations=[];let gatewayPosts=0;
async function context(session){
  const ctx=await browser.newContext({serviceWorkers:'block',locale:'es-CL',viewport:{width:1440,height:1000}});
  await ctx.addCookies([{name:cfg.cookie,value:session,url:origin,httpOnly:true,secure:false}]);
  await ctx.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url()),p=url.pathname;
    if(url.origin!==origin)return route.abort();
    if(p==='/__ddpb62_fake_gateway__/'){
      assert.equal(req.method(),'POST');assert.equal(new URLSearchParams(req.postData()).get('token_ws'),cfg.token);gatewayPosts++;
      return route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><h1>Webpay simulado DDPB62</h1>'});
    }
    if(p.startsWith('/api/')){
      if(req.method()!=='GET'&&req.method()!=='HEAD')mutations.push({path:p,body:req.postDataJSON()});
      const response=await route.fetch({maxRedirects:0});return route.fulfill({response});
    }
    if(p===cfg.returnPath)return route.continue();
    const f=resolve(dist,p==='/'?'index.html':'.'+p);
    if(!f.startsWith(dist+sep))return route.abort();
    try{return route.fulfill({status:200,contentType:mime[extname(f)]||'application/octet-stream',body:await readFile(f)});}catch{return route.fulfill({status:404,body:''});}
  });
  const page=await ctx.newPage();page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));return {ctx,page};
}
async function memberships(page){await page.getByRole('button',{name:/MEMBRES.AS VIP/i}).click();}
async function openProducer(page){
  // Prefer the real app's public URL grammar, with directory fallback.
  const id=String(cfg.producerId);
  const paths=[`/?profile=productor:${id}`,`/?profile=producer:${id}`,`/?profile=productor-${id}`,`/?profile=producer-${id}`,`/?profile=${id}`,`/?profile=${cfg.producerUsername}`];
  for(const path of paths){
    await page.goto(origin+path,{waitUntil:'domcontentloaded'});
    try{
      await page.getByRole('button',{name:/MEMBRES.AS VIP/i}).waitFor({timeout:2200});
      await memberships(page);
      await page.getByRole('button',{name:'Contratar servicio',exact:true}).waitFor({timeout:2200});
      if(await page.getByText(cfg.title,{exact:true}).count())return;
    }catch{}
  }
  await page.goto(origin+'/?tab=productores',{waitUntil:'domcontentloaded'});
  await page.getByText(cfg.producerUsername,{exact:false}).first().click();
  await memberships(page);
  await page.getByRole('button',{name:'Contratar servicio',exact:true}).waitFor();
}
try{
  const {ctx,page}=await context(cfg.artistSession);
  try{
    await openProducer(page);
    await page.getByRole('button',{name:'Contratar servicio',exact:true}).click();
    const quote=page.getByRole('region',{name:'Confirmar contratación',exact:true});
    await quote.getByText('Mezcla integral',{exact:true}).waitFor();
    await quote.getByText('Duración: 1 mes',{exact:true}).waitFor();
    const pay=quote.getByRole('button',{name:'Confirmar y pagar con Webpay',exact:true});
    assert.equal(await pay.isEnabled(),false);assert.equal(mutations.filter(m=>m.path==='/api/pago/').length,0);
    await quote.getByRole('checkbox').check();assert.equal(await pay.isEnabled(),true);
    await pay.click();await page.getByRole('heading',{name:'Webpay simulado DDPB62'}).waitFor();
    const starts=mutations.filter(m=>m.path==='/api/pago/');assert.equal(starts.length,1);assert.equal(starts[0].body.subscription_id,cfg.planId);assert.ok(starts[0].body.quote_token);assert.equal(gatewayPosts,1);
    console.log('PASS: real quote, explicit confirmation, one payment initiation, simulated form POST');
    const returned=await page.request.get(origin+cfg.returnPath+'?spa=1&token_ws='+encodeURIComponent(cfg.token),{maxRedirects:0});
    assert.equal(returned.status(),302);assert.equal(new URL(returned.headers().location,origin).searchParams.get('pago'),'exito');
    await page.goto(origin+'/?tab=perfil',{waitUntil:'domcontentloaded'});await memberships(page);
    const history=page.getByRole('region',{name:'Historial de pagos de membresías',exact:true});
    await history.getByText(cfg.title,{exact:true}).waitFor();await history.getByText('Vigente',{exact:true}).waitFor();
    await history.getByRole('button',{name:'Ver comprobante',exact:true}).click();
    const receipt=history.getByRole('region',{name:'Comprobante de contratación'});await receipt.getByText('Comprobante interno; no es una factura tributaria.').waitFor();await receipt.getByText(cfg.title,{exact:true}).waitFor();
    console.log('PASS: real callback and artist receipt');
  }finally{await ctx.close();}
  const {ctx:producerCtx,page:producerPage}=await context(cfg.producerSession);
  try{
    await producerPage.goto(origin+'/?tab=perfil',{waitUntil:'domcontentloaded'});await memberships(producerPage);
    const received=producerPage.getByRole('region',{name:'Contrataciones recibidas'});
    await received.getByText('Artista: '+cfg.artistUsername,{exact:true}).waitFor();await received.getByText(cfg.title,{exact:true}).waitFor();
    console.log('PASS: real producer received contract');
  }finally{await producerCtx.close();}
  assert.deepEqual(errors,[]);assert.equal(mutations.filter(m=>m.path==='/api/pago/').length,1);
}finally{await browser.close();}
