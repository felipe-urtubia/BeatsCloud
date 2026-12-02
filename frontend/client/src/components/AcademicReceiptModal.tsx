import React, { useEffect, useState } from 'react';
import { FileText, X } from 'lucide-react';
import { LicenseCertificateModal } from './LicenseCertificateModal';
import { academicReceiptView } from '../api/academicReceiptView';
import { DjangoApi } from '../api/django.service';
import type { DTrack } from '../api/types';
import { useApp } from '../context/AppContext';
import { findAcademicReceipt } from '../paypalAcademicReceipts.mjs';
import type { AcademicPurchase } from '../paypalAcademicReceipts.mjs';

interface Props {
  owner: string;
  trackId: number;
  reference?: string;
  onClose: () => void;
}

export function AcademicReceiptModal({
  owner, trackId, reference, onClose,
}: Props) {
  const { currentUser, isSwitchingAccount } = useApp();
  const [metadata, setMetadata] = useState<DTrack | null>(null);
  const [receipt, setReceipt] = useState<AcademicPurchase | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;

    setReceipt(null);
    setMetadata(null);
    setLoading(true);
    setError('');

    void (async () => {
      const result = await findAcademicReceipt(
        owner, trackId, reference, { signal }
      );

      signal.throwIfAborted();
      // A verified document remains usable even if optional track metadata is unavailable.
      try {
        const track = await DjangoApi.track(trackId, signal);
        signal.throwIfAborted();
        setMetadata(track);
      } catch {
        signal.throwIfAborted();
      }
      setReceipt(result);
    })().catch(() => {
      if (!signal.aborted) {
        setError('No se pudo verificar el comprobante PayPal TEST.');
      }
    }).finally(() => {
      if (!signal.aborted) setLoading(false);
    });

    return () => controller.abort();
  }, [owner, trackId, reference]);

  if (isSwitchingAccount || currentUser?.id !== owner) return null;

  if (receipt?.document) {
    const view = academicReceiptView(receipt, {
      name: currentUser.artistName || currentUser.username,
      username: currentUser.username,
    }, metadata);
    return <LicenseCertificateModal
      isOpen={true} contract={null} academic={view} onClose={onClose}
    />;
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
      <section role="dialog" aria-modal="true" aria-label="Comprobante de compra TEST"
        className="w-full max-w-lg rounded-2xl bg-[#0c0e15] border border-[#232a3d] p-5 text-zinc-200">
        <header className="flex justify-between items-center gap-3 mb-4">
          <h3 className="font-bold flex gap-2 items-center"><FileText className="w-5 h-5 text-amber-400" />Comprobante de compra TEST</h3>
          <button type="button" aria-label="Cerrar comprobante" onClick={onClose}><X className="w-5 h-5" /></button>
        </header>
        {loading && <p role="status">Verificando comprobante...</p>}
        {error && <p role="alert" className="text-red-400">{error}</p>}
      </section>
    </div>
  );
}
