export interface PayPalLiveAvailability { cart: boolean; subscription: boolean }
export const PAYPAL_LIVE_AVAILABILITY_PATH: string;
export function parsePayPalLiveAvailability(value: unknown): PayPalLiveAvailability;
export function getPayPalLiveAvailability(options?: { fetchImpl?: typeof fetch; signal?: AbortSignal }): Promise<PayPalLiveAvailability>;
