import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { ProducerDefenseReport } from '../api/subscriptionDefenses';

const dateLabel = (v: string) => Number.isFinite(Date.parse(v)) ? new Date(v).toLocaleString('es-CL') : 'No disponible';
const button = 'rounded-xl border border-zinc-700 px-4 py-2 text-sm font-semibold text-zinc-200 disabled:opacity-40';
export function ProducerSubscriptionDefenses({ ownerId }: { ownerId: string }) {
  const [reports, setReports] = useState<ProducerDefenseReport[]>([]);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [refreshRequired, setRefreshRequired] = useState(false);
  const scope = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  useLayoutEffect(() => {
    const controller = new AbortController();
    scope.current = controller;
    inFlight.current = false;
    setLoading(true); setReports([]); setBusy(false); setError(''); setNotice('');
    setSelected(null); setDraft(''); setConfirmed(false); setRefreshRequired(false);
    void (async () => {
      try {
        const data = await DjangoApi.producerSubscriptionDefenses(ownerId, controller.signal);
        controller.signal.throwIfAborted(); setReports(data.reports);
      } catch (cause) {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar los reportes.');
      } finally { if (!controller.signal.aborted) setLoading(false); }
    })();
    return () => controller.abort();
  }, [ownerId, revision]);
  const description = draft.trim();
  const length = Array.from(description).length;
  const valid = length >= 20 && length <= 2000 && !description.includes('\0');
  const submit = async (report: ProducerDefenseReport) => {
    const signal = scope.current?.signal;
    if (!signal || signal.aborted || inFlight.current || refreshRequired || loading || !confirmed || !valid || selected !== report.id || report.status !== 'IN_REVIEW' || !report.can_submit_defense || report.defense) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice('');
    try {
      const data = await DjangoApi.submitProducerSubscriptionDefense(ownerId, report.id, description, signal);
      signal.throwIfAborted();
      setReports(previous => previous.map(item => item.id === report.id ? data.report : item));
      setSelected(null); setDraft(''); setConfirmed(false); setNotice('Descargo registrado correctamente.');
    } catch (cause) {
      if (!signal.aborted) {
        setRefreshRequired(true); setConfirmed(false);
        setError((cause instanceof Error ? cause.message : 'No fue posible verificar el envío.') + ' Actualiza los reportes antes de intentar nuevamente.');
      }
    } finally { if (!signal.aborted) { inFlight.current = false; setBusy(false); } }
  };
  return <section aria-label="Reportes y descargos recibidos" className="col-span-full min-w-0 rounded-3xl border border-zinc-800 bg-[#14151f] p-5 space-y-4 sm:p-8">
    <div className="flex flex-wrap justify-between items-start gap-3">
      <div><p className="text-xs uppercase tracking-widest text-amber-400">Responsabilidad del productor</p><h3 className="text-xl font-bold text-white">Reportes y descargos recibidos</h3><p className="mt-2 text-sm text-zinc-400">Consulta los reportes de tus contrataciones y presenta antecedentes durante la revisión. Enviar un descargo no genera multas ni devoluciones.</p></div>
      <button type="button" className={button} disabled={loading || busy} onClick={() => setRevision(n => n + 1)}>Actualizar reportes recibidos</button>
    </div>
    {loading && <p role="status" className="text-zinc-300">Cargando reportes recibidos...</p>}
    {error && <p role="alert" className="break-words text-sm text-rose-300">{error}</p>}
    {notice && <p role="status" className="text-emerald-300">{notice}</p>}
    {!loading && !error && !reports.length && <p className="text-zinc-400">No tienes reportes recibidos.</p>}
    {reports.map(report => <article key={report.id} className="min-w-0 rounded-2xl border border-zinc-800 bg-zinc-950/30 p-4 space-y-3">
      <div className="flex flex-wrap justify-between gap-2"><h4 className="break-words font-semibold text-white">{report.subscription_title}</h4><span className="text-sm text-amber-300">{report.status_label}</span></div>
      <p className="text-xs text-zinc-400">Reporte #{report.id} · {dateLabel(report.created_at)}</p>
      <p className="text-sm text-zinc-300">Motivo: {report.reason_label}</p>
      <p className="whitespace-pre-wrap break-words text-sm text-zinc-200">{report.description}</p>
      {report.resolution && <p className="whitespace-pre-wrap break-words text-sm text-zinc-300">Resolución: {report.resolution}</p>}
      {report.defense ? <div className="rounded-xl border border-zinc-700 p-3 space-y-2"><p className="font-semibold text-emerald-300">Descargo registrado</p><p className="whitespace-pre-wrap break-words text-sm text-zinc-200">{report.defense.description}</p><p className="text-xs text-zinc-400">{dateLabel(report.defense.created_at)}</p></div> : report.can_submit_defense && report.status === 'IN_REVIEW' ? (
        selected === report.id ? <form className="space-y-3" onSubmit={event => { event.preventDefault(); void submit(report); }}>
          <label className="block text-sm text-zinc-200">Descripción del descargo<textarea value={draft} onChange={event => { setDraft(event.target.value); setConfirmed(false); }} maxLength={2000} disabled={busy || refreshRequired} rows={4} className="mt-2 block w-full rounded-xl border border-zinc-700 bg-zinc-900 p-3 text-white"/></label>
          <p className="text-xs text-zinc-400">{length}/2000 caracteres (mínimo 20).</p>
          <label className="flex items-start gap-2 text-sm text-zinc-300"><input type="checkbox" checked={confirmed} disabled={!valid || busy || refreshRequired} onChange={event => setConfirmed(event.target.checked)}/>Confirmo que deseo registrar este descargo. No podré editarlo después.</label>
          <div className="flex flex-wrap gap-2"><button type="submit" disabled={!valid || !confirmed || busy || refreshRequired} className="rounded-xl bg-amber-400 px-4 py-2 font-semibold text-zinc-950 disabled:opacity-40">Enviar descargo</button><button type="button" className={button} disabled={busy} onClick={() => { setSelected(null); setDraft(''); setConfirmed(false); }}>Cancelar descargo</button></div>
        </form> : <button type="button" className={button} disabled={busy || refreshRequired} onClick={() => { setSelected(report.id); setDraft(''); setConfirmed(false); }}>Presentar descargo</button>
      ) : <p className="text-xs text-zinc-400">No es posible presentar un descargo en el estado actual.</p>}
    </article>)}
  </section>;
}
