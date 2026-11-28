import type { SubscriptionQuote } from './subscriptionPayments';

export function subscriptionPlanId(value: string): number {
  if (!/^sus-[1-9][0-9]*$/.test(value)) throw new Error('Plan no válido.');
  const id = Number(value.slice(4));
  if (!Number.isSafeInteger(id) || id > 2147483647) throw new Error('Plan no válido.');
  return id;
}

export function quoteDeadline(quote: SubscriptionQuote, requestStarted: number): number {
  return requestStarted + quote.expires_in * 1000;
}

export function quoteMatchesScope(quote: SubscriptionQuote, ownerId: string, producerId: string, planId: number): boolean {
  return quote.owner_id === ownerId && String(quote.buyer_id) === ownerId &&
    String(quote.producer_user_id) === producerId && quote.subscription_id === planId;
}

export function canConfirmQuote(deadline: number, now: number, accepted: boolean, busy: boolean): boolean {
  return accepted && !busy && Number.isFinite(deadline) && Number.isFinite(now) && now < deadline;
}
