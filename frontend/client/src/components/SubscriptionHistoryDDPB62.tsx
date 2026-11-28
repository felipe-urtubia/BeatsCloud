import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { SubscriptionPayment, ReceivedSubscriptionContract } from '../api/subscriptionPayments';

type Filter = 'all' | 'active' | 'expired';
const clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });
const labels: Record<SubscriptionPayment['state'], string> = { active: 'Vigente', expired: 'Vencida', pending: 'Pendiente', cancelled: 'Cancelada', review: 'Requiere revisión' };
const dateLabel = (value: string | null) => value && Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString('es-CL') : 'No disponible';
const amountLabel = (value: number | null) => value === null ? 'No disponible' : clp.format(value) + ' CLP';
const buttonClass = 'rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-40';

function ContractDetails({ row }: { row: SubscriptionPayment }) {
  return <div className="space-y-2 text-sm text-zinc-300">
    <div className="flex flex-wrap justify-between gap-2"><strong className="text-white">{row.snapshot?.detalle ?? 'Plan #' + row.subscription_id}</strong><span className="text-amber-300">{labels[row.state] ?? 'Requiere revisión'}</span></div>
    <p>Importe contratado: {amountLabel(row.amount_clp)}</p>
    <p>Referencia: {row.reference}</p>
    <p>Operación: {dateLabel(row.created_at)}</p>
    {row.period && <><p>Inicio: {dateLabel(row.period.starts_at)}</p><p>Vencimiento: {dateLabel(row.period.expires_at)}</p><p>Duración: {row.period.duration_count} {row.period.duration_unit === 'anios' ? (row.period.duration_count === 1 ? 'año' : 'años') : row.period.duration_unit === 'meses' ? (row.period.duration_count === 1 ? 'mes' : 'meses') : row.period.duration_unit}</p></>}
    {row.snapshot ? <><p className="whitespace-pre-wrap">{row.snapshot.descripcion}</p>{row.snapshot.beneficios.length > 0 && <ul className="list-disc pl-5">{row.snapshot.beneficios.map((benefit, i) => <li key={i}>{benefit}</li>)}</ul>}</> : <p className="text-zinc-400">Condiciones originales no disponibles. No se reemplazan por las del plan actual.</p>}
  </div>;
}

export function SubscriptionHistoryDDPB62({ ownerId, producer = false }: { ownerId: string; producer?: boolean }) {
  const [rows, setRows] = useState<(SubscriptionPayment | ReceivedSubscriptionContract)[]>([]);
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
  const [receipt, setReceipt] = useState<SubscriptionPayment | null>(null);
  const controller = useRef<AbortController | null>(null);
  const inFlight = useRef(false);

  useLayoutEffect(() => {
    const scope = new AbortController();
    controller.current = scope;
    inFlight.current = false;
    setRows([]); setReceipt(null); setMore(false); setError(''); setLoading(true); setBusy(false);
    void (async () => {
      try {
        if (producer) {
          const data = await DjangoApi.subscriptionReceived(ownerId, page, filter, search, scope.signal);
          scope.signal.throwIfAborted(); setRows(data.contracts); setMore(data.has_more);
        } else {
          const data = await DjangoApi.subscriptionHistory(ownerId, page, scope.signal);
          scope.signal.throwIfAborted(); setRows(data.payments); setMore(data.has_more);
        }
      } catch (cause) {
        if (!scope.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar el historial.');
      } finally { if (!scope.signal.aborted) setLoading(false); }
    })();
    return () => scope.abort();
  }, [ownerId, producer, page, filter, search, revision]);

  const act = async (row: SubscriptionPayment, recover: boolean) => {
    const signal = controller.current?.signal;
    if (!signal || signal.aborted || inFlight.current || producer) return;
    if (recover && !row.can_recover) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice(''); setReceipt(null);
    try {
      if (recover) {
        await DjangoApi.recoverSubscriptionPayment(ownerId, row.transaction_id, signal);
        signal.throwIfAborted();
        setNotice('Pago recuperado. Actualiza tu perfil para sincronizar tus membresías.');
        setRevision(value => value + 1);
      } else {
        const result = await DjangoApi.subscriptionReceipt(ownerId, row.transaction_id, signal);
        signal.throwIfAborted(); setReceipt(result.receipt);
      }
    } catch (cause) {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible verificar la operación.');
    } finally { if (!signal.aborted) { inFlight.current = false; setBusy(false); } }
  };

  return <section aria-label={producer ? 'Contrataciones recibidas' : 'Historial de pagos de membresías'} className="col-span-full rounded-2xl border border-zinc-800 bg-[#14151f] p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-lg font-bold text-white">{producer ? 'Contrataciones recibidas' : 'Historial de pagos de membresías'}</h3><button type="button" disabled={busy || loading} onClick={() => setRevision(value => value + 1)} className={buttonClass}>Actualizar historial</button></div>
    {producer && <><p className="text-xs text-zinc-400">Los importes contratados no representan liquidaciones bancarias netas.</p><form className="flex flex-wrap items-center gap-2" onSubmit={event => { event.preventDefault(); setPage(1); setSearch(searchInput.trim()); }}>
      <label className="text-sm text-zinc-300">Vigencia <select value={filter} onChange={event => { setPage(1); setFilter(event.target.value as Filter); }} className="rounded-lg bg-zinc-900 p-2 text-white"><option value="all">Todas</option><option value="active">Vigentes</option><option value="expired">Vencidas</option></select></label>
      <input aria-label="Buscar contrataciones" value={searchInput} maxLength={100} onChange={event => setSearchInput(event.target.value)} placeholder="Artista, referencia o plan" className="rounded-lg bg-zinc-900 p-2 text-white"/><button type="submit" className={buttonClass}>Buscar</button>
    </form></>}
    {loading && <p role="status" className="text-zinc-300">Cargando historial...</p>}
    {error && <p role="alert" className="text-red-300">{error}</p>}
    {notice && <div role="status" className="text-green-300 text-sm space-y-2"><p>{notice}</p><button type="button" onClick={() => window.location.reload()} className={buttonClass}>Actualizar perfil</button></div>}
    {!loading && !error && rows.length === 0 && <p className="text-zinc-400">No hay operaciones para mostrar.</p>}
    {rows.map(row => <article key={row.transaction_id} className="rounded-xl border border-zinc-800 p-4 space-y-3">
      {producer && 'buyer_username' in row && <p className="text-sm text-zinc-300">Artista: {row.buyer_username}</p>}
      <ContractDetails row={row}/>
      {!producer && <div className="flex flex-wrap gap-2">{row.period && row.amount_clp !== null && <button type="button" disabled={busy} onClick={() => void act(row, false)} className={buttonClass}>Ver comprobante</button>}{row.can_recover && <button type="button" disabled={busy} onClick={() => void act(row, true)} className={buttonClass}>Recuperar pago</button>}</div>}
    </article>)}
    {receipt && <section aria-label="Comprobante de contratación" className="rounded-xl border border-amber-500/40 p-4 space-y-3"><h4 className="font-bold text-white">Comprobante de contratación</h4><p className="text-xs text-zinc-400">Comprobante interno; no es una factura tributaria.</p><ContractDetails row={receipt}/><button type="button" onClick={() => setReceipt(null)} className={buttonClass}>Cerrar comprobante</button></section>}
    <div className="flex items-center justify-between"><button type="button" disabled={page <= 1 || loading || busy} onClick={() => setPage(value => value - 1)} className={buttonClass}>Anterior</button><span className="text-sm text-zinc-400">Página {page}</span><button type="button" disabled={!more || loading || busy || page >= 1000} onClick={() => setPage(value => value + 1)} className={buttonClass}>Siguiente</button></div>
  </section>;
}
