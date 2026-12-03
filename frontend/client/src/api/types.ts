/**
 * DTOs espejo 1:1 del backend Django de Felipe (github.com/felipe-urtubia/BeatsCloud).
 * Nomenclatura snake_case idéntica a los serializers que expondrá la Fase B (DRF),
 * para que el día del swap el único cambio sea la URL base.
 * Fuente: app/models.py @ commit analizado 01-10-2026.
 */

export type DjangoUserId = number;

/** app.models.Usuario.tipo_usu */
export type TipoUsu = 1 | 2;

/** django.contrib.auth.User + perfil Usuario (payload combinado) */
export interface DUser {
  id: DjangoUserId;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  // Perfil Usuario (OneToOne)
  tipo_usu: TipoUsu | null;
  nombre_artistico: string;
  descripcion: string | null;
  foto_perfil: string | null;   // MEDIA_URL relativa o absoluta
  foto_fondo: string | null;
  spotify: string | null;
  youtube: string | null;
  instagram: string | null;
  /** Solo en login/sesión del propio usuario (nunca en payloads públicos, donde email viene vacío). */
  liked_track_ids?: number[];
  /** Solo en sesión propia; no se exponen las relaciones privadas en el directorio público. */
  subscription_ids?: number[];
  subscription_periods?: Record<string, DSubscriptionPeriod>;
}

/** app.models.Genero_Musical — 9 choices declarados */
export interface DGenero {
  id: number;
  descripcion: string; // 'Pop' | 'Rock' | 'Hip-Hop' | 'Electronica' | 'Reggaeton' | 'R&B' | 'Jazz' | 'Metal' | 'Soul'
}

/** app.models.Track */
export interface DTrack {
  id_track: number;
  nombre_track: string;
  precio: number; // CLP entero
  track: string | null;      // path media original -> servir por /track/<id>/reproducir/
  preview: string | null;    // mp3 30s FFmpeg -> /track/<id>/preview/ (abierto a anónimos)
  descripcion: string | null;
  foto: string | null;
  genero: DGenero;
  usuario: DUser;            // productor dueño
  likes_count?: number;      // tracks_gustados.count()
  is_purchased?: boolean;    // el usuario autenticado ya lo compró
  is_retired?: boolean;
  is_owner?: boolean;        // el usuario autenticado es el productor
  // Metadatos propuestos (migración 0016_track_metadata, ver docs/INTEGRACION_BACKEND.md §3-C)
  resource_type?: 'instrumental' | 'acapella' | 'loop' | 'drumkit';
  subgenre?: string;
  bpm?: number;
  scale_key?: string;
  mood?: string;
  has_stems?: boolean;
  has_wav?: boolean;
  has_midi?: boolean;
  allow_free_download?: boolean;
  has_watermark?: boolean;
  duration?: number;
}

/** Respuesta de GET /api/catalogo/ (espejo del contexto de catalogo()) */
export interface DCatalogoPage {
  page_size: number;
  tracks: DTrack[];
  total_resultados: number;
  pagina_actual: number;
  total_paginas: number;
  tracks_comprados: number[]; // ids que el usuario autenticado ya adquirió
  academic_track_ids?: number[]; // derechos TEST verificados por Django
  generos: DGenero[];
}

/** app.models.Venta (fila del carrito persistente, completada=False) */
export interface DVenta {
  id: number;
  detalle: string;
  fecha: string;
  precio: number;
  iva: number;               // round(precio * 0.19) — regla confirmada en views.py
  precio_total: number;
  track: number;             // id_track
}

/** app.models.Comentario */
export interface DComentario {
  id: number;
  usuario: { id: number; username: string; first_name: string; last_name: string; foto_perfil?: string | null };
  contenido: string;
  fecha_creacion: string;    // ISO
}

/** app.models.HistorialCompra */
export interface DHistorialCompra {
  id: number;
  track: DTrack;
  fecha_compra: string;
}

/** Compra de pista derivada de una orden Webpay autorizada y entregada. */
export interface DCompraConfirmada {
  id: string;
  transaction_id: number;
  buy_order: string;
  order_amount: number;
  line_amount: number;
  fecha_compra: string;
  status: 'AUTHORIZED';
  download_available: boolean;
  track: DTrack;
}

/** app.models.HistorialVenta */
export interface DHistorialVenta {
  id: number;
  comprador: { id: number; username: string } | null;
  precio: number;
  track: DTrack;
  fecha_venta: string;
}

/** app.models.WebpayTransaction */
export type WebpayStatus = 'PENDING' | 'AUTHORIZED' | 'CANCELLED';
export interface DWebpayTransaction {
  id: number;
  buy_order: string;
  session_id: string;
  amount: number;
  status: WebpayStatus;
  timestamp: string;
  suscripcion: number | null;
}

/** POST /api/pago/ -> resultado de tx.create() del SDK Transbank */
export interface DPagoInit {
  url_webpay: string;   // redirigir el navegador aquí
  token_ws: string;
  buy_order: string;
  amount: number;
  transaction_id: number;
}

/** app.models.Suscripcion */
export interface DSubscriptionPeriod {
  starts_at: string;
  expires_at: string;
  active: boolean;
  revoked?: boolean;
  duration_count: number;
  duration_unit: 'dias' | 'meses' | 'anios';
  contract?: {
    detalle: string;
    descripcion: string;
    beneficios: string[];
    precio: number;
  } | null;
  amount_clp?: string;
  environment?: 'TEST' | 'LIVE';
  provider?: 'PAYPAL' | 'WEBPAY';
}

export interface DSubscriptionPlanInput {
  detalle: string;
  precio: number;
  descripcion?: string;
  beneficios?: string[];
  activo?: boolean;
  duracion_cantidad?: number;
  duracion_unidad?: 'meses' | 'anios';
}

export type DSubscriptionPlanDetails = Omit<
  DSubscriptionPlanInput, 'detalle' | 'precio'
>;

export interface DSuscripcion extends DSubscriptionPlanInput {
  id_sus: number;
  user: DUser;
}

export interface DLicense {
  payment_environment?: 'TEST' | 'LIVE' | 'UNKNOWN';
  record_type: 'paid_license' | 'legacy_free_receipt';
  verified: boolean;
  license_code: string;
  verification_hash: string;
  issue_date: string;
  purchase_reference: string;
  amount_clp: number;
  track: DTrack;
  buyer: {
    id: number;
    username: string;
    nombre_artistico: string;
  };
}


/** Reportes privados de incumplimiento de suscripciones. */

export type DSubscriptionReportReason =
  | 'MISSING_BENEFITS'
  | 'NO_RESPONSE'
  | 'TERMS_NOT_MET'
  | 'OTHER';

export type DSubscriptionReportStatus =
  | 'OPEN'
  | 'IN_REVIEW'
  | 'RESOLVED'
  | 'DISMISSED';

export interface DSubscriptionReport {
  id: number;
  subscription_id: number;
  subscription_title: string;
  producer_name: string;
  reason: DSubscriptionReportReason;
  reason_label: string;
  description: string;
  status: DSubscriptionReportStatus;
  status_label: string;
  resolution: string;
  created_at: string;
  updated_at: string;
  contract_started_at: string | null;
  reviewed_at: string | null;
}

export interface DSubscriptionReportInput {
  subscription_id: number;
  reason: DSubscriptionReportReason;
  description: string;
}

export interface DSubscriptionReportsResponse {
  owner_id: string;
  reports: DSubscriptionReport[];
}

export interface DSubscriptionReportCreated {
  detail: string;
  owner_id: string;
  report: DSubscriptionReport;
}
