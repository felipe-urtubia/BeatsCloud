import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { getPayPalLiveAvailability } from '../paypalLiveAvailability.mjs';

type Kind = 'cart' | 'subscription';
type AvailabilityState = 'checking' | 'unavailable' | 'server-ready';

// Informational only: neither server availability nor this notice initiates payment.
export function PayPalAvailabilityStatus({ state }: { state: AvailabilityState }) {
  return (
    <section aria-label="Disponibilidad PayPal" className="rounded-xl border border-zinc-700/70 bg-zinc-900/60 p-3 text-xs text-zinc-300">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold text-zinc-100">PayPal</span>
        <span className="rounded-lg bg-zinc-800 px-2 py-1 text-zinc-300">No habilitado para pagar</span>
      </div>
      <p role="status" className="mt-2 text-zinc-400">
        {state === 'checking' ? 'Consultando disponibilidad...' : state === 'server-ready'
          ? 'El servidor informa disponibilidad; la integración del pago aún está pendiente.'
          : 'PayPal no está disponible en este momento.'}
      </p>
    </section>
  );
}

function ScopedAvailability({ kind, children }: { kind: Kind; children?: ReactNode }) {
  const [state, setState] = useState<AvailabilityState>('checking');
  useEffect(() => {
    const controller = new AbortController();
    void getPayPalLiveAvailability({ signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) setState(value[kind] ? 'server-ready' : 'unavailable');
    }).catch(() => {
      if (!controller.signal.aborted) setState('unavailable');
    });
    return () => controller.abort();
  }, [kind]);
  return state === 'server-ready' && children ? <>{children}</> : <PayPalAvailabilityStatus state={state} />;
}

export function PayPalAvailabilityNotice({ ownerId, kind, children }: { ownerId: string | null; kind: Kind; children?: ReactNode }) {
  // Remount on account or purchase-kind changes so no old state can be displayed.
  if (!ownerId || (kind !== 'cart' && kind !== 'subscription')) return null;
  return <ScopedAvailability key={`${ownerId}:${kind}`} kind={kind}>{children}</ScopedAvailability>;
}
