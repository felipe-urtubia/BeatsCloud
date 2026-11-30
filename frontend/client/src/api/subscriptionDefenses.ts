export interface ProducerDefenseReport {
  id: number;
  subscription_title: string;
  reason: string;
  reason_label: string;
  description: string;
  status: 'OPEN' | 'IN_REVIEW' | 'RESOLVED' | 'DISMISSED';
  status_label: string;
  resolution: string;
  created_at: string;
  can_submit_defense: boolean;
  defense: { description: string; created_at: string } | null;
}
export interface ProducerDefenseList { owner_id: string; reports: ProducerDefenseReport[] }
export interface ProducerDefenseCreated { owner_id: string; report: ProducerDefenseReport }
export function validateDefenseReport(value: ProducerDefenseReport): ProducerDefenseReport {
  if (!value || !Number.isSafeInteger(value.id) || value.id <= 0 ||
      !['OPEN', 'IN_REVIEW', 'RESOLVED', 'DISMISSED'].includes(value.status) ||
      ![value.subscription_title, value.reason, value.reason_label, value.description, value.status_label, value.resolution, value.created_at].every(v => typeof v === 'string') ||
      typeof value.can_submit_defense !== 'boolean' ||
      (value.defense !== null && (!value.defense || typeof value.defense.description !== 'string' || typeof value.defense.created_at !== 'string')) ||
      (value.can_submit_defense && (value.status !== 'IN_REVIEW' || value.defense !== null))) {
    throw new Error('Reporte de incumplimiento inválido.');
  }
  return value;
}
