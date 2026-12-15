import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Bot,
  Check,
  CheckCircle2,
  Copy,
  Gavel,
  Lock,
  PlusCircle,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import AuctionSimulator from './AuctionSimulator';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import TeamCrest from '../components/common/TeamCrest';
import { useAsyncData } from '../hooks/useAsyncData';
import { useAuth } from '../context/AuthContext';
import {
  auctionService,
  clearRoomSession,
  getRoomSession,
  pruneStaleRoomSessions,
  saveRoomSession,
} from '../services/auctionService';
import { playerService } from '../services/playerService';
import { FRANCHISE_META } from '../theme/auroraTheme';

const GAME_MODES = [
  {
    value: 'HUMAN_VS_AI',
    label: 'Human Manual / vs AI',
    desc: 'Manual bidding for your franchise; optionally enable AI for rivals.',
  },
  {
    value: 'MULTIPLAYER',
    label: 'Multiplayer Manual Room',
    desc: 'Private invite links; manual bidding for human participants.',
  },
  {
    value: 'AI_VS_AI',
    label: 'AI vs AI (AI-Only Simulation)',
    desc: 'Automated AI agents across all 10 franchises (manual bidding disabled).',
  },
  {
    value: 'FULL_SIMULATOR',
    label: 'Custom Manual Simulator',
    desc: 'Manual bidding with configurable budgets and custom player pool.',
  },
];

export default function AuctionHub() {
  const navigate = useNavigate();
  const { user, openAuthModal } = useAuth();
  const isAdmin = user?.role?.toLowerCase() === 'admin';
  const [activeTab, setActiveTab] = useState('create');

  const [title, setTitle] = useState('Aurora Stadium IPL 2026 Auction');
  const [season, setSeason] = useState('2026');
  const [auctionType, setAuctionType] = useState('Mega Auction');
  const [gameMode, setGameMode] = useState('HUMAN_VS_AI');
  const [hostName, setHostName] = useState('Team Director');

  useEffect(() => {
    if (user?.username && hostName === 'Team Director') {
      setHostName(user.username);
    }
  }, [user, hostName]);
  const [hostTeam, setHostTeam] = useState('RCB');
  const [maxParticipants, setMaxParticipants] = useState(10);
  const [expireHours, setExpireHours] = useState(24);
  const [password, setPassword] = useState('');
  const [defaultPurseCr, setDefaultPurseCr] = useState(100);
  const [squadLimit, setSquadLimit] = useState(25);
  const [overseasLimit, setOverseasLimit] = useState(8);
  const [bidIncrementCr, setBidIncrementCr] = useState(0.25);
  const [timerSeconds, setTimerSeconds] = useState(18);
  const [poolSize, setPoolSize] = useState(25);

  // Strict default: AI bidding is OFF by default
  const [aiBiddingEnabled, setAiBiddingEnabled] = useState(false);
  const [aiUnassignedEnabled, setAiUnassignedEnabled] = useState(false);
  const [aiSelectedTeams, setAiSelectedTeams] = useState([]);

  const [customBudgetsEnabled, setCustomBudgetsEnabled] = useState(false);
  const [teamBudgets, setTeamBudgets] = useState(
    Object.fromEntries(Object.keys(FRANCHISE_META).map((c) => [c, 100]))
  );
  const [selectedPlayerIds, setSelectedPlayerIds] = useState([]);
  const [playerFilter, setPlayerFilter] = useState('');

  const [inviteInput, setInviteInput] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState(null);
  const [createdRoom, setCreatedRoom] = useState(null);
  const [copied, setCopied] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [endingLive, setEndingLive] = useState(false);
  const [deleteModalError, setDeleteModalError] = useState(null);
  const [roomNotice, setRoomNotice] = useState(null);
  const [roomError, setRoomError] = useState(null);
  const [refreshingRooms, setRefreshingRooms] = useState(false);

  const {
    data: roomsData,
    setData: setRoomsData,
    refetch: refetchRooms,
  } = useAsyncData(() => auctionService.listRooms(), []);

  useEffect(() => {
    const rooms = roomsData?.rooms;
    if (!Array.isArray(rooms)) return;
    const ids = rooms.map((r) => r.room_id);
    pruneStaleRoomSessions(ids);
  }, [roomsData]);
  const { data: playersData } = useAsyncData(
    () => playerService.listPlayers({ search: playerFilter, limit: 36, sort_by: 'impact_score' }),
    [playerFilter]
  );

  const togglePlayerPick = (pid) => {
    setSelectedPlayerIds((prev) =>
      prev.includes(pid) ? prev.filter((id) => id !== pid) : [...prev, pid]
    );
  };

  const toggleAiTeam = (code) => {
    if (gameMode !== 'AI_VS_AI' && code === hostTeam) return;
    setAiSelectedTeams((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleGameModeChange = (nextMode) => {
    setGameMode(nextMode);
    if (nextMode === 'AI_VS_AI') {
      setAiBiddingEnabled(true);
      setAiUnassignedEnabled(true);
    } else if (gameMode === 'AI_VS_AI') {
      setAiBiddingEnabled(false);
      setAiUnassignedEnabled(false);
    }
  };

  const handleCreateRoom = async (e) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      const isAiOnlyMode = gameMode === 'AI_VS_AI';
      const effectiveAiEnabled = isAiOnlyMode ? true : aiBiddingEnabled;
      const effectiveAiUnassigned = isAiOnlyMode
        ? aiUnassignedEnabled || aiSelectedTeams.length === 0
        : effectiveAiEnabled
        ? aiUnassignedEnabled
        : false;
      const payload = {
        title,
        season,
        auction_type: auctionType,
        game_mode: gameMode,
        host_name: hostName,
        host_team: isAiOnlyMode ? null : hostTeam,
        max_participants: Number(maxParticipants),
        expire_hours: Number(expireHours),
        password: password.trim() || null,
        default_purse_cr: Number(defaultPurseCr),
        team_budgets: customBudgetsEnabled
          ? Object.fromEntries(Object.entries(teamBudgets).map(([k, v]) => [k, Number(v)]))
          : null,
        squad_limit: Number(squadLimit),
        overseas_limit: Number(overseasLimit),
        bid_increment_cr: Number(bidIncrementCr),
        timer_seconds: Number(timerSeconds),
        pool_size: Number(poolSize),
        player_ids: selectedPlayerIds.length > 0 ? selectedPlayerIds : null,
        ai_bidding_enabled: effectiveAiEnabled,
        ai_unassigned_enabled: effectiveAiUnassigned,
        ai_selected_teams: effectiveAiEnabled ? aiSelectedTeams : [],
      };
      const res = await auctionService.createRoom(payload);
      saveRoomSession(res.room_id, res.session_token, res.participant_id, res.invite_token);
      setRoomsData((prev) => {
        const prevRooms = Array.isArray(prev?.rooms) ? prev.rooms : [];
        if (prevRooms.some((r) => r.room_id === res.room_id)) return prev;
        return {
          ...(prev || {}),
          rooms: [
            {
              room_id: res.room_id,
              title: res.title,
              season: res.season,
              auction_type: res.auction_type,
              game_mode: res.game_mode,
              status: res.status,
              host_name: res.host_name,
              host_participant_id: res.host_participant_id,
              created_by_user_id: res.created_by_user_id,
              default_purse_cr: res.default_purse_cr,
              created_at: new Date().toISOString(),
            },
            ...prevRooms,
          ],
        };
      });
      setCreatedRoom(res);
      refetchRooms();
      if (gameMode !== 'MULTIPLAYER') {
        navigate(`/auction/room/${encodeURIComponent(res.room_id)}/lobby`, {
          state: { inviteToken: res.invite_token },
        });
      }
    } catch (err) {
      setCreateError(err.message || 'Failed to create auction room');
    } finally {
      setCreating(false);
    }
  };

  const inviteUrl = createdRoom?.invite_token
    ? `${window.location.origin}/auction/join/${createdRoom.invite_token}`
    : '';

  const handleCopyInvite = async () => {
    if (!inviteUrl) return;
    try {
      await navigator.clipboard.writeText(inviteUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore
    }
  };

  const handleQuickJoin = (e) => {
    e.preventDefault();
    const raw = inviteInput.trim();
    if (!raw) return;
    const token = raw.includes('/join/') ? raw.split('/join/').pop() : raw;
    navigate(`/auction/join/${encodeURIComponent(token)}`);
  };

  const openDeleteModal = (room) => {
    setDeleteTarget(room);
    setDeleteModalError(null);
  };

  const closeDeleteModal = () => {
    if (deleting || endingLive) return;
    setDeleteTarget(null);
    setDeleteModalError(null);
  };

  const handleEndLiveBeforeDelete = async () => {
    if (!deleteTarget) return;
    setEndingLive(true);
    setDeleteModalError(null);
    try {
      await auctionService.endAuction(deleteTarget.room_id);
      setDeleteTarget((prev) => (prev ? { ...prev, status: 'completed' } : null));
      await refetchRooms();
    } catch (err) {
      setDeleteModalError(err.message || 'Unable to end live auction.');
    } finally {
      setEndingLive(false);
    }
  };

  const handleRefreshRooms = async () => {
    setRefreshingRooms(true);
    setRoomError(null);
    try {
      const fresh = await refetchRooms();
      const count = fresh?.rooms?.length ?? 0;
      setRoomNotice(`Synced live room list from database (${count} active ${count === 1 ? 'room' : 'rooms'}).`);
    } catch (err) {
      setRoomError(err.message || 'Failed to refresh auction rooms.');
    } finally {
      setRefreshingRooms(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const targetId = deleteTarget.room_id;
    const targetTitle = deleteTarget.title;
    setDeleting(true);
    setDeleteModalError(null);
    setRoomError(null);
    setRoomNotice(null);
    try {
      const res = await auctionService.deleteRoom(targetId);
      clearRoomSession(targetId);
      if (createdRoom?.room_id === targetId) {
        setCreatedRoom(null);
      }
      setRoomsData((prev) =>
        prev
          ? {
              ...prev,
              rooms: (prev.rooms || []).filter((item) => item.room_id !== targetId),
            }
          : prev
      );
      setDeleteTarget(null);
      setRoomNotice(`Permanently deleted "${res.title || targetTitle}" (${targetId}).`);
      await refetchRooms();
    } catch (err) {
      const msg = err.message || 'Failed to delete auction room.';
      setDeleteModalError(msg);
      setRoomError(msg);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-gold-text)]">
            Interactive Bidding Arena
          </p>
          <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
            IPL Auction Game &amp; Strategy Hub
          </h1>
        </div>

        <div className="stadium-panel inline-flex flex-wrap p-1" role="tablist">
          {[
            { id: 'create', label: 'Auction Lobby', icon: PlusCircle },
            { id: 'rooms', label: `Active Rooms (${roomsData?.rooms?.length || 0})`, icon: Users },
            { id: 'simulator', label: 'Purse Strategy Tool', icon: Gavel },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={activeTab === id}
              onClick={() => {
                setActiveTab(id);
                if (id === 'rooms') refetchRooms();
              }}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                activeTab === id
                  ? 'stadium-btn-primary shadow-sm'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {activeTab === 'simulator' && <AuctionSimulator />}

      {activeTab === 'rooms' && (
        <div className="space-y-5">
          <form onSubmit={handleQuickJoin} className="stadium-panel flex flex-wrap items-end gap-3 p-5">
            <div className="min-w-[240px] flex-1">
              <label htmlFor="quick-invite-input" className="block text-xs font-medium text-[var(--text-secondary)]">
                Join Private Room via Invite Link or Token
              </label>
              <input
                id="quick-invite-input"
                type="text"
                value={inviteInput}
                onChange={(e) => setInviteInput(e.target.value)}
                placeholder="Paste invite URL or token..."
                className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              className="rounded-xl bg-[var(--brand-cyan)] px-4 py-2.5 text-xs font-bold text-white transition hover:opacity-90"
            >
              Open Invite
            </button>
            <button
              type="button"
              onClick={handleRefreshRooms}
              disabled={refreshingRooms}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3.5 py-2.5 text-xs font-semibold text-[var(--text-secondary)] transition hover:border-[var(--border-accent)] hover:text-[var(--text-primary)] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshingRooms ? 'animate-spin' : ''}`} aria-hidden="true" />
              {refreshingRooms ? 'Refreshing...' : 'Refresh List'}
            </button>
          </form>

          <ErrorBanner message={roomError} onRetry={() => setRoomError(null)} />

          {roomNotice && (
            <div
              role="status"
              className="flex items-center justify-between gap-3 rounded-xl border border-[var(--brand-success)]/40 bg-[var(--brand-success)]/12 px-4 py-3 text-sm text-[var(--brand-success)]"
            >
              <span className="inline-flex items-center gap-2 font-medium">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                {roomNotice}
              </span>
              <button
                type="button"
                onClick={() => setRoomNotice(null)}
                aria-label="Dismiss notification"
                className="rounded-lg p-1 hover:bg-[var(--brand-success)]/15"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          )}

          {isAdmin && (
            <div className="flex items-center gap-2 rounded-xl border border-[var(--brand-gold)]/40 bg-[var(--brand-gold)]/10 px-4 py-2.5 text-xs font-medium text-[var(--brand-gold-text)]">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Administrator Role Active ({user.username}) — You can manage and delete any auction room without additional tokens.
              </span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {(roomsData?.rooms || []).map((r) => (
              <div key={r.room_id} className="stadium-card flex flex-col justify-between p-5">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Badge
                        tone={
                          r.status === 'live'
                            ? 'success'
                            : r.status === 'completed' || r.status === 'cancelled'
                            ? 'neutral'
                            : 'gold'
                        }
                      >
                        {r.status.toUpperCase()}
                      </Badge>
                      {user?.user_id && r.created_by_user_id === user.user_id && (
                        <Badge tone="primary">Your Room</Badge>
                      )}
                    </div>
                    <span className="font-mono text-xs text-[var(--text-muted)]">IPL {r.season}</span>
                  </div>
                  <h2 className="mt-2.5 font-display text-base font-bold text-[var(--text-primary)]">{r.title}</h2>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    {r.game_mode.replace(/_/g, ' ')} · {r.auction_type} · Host: {r.host_name}
                  </p>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-3">
                  <span className="font-mono text-xs font-bold text-[var(--brand-gold-text)]">₹{r.default_purse_cr} Cr</span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openDeleteModal(r)}
                      aria-label={`Delete ${r.title}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--brand-danger)]/45 bg-gradient-to-r from-[#E11D48]/14 to-[#EC4899]/16 px-2.5 py-1.5 text-xs font-semibold text-[var(--brand-danger)] transition hover:border-[var(--brand-danger)] hover:from-[#E11D48] hover:to-[#EC4899] hover:text-white"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Delete
                    </button>
                    <Link
                      to={
                        r.status === 'live'
                          ? `/auction/room/${encodeURIComponent(r.room_id)}/live`
                          : r.status === 'completed'
                          ? `/auction/room/${encodeURIComponent(r.room_id)}/results`
                          : `/auction/room/${encodeURIComponent(r.room_id)}/lobby`
                      }
                      className="stadium-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold no-underline"
                    >
                      Enter Room
                    </Link>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {deleteTarget && (
            <div
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
              role="dialog"
              aria-modal="true"
              aria-labelledby="delete-room-modal-title"
            >
              <div className="stadium-card w-full max-w-md border-[var(--brand-danger)]/45 p-6 shadow-2xl">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#E11D48]/20 to-[#EC4899]/25 text-[var(--brand-danger)]">
                      <Trash2 className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <div>
                      <h2
                        id="delete-room-modal-title"
                        className="font-display text-lg font-bold text-[var(--text-primary)]"
                      >
                        Delete Auction Room
                      </h2>
                      <p className="text-xs text-[var(--text-muted)]">Permanent room removal</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={closeDeleteModal}
                    disabled={deleting || endingLive}
                    aria-label="Close confirmation modal"
                    className="rounded-lg p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>

                <div className="stadium-inset mt-4 space-y-1.5 rounded-xl p-3.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--text-muted)]">Room Name</span>
                    <span className="truncate font-semibold text-[var(--text-primary)]">{deleteTarget.title}</span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--text-muted)]">Room ID</span>
                    <code className="font-mono text-[var(--brand-cyan-text)]">{deleteTarget.room_id}</code>
                  </div>
                </div>

                <p className="mt-4 text-sm text-[var(--text-secondary)]">
                  Are you sure you want to permanently delete this auction room?
                </p>
                <p className="mt-1 text-xs text-[var(--text-muted)]">
                  This removes room participants, invites, bids, and auction-specific results without affecting global player statistics.
                </p>

                {deleteTarget.status === 'live' && (
                  <div className="mt-4 rounded-xl border border-[var(--brand-gold)]/45 bg-[var(--brand-gold)]/12 p-3 text-xs text-[var(--brand-gold-text)]">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                      <div className="space-y-2">
                        <p>Live auctions must be ended before deletion.</p>
                        {(getRoomSession(deleteTarget.room_id) ||
                          isAdmin ||
                          (user?.user_id && deleteTarget.created_by_user_id === user.user_id)) && (
                          <button
                            type="button"
                            onClick={handleEndLiveBeforeDelete}
                            disabled={endingLive}
                            className="rounded-lg bg-[var(--brand-gold)] px-3 py-1.5 text-[11px] font-bold text-[#2A1B02] transition hover:opacity-90 disabled:opacity-50"
                          >
                            {endingLive ? 'Ending Auction...' : 'End Live Auction First'}
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {!user && !getRoomSession(deleteTarget.room_id) && (
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-inset)] px-3 py-2.5 text-xs text-[var(--text-secondary)]">
                    <span>Sign in as the room creator or administrator to verify identity.</span>
                    <button
                      type="button"
                      onClick={openAuthModal}
                      className="rounded-lg bg-[var(--brand-primary)] px-2.5 py-1 text-[11px] font-semibold text-white hover:opacity-90"
                    >
                      Sign In
                    </button>
                  </div>
                )}

                {deleteModalError && (
                  <div className="mt-3 rounded-xl border border-[var(--brand-danger)]/45 bg-[var(--brand-danger)]/12 px-3 py-2 text-xs text-[var(--brand-danger)]">
                    {deleteModalError}
                  </div>
                )}

                <div className="mt-5 flex flex-wrap items-center justify-end gap-2.5">
                  <button
                    type="button"
                    onClick={closeDeleteModal}
                    disabled={deleting || endingLive}
                    className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] px-4 py-2 text-xs font-semibold text-[var(--text-secondary)] transition hover:text-[var(--text-primary)] disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmDelete}
                    disabled={deleting || endingLive || deleteTarget.status === 'live'}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#E11D48] to-[#EC4899] px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {deleting ? 'Deleting...' : 'Delete Permanently'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'create' && (
        <div className="space-y-5">
          <ErrorBanner message={createError} />

          {createdRoom && (
            <section className="stadium-card border-[var(--brand-success)] p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <Badge tone="success">Room Created · Ready for Participants</Badge>
                  <h2 className="mt-2 font-display text-lg font-bold text-[var(--text-primary)]">
                    {createdRoom.title}
                  </h2>
                  <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                    Share this secure invitation link with participants before launching the waiting lobby.
                  </p>
                </div>
                <Link
                  to={`/auction/room/${encodeURIComponent(createdRoom.room_id)}/lobby`}
                  className="rounded-xl bg-[var(--brand-success)] px-4 py-2.5 text-xs font-bold text-white no-underline hover:opacity-90"
                >
                  Enter Waiting Lobby →
                </Link>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2">
                <code className="stadium-inset flex-1 truncate rounded-xl px-3 py-2 font-mono text-xs text-[var(--brand-cyan-text)]">
                  {inviteUrl}
                </code>
                <button
                  type="button"
                  onClick={handleCopyInvite}
                  className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)]"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-[var(--brand-success)]" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy Invite Link'}
                </button>
              </div>
            </section>
          )}

          <form onSubmit={handleCreateRoom} className="stadium-card space-y-6 p-5 sm:p-6">
            <div>
              <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
                Configure New Auction Room
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Set budgets, squad &amp; overseas caps, explicit AI bidding rules, and multiplayer invite security
              </p>
            </div>

            <fieldset>
              <legend className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Game Mode
              </legend>
              <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {GAME_MODES.map((m) => {
                  const active = gameMode === m.value;
                  return (
                    <label
                      key={m.value}
                      className={`cursor-pointer rounded-xl border p-3.5 transition ${
                        active
                          ? 'border-[var(--brand-primary)] bg-[var(--surface-solid)] shadow-sm'
                          : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--border-accent)]'
                      }`}
                    >
                      <input
                        type="radio"
                        name="game_mode"
                        value={m.value}
                        checked={active}
                        onChange={() => handleGameModeChange(m.value)}
                        className="visually-hidden"
                      />
                      <div className="flex items-center justify-between">
                        <span className="font-display text-sm font-bold text-[var(--text-primary)]">{m.label}</span>
                        {m.value === 'AI_VS_AI' && <Bot className="h-4 w-4 text-[var(--brand-cyan-text)]" aria-hidden="true" />}
                        {m.value === 'MULTIPLAYER' && <Users className="h-4 w-4 text-[var(--brand-accent)]" aria-hidden="true" />}
                      </div>
                      <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-muted)]">{m.desc}</p>
                    </label>
                  );
                })}
              </div>
            </fieldset>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label htmlFor="room-title" className="block text-xs font-medium text-[var(--text-secondary)]">Room Title</label>
                <input id="room-title" type="text" required value={title} onChange={(e) => setTitle(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm" />
              </div>

              <div>
                <label htmlFor="room-host" className="block text-xs font-medium text-[var(--text-secondary)]">Host Name</label>
                <input id="room-host" type="text" required value={hostName} onChange={(e) => setHostName(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm" />
              </div>

              <div>
                <label htmlFor="room-season" className="block text-xs font-medium text-[var(--text-secondary)]">Auction Season</label>
                <select id="room-season" value={season} onChange={(e) => setSeason(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm">
                  <option value="2026">IPL 2026</option>
                  <option value="2025">IPL 2025</option>
                </select>
              </div>

              <div>
                <label htmlFor="room-type" className="block text-xs font-medium text-[var(--text-secondary)]">Auction Type</label>
                <select id="room-type" value={auctionType} onChange={(e) => setAuctionType(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm">
                  <option value="Mega Auction">Mega Auction</option>
                  <option value="Mini Auction">Mini Auction</option>
                  <option value="Custom Pool">Custom Pool</option>
                </select>
              </div>

              {gameMode !== 'AI_VS_AI' && (
                <div>
                  <label htmlFor="host-team" className="block text-xs font-medium text-[var(--text-secondary)]">Your Franchise</label>
                  <select id="host-team" value={hostTeam} onChange={(e) => setHostTeam(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm">
                    {Object.values(FRANCHISE_META).map((t) => (
                      <option key={t.code} value={t.code}>
                        {t.code} — {t.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label htmlFor="default-purse" className="block text-xs font-medium text-[var(--text-secondary)]">Team Budget (₹ Cr)</label>
                <input id="default-purse" type="number" min={10} max={250} step={5} value={defaultPurseCr} onChange={(e) => setDefaultPurseCr(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="squad-limit" className="block text-xs font-medium text-[var(--text-secondary)]">Squad Limit</label>
                <input id="squad-limit" type="number" min={2} max={30} value={squadLimit} onChange={(e) => setSquadLimit(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="overseas-limit" className="block text-xs font-medium text-[var(--text-secondary)]">Overseas Limit</label>
                <input id="overseas-limit" type="number" min={1} max={12} value={overseasLimit} onChange={(e) => setOverseasLimit(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="bid-inc" className="block text-xs font-medium text-[var(--text-secondary)]">Bid Increment (₹ Cr)</label>
                <select id="bid-inc" value={bidIncrementCr} onChange={(e) => setBidIncrementCr(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm">
                  <option value={0.25}>₹0.25 Cr</option>
                  <option value={0.5}>₹0.50 Cr</option>
                  <option value={1.0}>₹1.00 Cr</option>
                </select>
              </div>

              <div>
                <label htmlFor="timer-sec" className="block text-xs font-medium text-[var(--text-secondary)]">Lot Countdown (sec)</label>
                <input id="timer-sec" type="number" min={6} max={60} value={timerSeconds} onChange={(e) => setTimerSeconds(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="max-participants" className="block text-xs font-medium text-[var(--text-secondary)]">Max Participants</label>
                <input id="max-participants" type="number" min={1} max={10} value={maxParticipants} onChange={(e) => setMaxParticipants(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="expire-hours" className="block text-xs font-medium text-[var(--text-secondary)]">Invite Expiry (hours)</label>
                <input id="expire-hours" type="number" min={1} max={168} value={expireHours} onChange={(e) => setExpireHours(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>

              <div>
                <label htmlFor="room-password" className="flex items-center gap-1 text-xs font-medium text-[var(--text-secondary)]">
                  <Lock className="h-3 w-3 text-[var(--brand-gold-text)]" aria-hidden="true" />
                  Room Password (Optional)
                </label>
                <input id="room-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Leave blank for token-only" className="stadium-input mt-1 w-full rounded-xl px-3 py-2 text-sm" />
              </div>

              <div>
                <label htmlFor="pool-size" className="block text-xs font-medium text-[var(--text-secondary)]">Auto Pool Size</label>
                <input id="pool-size" type="number" min={5} max={100} value={poolSize} onChange={(e) => setPoolSize(e.target.value)} className="stadium-input mt-1 w-full rounded-xl px-3 py-2 font-mono text-sm" />
              </div>
            </div>

            {/* Explicit AI Bidding Controls — OFF by default */}
            <div className="stadium-inset space-y-3 rounded-xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
                    <ShieldCheck className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
                    {gameMode === 'AI_VS_AI'
                      ? 'AI-Only Simulation Controls (Active for 10 Franchises)'
                      : 'AI Bidding Controls (Disabled by Default — Manual Mode)'}
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    {gameMode === 'AI_VS_AI'
                      ? 'Manual franchise bidding is disabled in AI vs AI mode. Choose Human Manual / vs AI or Multiplayer above for human bidding.'
                      : 'Human-controlled teams bid manually. Enable AI below only if you want computer-controlled rivals.'}
                  </p>
                </div>

                <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-solid)] px-3.5 py-2 text-xs font-bold text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={gameMode === 'AI_VS_AI' ? true : aiBiddingEnabled}
                    disabled={gameMode === 'AI_VS_AI'}
                    onChange={(e) => setAiBiddingEnabled(e.target.checked)}
                    className="accent-[var(--brand-primary)]"
                  />
                  Enable AI Bidding
                </label>
              </div>

              {aiBiddingEnabled && (
                <div className="space-y-3 border-t border-[var(--border-hairline)] pt-3">
                  <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-[var(--text-primary)]">
                    <input
                      type="checkbox"
                      checked={aiUnassignedEnabled}
                      onChange={(e) => setAiUnassignedEnabled(e.target.checked)}
                      className="accent-[var(--brand-primary)]"
                    />
                    Enable AI for all unassigned teams
                  </label>

                  <div>
                    <span className="block text-[11px] font-medium text-[var(--text-muted)]">
                      Or enable AI for selected franchises (human-owned teams are always excluded):
                    </span>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {Object.keys(FRANCHISE_META).map((code) => {
                        const isHumanHost = gameMode !== 'AI_VS_AI' && code === hostTeam;
                        const active = aiSelectedTeams.includes(code) && !isHumanHost;
                        return (
                          <button
                            key={code}
                            type="button"
                            disabled={isHumanHost}
                            onClick={() => toggleAiTeam(code)}
                            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition ${
                              isHumanHost
                                ? 'cursor-not-allowed border-[var(--border-hairline)] opacity-45'
                                : active
                                ? 'border-[var(--brand-primary)] bg-[var(--brand-primary)] text-white'
                                : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)]'
                            }`}
                          >
                            <TeamCrest code={code} size="sm" />
                            <span>{code}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Optional Per-Team Budget Overrides */}
            <div className="stadium-inset rounded-xl p-4">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-[var(--text-primary)]">
                <input
                  type="checkbox"
                  checked={customBudgetsEnabled}
                  onChange={(e) => setCustomBudgetsEnabled(e.target.checked)}
                  className="accent-[var(--brand-primary)]"
                />
                Customize Individual Franchise Budgets
              </label>

              {customBudgetsEnabled && (
                <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
                  {Object.keys(FRANCHISE_META).map((code) => (
                    <div key={code} className="flex items-center gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-2">
                      <TeamCrest code={code} size="sm" />
                      <input
                        type="number"
                        aria-label={`${code} budget in Cr`}
                        min={10}
                        max={250}
                        value={teamBudgets[code]}
                        onChange={(e) =>
                          setTeamBudgets((prev) => ({ ...prev, [code]: e.target.value }))
                        }
                        className="w-full bg-transparent font-mono text-xs text-[var(--text-primary)] focus:outline-none"
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Optional Custom Player Selection */}
            <div className="stadium-inset rounded-xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold text-[var(--text-primary)]">
                  Custom Player Pool Selection ({selectedPlayerIds.length} selected · leave empty for top {poolSize} by Impact)
                </div>
                <input
                  type="search"
                  value={playerFilter}
                  onChange={(e) => setPlayerFilter(e.target.value)}
                  placeholder="Filter players..."
                  aria-label="Filter auction player pool"
                  className="stadium-input rounded-lg px-3 py-1.5 text-xs"
                />
              </div>

              <div className="mt-3 grid max-h-48 grid-cols-2 gap-2 overflow-y-auto sm:grid-cols-3 lg:grid-cols-4">
                {(playersData?.players || []).map((p) => {
                  const picked = selectedPlayerIds.includes(p.player_id);
                  return (
                    <button
                      key={p.player_id}
                      type="button"
                      onClick={() => togglePlayerPick(p.player_id)}
                      className={`flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-left text-xs transition ${
                        picked
                          ? 'border-[var(--brand-primary)] bg-[var(--brand-primary)]/15 text-[var(--text-primary)] font-semibold'
                          : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
                      }`}
                    >
                      <span className="truncate">{p.full_name || p.name}</span>
                      <span className="ml-2 shrink-0 font-mono text-[10px] text-[var(--brand-gold-text)]">
                        ₹{Number(p.base_price_cr || 1).toFixed(1)}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={creating}
                className="stadium-btn-primary inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-bold disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                {creating ? 'Creating Room...' : 'Create Auction Room & Generate Invite'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
