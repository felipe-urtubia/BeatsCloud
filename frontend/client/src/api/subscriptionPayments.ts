export interface SubscriptionQuotePenaltyPolicy {
  version: string;
  text: string;
  fine_amount_clp: number;
  currency: 'CLP';
  refund_percent: 100;
  digest: string;
  acceptance_id: number;
  producer_id: number;
  accepted_at: string;
}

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
  penalty_policy?: SubscriptionQuotePenaltyPolicy;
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
  | 'refunded'
  | 'pending'
  | 'cancelled'
  | 'review';

export interface SubscriptionPayment {
  payment_environment?: 'TEST' | 'LIVE' | 'UNKNOWN';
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

  if (Object.prototype.hasOwnProperty.call(quote, 'penalty_policy')) {
    const policy = quote.penalty_policy;
    if (!policy || typeof policy !== 'object' ||
        typeof policy.version !== 'string' || !/^[A-Za-z0-9_.-]{1,80}$/.test(policy.version) ||
        typeof policy.text !== 'string' || policy.text.trim().length < 20 ||
        policy.text.length > 10000 || policy.text.includes('\0') ||
        !Number.isSafeInteger(policy.fine_amount_clp) || policy.fine_amount_clp < 1 ||
        policy.fine_amount_clp > 99999999 || policy.currency !== 'CLP' ||
        policy.refund_percent !== 100 || typeof policy.digest !== 'string' ||
        !/^[a-f0-9]{64}$/.test(policy.digest) ||
        !Number.isSafeInteger(policy.acceptance_id) || policy.acceptance_id < 1 ||
        policy.producer_id !== quote.producer_id || typeof policy.accepted_at !== 'string' ||
        !Number.isFinite(Date.parse(policy.accepted_at))) {
      throw new Error('Las condiciones de responsabilidad no son válidas.');
    }
  }
  return quote;
}
