import React, { useState, useEffect, useRef } from 'react';
import { useApp } from './context/AppContext';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { GlobalAudioPlayer } from './components/GlobalAudioPlayer';







import { Track, UserType, ResourceType } from './types';
import {
  readNavigation,
  makeTrackUrl,
  makeProfileUrl,
  readPageNavigation,
  makeTabUrl,
  readArtistProfileSection,
  makeArtistNavigationUrl,
  artistSidebarTab,
  lookupPublicProfile,
  lookupPublicProfileForRoute,
} from './navigation/urlState';
import { BackendStatusBanner } from './components/BackendStatusBanner';
import { WebpayReceipt } from './components/WebpayReceipt';
import { SubscriptionFineReturn } from './components/SubscriptionFineReturn';
import { PayPalPendingOrder } from './components/PayPalSandboxCheckout';
import type { ConfirmedSandboxPayment } from './components/PayPalSandboxCheckout';
import { PaymentConfirmation } from './components/PaymentConfirmation';
import { getProtectedSectionNotice } from './navigation/authGuard';
import { X } from 'lucide-react';
const TrackDetailModal = React.lazy(() => import('./components/TrackDetailModal').then(module => ({ default: module.TrackDetailModal })));
const UploadTrackModal = React.lazy(() => import('./components/UploadTrackModal').then(module => ({ default: module.UploadTrackModal })));
const AuthModal = React.lazy(() => import('./components/AuthModal').then(module => ({ default: module.AuthModal })));
const AccountDeletionModal = React.lazy(() => import('./components/AccountDeletionModal').then(module => ({ default: module.AccountDeletionModal })));
const AboutPage = React.lazy(() => import('./components/AboutPage').then(module => ({ default: module.AboutPage })));
const ArtistProfilePage = React.lazy(() => import('./components/ArtistProfilePage').then(module => ({ default: module.ArtistProfilePage })));
const ProducerProfilePage = React.lazy(() => import('./components/ProducerProfilePage').then(module => ({ default: module.ProducerProfilePage })));
const UsersCatalogPage = React.lazy(() => import('./components/UsersCatalogPage').then(module => ({ default: module.UsersCatalogPage })));
const CartPage = React.lazy(() => import('./components/CartPage').then(module => ({ default: module.CartPage })));
const CatalogPage = React.lazy(() => import('./components/CatalogPage').then(module => ({ default: module.CatalogPage })));
const DiscoverPage = React.lazy(() => import('./components/DiscoverPage').then(module => ({ default: module.DiscoverPage })));

// Defer the first mount, then retain the existing modal lifecycle and state.
function DeferredModal({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const [activated, setActivated] = useState(false);
  useEffect(() => { if (open) setActivated(true); }, [open]);
  if (!open && !activated) return null;
  return <React.Suspense fallback={open ? (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/80 p-4">
      <section role="dialog" aria-modal="true" aria-label="Cargando ventana" className="rounded-2xl border border-zinc-700 bg-[#14151f] p-6 text-center text-zinc-200">
        <p role="status">Cargando ventana...</p>
        <button type="button" onClick={onClose} className="mt-4 rounded-xl bg-zinc-800 px-4 py-2">Cerrar</button>
      </section>
    </div>
  ) : null}>{children}</React.Suspense>;
}

export const App: React.FC = () => {
  const { currentUser, users, isSwitchingAccount, paymentNotice, paymentReturnReady, paymentReceipt, membershipPaymentReceipt, clearPaymentNotice, authNotice, clearAuthNotice, setActiveResourceFilter, notifications, dismissNotification } = useApp();
  const [profileSection, setProfileSection] = useState<'compras' | 'membresias'>(() => readArtistProfileSection(window.location.search));
  const [sandboxConfirmation, setSandboxConfirmation] = useState<ConfirmedSandboxPayment | null>(null);
  const routedWebpay = useRef<string | null>(null);

  const [currentTab, setCurrentTab] = useState<string>(
    () => readNavigation(window.location.search).profileUsername
      ? 'perfil_externo'
      : readPageNavigation(window.location.search).tab,
  );
  const [selectedTrackId, setSelectedTrackId] = useState<string | null>(
    () => readNavigation(window.location.search).trackId,
  );

  // Profile view state
  const [viewedProfileUsername, setViewedProfileUsername] = useState<string | null>(
    () => readNavigation(window.location.search).profileUsername,
  );

  const viewedProfile = lookupPublicProfile(
    users, viewedProfileUsername
  );

  // Modals & Mobile state
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [trackToEdit, setTrackToEdit] = useState<Track | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(
    () => new URLSearchParams(window.location.search).get('auth') === 'login',
  );
  const [accountDeletionOpen, setAccountDeletionOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');

  useEffect(() => {
    const syncTrackFromUrl = () => {
      const { trackId, profileUsername: username } =
        readNavigation(window.location.search);

      setSelectedTrackId(trackId);

      setViewedProfileUsername(username);
      const page = readPageNavigation(window.location.search);
      setActiveResourceFilter(page.resource);

      setProfileSection(readArtistProfileSection(window.location.search));
      setCurrentTab(username ? 'perfil_externo' : page.tab);
    };

    syncTrackFromUrl();
    window.addEventListener('popstate', syncTrackFromUrl);

    return () => {
      window.removeEventListener('popstate', syncTrackFromUrl);
    };
  }, [setActiveResourceFilter]);

  const handleOpenTrackDetail = (id: string) => {
    if (!id) return;

    const url = new URL(window.location.href);

    if (url.searchParams.get('track') !== id) {
      const previousState = window.history.state;
      const state =
        typeof previousState === 'object' && previousState !== null
          ? { ...previousState, beatcloudTrackOverlay: true }
          : { beatcloudTrackOverlay: true };

      window.history.pushState(
        state,
        '',
        makeTrackUrl(window.location.href, id)
      );
    }

    setSelectedTrackId(id);
  };

  const handleCloseTrackDetail = () => {
    const url = new URL(window.location.href);

    if (url.searchParams.has('track')) {
      if (window.history.state?.beatcloudTrackOverlay === true) {
        window.history.back();
      } else {
        url.searchParams.delete('track');
        window.history.replaceState(
          window.history.state,
          '',
          `${url.pathname}${url.search}${url.hash}`
        );
      }
    }

    setSelectedTrackId(null);
  };

  const handleOpenAuth = (mode: 'login' | 'register') => {
    setAuthMode(mode);
    setAuthModalOpen(true);
  };

  const handleOpenUpload = () => {
    setTrackToEdit(null);
    setUploadModalOpen(true);
  };

  const handleEditTrack = (track: Track) => {
    setTrackToEdit(track);
    setUploadModalOpen(true);
  };

  const handleNavigateTab = (tab: string, resource?: ResourceType) => {
    const chosenResource = tab === 'catalogo' ? resource ?? 'all' : 'all';
    const destination = makeArtistNavigationUrl(window.location.href, tab, chosenResource);
    setProfileSection(readArtistProfileSection(new URL(destination, window.location.origin).search));
    const actual =
      `${window.location.pathname}${window.location.search}${window.location.hash}`;

    if (destination !== actual) {
      window.history.pushState({ beatcloudTab: tab }, '', destination);
    }

    setActiveResourceFilter(chosenResource);
    setSelectedTrackId(null);
    setViewedProfileUsername(null);
    setCurrentTab(readPageNavigation(new URL(destination, window.location.origin).search).tab);
  };

  const handleOpenPublicProfile = (userId: string, role: UserType) => {
    const target = lookupPublicProfileForRoute(
      users, userId, role
    );

    if (!target) return;

    const destino = makeProfileUrl(
      window.location.href, target.username
    );
    const actual =
      `${window.location.pathname}${window.location.search}${window.location.hash}`;

    if (destino !== actual) {
      if (!new URLSearchParams(window.location.search).has('profile')) {
        const previousState = window.history.state;

        const state =
          typeof previousState === 'object' && previousState !== null
            ? previousState
            : {};

        window.history.replaceState(
          { ...state, beatcloudTab: currentTab },
          '',
          actual
        );
      }

      window.history.pushState(
        { beatcloudPublicProfile: true },
        '',
        destino
      );
    }

    setSelectedTrackId(null);
    setViewedProfileUsername(target.username);
    setCurrentTab('perfil_externo');
  };

  const handleOpenProducerProfile = (producerId: string) => {
    handleOpenPublicProfile(producerId, 'productor');
  };

  const handleSelectCommunityUser = (userId: string, role: UserType) => {
    handleOpenPublicProfile(userId, role);
  };

  const navigateAfterPayment = (section: 'compras' | 'membresias') => {
    const url = new URL(makeTabUrl(window.location.href, 'perfil'), window.location.origin);
    if (section === 'membresias') url.searchParams.set('profile_section', 'membresias');
    else url.searchParams.delete('profile_section');
    for (const key of ['paypal_demo', 'token', 'PayerID']) url.searchParams.delete(key);
    window.history.replaceState({ beatcloudTab: 'perfil' }, '', `${url.pathname}${url.search}${url.hash}`);
    setActiveResourceFilter('all');
    setSelectedTrackId(null);
    setViewedProfileUsername(null);
    setProfileSection(section);
    setCurrentTab('perfil');
  };

  useEffect(() => {
    if (isSwitchingAccount || currentUser?.role !== 'artista' || !paymentReturnReady || !paymentReceipt || paymentReceipt.owner_id !== currentUser.id) return;
    const key = `${currentUser.id}:${paymentReceipt.buy_order}`;
    if (routedWebpay.current === key) return;
    routedWebpay.current = key;
    navigateAfterPayment('compras');
  }, [isSwitchingAccount, currentUser?.id, currentUser?.role, paymentReturnReady, paymentReceipt]);

  useEffect(() => {
    if (isSwitchingAccount || currentUser?.role !== 'artista' || !membershipPaymentReceipt || membershipPaymentReceipt.ownerId !== currentUser.id) return;
    const key = `subscription:${currentUser.id}:${membershipPaymentReceipt.transactionId}`;
    if (routedWebpay.current === key) return;
    routedWebpay.current = key;
    navigateAfterPayment('membresias');
  }, [isSwitchingAccount, currentUser?.id, currentUser?.role, membershipPaymentReceipt]);

  useEffect(() => {
    setSandboxConfirmation(null);
  }, [currentUser?.id, isSwitchingAccount]);

  const finishSandbox = (confirmation: ConfirmedSandboxPayment) => {
    if (isSwitchingAccount || currentUser?.role !== 'artista' || currentUser.id !== confirmation.ownerId) return;
    clearPaymentNotice();
    setSandboxConfirmation(confirmation);
    navigateAfterPayment(confirmation.kind === 'CART' ? 'compras' : 'membresias');
  };
  const ownSandbox = !isSwitchingAccount && currentUser?.role === 'artista' && sandboxConfirmation?.ownerId === currentUser.id ? sandboxConfirmation : null;
  const ownWebpay = !isSwitchingAccount && currentUser?.role === 'artista' && paymentReturnReady && paymentReceipt?.owner_id === currentUser.id ? paymentReceipt : null;
  const ownMembership = !isSwitchingAccount && currentUser?.role === 'artista' && membershipPaymentReceipt?.ownerId === currentUser.id ? membershipPaymentReceipt : null;
  const accessNotice = getProtectedSectionNotice(currentTab === 'perfil' && profileSection === 'membresias' ? 'membresias' : currentTab, currentUser?.role);
  const selectArtistTab = (tab: 'compras' | 'favoritos' | 'membresias') => {
    if (isSwitchingAccount || currentUser?.role !== 'artista') return;
    handleNavigateTab(tab === 'compras' ? 'perfil' : tab);
  };

  return (
    <div className="min-h-screen bg-[#0a0c10] text-zinc-100 flex flex-row font-['Plus_Jakarta_Sans',sans-serif]">
      {/* Studio Left Sidebar */}
      <Sidebar
        currentTab={artistSidebarTab(currentTab, profileSection, currentUser?.role)}
        setCurrentTab={handleNavigateTab}
        onOpenAuth={handleOpenAuth}
        onOpenUpload={handleOpenUpload}
        isMobileOpen={isMobileMenuOpen}
        onCloseMobile={() => setIsMobileMenuOpen(false)}
      />

      {/* Main App Workspace */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden">
        {/* TopBar */}
        <TopBar
          currentTab={currentTab}
          setCurrentTab={handleNavigateTab}
          onOpenAuth={handleOpenAuth}
          onOpenAccountDeletion={() => setAccountDeletionOpen(true)}
          onOpenUpload={handleOpenUpload}
          onToggleMobileMenu={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
        />
        <BackendStatusBanner />
      <div aria-label="Notificaciones" className="fixed right-4 top-20 z-[100] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite" aria-relevant="additions">
        {notifications.map((notification) => (
          <div
            key={notification.id}
            role={notification.kind === 'error' ? 'alert' : 'status'}
            className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-sm shadow-xl ${notification.kind === 'error' ? 'border-rose-400/40 bg-[#211116] text-rose-100' : 'border-emerald-400/40 bg-[#101e19] text-emerald-100'}`}
          >
            <span>{notification.message}</span>
            <button type="button" onClick={() => dismissNotification(notification.id)} aria-label="Cerrar notificación" className="shrink-0 rounded p-1 hover:bg-white/10">
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>

        {/* Dynamic Main Views Container */}
        <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 pt-4 pb-28">
          <React.Suspense fallback={<div role="status" className="p-6 text-zinc-400">Cargando sección...</div>}>
          <PayPalPendingOrder onComplete={finishSandbox} />
          <SubscriptionFineReturn ownerId={currentUser?.role === 'productor' ? currentUser.id : null} onLogin={()=>handleOpenAuth('login')} onProfile={()=>handleNavigateTab('perfil')} />
          {authNotice && (
            <div role="alert" className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/40 bg-zinc-900 p-4 text-sm text-amber-100">
              <span>{authNotice}</span>
              <button type="button" className="rounded-lg bg-amber-400 px-3 py-2 font-bold text-zinc-950" onClick={() => {
                clearAuthNotice();
                handleOpenAuth('login');
              }}>Iniciar sesión</button>
            </div>
          )}
          {paymentNotice && !ownWebpay && (
            <div
              role="status"
              className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 text-sm text-amber-100"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-3">
                <span>{paymentNotice}</span>
                {paymentReceipt && (
                  <WebpayReceipt receipt={paymentReceipt} />
                )}
                {paymentReturnReady && currentUser?.role === 'artista' && (
                  <button
                    type="button"
                    onClick={() => {
                      handleNavigateTab('perfil');
                      clearPaymentNotice();
                    }}
                    className="w-fit shrink-0 rounded-lg bg-amber-400 px-3 py-2 text-xs font-bold text-zinc-950 hover:bg-amber-300"
                  >
                    Ir a mis compras y descargas
                  </button>
                )}
              </div>
              <button type="button" onClick={clearPaymentNotice} aria-label="Cerrar aviso de pago">
                <X className="h-4 w-4" />
              </button>
            </div>
          )}
          {accessNotice && (
            <div role="status" className="rounded-2xl border border-zinc-700 bg-zinc-900 p-6 text-zinc-200">
              <h2 className="text-lg font-bold mb-2">{accessNotice.title}</h2>
              <p className="text-sm text-zinc-400">{accessNotice.description}</p>
              <div className="mt-4 flex flex-wrap gap-3">
                {accessNotice.requiresLogin && (
                  <>
                    <button
                      type="button"
                      onClick={() => handleOpenAuth('login')}
                      className="rounded-lg bg-amber-400 px-4 py-2 font-bold text-zinc-950 hover:bg-amber-300"
                    >
                      Iniciar sesión
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOpenAuth('register')}
                      className="rounded-lg border border-zinc-600 px-4 py-2 font-bold text-zinc-100 hover:bg-zinc-800"
                    >
                      Crear cuenta
                    </button>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => handleNavigateTab('descubrir')}
                  className="rounded-lg border border-zinc-600 px-4 py-2 font-bold text-zinc-100 hover:bg-zinc-800"
                >
                  Volver al inicio
                </button>
              </div>
            </div>
          )}
          {(currentTab === 'descubrir' || currentTab === 'inicio') && (
            <DiscoverPage
              onNavigateCatalog={(resource) => handleNavigateTab('catalogo', resource)}
              onOpenTrackDetail={handleOpenTrackDetail}
              onOpenProducerProfile={handleOpenProducerProfile}
            />
          )}

          {currentTab === 'catalogo' && (
            <CatalogPage
              onSelectResource={(resource) => handleNavigateTab('catalogo', resource === 'all' ? undefined : resource)}
              onOpenTrackDetail={handleOpenTrackDetail}
              onOpenProducerProfile={handleOpenProducerProfile}
            />
          )}

          {currentTab === 'carrito' && currentUser && (
            <CartPage
              onNavigateCatalog={() => handleNavigateTab('catalogo')}
              onOpenTrackDetail={handleOpenTrackDetail}
            />
          )}

          {currentTab === 'usuarios' && (
            <UsersCatalogPage onSelectUser={handleSelectCommunityUser} />
          )}

          {currentTab === 'sobre_nosotros' && <AboutPage />}

          {/* Current Logged-in User Profile */}
          {currentTab === 'perfil' && currentUser && !accessNotice && (
            currentUser?.role === 'productor' ? (
              <ProducerProfilePage
                initialTab="beats"
                onOpenTrackDetail={handleOpenTrackDetail}
                onOpenUploadModal={handleOpenUpload}
                onEditTrack={handleEditTrack}
              />
            ) : (
              <ArtistProfilePage
                key={`${currentUser.id}:${profileSection}`}
                initialTab={profileSection}
                onSelectTab={selectArtistTab}
                purchaseConfirmation={ownWebpay ? <PaymentConfirmation provider="Webpay (Transbank)" reference={ownWebpay.buy_order} amount={Number(ownWebpay.amount)} date={ownWebpay.fulfilled_at} onClose={clearPaymentNotice} /> : ownSandbox?.kind === 'CART' ? <PaymentConfirmation provider="PayPal Sandbox" reference={ownSandbox.orderId} amount={ownSandbox.amountClp} test onClose={() => setSandboxConfirmation(null)} /> : undefined}
                membershipConfirmation={ownMembership ? <PaymentConfirmation provider="Webpay (Transbank)" reference={ownMembership.reference} amount={ownMembership.amount} date={ownMembership.date} membership onClose={clearPaymentNotice} /> : ownSandbox?.kind === 'SUBSCRIPTION' ? <PaymentConfirmation provider="PayPal Sandbox" reference={ownSandbox.orderId} amount={ownSandbox.amountClp} test membership onClose={() => setSandboxConfirmation(null)} /> : undefined}
                onOpenTrackDetail={handleOpenTrackDetail}
                onNavigateCatalog={() => handleNavigateTab('catalogo')}
              />
            )
          )}

          {/* Producer Sales View */}
          {currentTab === 'ventas' && currentUser?.role === 'productor' && (
            <ProducerProfilePage
              initialTab="ventas"
              onOpenTrackDetail={handleOpenTrackDetail}
              onOpenUploadModal={handleOpenUpload}
              onEditTrack={handleEditTrack}
            />
          )}

          {/* Artist Favorites View */}
          {currentTab === 'favoritos' && currentUser?.role === 'artista' && (
            <ArtistProfilePage
              key={`${currentUser.id}:favoritos`}
              initialTab="favoritos"
              onSelectTab={selectArtistTab}
              onOpenTrackDetail={handleOpenTrackDetail}
              onNavigateCatalog={() => handleNavigateTab('catalogo')}
            />
          )}

          {/* External Viewed Profile */}
          {currentTab === 'perfil_externo' && viewedProfile && (
            viewedProfile.role === 'productor' ? (
              <ProducerProfilePage
                producerId={viewedProfile.id}
                onOpenTrackDetail={handleOpenTrackDetail}
                onOpenUploadModal={handleOpenUpload}
                onEditTrack={handleEditTrack}
              />
            ) : (
              <ArtistProfilePage
                artistId={viewedProfile.id}
                onOpenTrackDetail={handleOpenTrackDetail}
                onNavigateCatalog={() => handleNavigateTab('catalogo')}
              />
            )
          )}
          {currentTab === 'perfil_externo' && !viewedProfile && (
            <div
              role="status"
              className="rounded-2xl border border-zinc-700 bg-zinc-900 p-6 text-zinc-200"
            >
              <h2 className="text-lg font-bold mb-2">
                Perfil no disponible
              </h2>
              <p className="text-sm text-zinc-400">
                No pudimos encontrar este perfil entre los usuarios cargados.
                Comprueba el enlace y la conexión con el servidor.
              </p>
              <button
                type="button"
                className="mt-4 rounded-lg bg-amber-400 px-4 py-2 font-bold text-zinc-950"
                onClick={() => handleNavigateTab('usuarios')}
              >
                Ver comunidad
              </button>
            </div>
          )}
          </React.Suspense>
        </main>
      </div>

      {/* Track Detail Modal */}
      <DeferredModal open={selectedTrackId !== null} onClose={handleCloseTrackDetail}>
        <TrackDetailModal
          trackId={selectedTrackId}
          onClose={handleCloseTrackDetail}
          onOpenProducerProfile={handleOpenProducerProfile}
        />
      </DeferredModal>

      {/* Upload Track Modal with Acoustic Analyzer Fallback */}
      <DeferredModal open={uploadModalOpen} onClose={() => setUploadModalOpen(false)}>
        <UploadTrackModal
          isOpen={uploadModalOpen}
          onClose={() => setUploadModalOpen(false)}
          trackToEdit={trackToEdit}
        />
      </DeferredModal>

      {/* Auth Modal */}
      <DeferredModal open={authModalOpen} onClose={() => setAuthModalOpen(false)}>
        <AuthModal
          isOpen={authModalOpen}
          mode={authMode}
          onClose={() => setAuthModalOpen(false)}
          onSwitchMode={(mode) => setAuthMode(mode)}
        />
      </DeferredModal>
      <DeferredModal open={accountDeletionOpen} onClose={() => setAccountDeletionOpen(false)}>
        <AccountDeletionModal
          isOpen={accountDeletionOpen}
          onClose={() => setAccountDeletionOpen(false)}
        />
      </DeferredModal>

      {/* Global Persistent Audio Player */}
      <GlobalAudioPlayer onOpenTrackDetail={handleOpenTrackDetail} />
    </div>
  );
};
