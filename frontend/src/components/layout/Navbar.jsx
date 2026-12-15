import { LogIn, LogOut, Menu, Search, Settings, Shield, UserCheck } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppContext } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { formatTimestamp } from '../../utils/formatters';
import ThemeToggle from '../common/ThemeToggle';

export default function Navbar({ pageTitle, onOpenMobileMenu, onOpenSettings }) {
  const [quickQuery, setQuickQuery] = useState('');
  const navigate = useNavigate();
  const { dataStatus, selectedSeason, setSelectedSeason } = useAppContext();
  const { user, openAuthModal, logout } = useAuth();

  const seasons = dataStatus?.available_seasons || ['ALL', '2026', '2025', '2024', '2023'];

  const handleQuickSearch = (e) => {
    e.preventDefault();
    const q = quickQuery.trim();
    if (!q) return;
    navigate(`/players?search=${encodeURIComponent(q)}`);
    setQuickQuery('');
  };

  return (
    <header className="stadium-header sticky top-0 z-30">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="inline-flex items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-2 text-[var(--text-primary)] hover:border-[var(--border-accent)] lg:hidden"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>

          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span
                className="hidden h-2 w-2 rounded-full bg-[var(--brand-accent)] sm:inline-block"
                aria-hidden="true"
              />
              <span className="truncate font-display text-sm font-bold tracking-wide text-[var(--text-primary)] sm:text-base">
                {pageTitle}
              </span>
            </div>
            <p className="hidden truncate text-xs text-[var(--text-muted)] sm:block">
              Last dataset sync: {formatTimestamp(dataStatus?.last_updated)}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <search className="hidden md:block">
            <form onSubmit={handleQuickSearch} className="relative flex items-center">
              <label htmlFor="navbar-player-search" className="visually-hidden">
                Jump to player search
              </label>
              <Search
                className="pointer-events-none absolute left-3 h-4 w-4 text-[var(--text-muted)]"
                aria-hidden="true"
              />
              <input
                id="navbar-player-search"
                type="search"
                value={quickQuery}
                onChange={(e) => setQuickQuery(e.target.value)}
                placeholder="Find player..."
                className="stadium-input w-48 rounded-xl py-1.5 pl-9 pr-3 text-sm transition focus:w-60"
              />
            </form>
          </search>

          <div className="hidden sm:block">
            <label htmlFor="season-scope" className="visually-hidden">
              Season scope
            </label>
            <select
              id="season-scope"
              value={selectedSeason}
              onChange={(e) => setSelectedSeason(e.target.value)}
              className="stadium-input rounded-xl px-2.5 py-1.5 font-mono text-xs font-semibold"
            >
              <option value="ALL">All Seasons</option>
              {seasons
                .filter((s) => s !== 'ALL')
                .map((s) => (
                  <option key={s} value={s}>
                    IPL {s}
                  </option>
                ))}
            </select>
          </div>

          <ThemeToggle />

          {user ? (
            <div className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-2.5 py-1.5 text-xs">
              {user.role?.toLowerCase() === 'admin' ? (
                <Shield className="h-3.5 w-3.5 text-[var(--brand-gold-text)]" aria-hidden="true" />
              ) : (
                <UserCheck className="h-3.5 w-3.5 text-[var(--brand-success)]" aria-hidden="true" />
              )}
              <span className="max-w-[96px] truncate font-semibold text-[var(--text-primary)]">
                {user.username}
              </span>
              {user.role?.toLowerCase() === 'admin' && (
                <span className="rounded bg-[var(--brand-gold)]/20 px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-[var(--brand-gold-text)]">
                  Admin
                </span>
              )}
              <button
                type="button"
                onClick={logout}
                aria-label="Sign out"
                title="Sign out"
                className="ml-0.5 rounded p-0.5 text-[var(--text-muted)] transition hover:text-[var(--brand-danger)]"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={openAuthModal}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] transition hover:border-[var(--brand-primary)]"
            >
              <LogIn className="h-3.5 w-3.5 text-[var(--brand-primary)]" aria-hidden="true" />
              Sign In
            </button>
          )}

          <button
            type="button"
            onClick={onOpenSettings}
            aria-label="Open theme and platform settings"
            className="inline-flex items-center justify-center rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-2 text-[var(--text-secondary)] transition hover:border-[var(--border-accent)] hover:text-[var(--brand-primary)]"
          >
            <Settings className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>
  );
}
