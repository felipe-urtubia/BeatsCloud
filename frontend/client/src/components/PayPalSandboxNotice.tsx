import {useEffect,useState} from 'react';
import type {ReactNode} from 'react';
import {sandboxAvailable} from '../paypalSandboxDemo.mjs';
function Scoped({owner,children}:{owner:string;children?:ReactNode}) {
  const [ready,setReady]=useState(false);
  useEffect(()=>{const c=new AbortController();void sandboxAvailable(owner,{signal:c.signal}).then(v=>{if(!c.signal.aborted)setReady(v);});return()=>c.abort();},[owner]);
  return ready && children ? <>{children}</> : <p role="status" className="text-sm text-zinc-400">PayPal Sandbox (DEMO): no disponible.</p>;
}
export function PayPalAvailabilityNotice({ownerId,kind,children}:{ownerId:string|null;kind:'cart'|'subscription';children?:ReactNode}) {
  return ownerId ? <Scoped key={`${ownerId}:${kind}`} owner={ownerId}>{children}</Scoped> : null;
}
