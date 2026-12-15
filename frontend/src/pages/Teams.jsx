import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { MapPin, Shield } from 'lucide-react';
import TeamCrest from '../components/common/TeamCrest';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TradesPanel from '../components/trades/TradesPanel';
import { useAsyncData } from '../hooks/useAsyncData';
import { predictionService } from '../services/predictionService';
import { formatEconomy, formatNumber, formatStrikeRate, formatTimestamp } from '../utils/formatters';

export default function Teams() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCode = searchParams.get('code') || 'CSK';
  const [selectedCode, setSelectedCode] = useState(initialCode);

  useEffect(() => {
    const codeParam = searchParams.get('code');
    if (codeParam) setSelectedCode(codeParam);
  }, [searchParams]);

  const { data: teamsList, loading: loadingList, error: listError } = useAsyncData(
    () => predictionService.getTeams(),
    []
  );

  const { data: teamDetail, loading: loadingDetail, error: detailError, refetch } = useAsyncData(
    () => predictionService.getTeamDetail(selectedCode),
    [selectedCode]
  );

  const handleSelectTeam = (code) => {
    setSelectedCode(code);
    setSearchParams({ code });
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
          Franchise Architecture
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
          Team Intelligence &amp; Squad Requirements
        </h1>
      </div>

      <ErrorBanner message={listError || detailError} onRetry={refetch} />

      {/* 10 Franchise Selector Pills */}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="IPL Franchises">
        {(teamsList?.teams || []).map((t) => {
          const active = t.code === selectedCode;
          return (
            <button
              key={t.code}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => handleSelectTeam(t.code)}
              className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                active
                  ? 'border-[var(--brand-cyan)] bg-[var(--surface-solid)] text-[var(--text-primary)] shadow-sm'
                  : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
              }`}
            >
              <TeamCrest code={t.code} size="sm" />
              <span>{t.code}</span>
            </button>
          );
        })}
      </div>

      {loadingList || loadingDetail ? (
        <LoadingPanel label="Loading franchise squad snapshot..." />
      ) : teamDetail ? (
        <div className="space-y-6">
          <section className="stadium-card p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-center gap-4">
                <TeamCrest code={teamDetail.code} size="lg" />
                <div>
                  <h2 className="font-display text-2xl font-bold text-[var(--text-primary)]">
                    {teamDetail.name}
                  </h2>
                  <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--text-muted)]">
                    <span className="inline-flex items-center gap-1 text-[var(--text-secondary)]">
                      <MapPin className="h-3.5 w-3.5 text-[var(--brand-accent)]" aria-hidden="true" />
                      {teamDetail.home_venue}
                    </span>
                    <span>·</span>
                    <span>Snapshot Season: IPL {teamDetail.snapshot_season}</span>
                    <span>·</span>
                    <span>Recorded: {formatTimestamp(teamDetail.snapshot_timestamp)}</span>
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="gold">Need: {teamDetail.top_need_role}</Badge>
                <Badge tone="success">
                  Balance Index {Number(teamDetail.balance_index || 0).toFixed(0)}/100
                </Badge>
              </div>
            </div>

            {/* Role Composition & Venue Profile */}
            <div className="mt-6 grid grid-cols-2 gap-3 border-t border-[var(--border-hairline)] pt-5 sm:grid-cols-5">
              {Object.entries(teamDetail.role_counts || {}).map(([roleName, count]) => (
                <div key={roleName} className="stadium-inset rounded-lg p-3">
                  <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">{roleName}</div>
                  <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[var(--text-primary)]">
                    {count}
                  </div>
                </div>
              ))}
              <div className="stadium-inset rounded-lg border border-[var(--border-accent)] p-3">
                <div className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Pitch Bias</div>
                <div className="mt-1 font-display text-sm font-semibold text-[var(--brand-cyan-text)]">
                  {teamDetail.venue_tendency}
                </div>
              </div>
            </div>

            <div className="stadium-inset mt-4 rounded-xl p-4 text-sm text-[var(--text-secondary)]">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <Shield className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
                Squad Gap Assessment:
              </span>{' '}
              {teamDetail.gap_summary}
            </div>
          </section>

          {/* Verified Roster Table */}
          <section className="stadium-panel p-5 sm:p-6">
            <h3 className="font-display text-lg font-bold text-[var(--text-primary)]">
              Verified Roster ({teamDetail.roster?.length || 0} players)
            </h3>
            <p className="text-xs text-[var(--text-muted)]">
              Source: {teamDetail.source_attribution}
            </p>
            <div className="table-wrapper mt-4 max-h-[460px]" tabIndex={0} role="region" aria-label="Franchise Roster">
              <table className="stadium-table text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-[var(--text-secondary)]">
                    <th scope="col" className="px-4 py-3">Player</th>
                    <th scope="col" className="px-4 py-3">Role</th>
                    <th scope="col" className="px-4 py-3">Matches</th>
                    <th scope="col" className="px-4 py-3">Runs</th>
                    <th scope="col" className="px-4 py-3">SR</th>
                    <th scope="col" className="px-4 py-3">Wickets</th>
                    <th scope="col" className="px-4 py-3">Econ</th>
                    <th scope="col" className="px-4 py-3">Impact</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {(teamDetail.roster || []).map((p) => (
                    <tr key={p.player_id} className="hover:bg-[var(--row-hover-bg)]">
                      <th scope="row" className="px-4 py-3 font-semibold text-[var(--text-primary)]">
                        <Link
                          to={`/players/${encodeURIComponent(p.player_id)}`}
                          className="text-[var(--text-primary)] hover:text-[var(--brand-cyan-text)] no-underline"
                        >
                          {p.full_name || p.name}
                        </Link>
                      </th>
                      <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">{p.role}</td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-secondary)]">{formatNumber(p.matches)}</td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-primary)]">{formatNumber(p.runs)}</td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-cyan-text)]">{formatStrikeRate(p.strike_rate)}</td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-accent-soft)]">{formatNumber(p.wickets)}</td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-success)]">{formatEconomy(p.economy)}</td>
                      <td className="px-4 py-3 font-mono font-semibold tabular-nums text-[var(--brand-gold-text)]">
                        {Number(p.impact_score || 0).toFixed(1)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Traded & Released Players Summary */}
          <section className="stadium-panel p-5 sm:p-6" aria-label="IPL 2027 Trades and Releases">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-display text-lg font-bold text-[var(--text-primary)]">
                  Traded &amp; Released Players ({teamDetail.code})
                </h3>
                <p className="text-xs text-[var(--text-muted)]">
                  Verified pre-auction franchise trades and released players ahead of IPL 2027
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Badge tone="success">
                  Traded In: {teamDetail.trades_summary?.traded_in?.length || 0}
                </Badge>
                <Badge tone="cyan">
                  Traded Out: {teamDetail.trades_summary?.traded_out?.length || 0}
                </Badge>
                <Badge tone="gold">
                  Released: {teamDetail.trades_summary?.released?.length || 0}
                </Badge>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
              {[
                {
                  key: 'traded_in',
                  title: 'Traded In',
                  empty: 'No incoming trades recorded.',
                  badge: (tx) => `From ${tx.previous_team}`,
                  tone: 'success',
                },
                {
                  key: 'traded_out',
                  title: 'Traded Out',
                  empty: 'No outgoing trades recorded.',
                  badge: (tx) => `To ${tx.new_team}`,
                  tone: 'cyan',
                },
                {
                  key: 'released',
                  title: 'Released Players',
                  empty: 'No released players recorded.',
                  badge: () => 'FREE AGENT',
                  tone: 'gold',
                },
              ].map((col) => {
                const items = teamDetail.trades_summary?.[col.key] || [];
                return (
                  <div key={col.key} className="stadium-inset rounded-xl p-4">
                    <div className="mb-2.5 flex items-center justify-between">
                      <span className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                        {col.title}
                      </span>
                      <span className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {items.length}
                      </span>
                    </div>
                    {items.length === 0 ? (
                      <p className="text-xs text-[var(--text-muted)]">{col.empty}</p>
                    ) : (
                      <ul className="max-h-56 space-y-2 overflow-y-auto pr-1">
                        {items.map((tx) => (
                          <li
                            key={`${col.key}-${tx.id}`}
                            className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs"
                          >
                            <Link
                              to={`/players/${encodeURIComponent(tx.player_id)}`}
                              className="truncate font-semibold text-[var(--text-primary)] hover:text-[var(--brand-cyan-text)] no-underline"
                            >
                              {tx.player_name}
                            </Link>
                            <Badge tone={col.tone}>{col.badge(tx)}</Badge>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          <TradesPanel teamFilter={selectedCode} onTradeApplied={refetch} />
        </div>
      ) : null}
    </div>
  );
}
