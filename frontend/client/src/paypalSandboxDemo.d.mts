export interface Journal {owner:string;kind:'CART'|'SUBSCRIPTION';amount_clp:number;order_id:string|null}
export interface Attempt {attempt_id:string;status:'STARTING'|'PENDING'|'REVIEW_REQUIRED'|'CAPTURED'|'CANCELLED';amount_minor:number;currency:'USD'}
export interface Order {order_id:string;kind:Journal['kind'];status:'OPEN'|'REVIEW_REQUIRED'|'CANCELLED'|'TEST_COMPLETED';amount_clp:number;fulfilled:false;test_completed:boolean;attempt:Attempt|null;environment:'TEST';currency:'CLP'}
export interface Quote {order:string;amount_clp:number;amount_minor:number;currency:'USD';environment:'TEST';rate:string;quote_token:string;expires_in:number;deadline:number}
export interface SubscriptionInput {subscription_id:number;quote_token:string;policy_acceptance_digest?:string}
export interface PreparedQuote {entry:Journal;quote:Quote}
export interface CheckoutAPI {reserve(entry:Journal,subscription?:SubscriptionInput):Promise<unknown>;status(id:string):Promise<unknown>;quote(id:string):Promise<unknown>;start(id:string,q:Quote):Promise<unknown>;cancel(id:string,attemptId?:string):Promise<unknown>;confirm(id:string):Promise<unknown>;recover(id:string):Promise<unknown>;complete(id:string):Promise<unknown>}
export const JOURNAL_EVENT:string;
export function validateJournal(x:unknown,owner:string):Journal;
export function readJournal(owner:string,storage?:Storage):Journal|null;
export function saveJournal(entry:Journal,storage?:Storage):Journal;
export function clearJournal(entry:Journal,storage?:Storage):void;
export function hasJournal(owner:string|null):boolean;
export function validateOrder(x:unknown,entry:Journal):Order;
export function validateQuote(x:unknown,entry:Journal,started:number):Quote;
export function approvalURL(value:unknown):string;
export function validateStart(x:unknown,quote:Quote):{attempt_id:string;approval_url:string;amount_minor:number;environment:'TEST';currency:'USD'};
export function makeCheckoutAPI(owner:string,options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):CheckoutAPI;
export function reserveAndQuote(api:CheckoutAPI,entry:Journal,subscription?:SubscriptionInput,storage?:Storage):Promise<PreparedQuote>;
export function refreshReservedQuote(api:CheckoutAPI,entry:Journal,storage?:Storage,signal?:AbortSignal):Promise<PreparedQuote>;
export function startQuoted(api:CheckoutAPI,entry:Journal,quote:Quote,storage?:Storage):Promise<ReturnType<typeof validateStart>>;
export function validateCapture(x:unknown,attempt:Attempt):unknown;
export function validateCompletion(x:unknown,entry:Journal,attempt:Attempt):unknown;
export function sandboxAvailable(owner:string,options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):Promise<boolean>;
