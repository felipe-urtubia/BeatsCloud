import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { PenaltyPolicyResponse } from '../api/subscriptionPenaltyPolicy';

const clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });
export function ProducerPenaltyPolicy({ ownerId }: { ownerId: string }) {
  const [data, setData] = useState<PenaltyPolicyResponse | null>(null);
  const [revision, setRevision] = useState(0);
  const [checked, setChecked] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const scope = useRef<AbortController | null>(null);
  const flight = useRef(false);
  useLayoutEffect(() => {
    const controller = new AbortController(); scope.current = controller;
    flight.current = false; setData(null); setChecked(false); setBusy(false); setLoading(true); setError(''); setNotice('');
    void DjangoApi.producerPenaltyPolicy(ownerId, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(cause => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar las condiciones.');
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [ownerId, revision]);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const signal = scope.current?.signal;
    if (!signal || signal.aborted || flight.current || !checked || !data?.policy || !data.enabled || data.accepted || data.version_conflict) return;
    const policy = data.policy;
    flight.current = true; setBusy(true); setError(''); setNotice('');
    try {
      const result = await DjangoApi.acceptProducerPenaltyPolicy(ownerId, policy.version, policy.digest, signal);
      signal.throwIfAborted(); setData(result); setChecked(false); setNotice('Aceptación registrada correctamente.');
    } catch (cause) {
      if (!signal.aborted) { setData(null); setChecked(false); setError((cause instanceof Error ? cause.message : 'No se pudo verificar la aceptación.') + ' Actualiza las condiciones antes de continuar.'); }
    } finally { if (!signal.aborted) { flight.current = false; setBusy(false); } }
  };
  return <section aria-label="Condiciones de responsabilidad" className="col-span-full min-w-0 rounded-2xl border border-zinc-800 bg-[#14151f] p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-bold text-white">Condiciones de responsabilidad</h3><button type="button" disabled={busy || loading} onClick={() => setRevision(v => v+1)} className="rounded-xl border border-zinc-700 px-4 py-2 text-sm text-zinc-200 disabled:opacity-40">Actualizar condiciones</button></div>
    {loading && <p role="status" className="text-zinc-300">Cargando condiciones...</p>}
    {error && <p role="alert" className="text-rose-300 break-words">{error}</p>}
    {notice && <p role="status" className="text-green-300">{notice}</p>}
    {data && !data.enabled && <p className="text-zinc-400">La política comercial no está habilitada.</p>}
    {data?.enabled && data.policy && <div className="space-y-3 text-sm text-zinc-300">
      <p>Versión: {data.policy.version}</p><p className="whitespace-pre-wrap break-words">{data.policy.text}</p>
      <p>Multa prevista: <strong className="text-amber-300">{clp.format(data.policy.fine_amount_clp)} CLP</strong></p>
      <p>Devolución prevista: {data.policy.refund_percent}% del importe original, tras revisión del incumplimiento.</p>
      <p className="text-zinc-400">Aceptar estas condiciones no realiza ningún cobro ni devolución.</p>
      {data.version_conflict ? <p role="alert" className="text-rose-300">La versión tiene condiciones incompatibles. Contacta a administración.</p> : data.accepted ? <p className="text-green-300">Condiciones aceptadas: {new Date(data.accepted_at!).toLocaleString('es-CL')}</p> : <form onSubmit={submit} className="space-y-3">
        <label className="flex items-start gap-2"><input type="checkbox" checked={checked} disabled={busy} onChange={event => setChecked(event.target.checked)}/>He leído y acepto expresamente estas condiciones de responsabilidad.</label>
        <button type="submit" disabled={!checked || busy} className="rounded-xl bg-amber-400 px-4 py-2 font-semibold text-zinc-950 disabled:opacity-40">Aceptar condiciones</button>
      </form>}
    </div>}
  </section>;
}
