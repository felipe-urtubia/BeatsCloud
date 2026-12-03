import type { Journal, Order, CheckoutAPI, validateStart } from './paypalSandboxDemo.mjs';
export interface PayPalReturnClaim {attempt_id:string;amount_minor:number}
export function rememberPayPalStart(entry:Journal,start:ReturnType<typeof validateStart>,storage?:Storage,signal?:AbortSignal):Promise<void>;
export function readPayPalReturn(href:string):{kind:'cancel'}|{kind:'return';token:string}|null;
export function claimPayPalReturn(entry:Journal,href:string,storage?:Storage,signal?:AbortSignal):Promise<PayPalReturnClaim|null>;
export function finishPayPalReturn(api:CheckoutAPI,entry:Journal,claim:PayPalReturnClaim,options?:{signal?:AbortSignal}):Promise<Order>;

export function claimPayPalCancellation(entry:Journal,href:string,storage?:Storage,signal?:AbortSignal):Promise<PayPalReturnClaim|null>;
export function cancelPayPalOrder(api:CheckoutAPI,entry:Journal,options?:{claim?:PayPalReturnClaim;signal?:AbortSignal}):Promise<Order>;
