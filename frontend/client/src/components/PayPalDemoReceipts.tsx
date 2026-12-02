import {useEffect,useLayoutEffect,useRef,useState} from 'react';
import {useApp} from '../context/AppContext';
import {DjangoApi} from '../api/django.service';
import {RECEIPT_EVENT} from '../paypalDemoReceipts.mjs';
import {fetchAcademicPage} from '../paypalAcademicReceipts.mjs';
import type {AcademicPage,AcademicPurchase} from '../paypalAcademicReceipts.mjs';
const clp=(n:number)=>new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP'}).format(n);
const usd=(n:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(n/100);
const date=(s:string)=>new Date(s).toLocaleString('es-CL');
function Records({owner,producer=false}:{owner:string;producer?:boolean}){
  const {currentUser,tracks,playTrack}=useApp();
  const [page,setPage]=useState(1);const [data,setData]=useState<AcademicPage|null>(null);
  const [loading,setLoading]=useState(true);const [error,setError]=useState('');const [notice,setNotice]=useState('');
  const [disabled,setDisabled]=useState(false);const [busy,setBusy]=useState(false);
  const scope=useRef<AbortController|null>(null);const pending=useRef<AbortController|null>(null);const downloading=useRef(false);
  useLayoutEffect(()=>{const c=new AbortController();scope.current=c;return()=>{c.abort();pending.current?.abort();scope.current=null;};},[]);
  const refresh=()=>{
    if(!scope.current||scope.current.signal.aborted)return;
    pending.current?.abort();const c=new AbortController();pending.current=c;
    setLoading(true);setError('');setData(null);setDisabled(false);
    void fetchAcademicPage(owner,page,producer,{signal:c.signal}).then(value=>{if(!c.signal.aborted){setData(value);setDisabled(value===null);}}).catch(()=>{if(!c.signal.aborted)setError('No fue posible consultar los comprobantes TEST.');}).finally(()=>{if(!c.signal.aborted)setLoading(false);});
  };
  useEffect(()=>{refresh();window.addEventListener(RECEIPT_EVENT,refresh);return()=>{window.removeEventListener(RECEIPT_EVENT,refresh);pending.current?.abort();};},[owner,page,producer]);
  const download=async(r:AcademicPurchase)=>{
    const signal=scope.current?.signal;if(!signal||signal.aborted||downloading.current||!r.download_available)return;
    downloading.current=true;setBusy(true);setNotice('');
    try{await DjangoApi.downloadTrack(r.track_id,r.title,signal);signal.throwIfAborted();setNotice('Descarga de prueba iniciada.');}
    catch{if(!signal.aborted)setNotice('No fue posible descargar el archivo.');}
    finally{downloading.current=false;if(!signal.aborted)setBusy(false);}
  };
  if(disabled)return null;
  return <section aria-label="Operaciones PayPal Sandbox" className="mb-4 rounded-xl border border-emerald-400/30 bg-zinc-900 p-4 space-y-3 text-sm text-zinc-200">
    <h3 className="font-bold text-white">{producer?'Operaciones TEST de mi catálogo':'Mis comprobantes y descargas TEST'}</h3>
    <p>PayPal Sandbox: pagos ficticios, sin validez comercial. {producer?'Importes de prueba de tus pistas y planes actuales, no abonos ni liquidaciones.':''}</p>
    <button type="button" className="rounded-lg border border-zinc-600 px-3 py-2" disabled={loading||busy} onClick={refresh}>Actualizar</button>
    {loading&&<p role="status">Consultando comprobantes...</p>}{error&&<p role="alert">{error}</p>}
    {data&&<><h4 className="font-bold">{producer?'Ventas de prueba':'Beats adquiridos'}</h4>{data.purchases.length===0&&<p>No hay operaciones en esta página.</p>}
    {data.purchases.map(r=><article key={`${r.order_id}:${r.track_id}`} className="rounded-lg border border-zinc-700 p-3 space-y-2">
      <h5 className="font-bold">{r.title}</h5><p>{clp(r.line_amount_clp??r.amount_clp)} CLP (TEST)</p>
      <p>{date(r.completed_at)}</p><p className="break-all text-xs">Orden: {r.order_id}</p>
      {!producer&&r.document&&<details><summary>Comprobante académico verificable</summary><p className="break-all">Código: {r.document.license_code}</p><p className="break-all">Firma HMAC: {r.document.verification_hash}</p><p>No es una licencia comercial.</p></details>}
      {!producer&&currentUser?.id===owner&&currentUser.purchasedTrackIds.includes(`dj-${r.track_id}`)&&tracks.some(t=>t.id===`dj-${r.track_id}`)&&<button type="button" className="mr-2 rounded-lg border border-zinc-600 px-3 py-2" onClick={()=>{const track=tracks.find(t=>t.id===`dj-${r.track_id}`);if(track&&scope.current&&!scope.current.signal.aborted)playTrack(track);}}>Reproducir beat</button>}
      {!producer&&<button type="button" disabled={busy||!r.download_available} onClick={()=>void download(r)} className="rounded-lg bg-emerald-400 px-3 py-2 font-bold text-zinc-950 disabled:opacity-50">{r.download_available?'Descargar beat':'Archivo no disponible'}</button>}
    </article>)}
    <h4 className="font-bold">{producer?'Suscripciones recibidas TEST':'Mis suscripciones TEST'}</h4>{data.subscriptions.length===0&&<p>No hay suscripciones en esta página.</p>}
    {data.subscriptions.map(r=><article key={r.order_id} className="rounded-lg border border-zinc-700 p-3 space-y-2"><h5 className="font-bold">{r.title}</h5><p>{r.active?'Vigente':'Vencida'} · TEST</p><p>{clp(r.amount_clp)} CLP{r.amount_minor!==undefined?' · '+usd(r.amount_minor):''}{r.duration_count!==undefined?' · '+r.duration_count+' '+(r.duration_unit==='anios'?'años':'meses'):''}</p><p>{date(r.completed_at)} – {date(r.expires_at)}</p>{r.active&&r.benefits?.map((b,i)=><p key={i}>{b}</p>)}</article>)}
    <div className="flex gap-3 items-center"><button type="button" disabled={page===1||busy} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page}</span><button type="button" disabled={!data.has_more||page===1000||busy} onClick={()=>setPage(p=>p+1)}>Siguiente</button></div></>}
    {notice&&<p role="status">{notice}</p>}
  </section>;
}
export function PayPalDemoReceipts(){
  const {currentUser,configuredMode,isSwitchingAccount}=useApp();
  if(configuredMode!=='hybrid'||isSwitchingAccount||currentUser?.role!=='artista'||currentUser.hasProfile!==true)return null;
  return <Records key={currentUser.id} owner={currentUser.id}/>;
}
export function PayPalAcademicProducerReceipts({ownerId}:{ownerId:string}){
  const {currentUser,configuredMode,isSwitchingAccount}=useApp();
  if(configuredMode!=='hybrid'||isSwitchingAccount||currentUser?.role!=='productor'||currentUser.hasProfile!==true||currentUser.id!==ownerId)return null;
  return <Records key={ownerId} owner={ownerId} producer/>;
}
