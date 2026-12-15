import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { KeyRound, ShieldCheck, Users } from 'lucide-react';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import { useAuth } from '../context/AuthContext';
import { useAsyncData } from '../hooks/useAsyncData';
import { auctionService, saveRoomSession } from '../services/auctionService';
import { FRANCHISE_META } from '../theme/auroraTheme';

export default function JoinAuctionRoom() {
  const { inviteToken } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [preferredTeam, setPreferredTeam] = useState('');
  const [joining, setJoining] = useState(false);
  const [joinError, setJoinError] = useState(null);

  useEffect(() => {
    if (user?.username && !username) {
      setUsername(user.username);
    }
  }, [user, username]);

  const { data: preview, loading, error } = useAsyncData(
    () => auctionService.previewInvite(inviteToken),
    [inviteToken]
  );

  const handleJoin = async (e) => {
    e.preventDefault();
    setJoining(true);
    setJoinError(null);
    try {
      const res = await auctionService.joinInvite(inviteToken, {
        username,
        password: password || null,
        preferred_team: preferredTeam || null,
      });
      saveRoomSession(res.room_id, res.session_token, res.participant_id, inviteToken);
      navigate(
        res.status === 'live'
          ? `/auction/room/${encodeURIComponent(res.room_id)}/live`
          : `/auction/room/${encodeURIComponent(res.room_id)}/lobby`
      );
    } catch (err) {
      setJoinError(err.message || 'Unable to join auction room');
    } finally {
      setJoining(false);
    }
  };

  if (loading) return <LoadingPanel label="Verifying invitation token..." />;

  return (
    <div className="mx-auto max-w-2xl space-y-6 py-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
          Private Invitation Access
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
          Join Multiplayer Auction Room
        </h1>
      </div>

      <ErrorBanner message={error || joinError} />

      {preview && (
        <form onSubmit={handleJoin} className="stadium-card space-y-5 p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
            <div>
              <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">{preview.title}</h2>
              <p className="mt-1 text-xs text-[var(--text-muted)]">
                Host: {preview.host_name} · IPL {preview.season} · {preview.auction_type}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone="cyan">
                <Users className="h-3 w-3" aria-hidden="true" />
                {preview.participant_count}/{preview.max_participants} Joined
              </Badge>
              <Badge tone={preview.status === 'live' ? 'success' : 'gold'}>
                {preview.status.toUpperCase()}
              </Badge>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <label htmlFor="join-username" className="block text-xs font-medium text-[var(--text-secondary)]">
                Display Username
              </label>
              <input
                id="join-username"
                type="text"
                required
                minLength={2}
                maxLength={40}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter your franchise director name..."
                className="stadium-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
              />
            </div>

            {preview.requires_password && (
              <div>
                <label htmlFor="join-password" className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
                  <KeyRound className="h-3.5 w-3.5 text-[var(--brand-gold-text)]" aria-hidden="true" />
                  Room Password
                </label>
                <input
                  id="join-password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter room password..."
                  className="stadium-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
                />
              </div>
            )}

            <div>
              <span className="block text-xs font-medium text-[var(--text-secondary)]">
                Claim Franchise (Optional — can also pick in lobby)
              </span>
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-5">
                {Object.keys(FRANCHISE_META).map((code) => {
                  const taken = (preview.occupied_teams || []).includes(code);
                  const active = preferredTeam === code;
                  return (
                    <button
                      key={code}
                      type="button"
                      disabled={taken}
                      onClick={() => setPreferredTeam(active ? '' : code)}
                      className={`flex items-center gap-2 rounded-xl border px-2.5 py-2 text-xs font-semibold transition ${
                        taken
                          ? 'cursor-not-allowed border-[var(--border-hairline)] bg-[var(--surface-inset)] text-[var(--text-muted)] opacity-45'
                          : active
                          ? 'border-[var(--brand-success)] bg-[var(--brand-success)]/15 text-[var(--text-primary)]'
                          : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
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

          <button
            type="submit"
            disabled={joining || !username.trim()}
            className="stadium-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-bold disabled:opacity-50"
          >
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            {joining ? 'Authenticating...' : 'Join Waiting Lobby'}
          </button>
        </form>
      )}
    </div>
  );
}
