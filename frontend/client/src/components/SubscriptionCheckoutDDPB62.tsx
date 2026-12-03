import React, { useLayoutEffect, useRef, useState } from 'react';
import { DjangoApi } from '../api/django.service';
import type { SubscriptionQuote } from '../api/subscriptionPayments';
import { subscriptionPlanId, quoteDeadline, quoteMatchesScope, canConfirmQuote } from '../api/subscriptionUiDDPB62';
import { useApp } from '../context/AppContext';
import { PayPalAvailabilityNotice } from './PayPalSandboxNotice';
import { PaymentProviderSelector } from './PaymentProviderSelector';
import { PaymentMethodsNotice } from './PaymentMethodsNotice';
import { PayPalCheckoutPanel, usePayPalJournal } from './PayPalSandboxCheckout';
import { hasJournal } from '../paypalSandboxDemo.mjs';

const clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });

export function SubscriptionCheckoutDDPB62({ ownerId, producerId, planId, onClose }: {
  ownerId: string; producerId: string; planId: string; onClose: () => void;
}) {
  const { purchaseSubscription, currentUser, configuredMode, isSwitchingAccount } = useApp();
  const paypalOwnerId = configuredMode === 'hybrid' && !isSwitchingAccount && currentUser?.role === 'artista' && currentUser.hasProfile === true && currentUser.id === ownerId ? ownerId : null;
  const paypalJournal = usePayPalJournal(paypalOwnerId);
  const [quote, setQuote] = useState<SubscriptionQuote | null>(null);
  const [deadline, setDeadline] = useState(0);
  const [now, setNow] = useState(Date.now);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const panel = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => { panel.current?.scrollIntoView({ block: 'nearest' }); }, []);
  const controller = useRef<AbortController | null>(null);
  const inFlight = useRef(false);

  useLayoutEffect(() => {
    const scope = new AbortController();
    controller.current = scope;
    inFlight.current = false;
    setQuote(null); setAccepted(false); setBusy(false); setError(''); setLoading(true);
    const started = Date.now();
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    void (async () => {
      try {
        const id = subscriptionPlanId(planId);
        const result = await DjangoApi.subscriptionQuote(ownerId, id, scope.signal);
        scope.signal.throwIfAborted();
        if (!quoteMatchesScope(result, ownerId, producerId, id)) throw new Error('La cotización no corresponde al plan seleccionado.');
        setQuote(result); setDeadline(quoteDeadline(result, started)); setNow(Date.now());
      } catch (cause) {
        if (!scope.signal.aborted) setError(cause instanceof Error ? cause.message : 'No fue posible consultar el plan.');
      } finally {
        if (!scope.signal.aborted) setLoading(false);
      }
    })();
    return () => { scope.abort(); window.clearInterval(timer); };
  }, [ownerId, producerId, planId, revision]);

  const pay = async () => {
    const signal = controller.current?.signal;
    if (!quote || !signal || signal.aborted || (paypalOwnerId && hasJournal(paypalOwnerId)) || !canConfirmQuote(deadline, Date.now(), accepted, inFlight.current)) return;
    inFlight.current = true; setBusy(true); setError('');
    let redirecting = false;
    try {
      const result = await purchaseSubscription(quote, signal);
      if (signal.aborted) return;
      if (result.status === 'error') {
        setError(result.message + ' Revisa tu historial antes de volver a pagar.');
        setQuote(null); setAccepted(false);
      } else {
        redirecting = true;
      }
    } catch {
      if (!signal.aborted) {
        setError('No fue posible verificar el inicio del pago. Revisa tu historial antes de volver a pagar.');
        setQuote(null); setAccepted(false);
      }
    } finally {
      if (!signal.aborted && !redirecting) { inFlight.current = false; setBusy(false); }
    }
  };

  const expired = now >= deadline;
  return (
    <section ref={panel} aria-label="Confirmar contratación" className="col-span-full rounded-2xl border border-amber-500/40 bg-[#14151f] p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-bold text-white">Confirmar contratación</h3>
        <button type="button" disabled={busy} onClick={onClose} className="text-sm text-zinc-300 disabled:opacity-50">Cerrar</button>
      </div>
      {loading && <p role="status" className="text-zinc-300">Consultando condiciones vigentes...</p>}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      {quote && <>
        <h4 className="font-semibold text-white">{quote.title}</h4>
        <p className="text-zinc-300 whitespace-pre-wrap">{quote.description}</p>
        <p className="text-2xl font-bold text-amber-400">{clp.format(quote.amount_clp)} CLP</p>
        <p className="text-sm text-zinc-300">Duración: {quote.duration_count} {quote.duration_unit === 'anios' ? (quote.duration_count === 1 ? 'año' : 'años') : (quote.duration_count === 1 ? 'mes' : 'meses')}</p>
        {quote.benefits.length > 0 && <ul className="list-disc pl-5 text-sm text-zinc-300">{quote.benefits.map((benefit, i) => <li key={i}>{benefit}</li>)}</ul>}
        {quote.penalty_policy && <section aria-label="Condiciones de responsabilidad" className="rounded-xl border border-amber-500/30 bg-zinc-950/30 p-4 space-y-2 text-sm text-zinc-200">
          <h5 className="font-semibold text-white">Responsabilidad del productor</h5>
          <p>Versión: {quote.penalty_policy.version}</p>
          <p className="whitespace-pre-wrap break-words">{quote.penalty_policy.text}</p>
          <p>Multa prevista para el productor: {clp.format(quote.penalty_policy.fine_amount_clp)} CLP.</p>
          <p>Devolución prevista por incumplimiento confirmado: {quote.penalty_policy.refund_percent}% del pago original, sujeta a revisión y procesamiento.</p>
        </section>}
        <p className="text-sm text-zinc-400">Pago único por el período completo. No se realiza renovación automática.</p>
        {expired && !paypalJournal.pending && <p role="status" className="text-amber-300">La cotización venció. Solicita una nueva.</p>}
        <label className="flex gap-2 items-start text-sm text-zinc-200">
          <input type="checkbox" checked={accepted} disabled={busy || expired} onChange={event => setAccepted(event.target.checked)} />
          {quote.penalty_policy ? "Confirmo el precio, duración, beneficios y condiciones de responsabilidad y devolución de este plan." : "Confirmo el precio, duración y condiciones originales de este plan."}
        </label>
        <PaymentProviderSelector
          key={`${ownerId}:${planId}:${quote.quote_token}`}
          owner={paypalOwnerId}
          locked={busy || paypalJournal.pending}
          webpay={<div className="space-y-3"><PaymentMethodsNotice compact /><button type="button" disabled={!canConfirmQuote(deadline, now, accepted, busy) || paypalJournal.pending} onClick={() => void pay()} className="w-full rounded-xl bg-amber-400 px-5 py-3 font-bold text-black disabled:opacity-40">{busy ? 'Iniciando Webpay...' : 'Continuar con Webpay'}</button></div>}
          paypal={<PayPalAvailabilityNotice ownerId={paypalOwnerId} kind="subscription">
          {paypalOwnerId && <PayPalCheckoutPanel key={`${ownerId}:${planId}:${quote.quote_token}`} owner={paypalOwnerId} kind="SUBSCRIPTION" amount={quote.amount_clp} allowed={canConfirmQuote(deadline, now, accepted, busy)} allowReserved={accepted && !busy && !!paypalOwnerId} subscription={{subscription_id:quote.subscription_id,quote_token:quote.quote_token,...(quote.penalty_policy?{policy_acceptance_digest:quote.penalty_policy.digest}:{})}} />}
        </PayPalAvailabilityNotice>}
        />
      </>}
      {!loading && !busy && !paypalJournal.pending && (!quote || expired) && <button type="button" onClick={() => {if (!paypalOwnerId || !hasJournal(paypalOwnerId)) setRevision(value => value + 1);}} className="rounded-lg border border-zinc-600 px-4 py-2 text-white">Solicitar nueva cotización</button>}
    </section>
  );
}
