// DDPB-90: fail-closed, same-origin commercial availability. No payment mutation.
export const PAYPAL_LIVE_AVAILABILITY_PATH = '/api/payments/paypal/live/availability/';
const closed = () => ({ cart: false, subscription: false });

export function parsePayPalLiveAvailability(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      value.provider !== 'PAYPAL' || value.environment !== 'LIVE' ||
      ['available', 'cart_available', 'subscription_available', 'fulfillment_available']
        .some(key => typeof value[key] !== 'boolean') ||
      value.available !== value.cart_available ||
      value.fulfillment_available !== value.cart_available ||
      (value.subscription_available && !value.cart_available)) return closed();
  return { cart: value.cart_available, subscription: value.subscription_available };
}

export async function getPayPalLiveAvailability({ fetchImpl = globalThis.fetch, signal } = {}) {
  try {
    if (signal?.aborted || typeof fetchImpl !== 'function') return closed();
    const response = await fetchImpl(PAYPAL_LIVE_AVAILABILITY_PATH, {
      method: 'GET', credentials: 'same-origin', cache: 'no-store',
      redirect: 'error', headers: { Accept: 'application/json' }, signal,
    });
    if (signal?.aborted || response?.ok !== true || response.status !== 200 || response.redirected) return closed();
    if (!/^application\/json(?:\s*;|$)/i.test(response.headers?.get('content-type') || '')) return closed();
    const value = await response.json();
    return signal?.aborted ? closed() : parsePayPalLiveAvailability(value);
  } catch {
    return closed();
  }
}
