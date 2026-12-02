import React, { useEffect, useState } from 'react';
import { FileText, ShieldCheck, Download, X } from 'lucide-react';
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
  const [receipt, setReceipt] = useState<AcademicPurchase | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;

    setReceipt(null);
    setLoading(true);
    setError('');

    void (async () => {
      const result = await findAcademicReceipt(
        owner, trackId, reference, { signal }
      );

      signal.throwIfAborted();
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

  const clp = (value: number) =>
    new Intl.NumberFormat('es-CL', {
      style: 'currency', currency: 'CLP'
    }).format(value);

  const usd = (value: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency', currency: 'USD'
    }).format(value / 100);

  const download = () => {
    if (!receipt?.document) return;

    const doc = receipt.document;
    const content = [
      'COMPROBANTE DE COMPRA TEST - BEATSCLOUD',
      'Proveedor: PayPal Sandbox',
      'Ambiente: TEST',
      'Estado: Confirmado TEST',
      `Pista: ${receipt.title}`,
      `Orden: ${doc.purchase_reference}`,
      `Fecha: ${receipt.completed_at}`,
      `Importe pista: ${clp(receipt.line_amount_clp ?? 0)} CLP`,
      `Total orden: ${clp(receipt.amount_clp)} CLP`,
      `Total orden USD: ${usd(receipt.amount_minor ?? 0)}`,
      `Codigo TEST: ${doc.license_code}`,
      `HMAC-SHA256: ${doc.verification_hash}`,
      '',
      'Dinero ficticio. Sin validez comercial.',
      'Este documento no otorga una licencia comercial.',
    ].join('\n');

    const url = URL.createObjectURL(
      new Blob([content], { type: 'text/plain;charset=utf-8' })
    );

    const link = document.createElement('a');
    link.href = url;
    link.download = `BeatsCloud_${doc.license_code}.txt`;
    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
      <section
        role="dialog"
        aria-modal="true"
        aria-label="Comprobante de compra TEST"
        className="w-full max-w-3xl max-h-[90vh] overflow-y-auto bg-[#0c0e15] border border-[#232a3d] rounded-3xl shadow-2xl text-zinc-200"
      >
        <header className="sticky top-0 bg-[#0e111a] border-b border-[#232a3d] p-5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <FileText className="w-5 h-5 text-amber-400" />
            <h3 className="font-bold">Comprobante de compra TEST</h3>
          </div>
          <button type="button" aria-label="Cerrar comprobante"
            onClick={onClose}>
            <X className="w-5 h-5" />
          </button>
        </header>

        <div className="p-6 space-y-5">
          {loading && <p role="status">Verificando comprobante...</p>}
          {error && <p role="alert" className="text-red-400">{error}</p>}

          {receipt?.document && (
            <>
              <div className="rounded-2xl bg-[#101a18] border border-emerald-500/30 p-5">
                <div className="flex items-center gap-2 text-emerald-400 font-bold">
                  <ShieldCheck className="w-6 h-6" />
                  Pago confirmado TEST
                </div>
                <p className="text-sm text-zinc-400 mt-2">
                  PayPal Sandbox - Sin dinero real ni validez comercial.
                </p>
                <h2 className="text-xl font-bold mt-4">{receipt.title}</h2>
              </div>

              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-zinc-400">Proveedor</dt>
                  <dd>PayPal Sandbox</dd>
                </div>
                <div>
                  <dt className="text-zinc-400">Importe de la pista</dt>
                  <dd className="font-bold text-amber-400">
                    {clp(receipt.line_amount_clp ?? 0)} CLP
                  </dd>
                </div>
                <div>
                  <dt className="text-zinc-400">Total orden CLP</dt>
                  <dd>{clp(receipt.amount_clp)} CLP</dd>
                </div>
                <div>
                  <dt className="text-zinc-400">Total orden USD</dt>
                  <dd>{usd(receipt.amount_minor ?? 0)}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-zinc-400">Referencia</dt>
                  <dd className="break-all">{receipt.document.purchase_reference}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-zinc-400">Fecha de registro</dt>
                  <dd>{new Date(receipt.completed_at).toLocaleString('es-CL')}</dd>
                </div>
              </dl>

              <div className="rounded-2xl bg-[#10131e] border border-[#232a3d] p-5 space-y-3">
                <p className="text-xs text-zinc-400">Codigo de registro TEST</p>
                <p className="font-mono font-bold text-amber-400 break-all">
                  {receipt.document.license_code}
                </p>
                <p className="text-xs text-zinc-400">Firma HMAC-SHA256</p>
                <p className="font-mono text-xs break-all">
                  {receipt.document.verification_hash}
                </p>
              </div>

              <button
                type="button"
                onClick={download}
                className="w-full flex items-center justify-center gap-2 bg-amber-400 hover:bg-amber-300 text-zinc-950 font-bold p-3 rounded-xl"
              >
                <Download className="w-4 h-4" />
                Descargar comprobante
              </button>

              <p className="text-xs text-zinc-400">
                Documento academico de prueba. No otorga una licencia comercial.
              </p>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
