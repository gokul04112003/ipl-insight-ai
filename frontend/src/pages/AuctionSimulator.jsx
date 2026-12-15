import { useState } from 'react';
import { Gavel } from 'lucide-react';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import Badge from '../components/common/Badge';
import { useAsyncData } from '../hooks/useAsyncData';
import { predictionService } from '../services/predictionService';
import { FRANCHISE_META } from '../theme/auroraTheme';
import { formatCurrencyCr } from '../utils/formatters';

export default function AuctionSimulator() {
  const [teamCode, setTeamCode] = useState('RCB');
  const [remainingPurseCr, setRemainingPurseCr] = useState(45);
  const [targetRole, setTargetRole] = useState('ALL');
  const [simResult, setSimResult] = useState(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState(null);

  const { data: poolData, loading: loadingPool, error: poolError } = useAsyncData(
    () => predictionService.getAuctionPool(),
    []
  );

  const handleSimulate = async (e) => {
    e.preventDefault();
    setSimLoading(true);
    setSimError(null);
    try {
      const res = await predictionService.simulateAuction({
        team_code: teamCode,
        remaining_purse_cr: Number(remainingPurseCr),
        target_role: targetRole === 'ALL' ? null : targetRole,
        limit: 8,
      });
      setSimResult(res);
    } catch (err) {
      setSimError(err.message || 'Auction simulation failed');
    } finally {
      setSimLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <ErrorBanner message={poolError || simError} />

      <form onSubmit={handleSimulate} className="stadium-card p-5 sm:p-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <label htmlFor="auction-team" className="block text-xs font-medium text-[var(--text-secondary)]">
              Bidding Franchise
            </label>
            <select
              id="auction-team"
              value={teamCode}
              onChange={(e) => setTeamCode(e.target.value)}
              className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
            >
              {Object.values(FRANCHISE_META).map((t) => (
                <option key={t.code} value={t.code}>
                  {t.code} — {t.name}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3">
            <label htmlFor="auction-purse" className="block text-xs font-medium text-[var(--text-secondary)]">
              Remaining Purse (₹ Cr)
            </label>
            <input
              id="auction-purse"
              type="number"
              min={5}
              max={120}
              step={1}
              value={remainingPurseCr}
              onChange={(e) => setRemainingPurseCr(e.target.value)}
              className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 font-mono text-sm"
            />
          </div>

          <div className="lg:col-span-3">
            <label htmlFor="auction-role" className="block text-xs font-medium text-[var(--text-secondary)]">
              Target Role Priority
            </label>
            <select
              id="auction-role"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              className="stadium-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
            >
              <option value="ALL">Balanced Best Fit</option>
              <option value="Batter">Batter</option>
              <option value="Bowler">Bowler</option>
              <option value="All-Rounder">All-Rounder</option>
              <option value="Wicketkeeper">Wicketkeeper</option>
            </select>
          </div>

          <div className="flex items-end lg:col-span-2">
            <button
              type="submit"
              disabled={simLoading}
              className="stadium-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50"
            >
              <Gavel className="h-4 w-4" aria-hidden="true" />
              {simLoading ? 'Simulating...' : 'Run Bid Plan'}
            </button>
          </div>
        </div>
      </form>

      {simLoading && <LoadingPanel label="Calculating franchise bid ceilings & purse allocation..." />}

      {!simLoading && simResult && (
        <section className="space-y-4">
          <div className="stadium-panel flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="flex items-center gap-3">
              <TeamCrest code={simResult.team_code} size="md" />
              <div>
                <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
                  {simResult.team_name} — Recommended Shortlist
                </h2>
                <p className="text-xs text-[var(--text-muted)]">{simResult.strategy_note}</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <Badge tone="gold">Purse: {formatCurrencyCr(simResult.remaining_purse_cr)}</Badge>
              <Badge tone="success">
                Allocated: {formatCurrencyCr(simResult.projected_spend_cr)}
              </Badge>
            </div>
          </div>

          <div className="stadium-panel p-5">
            <div className="table-wrapper" tabIndex={0} role="region" aria-label="Recommended Auction Bids">
              <table className="stadium-table text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-[var(--text-secondary)]">
                    <th scope="col" className="px-4 py-3">Player</th>
                    <th scope="col" className="px-4 py-3">Role</th>
                    <th scope="col" className="px-4 py-3">Franchise Fit</th>
                    <th scope="col" className="px-4 py-3">Projected Impact</th>
                    <th scope="col" className="px-4 py-3">Recommended Max Bid</th>
                    <th scope="col" className="px-4 py-3">Priority</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {(simResult.recommendations || []).map((rec) => (
                    <tr key={rec.player_id}>
                      <th scope="row" className="px-4 py-3 font-semibold text-[var(--text-primary)]">{rec.name}</th>
                      <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">{rec.role}</td>
                      <td className="px-4 py-3 font-mono font-semibold tabular-nums text-[var(--brand-success)]">
                        {Number(rec.suitability_score).toFixed(1)}%
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-cyan-text)]">
                        {Number(rec.predicted_impact).toFixed(1)}
                      </td>
                      <td className="px-4 py-3 font-mono font-bold tabular-nums text-[var(--brand-gold-text)]">
                        {formatCurrencyCr(rec.recommended_max_bid_cr)}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={rec.priority_tier === 'Marquee Target' ? 'accent' : 'cyan'}>
                          {rec.priority_tier}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}

      {!simResult && !loadingPool && poolData?.players && (
        <section className="stadium-panel p-5">
          <h2 className="font-display text-base font-bold text-[var(--text-primary)]">
            High-Impact Player Pool Preview
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Select a bidding franchise and purse above to generate tailored bid ceilings
          </p>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {poolData.players.slice(0, 8).map((p) => (
              <div key={p.player_id} className="stadium-inset rounded-xl p-3.5">
                <div className="font-display text-sm font-bold text-[var(--text-primary)]">{p.full_name || p.name}</div>
                <div className="mt-0.5 text-xs text-[var(--text-muted)]">
                  {p.role} · {p.current_team || 'IPL'}
                </div>
                <div className="mt-2.5 flex items-center justify-between font-mono text-xs">
                  <span className="text-[var(--brand-cyan-text)]">Impact {Number(p.impact_score).toFixed(1)}</span>
                  <span className="text-[var(--brand-gold-text)]">Val {formatCurrencyCr(p.estimated_value_cr)}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
