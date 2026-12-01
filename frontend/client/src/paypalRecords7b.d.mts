export type Kind = 'history'|'artist'|'producer';
export type Status = 'PENDING'|'PROCESSING'|'REVIEW_REQUIRED'|'CONFIRMED';
export interface SubscriptionRecord {owner_id:string; order_id:string; receipt_id:string; amount_clp:number; amount_minor:number; amount_usd:string; exchange_rate_clp_per_usd:string; captured_at:string; starts_at:string; expires_at:string; within_contract_period:boolean; refund_confirmed:boolean; refund_confirmed_at:string|null; contract_eligible:boolean; contract:{detalle:string;descripcion:string;beneficios:string[];precio:number;duracion_cantidad:number;duracion_unidad:string}}
export interface Receipt {reference:string; amount_clp:number; amount_minor:number; confirmed_at:string; rate_clp_per_usd?:string}
export interface Obligation {obligation_id:number; report_id:number; order_id:string;title:string; refund_amount_clp:number;refund_amount_minor:number;refund_status:Status;refund_confirmed_at:string|null;refund_receipt?:Receipt|null;fine_amount_clp?:number;fine_status?:Status;fine_confirmed_at?:string|null;fine_receipt?:Receipt|null}
export interface History {results:SubscriptionRecord[];has_next:boolean}
export interface Obligations {obligations:Obligation[];has_more:boolean}
export function validateSubscription(x:unknown,owner:string):SubscriptionRecord;
export function validateHistory(x:unknown,owner:string,page:number):History;
export function validateObligations(x:unknown,owner:string,producer:boolean,page:number):Obligations;
export function getRecords(owner:string,kind:Kind,page:number,options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):Promise<History|Obligations>;
