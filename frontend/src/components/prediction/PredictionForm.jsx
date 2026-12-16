import { useEffect, useMemo, useState } from 'react';
import { Crosshair, Lock, Search, UserPlus } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { tradeService } from '../../services/tradeService';
import { FRANCHISE_META } from '../../theme/auroraTheme';

const VENUE_CONDITIONS = [
  { value: 'balanced', label: 'Balanced Surface (All Venues)' },
  { value: 'batting_friendly', label: 'High-Scoring (Chinnaswamy / Wankhede)' },
  { value: 'spin_friendly', label: 'Spin Assist (Chepauk / Ekana)' },
  { value: 'pace_bounce', label: 'Pace & Bounce (Ahmedabad / Mullanpur)' },
];

export default function PredictionForm({
  players = [],
  initialPlayerId = '',
  onSubmit,
  onPlayerAdded,
  loading = false,
}) {
  const { isAdmin, openAuthModal } = useAuth();
  const [searchText, setSearchText] = useState('');
  const [selectedId, setSelectedId] = useState(initialPlayerId);
  const [venueProfile, setVenueProfile] = useState('balanced');
  const [targetRole, setTargetRole] = useState('AUTO');
  const [seasonContext, setSeasonContext] = useState('2025');

  const [showAddMissing, setShowAddMissing] = useState(false);
  const [newName, setNewName] = useState('');
  const [newRole, setNewRole] = useState('All-Rounder');
  const [newNationality, setNewNationality] = useState('India');
  const [newTeam, setNewTeam] = useState('FREE_AGENT');
  const [addingPlayer, setAddingPlayer] = useState(false);
  const [addError, setAddError] = useState('');
  const [addSuccess, setAddSuccess] = useState('');

  useEffect(() => {
    if (initialPlayerId) {
      setSelectedId(initialPlayerId);
      const found = players.find((p) => p.player_id === initialPlayerId);
      if (found) setSearchText(found.full_name || found.name);
    }
  }, [initialPlayerId, players]);

  const filteredPlayers = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return players.slice(0, 100);
    return players
      .filter((p) => {
        const shortName = (p.name || '').toLowerCase();
        const fullName = (p.full_name || '').toLowerCase();
        const team = (p.current_team || '').toLowerCase();
        const role = (p.role || '').toLowerCase();
        return (
          fullName.includes(q) ||
          shortName.includes(q) ||
          team.includes(q) ||
          role.includes(q)
        );
      })
      .slice(0, 100);
  }, [players, searchText]);

  useEffect(() => {
    if (filteredPlayers.length === 0) {
      if (selectedId) setSelectedId('');
      return;
    }
    if (!selectedId || !filteredPlayers.some((p) => p.player_id === selectedId)) {
      setSelectedId(filteredPlayers[0].player_id);
    }
  }, [filteredPlayers, selectedId]);

  const handleAddMissingPlayer = async () => {
    const clean = (newName || searchText).trim();
    if (clean.length < 2) {
      setAddError('Enter a player name (at least 2 characters).');
      return;
    }
    setAddingPlayer(true);
    setAddError('');
    setAddSuccess('');
    try {
      const res = await tradeService.registerMissingPlayer({
        name: clean,
        role: newRole,
        nationality: newNationality,
        team_code: newTeam,
        transaction_type: newTeam === 'FREE_AGENT' ? 'Release' : 'Retained',
        source: 'Franchise Fit Custom Player Registry',
      });
      const added = res.player;
      setAddSuccess(`${res.created ? 'Added' : 'Updated'} ${added.full_name} in player pool.`);
      setSearchText(added.full_name);
      setNewName('');
      setShowAddMissing(false);
      if (onPlayerAdded) await onPlayerAdded();
      setSelectedId(added.player_id);
    } catch (err) {
      setAddError(err.message || 'Could not add player');
    } finally {
      setAddingPlayer(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!selectedId) return;
    onSubmit({
      player_id: selectedId,
      venue_profile: venueProfile,
      target_role: targetRole === 'AUTO' ? null : targetRole,
      season: seasonContext,
    });
  };

  return (
    <form
      onSubmit={handleSubmit}
      aria-labelledby="prediction-form-title"
      className="stadium-card p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="prediction-form-title" className="font-display text-lg font-bold text-[var(--text-primary)]">
            Player Selection &amp; Match Context
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-xs text-[var(--text-muted)]">
              Runs XGBoost + Random Forest inference against verified franchise squad snapshots
            </p>
            {isAdmin && (
              <button
                type="button"
                onClick={() => {
                  if (!newName && searchText.trim()) setNewName(searchText.trim());
                  setShowAddMissing((prev) => !prev);
                }}
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--brand-cyan-text)] hover:bg-[var(--surface-inset)]"
              >
                <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                {showAddMissing ? 'Hide Add Player' : '+ Add Missing Player'}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-12">
        <div className="md:col-span-5">
          <label htmlFor="fit-player-filter" className="block text-xs font-medium text-[var(--text-secondary)]">
            Filter Player Pool
          </label>
          <div className="relative mt-1.5">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <input
              id="fit-player-filter"
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Type player name..."
              className="stadium-input w-full rounded-xl py-2 pl-9 pr-3 text-sm"
            />
          </div>
        </div>

        <div className="md:col-span-4">
          <label htmlFor="fit-player-select" className="block text-xs font-medium text-[var(--text-secondary)]">
            Select Player
          </label>
          <select
            id="fit-player-select"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            required
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            {filteredPlayers.length === 0 ? (
              <option value="">No matching players</option>
            ) : (
              filteredPlayers.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name || p.name} ({p.role} · {p.current_team || 'IPL'})
                </option>
              ))
            )}
          </select>
        </div>

        <div className="md:col-span-3">
          <label htmlFor="fit-role-override" className="block text-xs font-medium text-[var(--text-secondary)]">
            Target Slot
          </label>
          <select
            id="fit-role-override"
            value={targetRole}
            onChange={(e) => setTargetRole(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            <option value="AUTO">Natural Role (Auto)</option>
            <option value="Batter">Top / Middle Order Batter</option>
            <option value="All-Rounder">All-Rounder</option>
            <option value="Bowler">Specialist Bowler</option>
            <option value="Wicketkeeper">Wicketkeeper-Batter</option>
          </select>
        </div>

        <div className="md:col-span-5">
          <label htmlFor="fit-venue-select" className="block text-xs font-medium text-[var(--text-secondary)]">
            Venue Condition Scenario
          </label>
          <select
            id="fit-venue-select"
            value={venueProfile}
            onChange={(e) => setVenueProfile(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            {VENUE_CONDITIONS.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-3">
          <label htmlFor="fit-season-select" className="block text-xs font-medium text-[var(--text-secondary)]">
            Squad Snapshot Window
          </label>
          <select
            id="fit-season-select"
            value={seasonContext}
            onChange={(e) => setSeasonContext(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            <option value="2025">Latest Verified (2025)</option>
            <option value="2024">2024 Squad Cycle</option>
          </select>
        </div>

        <div className="flex items-end md:col-span-4">
          <button
            type="submit"
            disabled={loading || !selectedId}
            className="stadium-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Crosshair className="h-4 w-4" aria-hidden="true" />
            {loading ? 'Evaluating All 10 Franchises...' : 'Compute Franchise Suitability'}
          </button>
        </div>
      </div>

      {addError && (
        <p className="mt-3 text-xs font-medium text-[var(--brand-danger)]">{addError}</p>
      )}
      {addSuccess && (
        <p className="mt-3 text-xs font-medium text-[var(--brand-success)]">{addSuccess}</p>
      )}

      {!isAdmin && searchText.trim().length >= 2 && filteredPlayers.length === 0 && (
        <div className="stadium-inset mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-hairline)] px-4 py-2.5 text-xs text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <Lock className="h-3.5 w-3.5 text-[var(--brand-gold-text)]" aria-hidden="true" />
            No player matched &ldquo;{searchText.trim()}&rdquo;. Only administrators can add new players.
          </span>
          <button
            type="button"
            onClick={openAuthModal}
            className="rounded-lg border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-2.5 py-1 font-semibold text-[var(--brand-cyan-text)]"
          >
            Admin Sign In
          </button>
        </div>
      )}

      {isAdmin && (showAddMissing || (searchText.trim().length >= 2 && filteredPlayers.length === 0)) && (
        <div className="stadium-inset mt-4 rounded-xl border border-[var(--border-cyan)]/45 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--brand-cyan-text)]">
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Add Custom / Missing Player to Pool
            </span>
            {filteredPlayers.length === 0 && searchText.trim().length >= 2 && (
              <span className="text-[11px] text-[var(--text-muted)]">
                &ldquo;{searchText.trim()}&rdquo; not in pool yet — add below
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-12">
            <div className="md:col-span-4">
              <label htmlFor="fit-add-name" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Player Name
              </label>
              <input
                id="fit-add-name"
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder={searchText.trim() || 'Enter player name...'}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              />
            </div>
            <div className="md:col-span-2">
              <label htmlFor="fit-add-role" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Role
              </label>
              <select
                id="fit-add-role"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                <option value="Batter">Batter</option>
                <option value="Bowler">Bowler</option>
                <option value="All-Rounder">All-Rounder</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label htmlFor="fit-add-nat" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Nationality
              </label>
              <input
                id="fit-add-nat"
                type="text"
                value={newNationality}
                onChange={(e) => setNewNationality(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              />
            </div>
            <div className="md:col-span-2">
              <label htmlFor="fit-add-team" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Franchise / Pool
              </label>
              <select
                id="fit-add-team"
                value={newTeam}
                onChange={(e) => setNewTeam(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                <option value="FREE_AGENT">FREE_AGENT (Auction Pool)</option>
                {Object.keys(FRANCHISE_META).map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div className="flex items-end md:col-span-2">
              <button
                type="button"
                onClick={handleAddMissingPlayer}
                disabled={addingPlayer}
                className="stadium-btn-primary w-full rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50"
              >
                {addingPlayer ? 'Adding...' : 'Add Player'}
              </button>
            </div>
          </div>
        </div>
      )}
    </form>
  );
}
