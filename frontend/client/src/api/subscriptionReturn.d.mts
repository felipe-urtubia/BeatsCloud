import type { SubscriptionReceiptResponse } from './subscriptionPayments';
import type { PaymentSyncResult } from './webpayReturn.mjs';
export type SubscriptionReturnInput = {kind:'invalid'} | {kind:'subscription';transactionId:number;reference:string};
export type VerifiedSubscriptionReturn = {ownerId:string;transactionId:number;reference:string;amount:number;date:string};
export function readSubscriptionReturn(href:string):SubscriptionReturnInput|null;
export function resolveSubscriptionReturn(input:SubscriptionReturnInput,synchronize:()=>Promise<PaymentSyncResult|undefined>,getReceipt:(ownerId:string,transactionId:number,signal?:AbortSignal)=>Promise<SubscriptionReceiptResponse>,signal?:AbortSignal):Promise<{receipt:VerifiedSubscriptionReturn|null;notice:string|null}>;
