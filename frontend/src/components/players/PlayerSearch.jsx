import { Search } from 'lucide-react';
import { FRANCHISE_META } from '../../theme/auroraTheme';

const ROLES = [
  { value: 'ALL', label: 'All Roles' },
  { value: 'Batter', label: 'Batter' },
  { value: 'Bowler', label: 'Bowler' },
  { value: 'All-Rounder', label: 'All-Rounder' },
  { value: 'Wicketkeeper', label: 'Wicketkeeper' },
];

const SORT_OPTIONS = [
  { value: 'impact_score', label: 'Impact Index' },
  { value: 'runs', label: 'Total Runs' },
  { value: 'wickets', label: 'Total Wickets' },
  { value: 'strike_rate', label: 'Strike Rate' },
  { value: 'matches', label: 'Matches Played' },
];

export default function PlayerSearch({
  search,
  onSearchChange,
  role,
  onRoleChange,
  team,
  onTeamChange,
  sortBy,
  onSortChange,
}) {
  return (
    <search className="stadium-panel p-4 sm:p-5">
      <form
        onSubmit={(e) => e.preventDefault()}
        className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-12"
      >
        <div className="lg:col-span-5">
          <label htmlFor="player-explorer-search" className="block text-xs font-medium text-[var(--text-secondary)]">
            Player Name
          </label>
          <div className="relative mt-1.5">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <input
              id="player-explorer-search"
              type="search"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search e.g. Khaleel Ahmed, Virat Kohli, Jasprit Bumrah..."
              className="stadium-input w-full rounded-xl py-2 pl-9 pr-3 text-sm"
            />
          </div>
        </div>

        <div className="lg:col-span-3">
          <label htmlFor="player-role-filter" className="block text-xs font-medium text-[var(--text-secondary)]">
            Role
          </label>
          <select
            id="player-role-filter"
            value={role}
            onChange={(e) => onRoleChange(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            {ROLES.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </div>

        <div className="lg:col-span-2">
          <label htmlFor="player-team-filter" className="block text-xs font-medium text-[var(--text-secondary)]">
            Franchise
          </label>
          <select
            id="player-team-filter"
            value={team}
            onChange={(e) => onTeamChange(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            <option value="ALL">All Teams</option>
            {Object.keys(FRANCHISE_META).map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </div>

        <div className="lg:col-span-2">
          <label htmlFor="player-sort-select" className="block text-xs font-medium text-[var(--text-secondary)]">
            Sort By
          </label>
          <select
            id="player-sort-select"
            value={sortBy}
            onChange={(e) => onSortChange(e.target.value)}
            className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
          >
            {SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </form>
    </search>
  );
}
