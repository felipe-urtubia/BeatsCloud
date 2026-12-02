export type AcademicRefund = {request_id:number;report_id:number;order_id:string;title:string;amount_clp:number;amount_minor:number;currency:'USD';status:'PENDING'|'SIMULATED_CONFIRMED';requested_at:string;confirmed_at:string|null};
export type AcademicRefundPage = {owner_id:string;role:'artist'|'producer';provider:'PAYPAL';environment:'TEST';simulation:true;page:number;has_more:boolean;refunds:AcademicRefund[]};
export function validateAcademicRefunds(x:unknown,owner:string,role:'artist'|'producer',page:number):AcademicRefundPage;
export function getAcademicRefunds(owner:string,role:'artist'|'producer',page:number,options?:{signal?:AbortSignal;fetchImpl?:typeof fetch}):Promise<AcademicRefundPage>;
