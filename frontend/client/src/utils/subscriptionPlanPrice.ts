export const MAX_PLAN_PRICE = 250_000;

export function parseSubscriptionPlanPrice(raw: string): number | null {
  if (typeof raw !== 'string' || raw.length < 1 || raw.length > 8 || /[^0-9]/.test(raw)) return null;
  const price = Number(raw);
  return Number.isInteger(price) && price >= 1 && price <= MAX_PLAN_PRICE ? price : null;
}
