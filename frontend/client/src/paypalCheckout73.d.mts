export interface Journal {owner:string;kind:'CART'|'SUBSCRIPTION';amount_clp:number;order_id:string|null}
export interface Attempt {attempt_id:string;status:'STARTING'|'PENDING'|'REVIEW_REQUIRED'|'CAPTURED'|'CANCELLED';amount_minor:number;currency:'USD'}
export interface Order {order_id:string;kind:Journal['kind'];status:'OPEN'|'REVIEW_REQUIRED'|'CANCELLED'|'FULFILLED';amount_clp:number;fulfilled:boolean;attempt:Attempt|null;environment:'LIVE';provider:'PAYPAL';currency:'CLP'}
export interface Quote {kind:Journal['kind'];amount_clp:number;amount_minor:number;currency:'USD';environment:'LIVE';rate:string;quote_token:string;expires_in:number;deadline:number}
export interface SubscriptionInput {subscription_id:number;quote_token:string;policy_acceptance_digest?:string}
export interface PreparedQuote {entry:Journal;quote:Quote}
export interface CheckoutAPI {reserve(entry:Journal,subscription?:SubscriptionInput):Promise<unknown>;status(id:string):Promise<unknown>;quote(id:string):Promise<unknown>;start(id:string,q:Quote):Promise<unknown>;cancel(id:string):Promise<unknown>;confirm(id:string):Promise<unknown>;recover(id:string):Promise<unknown>}
export const JOURNAL_EVENT:string;
export function validateJournal(x:unknown,owner:string):Journal;
export function readJournal(owner:string,storage?:Storage):Journal|null;
export function saveJournal(entry:Journal,storage?:Storage):Journal;
export function clearJournal(entry:Journal,storage?:Storage):void;
export function hasJournal(owner:string|null):boolean;
export function validateOrder(x:unknown,entry:Journal):Order;
export function validateQuote(x:unknown,entry:Journal,started:number):Quote;
export function approvalURL(value:unknown):string;
export function validateStart(x:unknown,quote:Quote):{attempt_id:string;approval_url:string;amount_minor:number;status:'PENDING';environment:'LIVE';currency:'USD';fulfilled:false};
export function makeCheckoutAPI(owner:string,options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):CheckoutAPI;
export function reserveAndQuote(api:CheckoutAPI,entry:Journal,subscription?:SubscriptionInput,storage?:Storage):Promise<PreparedQuote>;
export function startQuoted(api:CheckoutAPI,entry:Journal,quote:Quote,storage?:Storage):Promise<ReturnType<typeof validateStart>>;
