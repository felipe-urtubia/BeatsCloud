export interface AcademicPurchase { buyer_username?:string; order_id:string;track_id:number;title:string;amount_clp:number;line_amount_clp?:number;amount_minor?:number;completed_at:string;download_available?:boolean;document?:{license_code:string;verification_hash:string;purchase_reference:string} }
export interface AcademicSubscription { buyer_username?:string;description?:string;order_id:string;subscription_id:number;title:string;amount_clp:number;amount_minor?:number;completed_at:string;expires_at:string;active:boolean;revoked?:boolean;duration_count?:number;duration_unit?:'meses'|'anios';benefits?:string[]}
export interface AcademicPage {purchases:AcademicPurchase[];subscriptions:AcademicSubscription[];has_more:boolean}
export function validateAcademicPage(x:unknown,owner:string,page:number,producer?:boolean):AcademicPage;
export function fetchAcademicPage(owner:string,page:number,producer:boolean,options?:{signal?:AbortSignal;fetchImpl?:typeof fetch}):Promise<AcademicPage|null>;


export function findAcademicReceipt(
  owner:string,
  trackId:number,
  reference?:string,
  options?:{signal?:AbortSignal;fetchImpl?:typeof fetch}
):Promise<AcademicPurchase>;
