import { ArrowUpRight, Layers, Target, TrendingUp } from 'lucide-react';
import { Link } from 'react-router-dom';
import { formatNumber } from '../../utils/formatters';

export default function OverviewCards({ overview }) {
  const summary = overview?.summary || {};
  const leader = overview?.impact_leader;
  const bowlingLeader = overview?.bowling_leader;

  return (
    <section aria-label="League Telemetry Summary" className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Asymmetric Hero Telemetry Block (7 cols) */}
      <div className="stadium-card gsap-hero-reveal relative overflow-hidden p-6 lg:col-span-7">
        <div
          className="gsap-horizon-line absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-[var(--brand-cyan)] via-[var(--brand-primary)] to-[var(--brand-accent)]"
          aria-hidden="true"
        />

        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
              Cricsheet Verified Corpus
            </p>
            <h1 className="mt-1 font-display text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
              IPL Scouting &amp; Franchise Fit
            </h1>
          </div>
          <Link
            to="/prediction"
            className="stadium-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold no-underline shadow-sm"
          >
            Run Player Fit
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        <div className="mt-6 grid grid-cols-2 gap-4 border-t border-[var(--border-hairline)] pt-5 sm:grid-cols-4">
          <div>
            <div className="text-xs text-[var(--text-muted)]">Verified Players</div>
            <div
              className="gsap-count-up mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--text-primary)]"
              data-target={summary.total_players || 0}
            >
              {formatNumber(summary.total_players)}
            </div>
          </div>
          <div>
            <div className="text-xs text-[var(--text-muted)]">Matches Indexed</div>
            <div
              className="gsap-count-up mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-cyan-text)]"
              data-target={summary.total_matches || 0}
            >
              {formatNumber(summary.total_matches)}
            </div>
          </div>
          <div>
            <div className="text-xs text-[var(--text-muted)]">Deliveries</div>
            <div
              className="gsap-count-up mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-gold-text)]"
              data-target={summary.total_deliveries || 0}
            >
              {formatNumber(summary.total_deliveries)}
            </div>
          </div>
          <div>
            <div className="text-xs text-[var(--text-muted)]">Seasons</div>
            <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-success)]">
              {summary.season_span || '—'}
            </div>
          </div>
        </div>
      </div>

      {/* Stacked Asymmetric Tactical Readouts (5 cols) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-5 lg:grid-cols-1">
        <div className="stadium-panel gsap-hero-reveal flex items-center justify-between gap-4 p-5">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--brand-gold-text)]">
              <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
              Top Batting Impact
            </div>
            {leader ? (
              <>
                <Link
                  to={`/players/${encodeURIComponent(leader.player_id)}`}
                  className="mt-1.5 block truncate font-display text-lg font-bold text-[var(--text-primary)] hover:text-[var(--brand-primary)] no-underline"
                >
                  {leader.full_name || leader.name}
                </Link>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  {leader.current_team} · {formatNumber(leader.runs)} runs · SR {Number(leader.strike_rate || 0).toFixed(1)}
                </p>
              </>
            ) : (
              <p className="mt-1.5 text-sm text-[var(--text-muted)]">Awaiting dataset sync</p>
            )}
          </div>
          <div className="stadium-inset shrink-0 rounded-xl border-[var(--brand-gold)]/45 px-3.5 py-2 text-right">
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Index</div>
            <div className="font-mono text-xl font-bold tabular-nums text-[var(--brand-gold-text)]">
              {leader ? Number(leader.impact_score || 0).toFixed(1) : '—'}
            </div>
          </div>
        </div>

        <div className="stadium-panel gsap-hero-reveal flex items-center justify-between gap-4 p-5">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--brand-cyan-text)]">
              <Target className="h-3.5 w-3.5" aria-hidden="true" />
              Top Bowling Impact
            </div>
            {bowlingLeader ? (
              <>
                <Link
                  to={`/players/${encodeURIComponent(bowlingLeader.player_id)}`}
                  className="mt-1.5 block truncate font-display text-lg font-bold text-[var(--text-primary)] hover:text-[var(--brand-primary)] no-underline"
                >
                  {bowlingLeader.full_name || bowlingLeader.name}
                </Link>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  {bowlingLeader.current_team} · {formatNumber(bowlingLeader.wickets)} wkts · Econ {Number(bowlingLeader.economy || 0).toFixed(2)}
                </p>
              </>
            ) : (
              <p className="mt-1.5 text-sm text-[var(--text-muted)]">Awaiting dataset sync</p>
            )}
          </div>
          <div className="stadium-inset shrink-0 rounded-xl border-[var(--border-cyan)] px-3.5 py-2 text-right">
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Model R²</div>
            <div className="flex items-center justify-end gap-1 font-mono text-xl font-bold tabular-nums text-[var(--brand-cyan-text)]">
              <Layers className="h-4 w-4" aria-hidden="true" />
              {overview?.model_metrics?.suitability_r2 !== undefined
                ? Number(overview.model_metrics.suitability_r2).toFixed(2)
                : '—'}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
