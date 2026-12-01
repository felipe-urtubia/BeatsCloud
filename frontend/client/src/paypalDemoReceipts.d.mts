export const RECEIPT_EVENT: string;
export interface DemoReceipt { order_id:string; track_id:number; title:string; amount_clp:number; amount_minor:number; completed_at:string; }
export interface DemoSubscription { order_id:string; title:string; amount_clp:number; amount_minor:number; completed_at:string; expires_at:string; active:boolean; demo_content:string|null; }
export function validateSubscriptions(value:unknown,owner:string):DemoSubscription[];
export function validateReceipts(value:unknown, owner:string):DemoReceipt[];
export function makeDemoReceiptsAPI(owner:string, options?:{fetchImpl?:typeof fetch;signal?:AbortSignal}):{list():Promise<DemoReceipt[]>;listAll():Promise<{receipts:DemoReceipt[];subscriptions:DemoSubscription[]}>;download(row:DemoReceipt):Promise<Blob>};
