import { TrackCover } from './TrackCover';
import React, { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { Track } from '../types';
import { getResourceBadgeInfo } from '../utils/resourceHelpers';
import {
  X,
  Play,
  Pause,
  ShoppingCart,
  Download,
  Heart,
  MessageSquare,
  Trash2,
  Send,
  ExternalLink,
  ShieldCheck,
  Disc3,
  Clock,
  Layers,
  Sparkles,
  Lock,
  Mic2,
  FileText,
  CheckCircle2,
  Scale,
} from 'lucide-react';
import { AcademicReceiptModal } from './AcademicReceiptModal';
import { LicenseCertificateModal } from './LicenseCertificateModal';
import type { LicenseContract } from '../types';
import DjangoApi from '../api/django.service';
import { mapLicense, mapTrack } from '../api/mappers';

interface TrackDetailModalProps {
  trackId: string | null;
  onClose: () => void;
  onOpenProducerProfile: (producerId: string) => void;
}

export const TrackDetailModal: React.FC<TrackDetailModalProps> = ({
  trackId,
  onClose,
  onOpenProducerProfile,
}) => {
  const {
    tracks,
    users,
    playTrack,
    getTrackPlaybackDuration,
    activeTrack,
    isPlaying,
    currentTime,
    duration,
    seekAudio,
    toggleLike,
    pendingLikeTrackIds,
    addToCart,
    claimFreeTrack,
    downloadAuditionDemo,
    generateLicenseForTrack,
    addComment,
    deleteComment,
    refreshTrackComments,
    configuredMode,
    currentUser,
    isSwitchingAccount,
  } = useApp();

  const [commentText, setCommentText] = useState('');
  const [stemsDownloadError, setStemsDownloadError] = useState<string | null>(null);
  const [commentsError, setCommentsError] = useState<string | null>(null);
  const [downloadSuccess, setDownloadSuccess] = useState(false);
  const [auditionSuccess, setAuditionSuccess] = useState(false);
  const [certificateModalOpen, setCertificateModalOpen] = useState(false);
  const [viewingContract, setViewingContract] = useState<LicenseContract | null>(null);
  const [academicSelection, setAcademicSelection] = useState<{
    owner: string;
    trackId: string;
  } | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const [privateTrack, setPrivateTrack] = useState<Track | null>(null);
  const [privateIsPurchased, setPrivateIsPurchased] = useState(false);
  const [privateLoadState, setPrivateLoadState] =
    useState<'idle' | 'loading' | 'error'>('idle');


  useEffect(() => {
    if (
      !trackId ||
      configuredMode !== 'hybrid' ||
      !trackId.startsWith('dj-') ||
      !currentUser
    ) {
      setPrivateTrack(null);
      setPrivateIsPurchased(false);
      setPrivateLoadState('idle');
      return;
    }

    const numericId = Number(trackId.slice(3));

    if (!Number.isSafeInteger(numericId) || numericId <= 0) {
      setPrivateTrack(null);
      setPrivateIsPurchased(false);
      setPrivateLoadState('error');
      return;
    }

    let cancelled = false;

    setPrivateTrack(null);
    setPrivateIsPurchased(false);
    setPrivateLoadState('loading');

    // Django verifica que el usuario tenga acceso autorizado.
    void DjangoApi.track(numericId)
      .then((detail) => {
        if (cancelled) return;

        setPrivateTrack({
          ...mapTrack(detail, {
            isPurchased: detail.is_purchased === true,
          }),
          isRetired: detail.is_retired === true,
        });
        setPrivateIsPurchased(detail.is_purchased === true);
        setPrivateLoadState('idle');
      })
      .catch(() => {
        if (cancelled) return;

        setPrivateTrack(null);
        setPrivateIsPurchased(false);
        setPrivateLoadState('error');
      });

    return () => {
      cancelled = true;
    };
  }, [trackId, configuredMode, currentUser?.id]);

  useEffect(() => {
    if (!trackId?.startsWith('dj-') || configuredMode !== 'hybrid') return;
    setCommentsError(null);
    refreshTrackComments(trackId).catch(() =>
      setCommentsError('No se pudieron cargar los comentarios.'),
    );
    // Load once per opened track; context updates must not restart the request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trackId, configuredMode]);

  useEffect(() => {
    setAcademicSelection(null);
  }, [trackId, currentUser?.id, isSwitchingAccount]);

  if (!trackId) return null;

  const track = (
    currentUser && privateTrack?.id === trackId
      ? privateTrack
      : undefined
  ) ?? tracks.find((t) => t.id === trackId);

  if (!track) {
    const unavailable = privateLoadState === 'error'
      || configuredMode !== 'hybrid'
      || !trackId.startsWith('dj-')
      || !currentUser;

    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4">
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Detalle de pista"
          className="w-full max-w-md rounded-2xl border border-zinc-700 bg-[#0e111a] p-6 text-center"
        >
          <p role={unavailable ? 'alert' : 'status'} className="text-sm text-zinc-200">
            {unavailable
              ? 'Esta pista no está disponible para tu cuenta.'
              : 'Cargando detalles de la pista...'}
          </p>
          <button
            type="button"
            onClick={onClose}
            className="mt-5 rounded-xl bg-zinc-800 px-5 py-2 text-sm text-white"
          >
            Cerrar
          </button>
        </div>
      </div>
    );
  }

  const producer = users.find((u) => u.id === track.producerId);
  const isThisTrack = activeTrack?.id === track.id;
  const isThisPlaying = isPlaying && isThisTrack;

  const playbackDuration =
    isThisTrack && Number.isFinite(duration) && duration > 0
      ? duration
      : getTrackPlaybackDuration(track);

  const playbackTime =
    isThisTrack && Number.isFinite(currentTime)
      ? Math.max(0, Math.min(currentTime, playbackDuration))
      : 0;
  const isLiked = currentUser?.likedTrackIds.includes(track.id);
  const isPurchased = Boolean(
    currentUser?.purchasedTrackIds.includes(track.id)
    || (privateTrack?.id === track.id && privateIsPurchased)
  );
  const isRetired = track.isRetired === true;
  // Regla de negocio "Punto Medio": un beat de pago puede ofrecer la maqueta
  // de composición si el productor activó allowFreeDownload al subirlo.
  const canDownloadAuditionDemo = !isRetired && !isPurchased && (track.isFree || track.price === 0 ? false : track.allowFreeDownload === true);
  const badge = getResourceBadgeInfo(track.resourceType);

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `${m}:${s < 10 ? '0' : ''}${s}`;
  };

  const handleSendComment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    addComment(track.id, commentText);
    setCommentText('');
  };

  const handleDownloadFree = async () => {
    setDownloadError(null);
    if (configuredMode !== 'hybrid' || !track.id.startsWith('dj-')) {
      setDownloadError('Las descargas requieren conexión con BeatsCloud.');
      return;
    }
    try {
      const claimed = await claimFreeTrack(track.id);
      if (!claimed) throw new Error('Inicia sesión para reclamar esta pista gratuita.');
      await DjangoApi.downloadTrack(Number(track.id.slice(3)), track.title);
      setDownloadSuccess(true);
      setTimeout(() => setDownloadSuccess(false), 3000);
    } catch (error) {
      setDownloadError((error as Error).message);
    }
  };

  const handleDownload = async () => {
    setDownloadError(null);
    if (configuredMode !== 'hybrid' || !track.id.startsWith('dj-')) {
      setDownloadError('Las descargas requieren conexión con BeatsCloud.');
      return;
    }
    try {
      await DjangoApi.downloadTrack(Number(track.id.slice(3)), track.title);
      setDownloadSuccess(true);
      setTimeout(() => setDownloadSuccess(false), 3000);
    } catch (error) {
      setDownloadError((error as Error).message);
    }
  };

  const handleOpenLicense = async () => {
    setDownloadError(null);

    if (isSwitchingAccount) return;

    if (configuredMode === 'hybrid' &&
        currentUser?.academicPurchasedTrackIds?.includes(track.id)) {
      setAcademicSelection({
        owner: currentUser.id,
        trackId: track.id,
      });
      return;
    }
    if (configuredMode === 'hybrid' && track.id.startsWith('dj-')) {
      try {
        const license = await DjangoApi.license(Number(track.id.slice(3)));
        setViewingContract(mapLicense(license));
      } catch (error) {
        setDownloadError((error as Error).message);
        return;
      }
    } else {
      setViewingContract(generateLicenseForTrack(track));
    }
    setCertificateModalOpen(true);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/85 backdrop-blur-md animate-in fade-in duration-150">
      <div className="relative w-full max-w-4xl max-h-[90vh] bg-[#0e111a] border border-[#1f2538] rounded-3xl shadow-2xl overflow-y-auto">
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-4 right-4 z-20 w-9 h-9 rounded-full bg-zinc-900/80 hover:bg-zinc-800 text-zinc-300 hover:text-white flex items-center justify-center border border-zinc-700 transition-colors"
        >
          <X className="w-4 h-4" />
        </button>

        {/* Modal Header */}
        <div className="relative p-6 sm:p-8 bg-gradient-to-br from-[#131623] via-[#10131e] to-[#0c0e15] border-b border-[#1b2030]">
          <div className="flex flex-col sm:flex-row gap-6 items-start sm:items-center">
            {/* Big Cover */}
            <div className="relative w-36 h-36 sm:w-44 sm:h-44 rounded-2xl overflow-hidden shadow-2xl flex-shrink-0 group bg-zinc-800 border border-zinc-700">
              <TrackCover
                resourceType={track.resourceType} src={track.coverUrl}
                alt={track.title}
                className="w-full h-full object-cover"
              />
              <button
                onClick={() => playTrack(track)}
                className="absolute inset-0 m-auto w-14 h-14 rounded-full bg-amber-400 text-zinc-950 flex items-center justify-center shadow-2xl transition-transform hover:scale-110"
              >
                {isThisPlaying ? (
                  <Pause className="w-6 h-6 fill-current" />
                ) : (
                  <Play className="w-6 h-6 fill-current ml-0.5" />
                )}
              </button>

              {isPurchased && (
                <span className="absolute top-2 left-2 text-[10px] font-black uppercase tracking-wider bg-emerald-600 text-white px-2 py-0.5 rounded shadow">
                  Comprado
                </span>
              )}
            </div>

            {/* Track Info */}
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[10px] font-mono font-bold uppercase border ${badge.badgeClass}`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${badge.dotColor}`} />
                  <span>{badge.label}</span>
                </span>
                <span className="px-2 py-0.5 rounded-md text-[10px] font-mono font-bold bg-zinc-800 text-zinc-300">
                  {track.genre}
                </span>
                <span className="text-xs font-mono text-zinc-400">
                  {track.bpm} BPM · {track.scaleKey}
                </span>
              </div>

              <h1 className="text-2xl sm:text-3xl font-black text-white tracking-tight mb-1">
                {track.title}
              </h1>
              {isRetired && (
                <p
                  role="status"
                  className="mb-3 mt-2 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-xs font-semibold text-amber-200"
                >
                  Track retirado del catálogo. Las compras anteriores
                  conservan sus derechos de acceso.
                </p>
              )}

              {/* Producer quick link */}
              <div
                onClick={() => {
                  onOpenProducerProfile(track.producerId);
                }}
                className="flex items-center gap-2 text-zinc-300 hover:text-amber-400 cursor-pointer w-fit mb-4 transition-colors"
              >
                <img
                  src={track.producerAvatar}
                  alt={track.producerName}
                  className="w-5 h-5 rounded-full object-cover ring-1 ring-amber-400/30"
                />
                <span className="text-xs font-bold">{track.producerName}</span>
                <ExternalLink className="w-3 h-3 text-zinc-500" />
              </div>

              {/* Price & Action Row */}
              <div className="flex flex-wrap items-center gap-3">
                <div className="bg-[#151926] border border-[#23283b] px-4 py-2 rounded-xl">
                  <span className="text-[10px] text-zinc-400 block uppercase font-mono font-bold">
                    Precio de la pista
                  </span>
                  {track.isFree || track.price === 0 ? (
                    <span className="text-lg font-black text-emerald-400 font-mono">
                      GRATIS ($0 CLP)
                    </span>
                  ) : (
                    <span className="text-lg font-black text-amber-400 font-mono">
                      ${track.price.toLocaleString('es-CL')} CLP
                    </span>
                  )}
                </div>

                {isRetired && !isPurchased ? (
                  <span className="rounded-xl border border-zinc-600 bg-zinc-800 px-4 py-3 text-xs font-bold text-zinc-300">
                    No disponible para nuevas compras
                  </span>
                ) : !isPurchased ? (
                  track.isFree || track.price === 0 ? (
                    <button
                      onClick={() => void handleDownloadFree()}
                      className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-black px-5 py-3 rounded-xl text-xs transition-all shadow-md shadow-emerald-500/20 hover:scale-102"
                    >
                      <Download className="w-4 h-4 stroke-[2.5]" />
                      <span>{downloadSuccess ? '¡Descargado!' : 'Descargar Beat Gratis'}</span>
                    </button>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2.5">
                      <button
                        onClick={() => addToCart(track)}
                        className="flex items-center gap-2 bg-amber-400 hover:bg-amber-300 text-zinc-950 font-black px-5 py-3 rounded-xl text-xs transition-all shadow-md shadow-amber-400/20 hover:scale-102"
                      >
                        <ShoppingCart className="w-4 h-4" />
                        <span>Comprar pista</span>
                      </button>

                      {/* Sweet spot action: Writing / Audition demo (solo si el productor la habilitó) */}
                      {canDownloadAuditionDemo && (
                        <button
                          onClick={() => {
                            void downloadAuditionDemo(track).then(() => {
                              setAuditionSuccess(true);
                              setTimeout(() => setAuditionSuccess(false), 3000);
                            }).catch((error) => setDownloadError((error as Error).message));
                          }}
                          className="flex items-center gap-2 bg-zinc-800 hover:bg-zinc-700 text-zinc-200 hover:text-white font-bold px-4 py-3 rounded-xl text-xs border border-zinc-700 transition-colors"
                          title="Descarga el preview disponible de esta pista"
                        >
                          <Mic2 className="w-4 h-4 text-amber-400" />
                          <span>{auditionSuccess ? '¡Preview descargado!' : 'Descargar preview'}</span>
                        </button>
                      )}
                    </div>
                  )
                ) : (
                  <div className="flex flex-wrap items-center gap-2.5">
                    <button
                      onClick={() => void handleDownload()}
                      className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-black px-5 py-3 rounded-xl text-xs transition-all shadow-md shadow-emerald-500/20"
                    >
                      <Download className="w-4 h-4" />
                      <span>{downloadSuccess ? '¡Descargado!' : 'Descargar archivo de audio'}</span>
                    </button>

                    <button
                      onClick={() => void handleOpenLicense()}
                      className="flex items-center gap-2 bg-[#161a29] hover:bg-[#1e2338] text-amber-300 border border-amber-400/30 font-bold px-4 py-3 rounded-xl text-xs transition-colors"
                    >
                      <FileText className="w-4 h-4 text-amber-400" />
                      <span>Ver comprobante de compra</span>
                    </button>
                  </div>
                )}
                {downloadError && <p role="alert" className="mt-3 text-xs text-rose-400">{downloadError}</p>}

                <button
                  disabled={pendingLikeTrackIds.includes(track.id)}
                  onClick={() => void toggleLike(track.id)}
                  className={`flex items-center gap-2 px-4 py-3 rounded-xl border text-xs font-bold transition-colors ${
                    isLiked
                      ? 'border-rose-500/50 bg-rose-500/10 text-rose-400'
                      : 'border-zinc-800 bg-[#151926] text-zinc-300 hover:text-white'
                  }`}
                  title={pendingLikeTrackIds.includes(track.id) ? 'Guardando favorito…' : 'Me gusta'}
                >
                  <Heart className={`w-3.5 h-3.5 ${isLiked ? 'fill-current' : ''}`} />
                  <span>{track.likesCount} Likes</span>
                </button>
              </div>

              {/* Security & Sweet Spot (Punto Medio) Explainer Banner */}
              {!isRetired && !isPurchased && !track.isFree && track.price > 0 && (
                <div className="mt-3.5 p-3.5 rounded-2xl bg-gradient-to-r from-amber-500/10 via-[#141724] to-[#121522] border border-amber-500/25 text-xs text-zinc-300 space-y-2">
                  <div className="flex items-center gap-2 text-amber-300 font-bold font-mono">
                    <Scale className="w-4 h-4 text-amber-400 flex-shrink-0" />
                    <span>El Punto Medio BeatsCloud (Practicalidad vs Seguridad):</span>
                  </div>
                  <p className="text-[11px] leading-relaxed text-zinc-300">
                    <strong>1. Para cantar y probar:</strong> Descarga la <em>Maqueta de Composición</em> para grabar tus voces en tu DAW o teléfono y comprobar si tu estilo calza con el beat.<br />
                    <strong>2. Para comprar:</strong> agrega la pista al carrito.
                  </p>
                </div>
              )}

              {isPurchased && (
                <div className="mt-3.5 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <ShieldCheck className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                    <span>
                      <strong>Compra registrada:</strong> Ya puedes descargar el archivo disponible para esta pista.
                    </span>
                  </div>
                  <button
                    onClick={() => void handleOpenLicense()}
                    className="text-xs font-mono font-bold text-amber-400 hover:text-amber-300 underline flex-shrink-0"
                  >
                    Ver comprobante
                  </button>
                </div>
              )}

              {!isRetired && (track.isFree || track.price === 0) && !isPurchased && (
                <div className="mt-3.5 p-3 rounded-xl bg-sky-500/10 border border-sky-500/20 text-xs text-sky-200 flex items-center gap-2.5">
                  <Sparkles className="w-4 h-4 text-sky-400 flex-shrink-0" />
                  <span>
                    <strong>Pista gratuita:</strong> Consulta al productor las condiciones de uso de esta pista.
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* Interactive Live Waveform scrubber bar inside modal */}
          <div className="mt-6 pt-5 border-t border-[#1b2030]">
            <div className="flex items-center justify-between text-xs text-zinc-400 font-mono mb-2">
              <span className="font-bold text-amber-400">
                {isThisPlaying ? 'Reproduciendo vista previa en vivo' : 'Haz clic para escuchar'}
              </span>
              <span>
                {formatTime(playbackTime)} / {formatTime(playbackDuration)}
              </span>
            </div>

            <div className="flex items-center gap-1 h-12 bg-black/50 rounded-xl px-4 border border-[#1f2538]">
              {Array.from({ length: 48 }).map((_, i) => {
                const isActive = isThisTrack && playbackDuration > 0 && (playbackTime / playbackDuration) * 48 > i;
                const dynamicHeight = isThisPlaying
                  ? Math.sin(currentTime * 3 + i * 0.4) * 35 + 45
                  : Math.sin(i * 0.5) * 20 + 35;

                return (
                  <button
                    key={i}
                    onClick={() => {
                      if (playbackDuration <= 0) return;
                      if (!isThisTrack) playTrack(track);
                      seekAudio((i / 48) * playbackDuration);
                    }}
                    className="flex-1 h-full flex items-center justify-center focus:outline-none group py-1"
                    title={`Ir al ${Math.round((i / 48) * 100)}%`}
                  >
                    <div
                      className={`w-full rounded-full transition-all duration-150 ${
                        isActive
                          ? 'bg-amber-400 group-hover:bg-amber-300'
                          : 'bg-zinc-700 group-hover:bg-zinc-500'
                      }`}
                      style={{ height: `${Math.max(15, dynamicHeight)}%` }}
                    />
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Modal Body */}
        <div className="p-6 sm:p-8 grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Left Column: Description & Specs */}
          <div className="md:col-span-2 space-y-5">
            <div>
              <h3 className="text-sm font-bold text-white mb-2 font-mono uppercase">
                Descripción & Características
              </h3>
              <p className="whitespace-pre-wrap break-words text-xs text-zinc-300 leading-relaxed bg-[#121520] p-4 rounded-xl border border-[#1b2030]">
                {track.description?.trim() || 'Este track no tiene descripción'}
              </p>
            </div>

            {/* Technical Specs */}
            <div>
              <h3 className="text-sm font-bold text-white mb-3 font-mono uppercase">
                Ficha Técnica
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="bg-[#121520] p-3 rounded-xl border border-[#1b2030]">
                  <span className="text-[10px] text-zinc-400 block font-mono font-semibold">TEMPO</span>
                  <span className="text-xs font-bold text-white font-mono">{track.bpm} BPM</span>
                </div>
                <div className="bg-[#121520] p-3 rounded-xl border border-[#1b2030]">
                  <span className="text-[10px] text-zinc-400 block font-mono font-semibold">TONALIDAD</span>
                  <span className="text-xs font-bold text-white font-mono">{track.scaleKey}</span>
                </div>
                <div className="bg-[#121520] p-3 rounded-xl border border-[#1b2030]">
                  <span className="text-[10px] text-zinc-400 block font-mono font-semibold">MOOD</span>
                  <span className="text-xs font-bold text-white">{track.mood || 'Oscuro'}</span>
                </div>
                <div className="bg-[#121520] p-3 rounded-xl border border-[#1b2030]">
                  <span className="text-[10px] text-zinc-400 block font-mono font-semibold">STEMS</span>
                  <span className="text-xs font-bold text-amber-400">
                    {track.hasStems ? 'Incluidos' : 'No'}
                  </span>
                  {track.hasStems && track.id.startsWith('dj-') && (
                    <button
                      type="button"
                      onClick={async () => {
                        setStemsDownloadError(null);
                        try {
                          await DjangoApi.downloadStems(
                            Number(track.id.slice(3)),
                            track.title,
                          );
                        } catch (error) {
                          setStemsDownloadError(
                            error instanceof Error ? error.message : 'No se pudieron descargar los STEMS.'
                          );
                        }
                      }}
                      className="mt-2 w-full rounded-xl border border-amber-400/40 bg-amber-400/10 hover:bg-amber-400/20 text-amber-300 font-bold px-3 py-2 text-xs transition-colors"
                    >
                      Descargar archivos STEMS
                    </button>
                  )}
                  {stemsDownloadError && (
                    <p role="alert" className="mt-2 text-xs text-rose-400">
                      {stemsDownloadError}
                    </p>
                  )}
                </div>
              </div>
            </div>

            {/* Comments Thread */}
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2 mb-3 font-mono uppercase">
                <MessageSquare className="w-3.5 h-3.5 text-amber-400" />
                <span>Comentarios ({track.comments.length})</span>
              </h3>

              <form onSubmit={handleSendComment} className="flex gap-2 mb-3">
                <input
                  type="text"
                  placeholder={
                    currentUser
                      ? 'Escribe tu comentario sobre este beat...'
                      : 'Inicia sesión para comentar'
                  }
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  disabled={!currentUser}
                  className="flex-1 bg-[#121520] border border-[#23283b] rounded-xl px-3 py-2 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-amber-400 disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={!currentUser || !commentText.trim()}
                  className="bg-amber-400 hover:bg-amber-300 disabled:opacity-50 text-zinc-950 font-bold px-3 py-2 rounded-xl text-xs transition-colors flex items-center gap-1.5"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>Publicar</span>
                </button>
              </form>

              <div className="space-y-2">
                {commentsError && (
                  <p role="alert" className="text-xs text-rose-300">{commentsError}</p>
                )}
                {track.comments.length === 0 ? (
                  <p className="text-xs text-zinc-500 italic py-2">
                    Aún no hay comentarios. ¡Sé el primero en opinar!
                  </p>
                ) : (
                  track.comments.map((comm) => (
                    <div
                      key={comm.id}
                      className="bg-[#121520] p-3 rounded-xl border border-[#1b2030] flex items-start justify-between gap-3"
                    >
                      <div className="flex items-start gap-2.5">
                        <img
                          src={comm.userAvatar}
                          alt={comm.username}
                          className="w-7 h-7 rounded-full object-cover ring-1 ring-zinc-700"
                        />
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-bold text-white">@{comm.username}</span>
                            <span className="text-[10px] text-zinc-500">{comm.createdAt}</span>
                          </div>
                          <p className="text-xs text-zinc-300 mt-0.5">{comm.content}</p>
                        </div>
                      </div>

                      {currentUser?.id === comm.userId && (
                        <button
                          onClick={() => deleteComment(track.id, comm.id)}
                          className="text-zinc-500 hover:text-rose-400 transition-colors p-1"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Right Column: Producer Mini Card */}
          <div>
            <div className="bg-[#121520] p-5 rounded-2xl border border-[#1b2030] sticky top-4">
              <span className="text-[10px] font-bold text-amber-400 uppercase tracking-widest block mb-3 font-mono">
                Productor Verificado
              </span>

              <div className="flex items-center gap-3 mb-3">
                <img
                  src={producer?.avatarUrl || track.producerAvatar}
                  alt={track.producerName}
                  className="w-12 h-12 rounded-xl object-cover ring-2 ring-amber-400/40"
                />
                <div>
                  <h4 className="font-bold text-white text-sm leading-tight">
                    {track.producerName}
                  </h4>
                  <p className="text-xs text-zinc-400">@{track.producerUsername}</p>
                </div>
              </div>

              <p className="text-xs text-zinc-300 leading-relaxed mb-4">
                {producer?.bio || 'Productor independiente en BeatsCloud.'}
              </p>

              <button
                onClick={() => {
                  onOpenProducerProfile(track.producerId);
                }}
                className="w-full bg-zinc-800 hover:bg-zinc-700 text-white font-bold py-2 px-3 rounded-xl text-xs transition-colors border border-zinc-700 text-center block"
              >
                Ver Catálogo del Productor
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Purchase record and verification details */}
      {academicSelection &&
        !isSwitchingAccount &&
        currentUser?.id === academicSelection.owner &&
        track.id === academicSelection.trackId && (
        <AcademicReceiptModal
          key={`${academicSelection.owner}:${academicSelection.trackId}`}
          owner={academicSelection.owner}
          trackId={Number(academicSelection.trackId.slice(3))}
          onClose={() => setAcademicSelection(null)}
        />
      )}
      <LicenseCertificateModal
        isOpen={certificateModalOpen}
        onClose={() => setCertificateModalOpen(false)}
        contract={viewingContract}
      />
    </div>
  );
};
