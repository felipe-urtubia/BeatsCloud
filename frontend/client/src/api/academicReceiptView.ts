import type { AcademicPurchase } from '../paypalAcademicReceipts.mjs';
import type { DTrack } from './types';

// Presentation only: no LicenseContract, no commercial rights, no generated signature.
export function academicReceiptView(row: AcademicPurchase, buyer: {name: string; username: string}, track: DTrack | null) {
  const d = row.document;
  if (!d || !Number.isSafeInteger(row.line_amount_clp) || !Number.isSafeInteger(row.amount_minor)) {
    throw new Error('Comprobante TEST incompleto.');
  }
  // Metadata is optional and does not establish payment or entitlement.
  const meta = track?.id_track === row.track_id && track.is_purchased === true ? track : null;
  return {
    licenseCode: d.license_code,
    verificationHash: d.verification_hash,
    buyOrder: d.purchase_reference,
    issueDate: row.completed_at,
    trackTitle: row.title,
    amountClp: row.line_amount_clp!,
    orderAmountClp: row.amount_clp,
    amountMinor: row.amount_minor!,
    producerName: meta?.usuario?.nombre_artistico || meta?.usuario?.username || 'No disponible',
    producerUsername: meta?.usuario?.username || 'No disponible',
    producerRut: 'No registrado',
    buyerName: buyer.name,
    buyerUsername: buyer.username,
    buyerRut: 'No registrado',
    trackGenre: meta?.genero?.descripcion || 'No informado',
    trackBpm: meta?.bpm ?? 'No informado',
    trackKey: meta?.scale_key || 'No informado',
  };
}
export type AcademicReceiptView = ReturnType<typeof academicReceiptView>;
