export interface SubscriptionQuote {
  owner_id: string;
  version: number;
  buyer_id: number;
  subscription_id: number;
  producer_id: number;
  producer_user_id: number;
  title: string;
  description: string;
  benefits: string[];
  amount_clp: number;
  currency: 'CLP';
  duration_count: number;
  duration_unit: 'meses' | 'anios';
  quote_token: string;
  expires_in: number;
}

export interface SubscriptionSnapshot {
  detalle: string;
  descripcion: string;
  beneficios: string[];
  precio: number;
}

export interface SubscriptionContractPeriod {
  starts_at: string;
  expires_at: string;
  active: boolean;
  duration_count: number;
  duration_unit: string;
}

export type SubscriptionPaymentState =
  | 'active'
  | 'expired'
  | 'pending'
  | 'cancelled'
  | 'review';

export interface SubscriptionPayment {
  transaction_id: number;
  subscription_id: number;
  reference: string;
  amount_clp: number | null;
  state: SubscriptionPaymentState;
  created_at: string;
  fulfilled_at: string | null;
  snapshot: SubscriptionSnapshot | null;
  snapshot_available: boolean;
  can_recover: boolean;
  period: SubscriptionContractPeriod | null;
}

export interface ReceivedSubscriptionContract
  extends SubscriptionPayment {
  buyer_id: string;
  buyer_username: string;
}

export interface SubscriptionPage {
  owner_id: string;
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface SubscriptionHistoryResponse
  extends SubscriptionPage {
  payments: SubscriptionPayment[];
}

export interface SubscriptionReceivedResponse
  extends SubscriptionPage {
  contracts: ReceivedSubscriptionContract[];
}

export interface SubscriptionReceiptResponse {
  owner_id: string;
  receipt_type: 'subscription_contract';
  tax_invoice: false;
  receipt: SubscriptionPayment;
}

export interface SubscriptionRecoveryResponse {
  owner_id: string;
  code: 'fulfilled';
  transaction_id: number;
  subscription_id: number;
  fulfilled_at: string;
}

export function assertSubscriptionOwner<
  T extends { owner_id: string }
>(data: T, ownerId: string): T {
  if (!data || data.owner_id !== ownerId) {
    throw new Error(
      'No se pudo verificar la identidad de la respuesta.'
    );
  }
  return data;
}

export function assertSubscriptionQuote(
  quote: SubscriptionQuote,
  ownerId: string,
  subscriptionId: number,
): SubscriptionQuote {
  assertSubscriptionOwner(quote, ownerId);

  if (
    String(quote.buyer_id) !== ownerId ||
    quote.subscription_id !== subscriptionId ||
    typeof quote.title !== 'string' ||
    !quote.title.trim() ||
    typeof quote.description !== 'string' ||
    !Array.isArray(quote.benefits) ||
    !quote.benefits.every(item => typeof item === 'string') ||
    !Number.isSafeInteger(quote.amount_clp) ||
    quote.amount_clp <= 0 ||
    quote.currency !== 'CLP' ||
    !Number.isSafeInteger(quote.duration_count) ||
    quote.duration_count <= 0 ||
    !['meses', 'anios'].includes(quote.duration_unit) ||
    typeof quote.quote_token !== 'string' ||
    !quote.quote_token ||
    !Number.isSafeInteger(quote.expires_in) ||
    quote.expires_in <= 0 ||
    quote.expires_in > 600
  ) {
    throw new Error('La cotizacion recibida no es valida.');
  }

  return quote;
}
