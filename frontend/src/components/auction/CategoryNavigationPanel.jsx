import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Award,
  Flame,
  Layers,
  Lock,
  Orbit,
  Shield,
  SlidersHorizontal,
  Sparkles,
  Zap,
} from 'lucide-react';
import Badge from '../common/Badge';
import { formatCurrencyCr } from '../../utils/formatters';

const CATEGORY_CONFIG = [
  { id: 'Batsman', label: 'Batsman', icon: Flame },
  { id: 'Wicketkeeper', label: 'Wicketkeeper', icon: Shield },
  { id: 'Fast Bowler', label: 'Fast Bowler', icon: Zap },
  { id: 'Spin Bowler', label: 'Spin Bowler', icon: Orbit },
  { id: 'All-Rounder', label: 'All-Rounder', icon: Sparkles },
];

export default function CategoryNavigationPanel({
  categoryProgress,
  categoryPool = [],
  auctionSets = [],
  currentSet,
  currentPlayer,
  categorySelectionLocked = false,
  isHost = false,
  canConfigurePool = false,
  onConfigurePool,
}) {
  const hasSets = Array.isArray(auctionSets) && auctionSets.length > 0;
  const [viewMode, setViewMode] = useState(hasSets ? 'sets' : 'categories');
  const activePlayerCategory = currentPlayer?.primary_category || null;
  const activeSetCode = currentSet?.set_code || currentPlayer?.set_code || null;

  const [selectedCat, setSelectedCat] = useState(activePlayerCategory || 'Batsman');
  const [selectedSetCode, setSelectedSetCode] = useState(activeSetCode || 'SET_01');
  const [filterTab, setFilterTab] = useState('upcoming');

  useEffect(() => {
    if (hasSets) {
      setViewMode((prev) => (prev === 'categories' ? 'categories' : 'sets'));
    } else {
      setViewMode('categories');
    }
  }, [hasSets]);

  const progressMap = useMemo(() => {
    const map = {};
    (categoryProgress?.by_category || []).forEach((item) => {
      map[item.category] = item;
    });
    return map;
  }, [categoryProgress]);

  const firstIncludedCategory = useMemo(() => {
    const found = (categoryProgress?.by_category || []).find((item) => item.included);
    return found?.category || null;
  }, [categoryProgress]);

  useEffect(() => {
    if (activePlayerCategory) {
      setSelectedCat(activePlayerCategory);
    } else if (progressMap[selectedCat] && !progressMap[selectedCat].included && firstIncludedCategory) {
      setSelectedCat(firstIncludedCategory);
    }
  }, [activePlayerCategory, firstIncludedCategory, progressMap, selectedCat]);

  useEffect(() => {
    if (activeSetCode) {
      setSelectedSetCode(activeSetCode);
    } else if (hasSets && !auctionSets.some((s) => s.set_code === selectedSetCode)) {
      setSelectedSetCode(auctionSets[0].set_code);
    }
  }, [activeSetCode, auctionSets, hasSets, selectedSetCode]);

  const activeSetObj = useMemo(
    () => auctionSets.find((s) => s.set_code === selectedSetCode) || auctionSets[0] || null,
    [auctionSets, selectedSetCode]
  );

  const playersInScope = useMemo(() => {
    if (viewMode === 'sets' && activeSetObj) {
      return activeSetObj.players || [];
    }
    return categoryPool.filter((p) => p.primary_category === selectedCat);
  }, [viewMode, activeSetObj, categoryPool, selectedCat]);

  const upcomingPlayers = useMemo(
    () => playersInScope.filter((p) => p.pool_status === 'PENDING'),
    [playersInScope]
  );
  const completedPlayers = useMemo(
    () => playersInScope.filter((p) => p.pool_status === 'SOLD' || p.pool_status === 'UNSOLD'),
    [playersInScope]
  );

  const scopeStats = useMemo(() => {
    if (!playersInScope.length) {
      return { avgImpact: 0, totalRuns: 0, totalWickets: 0, overseas: 0 };
    }
    const count = playersInScope.length;
    const totalImpact = playersInScope.reduce(
      (acc, p) => acc + Number(p.overall_score || p.impact_score || 0),
      0
    );
    const totalRuns = playersInScope.reduce((acc, p) => acc + Number(p.runs || 0), 0);
    const totalWickets = playersInScope.reduce((acc, p) => acc + Number(p.wickets || 0), 0);
    const overseas = playersInScope.filter((p) => Boolean(p.is_overseas)).length;
    return {
      avgImpact: Math.round((totalImpact / count) * 10) / 10,
      totalRuns,
      totalWickets,
      overseas,
    };
  }, [playersInScope]);

  const shownPlayers = filterTab === 'upcoming' ? upcomingPlayers : completedPlayers;

  return (
    <section
      aria-label="Player Category and Set Navigation"
      className="stadium-panel flex flex-col overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--brand-cyan)]/15 text-[var(--brand-cyan-text)]">
            {viewMode === 'sets' ? (
              <Award className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Layers className="h-4 w-4" aria-hidden="true" />
            )}
          </span>
          <div>
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              {viewMode === 'sets' ? 'Auction Sets (SET 01–10)' : 'Player Categories'}
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Synchronized AI-ranked pool explorer
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {isHost && canConfigurePool && onConfigurePool && (
            <button
              type="button"
              onClick={onConfigurePool}
              className="stadium-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-[11px] font-bold"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Configure Player Pool
            </button>
          )}
          {categorySelectionLocked && (
            <Badge tone="neutral">
              <Lock className="h-3 w-3" aria-hidden="true" />
              Pool Locked
            </Badge>
          )}
        </div>
      </div>

      {hasSets && (
        <div className="flex items-center gap-1 border-b border-[var(--border-hairline)] bg-[var(--surface-inset)]/60 px-3.5 py-2 text-[11px]">
          <button
            type="button"
            onClick={() => setViewMode('sets')}
            className={`flex-1 rounded-lg px-2.5 py-1 font-bold transition ${
              viewMode === 'sets' ? 'bg-[var(--brand-primary)] text-white' : 'text-[var(--text-secondary)]'
            }`}
          >
            Mega Sets ({auctionSets.length})
          </button>
          <button
            type="button"
            onClick={() => setViewMode('categories')}
            className={`flex-1 rounded-lg px-2.5 py-1 font-bold transition ${
              viewMode === 'categories' ? 'bg-[var(--brand-primary)] text-white' : 'text-[var(--text-secondary)]'
            }`}
          >
            5 Roles
          </button>
        </div>
      )}

      {/* Switcher Cards */}
      <div className="max-h-[270px] space-y-2 overflow-y-auto p-3.5">
        {viewMode === 'sets' && hasSets ? (
          auctionSets.map((s) => {
            const isConfirmed = s.status === 'confirmed' || s.status === 'locked' || s.total_players > 0;
            const remaining = Number(s.remaining_count || 0);
            const pct = Number(s.progress_pct || 0);
            const isSelected = activeSetObj?.set_code === s.set_code;
            const isLiveSet = activeSetCode === s.set_code;
            return (
              <button
                key={s.set_id}
                type="button"
                onClick={() => setSelectedSetCode(s.set_code)}
                className={`w-full rounded-xl border p-2.5 text-left transition ${
                  isSelected
                    ? 'border-[var(--brand-primary)] bg-[var(--surface-solid)] shadow-sm'
                    : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--brand-primary)]/45'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="truncate font-display text-xs font-bold text-[var(--text-primary)]">
                      {s.set_name}
                    </span>
                    {isLiveSet && <Badge tone="accent">ACTIVE SET</Badge>}
                    {!isConfirmed && <Badge tone="neutral">Pending</Badge>}
                  </div>
                  <span className="shrink-0 font-mono text-[11px] font-bold text-[var(--brand-cyan-text)]">
                    {pct}%
                  </span>
                </div>

                <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 font-mono text-[10px] text-[var(--text-muted)]">
                  <span>Total {s.total_players}</span>
                  <span className="text-[var(--brand-success)]">Sold {s.sold_count}</span>
                  <span className="text-[var(--brand-accent)]">Unsold {s.unsold_count}</span>
                  <span>Left {remaining}</span>
                </div>

                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-solid)]">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[var(--brand-primary)] via-[var(--brand-accent)] to-[var(--brand-cyan)] transition-all duration-300"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </button>
            );
          })
        ) : (
          CATEGORY_CONFIG.map((cfg) => {
            const Icon = cfg.icon;
            const cp = progressMap[cfg.id] || {
              included: false,
              total: 0,
              sold: 0,
              unsold: 0,
              pending: 0,
            };
            const isIncluded = cp.included !== false && (cp.included === true || cp.total > 0);
            const remaining = cp.pending + cp.unsold;
            const done = cp.sold + cp.unsold;
            const pct = isIncluded && cp.total > 0 ? Math.round((done / cp.total) * 100) : 0;
            const isSelected = isIncluded && selectedCat === cfg.id;
            const isLiveLotCat = activePlayerCategory === cfg.id;

            return (
              <button
                key={cfg.id}
                type="button"
                disabled={!isIncluded}
                onClick={() => isIncluded && setSelectedCat(cfg.id)}
                className={`w-full rounded-xl border p-2.5 text-left transition ${
                  !isIncluded
                    ? 'cursor-not-allowed border-[var(--border-hairline)]/60 bg-[var(--surface-inset)]/50 opacity-65'
                    : isSelected
                    ? 'border-[var(--brand-primary)] bg-[var(--surface-solid)] shadow-sm'
                    : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--brand-primary)]/45'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Icon
                      className={`h-4 w-4 ${
                        !isIncluded
                          ? 'text-[var(--text-muted)]'
                          : isLiveLotCat
                          ? 'text-[var(--brand-accent)]'
                          : 'text-[var(--brand-primary)]'
                      }`}
                      aria-hidden="true"
                    />
                    <span className="font-display text-xs font-bold text-[var(--text-primary)]">
                      {cfg.label}
                    </span>
                    {isLiveLotCat && <Badge tone="accent">LIVE LOT</Badge>}
                    {!isIncluded && <Badge tone="neutral">Not Included</Badge>}
                  </div>
                  <span className="font-mono text-[11px] font-bold text-[var(--brand-cyan-text)]">
                    {isIncluded ? `${pct}%` : '—'}
                  </span>
                </div>

                {isIncluded ? (
                  <>
                    <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 font-mono text-[10px] text-[var(--text-muted)]">
                      <span>Eligible {cp.total}</span>
                      <span className="text-[var(--brand-success)]">Sold {cp.sold}</span>
                      <span className="text-[var(--brand-accent)]">Unsold {cp.unsold}</span>
                      <span>Left {remaining}</span>
                    </div>

                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-solid)]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[var(--brand-primary)] via-[var(--brand-accent)] to-[var(--brand-cyan)] transition-all duration-300"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </>
                ) : (
                  <div className="mt-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                    0 eligible auction players
                  </div>
                )}
              </button>
            );
          })
        )}
      </div>

      {/* Selected Scope Stats & Upcoming / Completed Players */}
      <AnimatePresence mode="wait">
        <motion.div
          key={`${viewMode}-${viewMode === 'sets' ? selectedSetCode : selectedCat}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.18 }}
          className="border-t border-[var(--border-hairline)] bg-[var(--surface-inset)]/60 p-3.5"
        >
          <div className="grid grid-cols-3 gap-2 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-2.5 text-center">
            <div>
              <div className="text-[9px] uppercase tracking-wider text-[var(--text-muted)]">Avg AI Score</div>
              <div className="font-mono text-xs font-bold text-[var(--brand-cyan-text)]">
                {scopeStats.avgImpact}
              </div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-wider text-[var(--text-muted)]">Runs / Wkts</div>
              <div className="font-mono text-xs font-bold text-[var(--text-primary)]">
                {scopeStats.totalRuns.toLocaleString()} / {scopeStats.totalWickets}
              </div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-wider text-[var(--text-muted)]">Overseas</div>
              <div className="font-mono text-xs font-bold text-[var(--brand-gold-text)]">
                {scopeStats.overseas}/{playersInScope.length}
              </div>
            </div>
          </div>

          <div className="mt-3 flex items-center justify-between gap-2">
            <div className="flex rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setFilterTab('upcoming')}
                className={`rounded-md px-2.5 py-1 font-semibold transition ${
                  filterTab === 'upcoming'
                    ? 'bg-[var(--brand-primary)] text-white'
                    : 'text-[var(--text-secondary)]'
                }`}
              >
                Upcoming ({upcomingPlayers.length})
              </button>
              <button
                type="button"
                onClick={() => setFilterTab('completed')}
                className={`rounded-md px-2.5 py-1 font-semibold transition ${
                  filterTab === 'completed'
                    ? 'bg-[var(--brand-primary)] text-white'
                    : 'text-[var(--text-secondary)]'
                }`}
              >
                Completed ({completedPlayers.length})
              </button>
            </div>
          </div>

          <ul className="mt-2.5 max-h-[210px] space-y-1.5 overflow-y-auto pr-0.5">
            {shownPlayers.length === 0 ? (
              <li className="rounded-xl border border-dashed border-[var(--border-hairline)] p-4 text-center text-[11px] text-[var(--text-muted)]">
                No {filterTab} players in this set.
              </li>
            ) : (
              shownPlayers.map((p) => {
                const isOnBlock = currentPlayer?.player_id === p.player_id;
                return (
                  <li
                    key={p.player_id}
                    className={`flex items-center justify-between gap-2 rounded-xl border px-2.5 py-2 text-xs ${
                      isOnBlock
                        ? 'border-[var(--brand-accent)] bg-[var(--surface-solid)]'
                        : 'border-[var(--border-hairline)] bg-[var(--surface-solid)]/80'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        {p.ai_rank && (
                          <span className="font-mono text-[10px] font-bold text-[var(--brand-cyan-text)]">
                            #{p.ai_rank}
                          </span>
                        )}
                        <span className="truncate font-semibold text-[var(--text-primary)]">{p.name}</span>
                        {isOnBlock && <Badge tone="accent">ON BLOCK</Badge>}
                      </div>
                      <div className="truncate text-[10px] text-[var(--text-muted)]">
                        {p.capped_status || 'Uncapped'} · {p.nationality_group || (p.is_overseas ? 'Overseas' : 'Indian')} ·{' '}
                        {p.subcategory || p.role}
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="font-mono text-[11px] font-bold text-[var(--brand-gold-text)]">
                        {formatCurrencyCr(p.base_price_cr)}
                      </div>
                      <div className="font-mono text-[9px] uppercase text-[var(--text-muted)]">
                        {p.pool_status}
                      </div>
                    </div>
                  </li>
                );
              })
            )}
          </ul>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
