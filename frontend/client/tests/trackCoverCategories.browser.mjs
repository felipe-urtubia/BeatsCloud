import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve, join, extname, sep } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(join(process.env.REPORTS_PLAYWRIGHT_DIR,'package.json'))('playwright-core');
const origin='http://127.0.0.1:4324';
const dist=resolve(fileURLToPath(new URL('../dist/',import.meta.url)));
const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2'};
const producer={id:43,username:'cover_producer',nombre_artistico:'Cover Producer',email:'',first_name:'',last_name:'',descripcion:'',foto_perfil:null,foto_fondo:null,spotify:null,youtube:null,instagram:null,liked_track_ids:[],subscription_ids:[],subscription_periods:{},tipo_usu:2};
const genre={id:1,descripcion:'Pop'};
const fixtures=[['instrumental',null],['loop',null],['acapella',null],['drumkit',null],['loop','/media/custom-cover.svg'],['acapella','/media/broken-cover.svg']].map(([resource_type,foto],i)=>({id_track:100+i,nombre_track:`Cover test ${i}`,precio:1000,track:null,preview:null,descripcion:'Test',foto,genero:genre,usuario:producer,resource_type,bpm:120,scale_key:'Am',duration:30,likes_count:0,has_stems:false,has_wav:true,has_midi:false}));
let browser;
for(const channel of ['msedge','chrome']){try{browser=await chromium.launch({channel,headless:true});break;}catch{}}
if(!browser)throw new Error('Edge or Chrome required');
const ctx=await browser.newContext({serviceWorkers:'block',locale:'es-CL',viewport:{width:1440,height:1000}});
const page=await ctx.newPage();page.setDefaultTimeout(15000);
const errors=[];page.on('pageerror',e=>errors.push(e.message));
await ctx.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),p=url.pathname;
  if(url.origin!==origin)return route.abort();
  const json=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(p.startsWith('/api/')){
    if(req.method()!=='GET')return json({detail:'Blocked mutation'},405);
    if(p==='/api/csrf/')return json({detail:'test-csrf'});
    if(p==='/api/session/')return json(producer);
    if(p==='/api/usuarios/')return json([producer]);
    if(p==='/api/auth/accounts/')return json({active_user_id:producer.id,accounts:[{id:producer.id,username:producer.username,is_current:true}]});
    if(p==='/api/catalogo/')return json({page_size:12,tracks:fixtures,total_resultados:fixtures.length,pagina_actual:1,total_paginas:1,tracks_comprados:[],generos:[genre]});
    if(p==='/api/carrito/')return json({items:[],subtotal:0,iva:0,total:0});
    if(p==='/api/subscription-reports/')return json({owner_id:String(producer.id),reports:[]});
    if(['/api/suscripciones/','/api/mis-compras/','/api/mis-compras/confirmadas/','/api/mis-ventas/'].includes(p))return json([]);
    return json({detail:'Unknown test endpoint'},404);
  }
  if(p==='/media/custom-cover.svg')return route.fulfill({status:200,contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="#55aaff"/></svg>'});
  if(p==='/media/broken-cover.svg')return route.fulfill({status:404,body:''});
  const file=resolve(dist,p==='/'?'index.html':'.'+p);
  if(!file.startsWith(dist+sep))return route.abort();
  try{return route.fulfill({status:200,contentType:mime[extname(file)]||'application/octet-stream',body:await readFile(file)});}catch{return route.fulfill({status:404,body:''});}
});
async function checkCover(title, kind, custom=false){
  await page.waitForFunction(({title,kind,custom})=>{
    const imgs=Array.from(document.querySelectorAll('img[data-track-cover]')).filter(img=>img.alt===title);
    return imgs.some(img=>{
      if(!img.complete||img.naturalWidth===0||img.dataset.trackCover!==kind)return false;
      const src=img.getAttribute('src')||'';
      if(custom)return new URL(img.src).pathname==='/media/custom-cover.svg';
      let decoded=src;
      if(src.startsWith('data:')){
        const comma=src.indexOf(',');
        if(comma<0)return false;
        const header=src.slice(0,comma);
        const payload=src.slice(comma+1);
        decoded=header.includes(';base64')
          ? atob(decodeURIComponent(payload))
          : decodeURIComponent(payload);
      }
      return decoded.includes('cover-'+kind)||decoded.includes('track-cover-'+(kind==='instrumental'?'placeholder':kind));
    });
  },{title,kind,custom});
}
try{
  await page.goto(origin+'/?tab=catalogo',{waitUntil:'domcontentloaded'});
  for(let i=0;i<4;i++)await checkCover(fixtures[i].nombre_track,fixtures[i].resource_type);
  console.log('PASS: four category-specific covers in catalog');
  await checkCover(fixtures[4].nombre_track,'loop',true);
  console.log('PASS: custom cover has priority');
  await checkCover(fixtures[5].nombre_track,'acapella');
  console.log('PASS: broken custom cover falls back to matching category');
  assert.deepEqual(errors,[]);
  console.log('TRACK COVER CATEGORIES BROWSER: 3/3 PASS');
}finally{await ctx.close();await browser.close();}
