import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CheckCircle2, Lock, Pencil, Trash2, UserPlus, X } from 'lucide-react';
import PlayerSearch from '../components/players/PlayerSearch';
import PlayerCard from '../components/players/PlayerCard';
import ErrorBanner from '../components/common/ErrorBanner';
import EmptyState from '../components/common/EmptyState';
import LoadingPanel from '../components/common/LoadingPanel';
import { useAuth } from '../context/AuthContext';
import { useAsyncData } from '../hooks/useAsyncData';
import { playerService } from '../services/playerService';
import { FRANCHISE_META } from '../theme/auroraTheme';
import { staggerContainerVariants, staggerItemVariants } from '../animations/motionVariants';

export default function Players() {
  const { isAdmin, openAuthModal } = useAuth();
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [role, setRole] = useState('ALL');
  const [team, setTeam] = useState('ALL');
  const [sortBy, setSortBy] = useState('impact_score');
  const [limit, setLimit] = useState(24);

  const [formMode, setFormMode] = useState(null); // null | 'add' | 'edit'
  const [editingPlayerId, setEditingPlayerId] = useState('');
  const [formName, setFormName] = useState('');
  const [formRole, setFormRole] = useState('All-Rounder');
  const [formNationality, setFormNationality] = useState('India');
  const [formTeam, setFormTeam] = useState('FREE_AGENT');
  const [formBasePrice, setFormBasePrice] = useState('0.5');
  const [savingPlayer, setSavingPlayer] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [deletingPlayer, setDeletingPlayer] = useState(false);
  const [adminFeedback, setAdminFeedback] = useState('');
  const [adminError, setAdminError] = useState('');

  useEffect(() => {
    const q = searchParams.get('search');
    if (q !== null) setSearch(q);
  }, [searchParams]);

  const { data, loading, error, refetch } = useAsyncData(
    () =>
      playerService.listPlayers({
        search,
        role,
        team,
        sort_by: sortBy,
        limit,
      }),
    [search, role, team, sortBy, limit]
  );

  const players = data?.players || [];
  const total = data?.total || 0;

  const openAddForm = () => {
    setFormMode('add');
    setEditingPlayerId('');
    setFormName('');
    setFormRole('All-Rounder');
    setFormNationality('India');
    setFormTeam(team !== 'ALL' ? team : 'FREE_AGENT');
    setFormBasePrice('0.5');
    setAdminError('');
    setAdminFeedback('');
  };

  const openEditForm = (player) => {
    setFormMode('edit');
    setEditingPlayerId(player.player_id);
    setFormName(player.full_name || player.name || '');
    setFormRole(player.role || 'All-Rounder');
    setFormNationality(player.nationality || 'India');
    setFormTeam(player.current_team || 'FREE_AGENT');
    setFormBasePrice(String(player.base_price_cr ?? 0.5));
    setAdminError('');
    setAdminFeedback('');
  };

  const handleSavePlayer = async (e) => {
    e.preventDefault();
    const cleanName = formName.trim();
    if (cleanName.length < 2) {
      setAdminError('Player name must be at least 2 characters.');
      return;
    }
    setSavingPlayer(true);
    setAdminError('');
    setAdminFeedback('');
    try {
      const priceVal = Math.max(0.1, Number(formBasePrice) || 0.5);
      if (formMode === 'add') {
        const res = await playerService.createPlayer({
          name: cleanName,
          role: formRole,
          nationality: formNationality.trim() || 'India',
          current_team: formTeam,
          base_price_cr: priceVal,
        });
        setAdminFeedback(
          `${res.created ? 'Added' : 'Updated'} ${res.player.full_name} (${res.player.current_team || 'FREE_AGENT'}).`
        );
      } else if (formMode === 'edit' && editingPlayerId) {
        const updated = await playerService.updatePlayer(editingPlayerId, {
          full_name: cleanName,
          name: cleanName,
          role: formRole,
          nationality: formNationality.trim() || 'India',
          current_team: formTeam,
          base_price_cr: priceVal,
        });
        setAdminFeedback(`Updated ${updated.full_name || updated.name}.`);
      }
      setFormMode(null);
      await refetch();
    } catch (err) {
      setAdminError(err.message || 'Could not save player changes');
    } finally {
      setSavingPlayer(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!pendingDelete) return;
    setDeletingPlayer(true);
    setAdminError('');
    setAdminFeedback('');
    try {
      const res = await playerService.deletePlayer(pendingDelete.player_id);
      setAdminFeedback(`Deleted ${res.name || pendingDelete.name} from player list.`);
      setPendingDelete(null);
      await refetch();
    } catch (err) {
      setAdminError(err.message || 'Could not delete player');
    } finally {
      setDeletingPlayer(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
            Verified Player Database
          </p>
          <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
            Player Explorer
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="font-mono text-xs text-[var(--text-secondary)]">
            Showing {players.length} of {total} indexed IPL players
          </div>
          {isAdmin ? (
            <button
              type="button"
              onClick={() => (formMode === 'add' ? setFormMode(null) : openAddForm())}
              className="stadium-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
            >
              <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
              {formMode === 'add' ? 'Close Add Form' : '+ Add Player'}
            </button>
          ) : (
            <button
              type="button"
              onClick={openAuthModal}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] px-3 py-1.5 text-xs font-medium text-[var(--text-muted)] hover:border-[var(--border-cyan)] hover:text-[var(--brand-cyan-text)]"
            >
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              Admin Sign In to Edit List
            </button>
          )}
        </div>
      </div>

      {isAdmin && formMode && (
        <form
          onSubmit={handleSavePlayer}
          className="stadium-panel rounded-2xl border border-[var(--border-cyan)]/45 p-5"
        >
          <div className="mb-3 flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--brand-cyan-text)]">
              {formMode === 'edit' ? (
                <>
                  <Pencil className="h-4 w-4" aria-hidden="true" />
                  Edit Player Details
                </>
              ) : (
                <>
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  Add New Player to Player List
                </>
              )}
            </span>
            <button
              type="button"
              onClick={() => setFormMode(null)}
              className="rounded-lg p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              aria-label="Close player form"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <label htmlFor="admin-player-name" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Player Name
              </label>
              <input
                id="admin-player-name"
                type="text"
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                required
                placeholder="Full player name..."
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              />
            </div>
            <div className="lg:col-span-2">
              <label htmlFor="admin-player-role" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Role
              </label>
              <select
                id="admin-player-role"
                value={formRole}
                onChange={(e) => setFormRole(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                <option value="Batter">Batter</option>
                <option value="Bowler">Bowler</option>
                <option value="All-Rounder">All-Rounder</option>
              </select>
            </div>
            <div className="lg:col-span-2">
              <label htmlFor="admin-player-nat" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Nationality
              </label>
              <input
                id="admin-player-nat"
                type="text"
                value={formNationality}
                onChange={(e) => setFormNationality(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              />
            </div>
            <div className="lg:col-span-2">
              <label htmlFor="admin-player-team" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Franchise / Pool
              </label>
              <select
                id="admin-player-team"
                value={formTeam}
                onChange={(e) => setFormTeam(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                <option value="FREE_AGENT">FREE_AGENT (Auction Pool)</option>
                {Object.keys(FRANCHISE_META).map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div className="lg:col-span-1">
              <label htmlFor="admin-player-price" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Base (Cr)
              </label>
              <input
                id="admin-player-price"
                type="number"
                step="0.25"
                min="0.1"
                max="25"
                value={formBasePrice}
                onChange={(e) => setFormBasePrice(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-2.5 py-2 text-xs"
              />
            </div>
            <div className="flex items-end lg:col-span-2">
              <button
                type="submit"
                disabled={savingPlayer}
                className="stadium-btn-primary w-full rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50"
              >
                {savingPlayer ? 'Saving...' : formMode === 'edit' ? 'Save Changes' : 'Add Player'}
              </button>
            </div>
          </div>
        </form>
      )}

      {isAdmin && pendingDelete && (
        <div
          role="alertdialog"
          aria-label="Confirm player deletion"
          className="stadium-panel flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--brand-danger)]/50 bg-[var(--brand-danger)]/10 px-4 py-3 text-xs"
        >
          <span className="inline-flex items-center gap-2 font-medium text-[var(--text-primary)]">
            <Trash2 className="h-4 w-4 text-[var(--brand-danger)]" aria-hidden="true" />
            Permanently delete <strong>{pendingDelete.full_name || pendingDelete.name}</strong> from the player list?
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPendingDelete(null)}
              className="rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-1.5 font-semibold text-[var(--text-secondary)]"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleConfirmDelete}
              disabled={deletingPlayer}
              className="rounded-lg bg-[var(--brand-danger)] px-3 py-1.5 font-semibold text-white disabled:opacity-50"
            >
              {deletingPlayer ? 'Deleting...' : 'Confirm Delete'}
            </button>
          </div>
        </div>
      )}

      {adminFeedback && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-[var(--brand-success)]/45 bg-[var(--brand-success)]/12 px-4 py-2.5 text-xs font-medium text-[var(--brand-success)]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{adminFeedback}</span>
        </div>
      )}

      <PlayerSearch
        search={search}
        onSearchChange={(val) => {
          setSearch(val);
          setLimit(24);
        }}
        role={role}
        onRoleChange={(val) => {
          setRole(val);
          setLimit(24);
        }}
        team={team}
        onTeamChange={(val) => {
          setTeam(val);
          setLimit(24);
        }}
        sortBy={sortBy}
        onSortChange={setSortBy}
      />

      <ErrorBanner message={error || adminError} onRetry={refetch} />

      {loading ? (
        <LoadingPanel label="Querying verified IPL player index..." />
      ) : players.length === 0 ? (
        <EmptyState
          title="No matching players found"
          description="Adjust your search query or clear the role/franchise filters."
          action={
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setRole('ALL');
                setTeam('ALL');
              }}
              className="stadium-btn-primary rounded-lg px-4 py-2 text-xs font-semibold"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <>
          <motion.div
            variants={staggerContainerVariants}
            initial="hidden"
            animate="visible"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
          >
            {players.map((player) => (
              <motion.div key={player.player_id} variants={staggerItemVariants}>
                <PlayerCard
                  player={player}
                  isAdmin={isAdmin}
                  onEdit={openEditForm}
                  onDelete={(p) => {
                    setPendingDelete(p);
                    setAdminError('');
                    setAdminFeedback('');
                  }}
                />
              </motion.div>
            ))}
          </motion.div>

          {players.length < total && (
            <div className="flex justify-center pt-2">
              <button
                type="button"
                onClick={() => setLimit((prev) => prev + 24)}
                className="stadium-card rounded-xl border border-[var(--border-accent)] px-5 py-2.5 text-sm font-semibold text-[var(--text-primary)] transition hover:border-[var(--brand-cyan)]"
              >
                Load More Players ({total - players.length} remaining)
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
