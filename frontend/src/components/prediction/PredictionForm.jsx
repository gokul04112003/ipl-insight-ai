import { useEffect, useMemo, useState } from 'react';
import { Crosshair, Search } from 'lucide-react';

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
  loading = false,
}) {
  const [searchText, setSearchText] = useState('');
  const [selectedId, setSelectedId] = useState(initialPlayerId);
  const [venueProfile, setVenueProfile] = useState('balanced');
  const [targetRole, setTargetRole] = useState('AUTO');
  const [seasonContext, setSeasonContext] = useState('2025');

  useEffect(() => {
    if (initialPlayerId) {
      setSelectedId(initialPlayerId);
      const found = players.find((p) => p.player_id === initialPlayerId);
      if (found) setSearchText(found.name);
    }
  }, [initialPlayerId, players]);

  const filteredPlayers = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return players.slice(0, 60);
    return players
      .filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          (p.current_team && p.current_team.toLowerCase().includes(q)) ||
          (p.role && p.role.toLowerCase().includes(q))
      )
      .slice(0, 60);
  }, [players, searchText]);

  useEffect(() => {
    if (!selectedId && filteredPlayers.length > 0) {
      setSelectedId(filteredPlayers[0].player_id);
    }
  }, [filteredPlayers, selectedId]);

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
          <p className="text-xs text-[var(--text-muted)]">
            Runs XGBoost + Random Forest inference against verified franchise squad snapshots
          </p>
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
                  {p.name} ({p.role} · {p.current_team || 'IPL'})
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
    </form>
  );
}
