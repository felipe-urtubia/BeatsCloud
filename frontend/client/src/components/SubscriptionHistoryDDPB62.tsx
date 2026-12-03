import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { SubscriptionPayment, ReceivedSubscriptionContract } from '../api/subscriptionPayments';
import { fetchAcademicPage } from '../paypalAcademicReceipts.mjs';
import type { AcademicSubscription } from '../paypalAcademicReceipts.mjs';
import { getRecords } from '../paypalRecords7b.mjs';
import type { History } from '../paypalRecords7b.mjs';
import { RECEIPT_EVENT } from '../paypalDemoReceipts.mjs';
import { collectHistoryPages, paginateHistory } from '../artistMembershipHistory.mjs';
import { MembershipReceiptModal } from './MembershipReceiptModal';
import type { MembershipReceiptSource } from '../api/membershipReceiptView';
import { useApp } from '../context/AppContext';

type HistoryRow =
  | { kind: 'standard'; key: string; time: string; row: SubscriptionPayment }
  | { kind: 'academic'; key: string; time: string; row: AcademicSubscription }
  | { kind: 'paypal-history'; key: string; time: string; row: History['results'][number] };
type ProducerHistoryRow = Omit<ReceivedSubscriptionContract, 'transaction_id' | 'buyer_id'> & { transaction_id: number | string; academic?: true };

type Filter = 'all' | 'active' | 'expired' | 'refunded';
const clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });
const labels: Record<SubscriptionPayment['state'], string> = { active: 'Vigente', expired: 'Vencida', refunded: 'Reembolsada', pending: 'Pendiente', cancelled: 'Cancelada', review: 'Requiere revisión' };
const dateLabel = (value: string | null) => value && Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString('es-CL') : 'No disponible';
const amountLabel = (value: number | null) => value === null ? 'No disponible' : clp.format(value) + ' CLP';
const buttonClass = 'rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40';

function ContractDetails({ row }: { row: SubscriptionPayment }) {
  return <div className="space-y-2 text-sm text-zinc-300">
    <div className="flex flex-wrap justify-between gap-2"><strong className="text-white">{row.snapshot?.detalle ?? 'Plan #' + row.subscription_id}</strong><span className={row.state === 'active' ? 'text-emerald-300' : row.state === 'refunded' ? 'text-red-300' : 'text-amber-300'}>{labels[row.state] ?? 'Requiere revisión'}</span></div>
    {row.state === 'refunded' && <p className="text-sky-300">Devolución confirmada. Los beneficios de esta contratación ya no están vigentes.</p>}
    <p>{row.payment_environment === 'TEST' ? 'Importe ficticio (TEST)' : 'Importe contratado'}: {amountLabel(row.amount_clp)}</p>
    <p>Referencia: {row.reference}</p>
    <p>Operación: {dateLabel(row.created_at)}</p>
    {row.period && <><p>Inicio: {dateLabel(row.period.starts_at)}</p><p>Vencimiento: {dateLabel(row.period.expires_at)}</p><p>Duración: {row.period.duration_count} {row.period.duration_unit === 'anios' ? (row.period.duration_count === 1 ? 'año' : 'años') : row.period.duration_unit === 'meses' ? (row.period.duration_count === 1 ? 'mes' : 'meses') : row.period.duration_unit}</p></>}
    {row.snapshot ? <><p className="whitespace-pre-wrap">{row.snapshot.descripcion}</p>{row.snapshot.beneficios.length > 0 && <ul className="list-disc pl-5">{row.snapshot.beneficios.map((benefit, i) => <li key={i}>{benefit}</li>)}</ul>}</> : <p className="text-zinc-400">Condiciones originales no disponibles. No se reemplazan por las del plan actual.</p>}
  </div>;
}

export function SubscriptionHistoryDDPB62({ ownerId, producer = false, academicRows, academicLoading = false, academicError }: { ownerId: string; producer?: boolean; academicRows?: AcademicSubscription[]; academicLoading?: boolean; academicError?: string }) {
  const {currentUser,isSwitchingAccount} = useApp();
  const [producerRows, setProducerRows] = useState<ProducerHistoryRow[]>([]);
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [sourceErrors, setSourceErrors] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(false);
  const [filter, setFilter] = useState<Filter>('all');
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [receipt, setReceipt] = useState<{owner:string;source:MembershipReceiptSource} | null>(null);
  const controller = useRef<AbortController | null>(null);
  const inFlight = useRef(false);

  useLayoutEffect(() => {
    if (producer) return;
    const refresh = () => { setPage(1); setRevision(v => v + 1); };
    window.addEventListener(RECEIPT_EVENT, refresh);
    return () => window.removeEventListener(RECEIPT_EVENT, refresh);
  }, [ownerId, producer]);

  useLayoutEffect(() => {
    const scope = new AbortController();
    controller.current = scope;
    inFlight.current = false;
    setRows([]); setSourceErrors([]); setProducerRows([]); setReceipt(null); setMore(false); setError(''); setLoading(true); setBusy(false);
    void (async () => {
      try {
        if (producer) {
          const needle = search.trim().toLocaleLowerCase('es-CL');
          const academic: ProducerHistoryRow[] = (academicRows ?? []).filter(r => {
            const active = r.active && Date.parse(r.expires_at) > Date.now();
            return (filter === 'all' || (filter === 'active' && active) || (filter === 'expired' && !active && !r.revoked) || (filter === 'refunded' && r.revoked === true)) && (!needle || [r.title, r.buyer_username ?? '', 'PP-TEST-'+r.order_id].some(v => v.toLocaleLowerCase('es-CL').includes(needle)));
          }).map(r => ({ transaction_id: 'paypal-test-'+r.order_id, subscription_id: r.subscription_id, reference: 'PP-TEST-'+r.order_id,
            buyer_username: r.buyer_username ?? 'No disponible', amount_clp: r.amount_clp, academic: true,
            state: r.revoked ? 'refunded' : r.active && Date.parse(r.expires_at) > Date.now() ? 'active' : 'expired', created_at: r.completed_at, fulfilled_at: r.completed_at,
            snapshot_available: true, can_recover: false,
            snapshot: { detalle: r.title, descripcion: r.description ?? '', beneficios: r.benefits ?? [], precio: r.amount_clp },
            period: { starts_at: r.completed_at, expires_at: r.expires_at, active: r.active && Date.parse(r.expires_at) > Date.now(), duration_count: r.duration_count ?? 0, duration_unit: r.duration_unit ?? '' } }));
          if (academic.length === 0) {
            const data = await DjangoApi.subscriptionReceived(ownerId, page, filter, search, scope.signal);
            scope.signal.throwIfAborted(); setProducerRows(data.contracts); setMore(data.has_more);
          } else {
            // Merge both providers before pagination; never show TEST as a Webpay transaction.
            const merged: ProducerHistoryRow[] = [...academic];
            const seen = new Set<number>();
            for (let p = 1; p <= 1000; p += 1) {
              const data = await DjangoApi.subscriptionReceived(ownerId, p, filter, search, scope.signal);
              scope.signal.throwIfAborted();
              for (const row of data.contracts) { if (seen.has(row.transaction_id)) throw new Error('Historial duplicado.'); seen.add(row.transaction_id); merged.push(row); }
              if (!data.has_more) break;
              if (p === 1000) throw new Error('Límite de paginación alcanzado.');
            }
            merged.sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at));
            setProducerRows(merged.slice((page-1)*20,page*20)); setMore(merged.length>page*20);
          }
        } else {
          const signal = scope.signal;
          const results = await Promise.allSettled([
            collectHistoryPages<HistoryRow>(async p => {
              const data = await DjangoApi.subscriptionHistory(ownerId, p, signal);
              return { rows: data.payments.map(row => ({kind: 'standard' as const, key: `standard:${row.transaction_id}`, time: row.created_at, row})), more: data.has_more };
            }, signal),
            collectHistoryPages<HistoryRow>(async p => {
              const data = await fetchAcademicPage(ownerId, p, false, {signal});
              if (!data) throw new Error('Consulta académica no disponible.');
              return { rows: data.subscriptions.map(row => ({kind: 'academic' as const, key: `academic:${row.order_id}`, time: row.completed_at, row})), more: data.has_more };
            }, signal),
            collectHistoryPages<HistoryRow>(async p => {
              const data = await getRecords(ownerId, 'history', p, {signal});
              if (!('results' in data)) throw new Error('Historial no verificable.');
              return { rows: data.results.map(row => ({kind: 'paypal-history' as const, key: `paypal-history:${row.order_id}`, time: row.captured_at, row})), more: data.has_next };
            }, signal),
          ]);
          signal.throwIfAborted();
          const names = ['historial estándar', 'PayPal Sandbox TEST', 'registros históricos PayPal'];
          const failures: string[] = [];
          const all: HistoryRow[] = [];
          results.forEach((result, i) => {
            if (result.status === 'fulfilled') all.push(...result.value);
            else failures.push(`No se pudo verificar ${names[i]}.`);
          });
          const view = paginateHistory(all, page, 20);
          setSourceErrors(failures); setRows(view.rows); setMore(view.more);
        }
      } catch (cause) {
        if (!scope.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar el historial.');
      } finally { if (!scope.signal.aborted) setLoading(false); }
    })();
    return () => scope.abort();
  }, [ownerId, producer, page, filter, search, revision, academicRows]);

  const act = async (row: SubscriptionPayment, recover: boolean) => {
    const signal = controller.current?.signal;
    if (!signal || signal.aborted || inFlight.current || producer) return;
    if (recover && (!row.can_recover || row.state === 'refunded')) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice(''); setReceipt(null);
    try {
      if (recover) {
        await DjangoApi.recoverSubscriptionPayment(ownerId, row.transaction_id, signal);
        signal.throwIfAborted();
        setNotice('Pago recuperado. Actualiza tu perfil para sincronizar tus membresías.');
        setRevision(value => value + 1);
      } else {
        const result = await DjangoApi.subscriptionReceipt(ownerId, row.transaction_id, signal);
        signal.throwIfAborted(); setReceipt({owner:ownerId,source:{kind:'standard',row:result.receipt}});
      }
    } catch (cause) {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible verificar la operación.');
    } finally { if (!signal.aborted) { inFlight.current = false; setBusy(false); } }
  };

  if (producer) return (
    <section aria-label="Contrataciones recibidas" className="col-span-full min-w-0 overflow-hidden rounded-3xl border border-zinc-800 bg-[#14151f]">
      <div className="border-b border-zinc-800 bg-gradient-to-br from-amber-400/10 via-transparent to-transparent px-5 py-6 sm:px-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 space-y-2">
            <p className="text-xs font-semibold uppercase tracking-widest text-amber-400">Gestión de membresías</p>
            <h3 className="text-2xl font-bold tracking-tight text-white">Contrataciones recibidas</h3>
            <p className="max-w-xl text-sm leading-relaxed text-zinc-400">Consulta los servicios contratados por tus artistas y sus condiciones originales.</p>
          </div>
          <button type="button" disabled={busy || loading} onClick={() => setRevision(value => value + 1)} className="rounded-xl border border-zinc-700 bg-zinc-900/60 px-4 py-2.5 text-sm font-semibold text-zinc-200 transition hover:border-amber-400/50 hover:text-amber-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-400 disabled:opacity-40">Actualizar historial</button>
        </div>
      </div>
      <div className="space-y-5 p-5 sm:p-8">
        <form className="grid min-w-0 gap-3 rounded-2xl border border-zinc-800 bg-zinc-950/30 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto] sm:items-end" onSubmit={event => { event.preventDefault(); setPage(1); setSearch(searchInput.trim()); }}>
          <label className="min-w-0 space-y-2 text-xs font-medium text-zinc-400">
            <span>Vigencia</span>
            <select value={filter} onChange={event => { setPage(1); setFilter(event.target.value as Filter); }} className="block w-full rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2.5 text-sm text-white focus:border-amber-400 focus:outline-none"><option value="all">Todas</option><option value="active">Vigentes</option><option value="expired">Vencidas</option><option value="refunded">Reembolsadas</option></select>
          </label>
          <label className="min-w-0 space-y-2 text-xs font-medium text-zinc-400">
            <span>Buscar contratación</span>
            <input aria-label="Buscar contrataciones" value={searchInput} maxLength={100} onChange={event => setSearchInput(event.target.value)} placeholder="Artista, referencia o plan" className="block w-full min-w-0 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-amber-400 focus:outline-none" />
          </label>
          <button type="submit" className="rounded-xl bg-amber-400 px-5 py-2.5 text-sm font-bold text-zinc-950 transition hover:bg-amber-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-300">Buscar</button>
        </form>
        {loading && <p role="status" className="rounded-2xl border border-zinc-800 p-6 text-center text-sm text-zinc-300">Cargando historial...</p>}
        {error && <p role="alert" className="break-words rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">{error}</p>}
        {academicLoading && <p role="status" className="text-sm text-zinc-400">Consultando contrataciones PayPal TEST...</p>}
        {academicError && <p role="alert" className="text-sm text-rose-300">{academicError}</p>}
        {!loading && !error && !academicLoading && !academicError && producerRows.length === 0 && (
          <div className="rounded-2xl border border-dashed border-zinc-700 bg-zinc-950/20 px-5 py-10 text-center">
            <div aria-hidden="true" className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl border border-amber-400/20 bg-amber-400/10 text-amber-300">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/></svg>
            </div>
            <p className="font-semibold text-zinc-200">No hay operaciones para mostrar.</p>
            <p className="mt-2 text-sm text-zinc-400">Las contrataciones confirmadas aparecerán aquí. Puedes ajustar los filtros para consultar otros resultados.</p>
          </div>
        )}
        <div className="grid min-w-0 gap-4">
          {producerRows.map(row => (
            <article key={row.transaction_id} className="min-w-0 rounded-2xl border border-zinc-800 bg-zinc-950/30 p-4 sm:p-5">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-zinc-800 pb-4">
                <div className="min-w-0 flex-1 space-y-2">
                  <h4 className="break-words text-lg font-semibold text-white">{row.snapshot?.detalle ?? 'Plan #' + row.subscription_id}</h4>
                  {'buyer_username' in row && <p className="break-words text-sm text-zinc-300">Artista: {row.buyer_username}</p>}
                  <span className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${row.state === 'active' ? 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300' : row.state === 'refunded' ? 'border-red-400/25 bg-red-400/10 text-red-300' : 'border-zinc-700 bg-zinc-800 text-zinc-300'}`}>{row.academic && row.state === 'refunded' ? 'Revocada' : labels[row.state] ?? 'Requiere revisión'}{row.academic ? ' · PayPal TEST' : row.payment_environment === 'TEST' ? ' · Webpay TEST' : row.payment_environment === 'LIVE' ? ' · Webpay' : ' · Webpay (ambiente no informado)'}</span>
                </div>
                <div className="min-w-0 sm:text-right">
                  <p className="text-xs text-zinc-400">{row.academic || row.payment_environment === 'TEST' ? 'Importe ficticio (TEST)' : 'Importe contratado'}</p>
                  <p className="break-words text-xl font-bold tabular-nums text-amber-300">{amountLabel(row.amount_clp)}</p>
                </div>
              </div>
              {row.state === 'refunded' && <p className="mt-3 text-sm text-red-300">{row.academic ? 'Devolución académica simulada confirmada.' : 'Devolución confirmada.'} Los beneficios de esta contratación ya no están vigentes.</p>}
              <dl className="grid min-w-0 grid-cols-1 gap-3 py-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
                <div className="min-w-0"><dt className="text-xs text-zinc-500">Referencia</dt><dd className="mt-1 break-all text-zinc-200">{row.reference}</dd></div>
                <div><dt className="text-xs text-zinc-500">Operación</dt><dd className="mt-1 text-zinc-200">{dateLabel(row.created_at)}</dd></div>
                {row.period && <>
                  <div><dt className="text-xs text-zinc-500">Duración</dt><dd className="mt-1 text-zinc-200">{row.period.duration_count} {row.period.duration_unit === 'anios' ? (row.period.duration_count === 1 ? 'año' : 'años') : row.period.duration_unit === 'meses' ? (row.period.duration_count === 1 ? 'mes' : 'meses') : row.period.duration_unit}</dd></div>
                  <div><dt className="text-xs text-zinc-500">Inicio</dt><dd className="mt-1 text-zinc-200">{dateLabel(row.period.starts_at)}</dd></div>
                  <div><dt className="text-xs text-zinc-500">Vencimiento</dt><dd className="mt-1 text-zinc-200">{dateLabel(row.period.expires_at)}</dd></div>
                </>}
              </dl>
              <div className="space-y-2 border-t border-zinc-800 pt-4 text-sm text-zinc-300">
                <p className="text-xs font-semibold uppercase tracking-wide text-zinc-400">Condiciones originales</p>
                {row.snapshot ? <>
                  <p className="whitespace-pre-wrap break-words leading-relaxed">{row.snapshot.descripcion}</p>
                  {row.snapshot.beneficios.length > 0 && <ul className="grid min-w-0 gap-2 sm:grid-cols-2">{row.snapshot.beneficios.map((benefit, i) => <li key={i} className="flex min-w-0 items-start gap-2"><span aria-hidden="true" className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400"/><span className="min-w-0 break-words">{benefit}</span></li>)}</ul>}
                </> : <p className="text-zinc-400">Condiciones originales no disponibles. No se reemplazan por las del plan actual.</p>}
              </div>
            </article>
          ))}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-800 pt-4">
          <p className="text-xs leading-relaxed text-zinc-400">Los importes contratados no representan liquidaciones bancarias netas.</p>
          <div className="flex flex-wrap items-center gap-2"><button type="button" disabled={page <= 1 || loading || busy} onClick={() => setPage(value => value - 1)} className={buttonClass}>Anterior</button><span className="text-sm tabular-nums text-zinc-400">Página {page}</span><button type="button" disabled={!more || loading || busy || page >= 1000} onClick={() => setPage(value => value + 1)} className={buttonClass}>Siguiente</button></div>
        </div>
      </div>
    </section>
  );

  return <section aria-label="Historial de pagos de membresías" className="col-span-full rounded-2xl border border-zinc-800 bg-[#14151f] p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-lg font-bold text-white">Historial de pagos de membresías</h3><button type="button" disabled={busy || loading} onClick={() => { setPage(1); setRevision(value => value + 1); }} className={buttonClass}>Actualizar historial</button></div>
    {loading && <p role="status" className="text-zinc-300">Cargando historial...</p>}
    {error && <p role="alert" className="text-red-300">{error}</p>}
    {notice && <div role="status" className="text-green-300 text-sm space-y-2"><p>{notice}</p><button type="button" onClick={() => window.location.reload()} className={buttonClass}>Actualizar perfil</button></div>}
    {sourceErrors.length > 0 && <div role="alert" className="rounded-xl border border-amber-500/40 p-3 text-sm text-amber-300"><p>Historial parcial: algunas fuentes no están disponibles.</p>{sourceErrors.map(message => <p key={message}>{message}</p>)}</div>}
    {!loading && !error && sourceErrors.length === 0 && rows.length === 0 && <p className="text-zinc-400">No hay operaciones para mostrar.</p>}
    {rows.map(item => <article key={item.key} className="rounded-xl border border-zinc-800 p-4 space-y-3">
      {item.kind === 'standard' ? <>
        <p className="text-xs font-semibold text-amber-300">{item.row.payment_environment === 'TEST' ? 'Webpay Plus · TEST' : item.row.payment_environment === 'LIVE' ? 'Webpay (Transbank)' : 'Webpay · Ambiente no informado'}</p>
        <ContractDetails row={item.row}/>
        <div className="flex flex-wrap gap-2">{item.row.period && item.row.amount_clp !== null && <button type="button" disabled={busy} onClick={() => void act(item.row, false)} className={buttonClass}>Ver comprobante</button>}{item.row.can_recover && item.row.state !== 'refunded' && <button type="button" disabled={busy} onClick={() => void act(item.row, true)} className={buttonClass}>Recuperar pago</button>}</div>
      </> : item.kind === 'academic' ? <>
        <p className="text-xs font-semibold text-amber-300">PayPal Sandbox · TEST</p>
        <div className="flex flex-wrap justify-between gap-2"><strong className="text-white break-words">{item.row.title}</strong><span className={item.row.revoked ? 'text-red-300' : item.row.active && Date.parse(item.row.expires_at) > Date.now() ? 'text-emerald-300' : 'text-amber-300'}>{item.row.revoked ? 'Revocada' : item.row.active && Date.parse(item.row.expires_at) > Date.now() ? 'Vigente' : 'Vencida'}</span></div>
        <p>Importe ficticio: {amountLabel(item.row.amount_clp)}</p>
        <p>Operación: {dateLabel(item.row.completed_at)} · {item.row.revoked ? 'Vencimiento original' : 'Vencimiento'}: {dateLabel(item.row.expires_at)}</p>
        <button type="button" disabled={busy || isSwitchingAccount || currentUser?.id !== ownerId} onClick={() => setReceipt({owner:ownerId,source:{kind:'academic',row:item.row}})} className={buttonClass}>Ver comprobante</button>
        {item.row.revoked && <p className="text-sm text-red-300">Devolución académica simulada confirmada. Beneficios revocados.</p>}
        <p className="text-xs text-zinc-400">Registro académico. Sin dinero real ni validez comercial.</p>
      </> : <>
        <p className="text-xs font-semibold text-zinc-400">PayPal · registro histórico</p>
        <h4 className="font-semibold text-white break-words">{item.row.contract.detalle}</h4>
        <p>{amountLabel(item.row.amount_clp)} / {new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(item.row.amount_minor/100)} USD</p>
        <p>{item.row.refund_confirmed ? 'Devolución confirmada' : item.row.contract_eligible ? 'Dentro del período contractual, sin devolución confirmada' : 'Fuera del período contractual'}</p>
        <p>Inicio: {dateLabel(item.row.starts_at)} · Vencimiento: {dateLabel(item.row.expires_at)}</p>
        <details className="rounded-lg border border-zinc-700 p-3 text-sm text-zinc-300"><summary className="cursor-pointer font-semibold">Comprobante interno de suscripción</summary><p className="mt-2 break-all">Referencia: {item.row.receipt_id}</p><p>Captura: {dateLabel(item.row.captured_at)}</p><p>Tasa original: {item.row.exchange_rate_clp_per_usd} CLP/USD</p><p className="break-words">{item.row.contract.descripcion}</p><p>Duración: {item.row.contract.duracion_cantidad} {item.row.contract.duracion_unidad === 'anios' ? 'años' : 'meses'}</p>{item.row.contract.beneficios.map((b,i) => <p key={i} className="break-words">{b}</p>)}{item.row.refund_confirmed_at && <p>Devolución: {dateLabel(item.row.refund_confirmed_at)}</p>}<p className="text-zinc-400">Registro interno; no constituye documento tributario.</p></details>
      </>}
    </article>)}
    {receipt && receipt.owner===ownerId && !isSwitchingAccount && currentUser?.id===ownerId && <MembershipReceiptModal key={receipt.owner+":"+receipt.source.kind+":"+(receipt.source.kind==='academic'?receipt.source.row.order_id:receipt.source.row.transaction_id)} source={receipt.source} onClose={()=>setReceipt(null)}/>}
    <div className="flex items-center justify-between"><button type="button" disabled={page <= 1 || loading || busy} onClick={() => setPage(value => value - 1)} className={buttonClass}>Anterior</button><span className="text-sm text-zinc-400">Página {page}</span><button type="button" disabled={!more || loading || busy || page >= 1000} onClick={() => setPage(value => value + 1)} className={buttonClass}>Siguiente</button></div>
  </section>;
}
