export interface Terms {reservation_id:number;amount_clp:number;amount_minor:number;currency:'USD';rate_clp_per_usd:string}
export interface Intent extends Terms {intent_id:number}
export interface Quote extends Terms {accepted:false;quote_token:string;expires_in_seconds:number;deadline:number}
export interface FineState {owner_id:string;obligation_id:number;amount_clp:number;enabled:boolean;reservation_id:number|null;intent:Intent|null;order:{order_id:number;status:'STARTING'|'PENDING'|'REVIEW_REQUIRED';capture_status:'PROCESSING'|'REVIEW_REQUIRED'|'CONFIRMED'|null}|null}
export function terms(x:unknown,amount:number):Terms;
export function state(x:unknown,owner:string,id:number,amount:number):FineState;
export function quote(x:unknown,amount:number,started:number):Quote;
export function accepted(x:unknown,q:Quote):Intent;
export function actions(s:FineState|null):{quote:boolean;start:boolean;confirm:boolean;recover:boolean};
export function startResult(x:unknown,existing:number|null):{order_id:number;status:string;approval_url:string|null};
export function complete(x:unknown,id:number):{order_id:number;status:string;confirmed:boolean};
export function fineAPI(owner:string,options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):{state(id:number):Promise<unknown>;quote(id:number,amount:number):Promise<unknown>;accept(id:number,t:string):Promise<unknown>;start(id:number):Promise<unknown>;confirm(id:number):Promise<unknown>;recover(id:number):Promise<unknown>};
