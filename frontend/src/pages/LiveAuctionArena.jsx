import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import gsap from 'gsap';
import {
  Award,
  Ban,
  Bot,
  CheckCircle2,
  Gavel,
  Layers,
  MessageSquare,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trophy,
  UserCheck,
  Wifi,
  WifiOff,
} from 'lucide-react';
import AuctionChatPanel from '../components/auction/AuctionChatPanel';
import CategoryNavigationPanel from '../components/auction/CategoryNavigationPanel';
import CategorySelectionModal from '../components/auction/CategorySelectionModal';
import CountdownRing from '../components/auction/CountdownRing';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import { auctionService, buildAuctionWebSocketUrl } from '../services/auctionService';
import { FRANCHISE_META } from '../theme/auroraTheme';
import { formatCurrencyCr, formatEconomy, formatNumber, formatStrikeRate, getInitials } from '../utils/formatters';

function PlayerAvatar({ player }) {
  const [imgFailed, setImgFailed] = useState(false);
  useEffect(() => {
    setImgFailed(false);
  }, [player?.player_id, player?.image_url]);

  if (player?.image_url && !imgFailed) {
    return (
      <div className="relative h-20 w-20 shrink-0 overflow-hidden rounded-2xl border border-[var(--border-accent)] bg-[var(--surface-inset)]">
        <img
          src={player.image_url}
          alt={player.full_name || player.name}
          onError={() => setImgFailed(true)}
          className="h-full w-full object-cover object-top"
        />
        <span className="absolute inset-x-0 bottom-0 bg-black/65 px-1 py-0.5 text-center font-mono text-[9px] font-semibold uppercase text-white">
          {player.previous_team}
        </span>
      </div>
    );
  }
  return (
    <div className="stadium-inset flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-2xl border border-[var(--border-accent)] font-display text-2xl font-bold text-[var(--brand-primary)]">
      {getInitials(player?.full_name || player?.name)}
      <span className="mt-0.5 font-mono text-[9px] font-semibold uppercase text-[var(--brand-gold-text)]">
        {player?.previous_team}
      </span>
    </div>
  );
}

export default function LiveAuctionArena() {
  const { roomId } = useParams();
  const navigate = useNavigate();

  const [state, setState] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [remainingSec, setRemainingSec] = useState(0);
  const [bannerEvent, setBannerEvent] = useState(null);
  const [biddingBusy, setBiddingBusy] = useState(false);
  const [recTeam, setRecTeam] = useState('');
  const [recommendations, setRecommendations] = useState(null);
  const [recLoading, setRecLoading] = useState(false);
  const [chatMessages, setChatMessages] = useState([]);
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [mobileRightTab, setMobileRightTab] = useState('chat');
  const [poolModalOpen, setPoolModalOpen] = useState(false);
  const [pendingTeamPick, setPendingTeamPick] = useState('');
  const [selectingTeam, setSelectingTeam] = useState(false);

  const mergeIncomingState = (prev, nextState, { fromBroadcast = false } = {}) => {
    if (!nextState) return prev;
    if (
      prev?.status === 'live' &&
      nextState.status === 'live' &&
      Number(nextState.unsold_round_number || 0) === Number(prev.unsold_round_number || 0) &&
      Number(nextState.bid_sequence || 0) < Number(prev.bid_sequence || 0)
    ) {
      return prev;
    }

    const prevPid = prev?.viewer?.participant_id;
    const nextPid = nextState?.viewer?.participant_id;
    const viewerPid = fromBroadcast ? prevPid || null : nextPid || prevPid;
    const liveMatch = viewerPid
      ? (nextState.participants || []).find((p) => p.participant_id === viewerPid)
      : null;

    let mergedViewer;
    if (!fromBroadcast && nextPid) {
      mergedViewer = nextState.viewer;
    } else if (prevPid) {
      mergedViewer = {
        ...(prev?.viewer || {}),
        ...(liveMatch
          ? {
              participant_id: liveMatch.participant_id,
              username: liveMatch.username,
              assigned_team: liveMatch.assigned_team,
              is_ready: liveMatch.is_ready,
            }
          : {}),
      };
    } else {
      mergedViewer = {
        ...(prev?.viewer || {}),
        ...(nextState?.viewer || {}),
        ...(liveMatch
          ? {
              participant_id: liveMatch.participant_id,
              username: liveMatch.username,
              assigned_team: liveMatch.assigned_team,
              is_ready: liveMatch.is_ready,
            }
          : {}),
      };
    }

    return {
      ...nextState,
      viewer: mergedViewer,
    };
  };

  const mergeServerChat = (serverList) => {
    if (!Array.isArray(serverList)) return;
    setChatMessages((prev) => {
      const serverIds = new Set(serverList.map((m) => m.id).filter(Boolean));
      const serverClientIds = new Set(serverList.map((m) => m.client_msg_id).filter(Boolean));
      const pendingLocal = prev.filter(
        (m) =>
          (m.delivery_status === 'sending' || m.delivery_status === 'failed') &&
          !serverIds.has(m.id) &&
          (!m.client_msg_id || !serverClientIds.has(m.client_msg_id))
      );
      return [...serverList.map((m) => ({ ...m, delivery_status: 'sent' })), ...pendingLocal];
    });
  };

  const wsRef = useRef(null);
  const resetDialogRef = useRef(null);
  const bannerRef = useRef(null);
  const bidInFlightRef = useRef(false);

  const syncRemainingFromState = (s) => {
    if (!s || s.status !== 'live' || !s.timer_ends_at) {
      setRemainingSec(s?.remaining_seconds || 0);
      return;
    }
    const endMs = new Date(s.timer_ends_at).getTime();
    const diff = Math.max(0, (endMs - Date.now()) / 1000);
    setRemainingSec(diff);
  };

  const fetchInitial = async () => {
    try {
      const s = await auctionService.getRoomState(roomId);
      setState(s);
      mergeServerChat(s.chat_messages);
      syncRemainingFromState(s);
      setError(null);
      if (s.status === 'completed') {
        navigate(`/auction/room/${encodeURIComponent(roomId)}/results`);
      }
    } catch (err) {
      setError(err.message || 'Unable to load live auction');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    let reconnectTimer = null;

    const connect = () => {
      if (!active) return;
      const ws = new WebSocket(buildAuctionWebSocketUrl(roomId));
      wsRef.current = ws;

      ws.onopen = () => setWsConnected(true);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.event === 'error' && msg.detail) {
            setError(msg.detail);
            return;
          }
          // Synchronize countdown ONLY — never trigger bids
          if (msg.event === 'timer_tick') {
            setRemainingSec(Number(msg.remaining_seconds || 0));
            return;
          }
          if (msg.event === 'chat_message' && msg.message) {
            setChatMessages((prev) => {
              const incoming = { ...msg.message, delivery_status: 'sent' };
              const idx = prev.findIndex(
                (m) =>
                  (incoming.id && m.id === incoming.id) ||
                  (incoming.client_msg_id && m.client_msg_id === incoming.client_msg_id)
              );
              if (idx >= 0) {
                const copy = [...prev];
                copy[idx] = incoming;
                return copy;
              }
              return [...prev, incoming];
            });
            return;
          }
          if (msg.event === 'chat_error') {
            if (msg.client_msg_id) {
              setChatMessages((prev) =>
                prev.map((m) =>
                  m.client_msg_id === msg.client_msg_id ? { ...m, delivery_status: 'failed' } : m
                )
              );
            }
            return;
          }
          if (msg.state) {
            setState((prev) => mergeIncomingState(prev, msg.state, { fromBroadcast: true }));
            if (Array.isArray(msg.state.chat_messages)) {
              mergeServerChat(msg.state.chat_messages);
            }
            syncRemainingFromState(msg.state);
          }
          if (msg.event === 'player_finalized' && msg.finalized) {
            setBannerEvent(msg.finalized);
            setTimeout(() => setBannerEvent(null), 3200);
            if (msg.finalized.auction_completed) {
              setTimeout(() => {
                navigate(`/auction/room/${encodeURIComponent(roomId)}/results`);
              }, 1600);
            }
          }
        } catch {
          // ignore malformed messages
        }
      };
      ws.onclose = () => {
        setWsConnected(false);
        if (active) reconnectTimer = setTimeout(connect, 2000);
      };
    };

    const bootstrapArena = async () => {
      try {
        await auctionService.ensureRoomSession(roomId);
      } catch {
        // Non-participant viewers may still watch state read-only
      }
      if (!active) return;
      await fetchInitial();
      if (active) connect();
    };

    bootstrapArena();
    return () => {
      active = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomId]);

  useEffect(() => {
    bidInFlightRef.current = false;
    setBiddingBusy(false);
  }, [roomId, state?.current_player?.player_id]);

  // Countdown timer ONLY updates the displayed remaining time — NEVER triggers bids
  useEffect(() => {
    if (!state || state.status !== 'live') return undefined;
    const iv = setInterval(() => {
      syncRemainingFromState(state);
    }, 250);
    return () => clearInterval(iv);
  }, [state]);

  useEffect(() => {
    if (!bannerEvent || !bannerRef.current) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const ctx = gsap.context(() => {
      gsap.from(bannerRef.current, {
        scale: 0.9,
        opacity: 0,
        duration: 0.35,
        ease: 'back.out(1.7)',
      });
    }, bannerRef);
    return () => ctx.revert();
  }, [bannerEvent]);

  useEffect(() => {
    if (!state) return;
    if (!recTeam) {
      const preferred = state.viewer?.assigned_team || state.teams?.[0]?.team_code || 'CSK';
      setRecTeam(preferred);
    }
  }, [state, recTeam]);

  useEffect(() => {
    if (!roomId || !recTeam || !state) return undefined;
    let active = true;
    setRecLoading(true);
    auctionService
      .getRecommendations(roomId, recTeam, 4)
      .then((res) => {
        if (active) setRecommendations(res);
      })
      .catch(() => {
        if (active) setRecommendations(null);
      })
      .finally(() => {
        if (active) setRecLoading(false);
      });
    return () => {
      active = false;
    };
  }, [roomId, recTeam, state?.bid_sequence, state?.current_player_index, state?.status, state?.unsold_round_number]);

  const handleStartUnsoldRound = async () => {
    setError(null);
    try {
      const res = await auctionService.startUnsoldRound(roomId);
      setState((prev) => mergeIncomingState(prev, res));
      mergeServerChat(res.chat_messages);
      syncRemainingFromState(res);
    } catch (err) {
      setError(err.message);
    }
  };

  // Dedicated chat sender — completely separate from bidding engine
  const handleSendChatMessage = async (text, messageType = 'user', existingClientId = null) => {
    const viewer = state?.viewer;
    if (!viewer?.participant_id) {
      return { ok: false, error: 'Join room to send chat messages.' };
    }
    const clientMsgId =
      existingClientId ||
      (typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `chat-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`);

    const optimistic = {
      id: null,
      room_id: roomId,
      participant_id: viewer.participant_id,
      sender_name: viewer.username || 'You',
      team_code: viewer.assigned_team || null,
      message_type: messageType,
      message: text,
      client_msg_id: clientMsgId,
      created_at: new Date().toISOString(),
      delivery_status: 'sending',
    };

    setChatMessages((prev) => {
      const idx = prev.findIndex((m) => m.client_msg_id === clientMsgId);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = optimistic;
        return next;
      }
      return [...prev, optimistic];
    });

    try {
      const res = await auctionService.sendChatMessage(roomId, {
        message: text,
        messageType,
        clientMsgId,
      });
      if (res?.message) {
        setChatMessages((prev) => {
          const confirmed = { ...res.message, delivery_status: 'sent' };
          const idx = prev.findIndex(
            (m) => m.client_msg_id === clientMsgId || (confirmed.id && m.id === confirmed.id)
          );
          if (idx >= 0) {
            const next = [...prev];
            next[idx] = confirmed;
            return next;
          }
          return [...prev, confirmed];
        });
      }
      return { ok: true };
    } catch (err) {
      setChatMessages((prev) =>
        prev.map((m) =>
          m.client_msg_id === clientMsgId ? { ...m, delivery_status: 'failed' } : m
        )
      );
      return { ok: false, error: err.message || 'Failed to send message.' };
    }
  };

  const handleRetryChatMessage = async (failedMsg) => {
    if (!failedMsg?.message) return;
    await handleSendChatMessage(
      failedMsg.message,
      failedMsg.message_type || 'user',
      failedMsg.client_msg_id
    );
  };

  // Strict explicit user click bid handler with idempotency key & sequence check
  const handleExplicitBidClick = async (customAmount = null) => {
    if (!state?.viewer?.assigned_team || biddingBusy || bidInFlightRef.current) return;
    bidInFlightRef.current = true;
    setBiddingBusy(true);
    setError(null);
    try {
      const res = await auctionService.placeBid(roomId, state.viewer.assigned_team, customAmount, {
        expectedSequence: state.bid_sequence,
      });
      if (res.state) {
        setState((prev) => mergeIncomingState(prev, res.state));
        syncRemainingFromState(res.state);
      }
    } catch (err) {
      setError(err.message || 'Bid submission failed.');
      if (err?.status === 409 || err?.isTimeout) {
        fetchInitial();
      }
    } finally {
      bidInFlightRef.current = false;
      setBiddingBusy(false);
    }
  };

  const handleSelectLiveTeam = async () => {
    const unclaimed = (state?.teams || []).filter((t) => t.controller !== 'HUMAN');
    const chosen = (pendingTeamPick || unclaimed[0]?.team_code || '').toUpperCase().trim();
    if (!chosen || selectingTeam) return;
    setSelectingTeam(true);
    setError(null);
    try {
      const next = await auctionService.selectTeam(roomId, chosen);
      setState((prev) => mergeIncomingState(prev, next));
      setPendingTeamPick('');
    } catch (err) {
      setError(err.message || 'Could not assign franchise.');
    } finally {
      setSelectingTeam(false);
    }
  };

  const handleAiSettingChange = async (patch) => {
    setError(null);
    try {
      const next = await auctionService.updateAiSettings(roomId, patch);
      setState((prev) => mergeIncomingState(prev, next));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSwitchToManualMode = async () => {
    setError(null);
    try {
      const next = await auctionService.updateRoomMode(roomId, {
        game_mode: 'HUMAN_VS_AI',
        host_team: 'RCB',
        ai_bidding_enabled: false,
        ai_unassigned_enabled: false,
      });
      setState((prev) => mergeIncomingState(prev, next));
      syncRemainingFromState(next);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleHostAction = async (fn) => {
    setError(null);
    try {
      const s = await fn();
      const nextState = s.state || s;
      setState((prev) => mergeIncomingState(prev, nextState));
      syncRemainingFromState(nextState);
      if (s.finalized) {
        setBannerEvent(s.finalized);
        setTimeout(() => setBannerEvent(null), 3000);
      }
      if (nextState.status === 'completed') {
        navigate(`/auction/room/${encodeURIComponent(roomId)}/results`);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmReset = async () => {
    resetDialogRef.current?.close();
    try {
      await auctionService.resetAuction(roomId);
      navigate(`/auction/room/${encodeURIComponent(roomId)}/lobby`);
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) return <LoadingPanel label="Connecting to live auction arena..." />;
  if (!state) return <ErrorBanner message={error || 'Auction room unavailable'} onRetry={fetchInitial} />;

  const player = state.current_player;
  const isHost = Boolean(state.viewer?.is_host);
  const myTeamCode = state.viewer?.assigned_team;
  const myTeamState = (state.teams || []).find((t) => t.team_code === myTeamCode);
  const minNext = Number(state.min_next_bid_cr || 0);
  const isAlreadyLeading = Boolean(myTeamCode && state.current_highest_team === myTeamCode);
  const hasSelectedCategories =
    (state.selected_categories?.length || 0) > 0 || (state.selected_subcategories?.length || 0) > 0;
  const canStartBidding = hasSelectedCategories && Number(state.total_players || 0) > 0;
  const canConfigurePool =
    isHost && !state.category_selection_locked && state.status === 'waiting';

  const availableFranchises = (state.teams || []).filter((t) => t.controller !== 'HUMAN');
  const activeBidTargetCr = minNext > 0 ? minNext : Number(player?.base_price_cr || 0);
  const plusHalfCr = Number((activeBidTargetCr + 0.5).toFixed(2));
  const plusOneCr = Number((activeBidTargetCr + 1.0).toFixed(2));

  const canHumanBid =
    state.status === 'live' &&
    state.game_mode !== 'AI_VS_AI' &&
    Boolean(myTeamCode) &&
    Boolean(player) &&
    (myTeamState?.remaining_purse_cr || 0) >= activeBidTargetCr &&
    (myTeamState?.squad_count || 0) < state.squad_limit &&
    (!player?.is_overseas || (myTeamState?.overseas_count || 0) < state.overseas_limit);

  const bidDisabledHint = !myTeamCode
    ? 'Select a franchise above to enable bidding.'
    : state.status !== 'live'
    ? state.status === 'waiting'
      ? 'Click Start Bidding above when ready to open live bids.'
      : `Auction is ${state.status}.`
    : (myTeamState?.remaining_purse_cr || 0) < activeBidTargetCr
    ? 'Insufficient purse remaining for this bid.'
    : (myTeamState?.squad_count || 0) >= state.squad_limit
    ? 'Franchise squad limit reached.'
    : player?.is_overseas && (myTeamState?.overseas_count || 0) >= state.overseas_limit
    ? 'Franchise overseas player cap reached.'
    : null;

  const sortedTeams = [...(state.teams || [])].sort(
    (a, b) => b.squad_count - a.squad_count || b.remaining_purse_cr - a.remaining_purse_cr
  );

  const humanOwnedSet = new Set(
    (state.teams || []).filter((t) => t.controller === 'HUMAN').map((t) => t.team_code)
  );

  return (
    <div className="space-y-6">
      {/* Top Broadcast Control Strip */}
      <div className="stadium-panel flex flex-wrap items-center justify-between gap-4 px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <Badge tone={wsConnected ? 'success' : 'gold'}>
            {wsConnected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
            {wsConnected ? 'LIVE WS' : 'RECONNECTING'}
          </Badge>
          <Badge tone={state.ai_bidding_enabled && !state.ai_paused ? 'primary' : 'neutral'}>
            <Bot className="h-3 w-3" aria-hidden="true" />
            {state.game_mode === 'AI_VS_AI'
              ? !state.ai_bidding_enabled
                ? 'AI vs AI: AI OFF'
                : state.ai_paused
                ? 'AI vs AI: PAUSED'
                : 'AI vs AI: ACTIVE'
              : !state.ai_bidding_enabled
              ? 'AI: OFF (MANUAL)'
              : state.ai_paused
              ? 'AI: PAUSED'
              : 'AI: ACTIVE'}
          </Badge>
          <div>
            <h1 className="font-display text-base font-bold text-[var(--text-primary)] sm:text-lg">
              {state.title}
            </h1>
            <p className="text-[11px] text-[var(--text-muted)]">
              {state.unsold_round_number > 0 ? `Unsold Round #${state.unsold_round_number}` : 'Round 1'} · Lot{' '}
              {Math.min(state.current_player_index + 1, state.total_players)} of {state.total_players} ·{' '}
              Seq #{state.bid_sequence} · Status:{' '}
              <span className="font-semibold text-[var(--brand-cyan-text)]">{state.status.toUpperCase()}</span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            to={`/auction/room/${encodeURIComponent(roomId)}/results`}
            className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)] no-underline"
          >
            Standings
          </Link>

          {isHost && (
            <>
              {state.status === 'live' ? (
                <button
                  type="button"
                  onClick={() => handleHostAction(() => auctionService.pauseAuction(roomId))}
                  className="inline-flex items-center gap-1 rounded-xl border border-[var(--brand-gold)]/50 bg-[var(--brand-gold)]/15 px-3 py-1.5 text-xs font-semibold text-[var(--brand-gold-text)]"
                >
                  <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                  Pause
                </button>
              ) : state.status === 'paused' || state.status === 'waiting' ? (
                <button
                  type="button"
                  disabled={state.status === 'waiting' && !canStartBidding}
                  onClick={() =>
                    handleHostAction(() =>
                      state.status === 'waiting'
                        ? auctionService.startAuction(roomId)
                        : auctionService.resumeAuction(roomId)
                    )
                  }
                  className="inline-flex items-center gap-1 rounded-xl bg-[var(--brand-success)] px-3 py-1.5 text-xs font-bold text-white disabled:cursor-not-allowed disabled:opacity-45"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  {state.status === 'waiting' ? 'Start Bidding' : 'Resume'}
                </button>
              ) : null}

              <button
                type="button"
                onClick={() => handleHostAction(() => auctionService.finalizePlayer(roomId))}
                disabled={!player || !state.current_highest_team}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--brand-success)]/45 bg-[var(--brand-success)]/15 px-3 py-1.5 text-xs font-semibold text-[var(--brand-success)] disabled:opacity-40"
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Hammer Sold
              </button>

              <button
                type="button"
                onClick={() => handleHostAction(() => auctionService.markUnsold(roomId))}
                disabled={!player}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--text-secondary)] disabled:opacity-40"
              >
                <Ban className="h-3.5 w-3.5" aria-hidden="true" />
                Unsold
              </button>

              <button
                type="button"
                onClick={() => resetDialogRef.current?.showModal()}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--brand-danger)]/45 bg-[var(--brand-danger)]/12 px-3 py-1.5 text-xs font-semibold text-[var(--brand-danger)]"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </button>

              <button
                type="button"
                onClick={() => handleHostAction(() => auctionService.endAuction(roomId))}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--brand-accent)]/45 bg-[var(--brand-accent)]/15 px-3 py-1.5 text-xs font-semibold text-[var(--brand-accent-soft)]"
              >
                <Square className="h-3.5 w-3.5" aria-hidden="true" />
                End
              </button>
            </>
          )}
        </div>
      </div>

      {/* Host AI Controls Panel */}
      {isHost && (
        <section aria-label="Host AI Controls" className="stadium-panel flex flex-wrap items-center justify-between gap-3 px-5 py-3">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
              Host AI Controls:
            </span>
            <label className="inline-flex cursor-pointer items-center gap-1.5 font-semibold text-[var(--text-primary)]">
              <input
                type="checkbox"
                checked={Boolean(state.ai_bidding_enabled)}
                disabled={state.game_mode === 'AI_VS_AI'}
                onChange={(e) => handleAiSettingChange({ ai_bidding_enabled: e.target.checked })}
                className="accent-[var(--brand-primary)]"
              />
              Enable AI Bidding
            </label>

            {state.game_mode === 'AI_VS_AI' && (state.status === 'waiting' || !state.ai_bidding_enabled) && (
              <button
                type="button"
                onClick={handleSwitchToManualMode}
                className="rounded-lg border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-2.5 py-1 text-xs font-semibold text-[var(--brand-cyan-text)] hover:bg-[var(--surface-inset)]"
              >
                Switch to Human Manual Mode
              </button>
            )}

            {state.ai_bidding_enabled && (
              <>
                <label className="inline-flex cursor-pointer items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={Boolean(state.ai_unassigned_enabled)}
                    onChange={(e) => handleAiSettingChange({ ai_unassigned_enabled: e.target.checked })}
                    className="accent-[var(--brand-primary)]"
                  />
                  AI for Unassigned Teams
                </label>

                <button
                  type="button"
                  onClick={() => handleAiSettingChange({ ai_paused: !state.ai_paused })}
                  className="rounded-lg border border-[var(--border-accent)] bg-[var(--surface-inset)] px-2.5 py-1 text-xs font-semibold text-[var(--text-primary)]"
                >
                  {state.ai_paused ? 'Resume AI' : 'Pause AI'}
                </button>
              </>
            )}
          </div>

          {state.ai_bidding_enabled && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-[var(--text-muted)]">Selected AI teams:</span>
              {Object.keys(FRANCHISE_META).map((code) => {
                const isHuman = humanOwnedSet.has(code);
                const selected = (state.ai_selected_teams || []).includes(code) && !isHuman;
                return (
                  <button
                    key={code}
                    type="button"
                    disabled={isHuman}
                    onClick={() => {
                      const curr = state.ai_selected_teams || [];
                      const next = curr.includes(code)
                        ? curr.filter((c) => c !== code)
                        : [...curr, code];
                      handleAiSettingChange({ ai_selected_teams: next });
                    }}
                    className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold transition ${
                      isHuman
                        ? 'cursor-not-allowed opacity-35 bg-[var(--surface-inset)] text-[var(--text-muted)]'
                        : selected
                        ? 'bg-[var(--brand-primary)] text-white'
                        : 'border border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)]'
                    }`}
                  >
                    {code}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      )}

      <ErrorBanner message={error} />

      {/* SOLD / UNSOLD Celebration Banner */}
      <AnimatePresence>
        {bannerEvent && (
          <div
            ref={bannerRef}
            role="status"
            aria-live="polite"
            className={`stadium-card flex flex-wrap items-center justify-between gap-4 border-2 p-5 ${
              bannerEvent.status === 'SOLD'
                ? 'border-[var(--brand-success)]'
                : 'border-[var(--brand-gold)]'
            }`}
          >
            <div className="flex items-center gap-3.5">
              {bannerEvent.winning_team ? (
                <TeamCrest code={bannerEvent.winning_team} size="lg" />
              ) : (
                <Ban className="h-9 w-9 text-[var(--brand-gold-text)]" aria-hidden="true" />
              )}
              <div>
                <div className="font-mono text-xs font-bold uppercase tracking-widest text-[var(--brand-success)]">
                  {bannerEvent.status === 'SOLD' ? 'HAMMER DOWN — SOLD!' : 'LOT PASSED — UNSOLD'}
                </div>
                <div className="font-display text-xl font-bold text-[var(--text-primary)]">
                  {bannerEvent.player_name}
                </div>
              </div>
            </div>

            {bannerEvent.status === 'SOLD' && (
              <div className="text-right">
                <div className="text-xs text-[var(--text-secondary)]">Acquired by {bannerEvent.winning_team}</div>
                <div className="font-mono text-2xl font-bold text-[var(--brand-gold-text)]">
                  {formatCurrencyCr(bannerEvent.winning_bid_cr)}
                </div>
              </div>
            )}
          </div>
        )}
      </AnimatePresence>

      {/* Main Arena Grid */}
      {state.status === 'waiting' && (
        <section
          aria-label="Pre-Bidding Player Pool Configuration"
          className="stadium-panel flex flex-col justify-between gap-4 border border-[var(--border-accent)] p-5 lg:flex-row lg:items-center"
        >
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="gold">PRE-BIDDING SETUP</Badge>
              <Badge tone={canStartBidding ? 'cyan' : 'accent'}>
                {state.total_players} Eligible Players Queued
              </Badge>
            </div>
            <h2 className="font-display text-base font-bold text-[var(--text-primary)]">
              {canStartBidding
                ? 'Player Pool Confirmed — Ready to Start Bidding'
                : 'Select at Least One Player Category Before Starting Bidding'}
            </h2>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {(state.category_progress?.by_category || []).map((cp) => (
                <Badge key={cp.category} tone={cp.included ? 'primary' : 'neutral'}>
                  {cp.category}: {cp.included ? `${cp.total} players` : 'Not Included'}
                </Badge>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {canConfigurePool ? (
              <>
                <button
                  type="button"
                  onClick={() => setPoolModalOpen(true)}
                  className="rounded-xl border border-[var(--border-accent)] bg-[var(--surface-solid)] px-4 py-2.5 text-xs font-bold text-[var(--text-primary)] hover:border-[var(--brand-primary)]"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--brand-primary)]" aria-hidden="true" />
                    Configure Player Pool
                  </span>
                </button>
                <button
                  type="button"
                  disabled={!canStartBidding}
                  onClick={() => handleHostAction(() => auctionService.startAuction(roomId))}
                  className="inline-flex items-center gap-2 rounded-xl bg-[var(--brand-success)] px-5 py-2.5 text-xs font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
                >
                  <Play className="h-4 w-4" aria-hidden="true" />
                  Start Bidding
                </button>
              </>
            ) : (
              <span className="text-xs text-[var(--text-muted)]">
                Waiting for host to confirm player pool and start live bidding...
              </span>
            )}
          </div>
        </section>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Player Spotlight & Bidding Console (8 cols) */}
        <div className="space-y-6 xl:col-span-8">
          {player ? (
            <section aria-label="Current Auction Lot" className="stadium-card relative overflow-hidden p-6">
              <div
                className="absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-[var(--brand-primary)] via-[var(--brand-accent)] to-[var(--brand-cyan)]"
                aria-hidden="true"
              />

              <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
                <div className="flex items-start gap-4">
                  <PlayerAvatar player={player} />

                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {(state.current_set?.set_name || player.set_name) && (
                        <Badge tone="gold">
                          <Award className="h-3 w-3" aria-hidden="true" />
                          {state.current_set?.set_name || player.set_name}
                        </Badge>
                      )}
                      {player.ai_rank && (
                        <Badge tone="cyan">
                          AI Rank #{player.ai_rank} · Score {Number(player.overall_score || 0).toFixed(1)}
                        </Badge>
                      )}
                      <Badge tone={player.capped_status === 'Capped' ? 'success' : 'neutral'}>
                        {player.capped_status || 'Uncapped'}
                      </Badge>
                      {player.primary_category && (
                        <Badge tone="primary">{player.display_role || player.primary_category}</Badge>
                      )}
                      {player.subcategory && (
                        <Badge tone="gold">{player.subcategory}</Badge>
                      )}
                      <Badge tone={player.is_overseas ? 'accent' : 'neutral'}>
                        {player.nationality || 'India'}{player.is_overseas ? ' (OS)' : ' (IND)'}
                      </Badge>
                      {player.age && <Badge tone="neutral">{player.age} yrs</Badge>}
                    </div>
                    <h2 className="mt-2 font-display text-2xl font-bold text-[var(--text-primary)] sm:text-3xl">
                      {player.full_name || player.name}
                    </h2>
                    <p className="mt-1 text-xs text-[var(--text-muted)]">
                      Base Price <span className="font-mono font-semibold text-[var(--brand-gold-text)]">{formatCurrencyCr(player.base_price_cr)}</span> ·
                      AI Expected Value <span className="font-mono font-semibold text-[var(--brand-success)]">{formatCurrencyCr(player.expected_value_cr)}</span> ·
                      Impact <span className="font-mono font-semibold text-[var(--brand-cyan-text)]">{player.impact_score}</span>
                      {player.recent_matches > 0 && (
                        <>
                          {' '}· Last 3 Seasons <span className="font-mono font-semibold text-[var(--text-primary)]">{player.recent_matches}m / {player.recent_runs}r / {player.recent_wickets}w</span>
                        </>
                      )}
                    </p>
                    {player.ranking_explanation && (
                      <p className="mt-1.5 max-w-2xl text-[11px] leading-relaxed text-[var(--text-secondary)]">
                        {player.ranking_explanation}
                      </p>
                    )}
                  </div>
                </div>

                {/* Live Bid + Countdown Ring */}
                <div className="stadium-inset flex items-center gap-5 self-start rounded-2xl px-5 py-4 lg:self-center">
                  <CountdownRing remaining={remainingSec} total={state.timer_seconds} />
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      {state.current_highest_team ? 'Current Highest Bid' : 'Opening Base Price'}
                    </div>
                    <AnimatePresence mode="popLayout">
                      <motion.div
                        key={`${player.player_id}-${state.current_bid_cr}`}
                        initial={{ scale: 0.86, opacity: 0.5 }}
                        animate={{ scale: 1, opacity: 1 }}
                        transition={{ type: 'spring', stiffness: 360, damping: 22 }}
                        className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-gold-text)] sm:text-3xl"
                      >
                        {formatCurrencyCr(state.current_highest_team ? state.current_bid_cr : player.base_price_cr)}
                      </motion.div>
                    </AnimatePresence>
                    <div className="mt-1 flex items-center gap-2 text-xs">
                      {state.current_highest_team ? (
                        <>
                          <TeamCrest code={state.current_highest_team} size="sm" />
                          <span className="font-semibold text-[var(--brand-success)]">
                            Leading: {state.current_highest_team}
                          </span>
                        </>
                      ) : (
                        <span className="text-[var(--text-muted)]">Awaiting explicit bid</span>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              {/* Player Batting & Bowling Telemetry */}
              <dl className="mt-6 grid grid-cols-3 gap-3 border-t border-[var(--border-hairline)] pt-4 sm:grid-cols-6">
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Matches</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--text-primary)]">{formatNumber(player.matches)}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Runs</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--brand-cyan-text)]">{formatNumber(player.runs)}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Bat Avg</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--text-primary)]">{Number(player.batting_average || 0).toFixed(1)}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Strike Rate</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--brand-gold-text)]">{formatStrikeRate(player.strike_rate)}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Wickets</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--brand-accent-soft)]">{formatNumber(player.wickets)}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Economy</dt>
                  <dd className="font-mono text-sm font-bold text-[var(--brand-success)]">{formatEconomy(player.economy)}</dd>
                </div>
              </dl>

              {/* Explicit Human Bid Controls (Always Visible) */}
              {state.game_mode !== 'AI_VS_AI' ? (
                <div
                  aria-label="Manual Bidding Controls"
                  className="mt-5 rounded-2xl border border-[var(--border-accent)] bg-[var(--surface-inset)]/75 p-4"
                >
                  <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                    <div className="flex flex-wrap items-center gap-3">
                      {myTeamCode ? (
                        <>
                          <TeamCrest code={myTeamCode} size="md" />
                          <div className="text-xs">
                            <div className="font-display text-sm font-bold text-[var(--text-primary)]">
                              {FRANCHISE_META[myTeamCode]?.name || myTeamCode} ({myTeamCode})
                            </div>
                            <div className="mt-0.5 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                              <span>
                                Purse:{' '}
                                <strong className="text-[var(--brand-gold-text)]">
                                  {formatCurrencyCr(myTeamState?.remaining_purse_cr)}
                                </strong>
                              </span>
                              <span>
                                Highest:{' '}
                                <strong className="text-[var(--brand-cyan-text)]">
                                  {state.current_highest_team
                                    ? `${state.current_highest_team} · ${formatCurrencyCr(state.current_bid_cr)}`
                                    : `Base ${formatCurrencyCr(player.base_price_cr)}`}
                                </strong>
                              </span>
                              <span>
                                Squad {myTeamState?.squad_count}/{state.squad_limit} · OS{' '}
                                {myTeamState?.overseas_count}/{state.overseas_limit}
                              </span>
                            </div>
                          </div>
                        </>
                      ) : state.viewer?.participant_id ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-semibold text-[var(--text-primary)]">
                            Claim Franchise to Bid:
                          </span>
                          <select
                            aria-label="Select your IPL franchise"
                            value={pendingTeamPick || availableFranchises[0]?.team_code || ''}
                            onChange={(e) => setPendingTeamPick(e.target.value)}
                            className="stadium-input rounded-xl px-3 py-1.5 text-xs font-semibold"
                          >
                            {availableFranchises.map((t) => (
                              <option key={t.team_code} value={t.team_code}>
                                {t.team_code} — {t.team_name} (₹{Number(t.remaining_purse_cr || 0).toFixed(2)} Cr)
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={selectingTeam || availableFranchises.length === 0}
                            onClick={handleSelectLiveTeam}
                            className="stadium-btn-primary rounded-xl px-3.5 py-1.5 text-xs font-bold disabled:opacity-45"
                          >
                            {selectingTeam ? 'Assigning...' : 'Select Franchise'}
                          </button>
                        </div>
                      ) : (
                        <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                          <span>Spectator view — join via room invite or lobby to claim a franchise and bid.</span>
                          <Link
                            to={`/auction/room/${encodeURIComponent(roomId)}/lobby`}
                            className="font-bold text-[var(--brand-primary)] underline"
                          >
                            Go to Room Lobby
                          </Link>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={!canHumanBid || biddingBusy}
                        onClick={() => handleExplicitBidClick(null)}
                        className="stadium-btn-primary inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-bold shadow-sm disabled:cursor-not-allowed disabled:opacity-45"
                      >
                        <Gavel className="h-4 w-4" aria-hidden="true" />
                        {biddingBusy
                          ? 'Submitting...'
                          : isAlreadyLeading
                          ? `Raise Bid (${formatCurrencyCr(activeBidTargetCr)})`
                          : state.current_highest_team
                          ? `Bid ${formatCurrencyCr(activeBidTargetCr)}`
                          : `Bid Current Price (${formatCurrencyCr(activeBidTargetCr)})`}
                      </button>

                      <button
                        type="button"
                        disabled={!canHumanBid || biddingBusy || (myTeamState?.remaining_purse_cr || 0) < plusHalfCr}
                        onClick={() => handleExplicitBidClick(plusHalfCr)}
                        className="rounded-xl border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3.5 py-2.5 font-mono text-xs font-bold text-[var(--brand-cyan-text)] transition hover:bg-[var(--surface-inset)] disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        + ₹0.50 Cr ({formatCurrencyCr(plusHalfCr)})
                      </button>

                      <button
                        type="button"
                        disabled={!canHumanBid || biddingBusy || (myTeamState?.remaining_purse_cr || 0) < plusOneCr}
                        onClick={() => handleExplicitBidClick(plusOneCr)}
                        className="rounded-xl border border-[var(--brand-gold)]/55 bg-[var(--surface-solid)] px-3.5 py-2.5 font-mono text-xs font-bold text-[var(--brand-gold-text)] transition hover:bg-[var(--surface-inset)] disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        + ₹1.00 Cr ({formatCurrencyCr(plusOneCr)})
                      </button>
                    </div>
                  </div>

                  {bidDisabledHint && (
                    <p className="mt-2 text-[11px] font-medium text-[var(--text-muted)]">
                      {bidDisabledHint}
                    </p>
                  )}
                </div>
              ) : (
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border-hairline)] bg-[var(--surface-inset)]/60 px-4 py-3 text-xs text-[var(--text-muted)]">
                  <span>AI vs AI mode active — manual franchise bidding is disabled for this simulation room.</span>
                  {isHost && (state.status === 'waiting' || !state.ai_bidding_enabled) && (
                    <button
                      type="button"
                      onClick={handleSwitchToManualMode}
                      className="stadium-btn-primary rounded-lg px-3 py-1.5 text-xs font-bold"
                    >
                      Switch to Human Manual Mode
                    </button>
                  )}
                </div>
              )}
            </section>
          ) : state.status === 'waiting' ? (
            <div className="stadium-panel p-8 text-center">
              <SlidersHorizontal className="mx-auto h-10 w-10 text-[var(--brand-primary)]" aria-hidden="true" />
              <h2 className="mt-2 font-display text-xl font-bold text-[var(--text-primary)]">
                No Players Selected in Pool
              </h2>
              <p className="mt-1 text-xs text-[var(--text-muted)]">
                Choose one or more player categories to generate the live auction queue.
              </p>
              {canConfigurePool && (
                <button
                  type="button"
                  onClick={() => setPoolModalOpen(true)}
                  className="stadium-btn-primary mt-4 inline-flex items-center gap-1.5 rounded-xl px-5 py-2.5 text-xs font-bold"
                >
                  <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
                  Configure Player Pool
                </button>
              )}
            </div>
          ) : (
            <div className="stadium-panel p-8 text-center">
              <Trophy className="mx-auto h-10 w-10 text-[var(--brand-gold-text)]" aria-hidden="true" />
              <h2 className="mt-2 font-display text-xl font-bold text-[var(--text-primary)]">Auction Queue Completed</h2>
              <Link
                to={`/auction/room/${encodeURIComponent(roomId)}/results`}
                className="stadium-btn-primary mt-4 inline-block rounded-xl px-5 py-2.5 text-xs font-bold no-underline"
              >
                View Final Results
              </Link>
            </div>
          )}

          {/* 10 Franchise Purse & Squad Leaderboard */}
          <section aria-labelledby="franchise-panels-heading" className="stadium-panel p-5">
            <h2 id="franchise-panels-heading" className="font-display text-base font-bold text-[var(--text-primary)]">
              All 10 Franchises — Purse &amp; Squad Leaderboard
            </h2>
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {sortedTeams.map((t) => {
                const isLeading = state.current_highest_team === t.team_code;
                const pctLeft = Math.max(0, Math.min(100, (t.remaining_purse_cr / Math.max(1, t.initial_purse_cr)) * 100));
                return (
                  <div
                    key={t.team_code}
                    className={`rounded-xl border p-3 transition ${
                      isLeading
                        ? 'border-[var(--brand-success)] bg-[var(--surface-solid)] shadow-sm'
                        : 'border-[var(--border-hairline)] bg-[var(--surface-inset)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <TeamCrest code={t.team_code} size="sm" />
                        <span className="font-display text-xs font-bold text-[var(--text-primary)]">{t.team_code}</span>
                      </div>
                      <span className="text-[10px] text-[var(--text-muted)]">
                        {t.controller === 'HUMAN' ? (
                          <span className="inline-flex items-center gap-1 font-semibold text-[var(--brand-success)]">
                            <UserCheck className="h-3 w-3" aria-hidden="true" />
                            {t.owner_username}
                          </span>
                        ) : t.ai_active ? (
                          <span className="inline-flex items-center gap-1 text-[var(--brand-cyan-text)]">
                            <Bot className="h-3 w-3" aria-hidden="true" />
                            AI
                          </span>
                        ) : (
                          'Manual'
                        )}
                      </span>
                    </div>

                    <div className="mt-2 font-mono text-sm font-bold text-[var(--brand-gold-text)]">
                      {formatCurrencyCr(t.remaining_purse_cr)}
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-solid)]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[var(--brand-primary)] to-[var(--brand-cyan)]"
                        style={{ width: `${pctLeft}%` }}
                      />
                    </div>
                    <div className="mt-1.5 flex justify-between font-mono text-[10px] text-[var(--text-muted)]">
                      <span>Squad {t.squad_count}/{state.squad_limit}</span>
                      <span>OS {t.overseas_count}/{state.overseas_limit}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>

        {/* RIGHT SIDEBAR: Live Auction Chat + Player Category Navigation (4 cols) */}
        <aside aria-label="Chat and Category Navigation Sidebar" className="space-y-4 xl:col-span-4">
          {/* Mobile / Tablet Quick Tabs */}
          <div className="stadium-panel flex items-center gap-1.5 p-1.5 xl:hidden">
            <button
              type="button"
              onClick={() => setMobileRightTab('chat')}
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-bold transition ${
                mobileRightTab === 'chat'
                  ? 'bg-[var(--brand-primary)] text-white shadow-sm'
                  : 'text-[var(--text-secondary)]'
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
              Live Chat ({chatMessages.length})
            </button>
            <button
              type="button"
              onClick={() => setMobileRightTab('categories')}
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-bold transition ${
                mobileRightTab === 'categories'
                  ? 'bg-[var(--brand-primary)] text-white shadow-sm'
                  : 'text-[var(--text-secondary)]'
              }`}
            >
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              Categories
            </button>
          </div>

          <div className={mobileRightTab === 'chat' ? 'block' : 'hidden xl:block'}>
            <AuctionChatPanel
              messages={chatMessages}
              participants={state.participants || []}
              viewer={state.viewer}
              onSendMessage={handleSendChatMessage}
              onRetryMessage={handleRetryChatMessage}
              isCollapsed={chatCollapsed}
              onToggleCollapse={() => setChatCollapsed((v) => !v)}
            />
          </div>

          <div className={mobileRightTab === 'categories' ? 'block' : 'hidden xl:block'}>
            <CategoryNavigationPanel
              categoryProgress={state.category_progress}
              categoryPool={state.category_player_pool || []}
              auctionSets={state.auction_sets || []}
              currentSet={state.current_set}
              currentPlayer={player}
              categorySelectionLocked={Boolean(state.category_selection_locked)}
              isHost={isHost}
              canConfigurePool={canConfigurePool}
              onConfigurePool={() => setPoolModalOpen(true)}
            />
          </div>
        </aside>
      </div>

      {/* BOTTOM ROW: Category Progress · AI Franchise Recommendations · Live Bidding Timeline */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section aria-labelledby="category-progress-heading" className="stadium-panel p-5 lg:col-span-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
              <h2 id="category-progress-heading" className="font-display text-base font-bold text-[var(--text-primary)]">
                Category-Wise Progress
              </h2>
            </div>
            {isHost && state.category_progress?.can_start_unsold_round && state.status !== 'live' && (
              <button
                type="button"
                onClick={handleStartUnsoldRound}
                className="stadium-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Unsold Round
              </button>
            )}
          </div>

          {state.category_progress?.by_category?.length ? (
            <div className="mt-4 space-y-2.5">
              {state.category_progress.by_category.map((cp) => {
                const isIncluded = cp.included !== false && (cp.included === true || cp.total > 0);
                const doneCount = cp.sold + cp.unsold;
                const pctDone = isIncluded && cp.total > 0 ? Math.round((doneCount / cp.total) * 100) : 0;
                return (
                  <div
                    key={cp.category}
                    className={`rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] p-3 ${
                      !isIncluded ? 'opacity-65' : ''
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-[var(--text-primary)]">{cp.category}</span>
                      {isIncluded ? (
                        <div className="flex items-center gap-2 font-mono text-[11px]">
                          <span className="text-[var(--brand-success)]">Sold: {cp.sold}</span>
                          <span className="text-[var(--brand-accent)]">Unsold: {cp.unsold}</span>
                          <span className="text-[var(--text-muted)]">Left: {cp.pending}</span>
                        </div>
                      ) : (
                        <Badge tone="neutral">Not Included · 0 eligible</Badge>
                      )}
                    </div>
                    {isIncluded && (
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-solid)]">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-[var(--brand-primary)] via-[var(--brand-accent)] to-[var(--brand-cyan)] transition-all"
                          style={{ width: `${pctDone}%` }}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="mt-3 text-xs text-[var(--text-muted)]">
              Category breakdown populates from the room&apos;s verified player pool.
            </p>
          )}
        </section>

        <section aria-labelledby="ai-rec-heading" className="stadium-panel p-5 lg:col-span-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[var(--brand-cyan-text)]" aria-hidden="true" />
              <h2 id="ai-rec-heading" className="font-display text-base font-bold text-[var(--text-primary)]">
                AI Franchise Targets
              </h2>
            </div>
            <select
              aria-label="Select franchise for AI target recommendations"
              value={recTeam}
              onChange={(e) => setRecTeam(e.target.value)}
              className="stadium-input rounded-lg px-2.5 py-1 text-xs font-semibold"
            >
              {(state.teams || []).map((t) => (
                <option key={t.team_code} value={t.team_code}>
                  {t.team_code} · ₹{Number(t.remaining_purse_cr || 0).toFixed(2)} Cr
                </option>
              ))}
            </select>
          </div>

          {recommendations ? (
            <div className="mt-3 space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--text-secondary)]">
                <span>{recommendations.balance_summary}</span>
                {recommendations.missing_roles?.length > 0 && (
                  <Badge tone="accent">
                    Priority: {recommendations.missing_roles.join(', ')}
                  </Badge>
                )}
              </div>

              {recLoading ? (
                <p className="text-xs text-[var(--text-muted)]">Updating franchise fit scores...</p>
              ) : recommendations.recommendations?.length ? (
                <div className="space-y-2">
                  {recommendations.recommendations.map((rec) => (
                    <div
                      key={rec.player_id}
                      className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-xs font-bold text-[var(--text-primary)]">{rec.name}</p>
                          <p className="text-[11px] text-[var(--text-muted)]">
                            {rec.primary_category} · {rec.subcategory}
                            {rec.is_overseas ? ' · Overseas' : ''}
                          </p>
                        </div>
                        <div className="text-right">
                          <span className="font-mono text-xs font-bold text-[var(--brand-cyan-text)]">
                            Fit {rec.fit_score}%
                          </span>
                          <p className="font-mono text-[11px] text-[var(--brand-gold-text)]">
                            Max Bid ₹{Number(rec.recommended_max_bid_cr).toFixed(2)} Cr
                          </p>
                        </div>
                      </div>
                      {rec.reasons?.length > 0 && (
                        <p className="mt-1.5 text-[11px] text-[var(--text-secondary)]">
                          {rec.reasons.join(' · ')}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[var(--text-muted)]">
                  No remaining eligible targets match this franchise&apos;s purse or slot limits.
                </p>
              )}
            </div>
          ) : (
            <p className="mt-3 text-xs text-[var(--text-muted)]">
              Loading squad balance and role recommendations...
            </p>
          )}
        </section>

        <section aria-label="Live Bidding History" className="stadium-panel flex flex-col p-5 lg:col-span-4">
          <h2 className="font-display text-base font-bold text-[var(--text-primary)]">
            Live Bidding Timeline
          </h2>
          <p className="text-xs text-[var(--text-muted)]">Real-time persisted bids across human &amp; AI directors</p>

          <ul className="mt-4 max-h-[340px] flex-1 space-y-2.5 overflow-y-auto pr-1">
            {(state.bids || []).length === 0 ? (
              <li className="rounded-xl border border-dashed border-[var(--border-hairline)] p-6 text-center text-xs text-[var(--text-muted)]">
                No bids placed yet in this room.
              </li>
            ) : (
              (state.bids || []).map((b) => (
                <li
                  key={b.id}
                  className="stadium-inset flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-xs"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <TeamCrest code={b.team_code} size="sm" />
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-[var(--text-primary)]">{b.player_name}</div>
                      <div className="truncate text-[11px] text-[var(--text-muted)]">
                        #{b.bid_sequence} · {b.bidder_name} {b.is_ai ? '(AI)' : '(Human)'}
                      </div>
                    </div>
                  </div>
                  <div className="shrink-0 font-mono font-bold text-[var(--brand-cyan-text)]">
                    {formatCurrencyCr(b.bid_amount_cr)}
                  </div>
                </li>
              ))
            )}
          </ul>
        </section>
      </div>

      {/* Native Accessible Reset Confirmation Dialog */}
      <dialog
        ref={resetDialogRef}
        aria-labelledby="reset-dialog-title"
        className="m-auto w-full max-w-md rounded-2xl border border-[var(--brand-danger)]/45 bg-[var(--surface-solid)] p-6 text-[var(--text-primary)] shadow-2xl backdrop:bg-black/50"
      >
        <h2 id="reset-dialog-title" className="font-display text-lg font-bold text-[var(--text-primary)]">
          Reset Auction Room?
        </h2>
        <p className="mt-2 text-sm text-[var(--text-secondary)]">
          This will restore all 10 franchise purses, clear current squads, and wipe the bidding history for this room.
        </p>
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            autoFocus
            onClick={() => resetDialogRef.current?.close()}
            className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] px-4 py-2 text-xs font-semibold text-[var(--text-primary)]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleConfirmReset}
            className="rounded-xl bg-[var(--brand-danger)] px-4 py-2 text-xs font-bold text-white"
          >
            Confirm Reset
          </button>
        </div>
      </dialog>

      <CategorySelectionModal
        isOpen={poolModalOpen}
        onClose={() => setPoolModalOpen(false)}
        state={state}
        onPoolConfirmed={(next) => {
          setState((prev) => mergeIncomingState(prev, next));
          mergeServerChat(next.chat_messages);
          syncRemainingFromState(next);
        }}
      />
    </div>
  );
}
