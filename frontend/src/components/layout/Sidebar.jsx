import { NavLink } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Crosshair,
  Database,
  Gavel,
  GitCompare,
  LayoutDashboard,
  Settings,
  Shield,
  Users,
  X,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';

const NAV_ITEMS = [
  { to: '/', label: 'Command Center', icon: LayoutDashboard, end: true },
  { to: '/players', label: 'Player Explorer', icon: Users },
  { to: '/prediction', label: 'Franchise Fit', icon: Crosshair },
  { to: '/teams', label: 'Team Intelligence', icon: Shield },
  { to: '/comparison', label: 'Player Comparison', icon: GitCompare },
  { to: '/auction', label: 'Auction Arena', icon: Gavel },
  { to: '/analytics', label: 'Analytics Lab', icon: BarChart3 },
  { to: '/data-center', label: 'Data Center', icon: Database },
];

export default function Sidebar({ mobileOpen, onClose, onOpenSettings }) {
  const { dataStatus } = useAppContext();

  const navContent = (
    <div className="flex h-full flex-col justify-between px-3 py-5">
      <div>
        <div className="flex items-center justify-between px-2.5 pb-6">
          <NavLink
            to="/"
            onClick={onClose}
            className="flex items-center gap-3 text-left no-underline"
          >
            <img
              src="/logos/aurora-crest.svg"
              alt=""
              className="h-9 w-9 shrink-0 rounded-lg shadow-sm"
            />
            <div>
              <div className="font-display text-base font-bold tracking-tight text-[var(--text-primary)]">
                IPL INSIGHT
              </div>
              <div className="text-[11px] font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
                Scouting &amp; Fit
              </div>
            </div>
          </NavLink>

          {mobileOpen && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation menu"
              className="rounded-lg border border-[var(--border-hairline)] p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-inset)] lg:hidden"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        <nav aria-label="Primary">
          <ul className="space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={end}
                  onClick={onClose}
                  className={({ isActive }) =>
                    [
                      'group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all',
                      isActive
                        ? 'border border-[var(--border-accent)] bg-[var(--surface-solid)] text-[var(--text-primary)] shadow-sm'
                        : 'border border-transparent text-[var(--text-secondary)] hover:bg-[var(--surface-inset)] hover:text-[var(--text-primary)]',
                    ].join(' ')
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span
                        className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg transition-colors ${
                          isActive
                            ? 'bg-gradient-to-br from-[var(--brand-primary)] to-[var(--brand-accent)] text-white'
                            : 'bg-[var(--surface-inset)] text-[var(--text-muted)] group-hover:text-[var(--brand-primary)]'
                        }`}
                      >
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </span>
                      <span className="truncate">{label}</span>
                      {isActive && (
                        <span
                          className="ml-auto h-2 w-2 rounded-full bg-[var(--brand-cyan)]"
                          aria-hidden="true"
                        />
                      )}
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      <div className="mt-6 space-y-2.5">
        <button
          type="button"
          onClick={() => {
            onClose();
            onOpenSettings();
          }}
          className="flex w-full items-center gap-2.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3.5 py-2.5 text-xs font-semibold text-[var(--text-primary)] transition hover:border-[var(--border-accent)]"
        >
          <Settings className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
          <span>Settings &amp; Theme</span>
        </button>

        <div className="stadium-card p-3.5">
          <div className="flex items-center justify-between text-xs font-semibold text-[var(--text-primary)]">
            <span className="flex items-center gap-1.5">
              <Activity className="h-3.5 w-3.5 text-[var(--brand-success)]" aria-hidden="true" />
              Cricsheet Feed
            </span>
            <span className="rounded-full bg-[var(--brand-success)]/15 px-2 py-0.5 font-mono text-[10px] font-bold text-[var(--brand-success)]">
              {dataStatus?.total_players ? 'ACTIVE' : 'READY'}
            </span>
          </div>
          <dl className="mt-2.5 grid grid-cols-2 gap-2 text-xs">
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Players</dt>
              <dd className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {dataStatus?.total_players ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Matches</dt>
              <dd className="font-mono font-semibold tabular-nums text-[var(--brand-cyan-text)]">
                {dataStatus?.total_matches ?? '—'}
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside
        aria-label="Sidebar navigation"
        className="stadium-sidebar hidden w-64 shrink-0 lg:block"
      >
        <div className="sticky top-0 h-dvh overflow-y-auto">{navContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-sm"
            onClick={onClose}
            aria-hidden="true"
          />
          <aside className="stadium-sidebar relative z-10 h-full w-72 max-w-[85dvw] overflow-y-auto">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
