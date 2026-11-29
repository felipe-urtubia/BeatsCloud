import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve, join, extname, sep } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(join(process.env.REPORTS_PLAYWRIGHT_DIR,'package.json'))('playwright-core');
const origin='http://127.0.0.1:4321';
const dist=resolve(fileURLToPath(new URL('../dist/',import.meta.url)));
const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2'};
const base={first_name:'Usuario',last_name:'Prueba',descripcion:'',foto_perfil:null,foto_fondo:null,spotify:null,youtube:null,instagram:null,liked_track_ids:[],subscription_ids:[],subscription_periods:{}};
const producer={...base,id:43,username:'productor_ui',nombre_artistico:'Productor UI',email:'producer@example.test',tipo_usu:2};
const artist={...base,id:42,username:'artista_ui',nombre_artistico:'Artista UI',email:'artist@example.test',tipo_usu:1,foto_perfil:'/media/avatar-ui-test.svg'};
let browser;
for(const channel of ['msedge','chrome']){try{browser=await chromium.launch({channel,headless:true});break;}catch{}}
if(!browser)throw new Error('Edge or Chrome required');
async function scenario(expired){
  const ctx=await browser.newContext({serviceWorkers:'block',locale:'es-CL',viewport:{width:1440,height:900}});
  const page=await ctx.newPage();page.setDefaultTimeout(15000);
  let active=producer, added=false, addCount=0, switchCount=0;
  const errors=[]; page.on('pageerror',e=>errors.push(e.message));
  const accounts=()=>[producer,...(added?[artist]:[])].map(u=>({id:u.id,username:u.username,is_current:u.id===active.id}));
  const envelope=()=>({active_user_id:active.id,accounts:accounts()});
  await ctx.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url()),p=url.pathname,m=req.method();
    if(url.origin!==origin)return route.abort();
    const json=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
    if(p.startsWith('/api/')){
      if(p==='/api/auth/accounts/add/'&&m==='POST'){
        addCount++;
        const d=req.postDataJSON();
        assert.equal(req.headers()['x-csrftoken'],'ui-test-csrf');
        assert.equal(d.username,artist.username);
        if(expired)return json({detail:'Autenticacion requerida.'},401);
        if(d.password!=='SyntheticTestOnly!')return json({detail:'Credenciales incorrectas.',code:'additional_credentials_invalid'},401);
        added=true; return json(envelope());
      }
      if(p==='/api/auth/accounts/switch/'&&m==='POST'){
        switchCount++;assert.ok(added);assert.equal(req.postDataJSON().user_id,artist.id);
        active=artist;return json(envelope());
      }
      if(m!=='GET')return json({detail:'Blocked mutation'},405);
      if(p==='/api/csrf/')return json({detail:'ui-test-csrf'});
      if(p==='/api/session/')return json(active);
      if(p==='/api/auth/accounts/')return json(envelope());
      if(p==='/api/usuarios/')return json([artist,producer]);
      if(p==='/api/catalogo/')return json({page_size:6,tracks:[],total_resultados:0,pagina_actual:1,total_paginas:1,tracks_comprados:[],generos:[]});
      if(p==='/api/carrito/')return json({items:[],subtotal:0,iva:0,total:0});
      if(p==='/api/subscription-reports/')return json({owner_id:String(active.id),reports:[]});
      if(['/api/suscripciones/','/api/mis-compras/','/api/mis-compras/confirmadas/','/api/mis-ventas/'].includes(p))return json([]);
      return json({detail:'Unknown test endpoint'},404);
    }
    if(p==='/media/avatar-ui-test.svg')return route.fulfill({status:200,contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><rect width="32" height="32" fill="#55aaff"/></svg>'});
    const file=resolve(dist,p==='/'?'index.html':'.'+p);
    if(!file.startsWith(dist+sep))return route.abort();
    try{return route.fulfill({status:200,contentType:mime[extname(file)]||'application/octet-stream',body:await readFile(file)});}catch{return route.fulfill({status:404,body:''});}
  });
  try{
    await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
    const trigger=page.getByRole('button',{name:'Menú de cuentas',exact:true});
    await trigger.waitFor();
    await page.waitForFunction(()=>{const img=document.querySelector('[aria-label="Menú de cuentas"] img'); const src=img?.getAttribute('src')||''; return img?.complete && img.naturalWidth>0 && (src.startsWith('data:image/svg+xml')||src.includes('default-profile-avatar'));});
    await trigger.click();
    const menu=page.getByRole('region',{name:'Cuentas de usuario',exact:true});
    await menu.getByRole('button',{name:/@productor_ui.*Activa/}).waitFor();
    await menu.getByRole('button',{name:'Agregar otra cuenta',exact:true}).click();
    const user=menu.getByLabel('Usuario de la otra cuenta');
    const password=menu.getByLabel('Contraseña',{exact:true});
    await user.fill(artist.username);await password.fill('WrongSyntheticPassword');
    await page.mouse.move(20,300);assert.ok(await menu.isVisible());
    await menu.getByRole('button',{name:'Agregar cuenta',exact:true}).click();
    if(expired){
      await page.getByRole('button',{name:'Acceder',exact:true}).first().waitFor();
      assert.equal(await trigger.count(),0);assert.equal(switchCount,0);
      console.log('PASS: expired session invalidates active identity');return;
    }
    await menu.getByRole('alert').filter({hasText:'Credenciales incorrectas.'}).waitFor();
    assert.equal(await password.inputValue(),'');
    assert.ok(await menu.getByRole('button',{name:/@productor_ui.*Activa/}).isVisible());
    assert.equal(await menu.getByRole('button',{name:/@artista_ui.*Cambiar/}).count(),0);
    assert.equal(switchCount,0);
    console.log('PASS: invalid additional password preserves active session and menu');
    await password.fill('SyntheticTestOnly!');
    await menu.getByRole('button',{name:'Agregar cuenta',exact:true}).click();
    await menu.getByRole('status').filter({hasText:/Cuenta agregada correctamente/}).waitFor();
    const change=menu.getByRole('button',{name:/@artista_ui.*Cambiar/});await change.waitFor();
    assert.ok(await menu.getByRole('button',{name:/@productor_ui.*Activa/}).isVisible());
    assert.equal(addCount,2);assert.equal(switchCount,0);
    await page.mouse.move(20,300);assert.ok(await menu.isVisible());
    console.log('PASS: successful add keeps current identity and shows new account immediately');
    await page.keyboard.press('Escape');await menu.waitFor({state:'hidden'});
    await trigger.click();await change.waitFor();
    await change.click();
    await page.waitForFunction(()=>document.querySelector('[aria-label="Menú de cuentas"]')?.textContent?.includes('Artista UI'));
    assert.equal(switchCount,1);
    await page.waitForFunction(()=>{const img=document.querySelector('[aria-label="Menú de cuentas"] img');return img?.complete && img.naturalWidth>0 && new URL(img.src).pathname==='/media/avatar-ui-test.svg';});
    await trigger.click();await menu.getByRole('button',{name:/@artista_ui.*Activa/}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('PASS: explicit Cambiar switches identity and refreshes account list');
  }finally{await ctx.close();}
}
try{await scenario(false);await scenario(true);}finally{await browser.close();}
console.log('ACCOUNT SWITCHER BROWSER: 4/4 PASS');
