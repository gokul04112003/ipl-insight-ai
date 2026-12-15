import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { Bot, Check, CheckCircle2, Copy, Crown, Play, RefreshCw, ShieldBan, UserMinus } from 'lucide-react';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import { useAuth } from '../context/AuthContext';
import {
  auctionService,
  buildAuctionWebSocketUrl,
  getRoomSession,
  saveRoomSession,
} from '../services/auctionService';

export default function AuctionLobby() {
  const { roomId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const initialToken = location.state?.inviteToken || getRoomSession(roomId)?.inviteToken || '';
  const [state, setState] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [newInviteUrl, setNewInviteUrl] = useState(
    initialToken ? `${window.location.origin}/auction/join/${initialToken}` : ''
  );
  const [copied, setCopied] = useState(false);
  const wsRef = useRef(null);

  const loadState = async () => {
    try {
      const s = await auctionService.getRoomState(roomId);
      setState(s);
      setError(null);
      if (s.status === 'live') {
        navigate(`/auction/room/${encodeURIComponent(roomId)}/live`);
      } else if (s.status === 'completed') {
        navigate(`/auction/room/${encodeURIComponent(roomId)}/results`);
      }
    } catch (err) {
      setError(err.message || 'Could not load room lobby');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    let reconnectTimer = null;

    const connectWs = () => {
      if (!active) return;
      const ws = new WebSocket(buildAuctionWebSocketUrl(roomId));
      wsRef.current = ws;

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.state) {
            setState((prev) => {
              const prevPid = prev?.viewer?.participant_id;
              const matched = prevPid
                ? (msg.state.participants || []).find((p) => p.participant_id === prevPid)
                : null;
              const nextViewer = prevPid
                ? {
                    ...prev.viewer,
                    ...(matched
                      ? {
                          username: matched.username,
                          assigned_team: matched.assigned_team,
                          is_ready: matched.is_ready,
                        }
                      : {}),
                  }
                : msg.state.viewer;
              return { ...msg.state, viewer: nextViewer };
            });
            if (msg.event === 'arena_opened' || msg.state.status === 'live') {
              navigate(`/auction/room/${encodeURIComponent(roomId)}/live`);
            }
          }
        } catch {
          // ignore
        }
      };
      ws.onclose = () => {
        if (active) {
          reconnectTimer = setTimeout(connectWs, 2500);
        }
      };
    };

    const bootstrapLobby = async () => {
      try {
        await auctionService.ensureRoomSession(roomId);
      } catch {
        // Viewer may still inspect lobby or authenticate via invite
      }
      if (!active) return;
      await loadState();
      if (active) connectWs();
    };

    bootstrapLobby();
    return () => {
      active = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomId, user?.user_id]);

  const handleSelectTeam = async (code) => {
    setActionBusy(true);
    setError(null);
    try {
      const next = state?.viewer?.assigned_team === code ? null : code;
      const s = await auctionService.selectTeam(roomId, next);
      setState(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  const handleToggleReady = async () => {
    setActionBusy(true);
    setError(null);
    try {
      const s = await auctionService.toggleReady(roomId, !state?.viewer?.is_ready);
      setState(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  const handleHostAssign = async (participantId, teamCode) => {
    setActionBusy(true);
    setError(null);
    try {
      const s = await auctionService.hostAssignTeam(roomId, participantId, teamCode || null);
      setState(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  const handleRemoveParticipant = async (participantId) => {
    setActionBusy(true);
    setError(null);
    try {
      const s = await auctionService.removeParticipant(roomId, participantId);
      setState(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  const handleRotateInvite = async (revokeOnly) => {
    setInviteBusy(true);
    setError(null);
    try {
      const res = await auctionService.revokeInvite(roomId, !revokeOnly);
      if (res.invite_token) {
        saveRoomSession(roomId, null, null, res.invite_token);
        setNewInviteUrl(`${window.location.origin}/auction/join/${res.invite_token}`);
      } else {
        saveRoomSession(roomId, null, null, null);
        setNewInviteUrl('');
      }
      await loadState();
    } catch (err) {
      setError(err.message || 'Could not update invite link');
    } finally {
      setInviteBusy(false);
    }
  };

  const handleCopyLink = async () => {
    if (!newInviteUrl) return;
    try {
      await navigator.clipboard.writeText(newInviteUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore
    }
  };

  const handleOpenArena = async () => {
    setActionBusy(true);
    setError(null);
    try {
      await auctionService.openArena(roomId);
      navigate(`/auction/room/${encodeURIComponent(roomId)}/live`);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  const handleSwitchToManualMode = async () => {
    setActionBusy(true);
    setError(null);
    try {
      const s = await auctionService.updateRoomMode(roomId, {
        game_mode: 'HUMAN_VS_AI',
        host_team: 'RCB',
        ai_bidding_enabled: false,
        ai_unassigned_enabled: false,
      });
      setState(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) return <LoadingPanel label="Connecting to auction waiting lobby..." />;
  if (!state) return <ErrorBanner message={error || 'Room unavailable'} onRetry={loadState} />;

  const isHost = Boolean(state.viewer?.is_host);
  const myTeam = state.viewer?.assigned_team;
  const teams = state.teams || [];
  const participants = state.participants || [];

  return (
    <div className="space-y-6">
      <div className="stadium-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="gold">WAITING LOBBY</Badge>
              <Badge tone="cyan">{state.game_mode.replace(/_/g, ' ')}</Badge>
              <Badge tone="neutral">IPL {state.season}</Badge>
              <Badge tone={state.ai_bidding_enabled ? 'primary' : 'neutral'}>
                {state.ai_bidding_enabled ? 'AI: ENABLED' : 'AI: OFF'}
              </Badge>
            </div>
            <h1 className="mt-2 font-display text-2xl font-bold text-[var(--text-primary)]">{state.title}</h1>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              {state.total_players} players queued · Squad cap {state.squad_limit} · Overseas cap {state.overseas_limit} ·
              Increment ₹{state.bid_increment_cr} Cr
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {state.viewer?.participant_id && state.game_mode !== 'AI_VS_AI' && (
              <button
                type="button"
                disabled={actionBusy}
                onClick={handleToggleReady}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-4 py-2.5 text-xs font-bold transition ${
                  state.viewer?.is_ready
                    ? 'border-[var(--brand-success)] bg-[var(--brand-success)]/15 text-[var(--brand-success)]'
                    : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-primary)] hover:border-[var(--border-accent)]'
                }`}
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {state.viewer?.is_ready ? 'Ready' : 'Mark Ready'}
              </button>
            )}

            {isHost && (
              <button
                type="button"
                disabled={actionBusy}
                onClick={handleOpenArena}
                className="inline-flex items-center gap-2 rounded-xl bg-[var(--brand-success)] px-5 py-2.5 text-xs font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                Enter Live Auction Arena
              </button>
            )}
          </div>
        </div>

        {isHost && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--border-hairline)] pt-4">
            <button
              type="button"
              disabled={inviteBusy}
              onClick={() => handleRotateInvite(false)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--brand-cyan-text)] hover:bg-[var(--surface-inset)] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${inviteBusy ? 'animate-spin' : ''}`} aria-hidden="true" />
              {inviteBusy ? 'Generating Invite...' : newInviteUrl ? 'Generate Fresh Invite Link' : 'Generate Invite Link'}
            </button>
            <button
              type="button"
              disabled={inviteBusy}
              onClick={() => handleRotateInvite(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--brand-danger)]/45 bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--brand-danger)] hover:bg-[var(--brand-danger)]/10 disabled:opacity-50"
            >
              <ShieldBan className="h-3.5 w-3.5" aria-hidden="true" />
              {state.invite_revoked ? 'Invite Revoked' : 'Revoke Invite Link'}
            </button>

            {newInviteUrl && !state.invite_revoked && (
              <div className="flex min-w-[260px] flex-1 items-center gap-2">
                <code className="stadium-inset flex-1 truncate rounded-xl px-3 py-1.5 font-mono text-xs text-[var(--brand-cyan-text)]">
                  {newInviteUrl}
                </code>
                <button
                  type="button"
                  onClick={handleCopyLink}
                  className="inline-flex items-center gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)]"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-[var(--brand-success)]" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section aria-labelledby="team-selection-heading" className="stadium-panel p-5 sm:p-6 lg:col-span-7">
          <h2 id="team-selection-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
            10-Franchise Ownership Grid
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            One human owner per franchise. AI bidding on remaining teams runs only if explicitly enabled by host.
          </p>

          {state.game_mode === 'AI_VS_AI' && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-inset)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
              <span>
                AI vs AI simulation mode is active — manual franchise claiming is disabled.
              </span>
              {isHost && (
                <button
                  type="button"
                  disabled={actionBusy}
                  onClick={handleSwitchToManualMode}
                  className="stadium-btn-primary rounded-lg px-3 py-1.5 text-xs font-bold disabled:opacity-50"
                >
                  Switch to Human Manual Mode
                </button>
              )}
            </div>
          )}

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {teams.map((t) => {
              const mine = myTeam === t.team_code;
              const occupiedByOther = t.controller === 'HUMAN' && !mine;
              return (
                <button
                  key={t.team_code}
                  type="button"
                  disabled={actionBusy || occupiedByOther || state.game_mode === 'AI_VS_AI'}
                  onClick={() => handleSelectTeam(t.team_code)}
                  className={`flex items-center justify-between gap-3 rounded-xl border p-3.5 text-left transition ${
                    mine
                      ? 'border-[var(--brand-success)] bg-[var(--surface-solid)] shadow-sm'
                      : occupiedByOther
                      ? 'cursor-not-allowed border-[var(--border-hairline)] bg-[var(--surface-inset)] opacity-75'
                      : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--border-accent)]'
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <TeamCrest code={t.team_code} size="md" />
                    <div className="min-w-0">
                      <div className="truncate font-display text-sm font-bold text-[var(--text-primary)]">
                        {t.team_name}
                      </div>
                      <div className="mt-0.5 flex items-center gap-1.5 text-xs">
                        {t.controller === 'HUMAN' ? (
                          <span className="font-semibold text-[var(--brand-success)]">
                            Owner: {t.owner_username} {mine ? '(You)' : ''}
                          </span>
                        ) : t.ai_active ? (
                          <span className="inline-flex items-center gap-1 text-[var(--brand-cyan-text)]">
                            <Bot className="h-3 w-3" aria-hidden="true" />
                            AI Agent ({t.strategy})
                          </span>
                        ) : (
                          <span className="text-[var(--text-muted)]">Unassigned (Manual / AI Off)</span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="shrink-0 font-mono text-xs font-bold text-[var(--brand-gold-text)]">
                    ₹{t.initial_purse_cr} Cr
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <section aria-labelledby="participants-heading" className="stadium-panel p-5 sm:p-6 lg:col-span-5">
          <h2 id="participants-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
            Participants ({participants.length}/{state.max_participants})
          </h2>
          <p className="text-xs text-[var(--text-muted)]">Live connection, franchise assignment, and readiness</p>

          <ul className="mt-4 space-y-2.5">
            {participants.map((p) => (
              <li
                key={p.participant_id}
                className="stadium-inset flex flex-wrap items-center justify-between gap-2 rounded-xl p-3"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      p.is_connected ? 'bg-[var(--brand-success)]' : 'bg-[var(--text-muted)]'
                    }`}
                    title={p.is_connected ? 'Connected' : 'Disconnected'}
                  />
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-sm font-semibold text-[var(--text-primary)]">
                      <span className="truncate">{p.username}</span>
                      {p.role === 'host' && (
                        <Crown className="h-3.5 w-3.5 shrink-0 text-[var(--brand-gold-text)]" aria-label="Room Host" />
                      )}
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)]">
                      Team: {p.assigned_team || 'Unassigned'} · {p.is_ready ? 'Ready' : 'Waiting'}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  {p.assigned_team && <TeamCrest code={p.assigned_team} size="sm" />}
                  {isHost && (
                    <select
                      aria-label={`Assign franchise for ${p.username}`}
                      value={p.assigned_team || ''}
                      onChange={(e) => handleHostAssign(p.participant_id, e.target.value)}
                      className="stadium-input rounded-lg px-2 py-1 text-xs"
                    >
                      <option value="">Unassigned</option>
                      {teams.map((t) => (
                        <option key={t.team_code} value={t.team_code}>
                          {t.team_code}
                        </option>
                      ))}
                    </select>
                  )}
                  {isHost && p.role !== 'host' && (
                    <button
                      type="button"
                      onClick={() => handleRemoveParticipant(p.participant_id)}
                      aria-label={`Remove ${p.username}`}
                      className="rounded-lg border border-[var(--brand-danger)]/45 p-1.5 text-[var(--brand-danger)] hover:bg-[var(--brand-danger)]/10"
                    >
                      <UserMinus className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
