import { ArrowRight, Clock } from 'lucide-react';
import { Link } from 'react-router-dom';
import TeamCrest from '../common/TeamCrest';
import { formatTimestamp } from '../../utils/formatters';

export default function RecentInsights({ history = [] }) {
  return (
    <section aria-labelledby="recent-evals-heading" className="stadium-panel flex h-full flex-col p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 id="recent-evals-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
            Recent Fit Evaluations
          </h2>
          <p className="text-xs text-[var(--text-muted)]">Persisted ML franchise suitability runs</p>
        </div>
        <Link
          to="/prediction"
          className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--brand-cyan-text)] hover:text-[var(--brand-primary)] no-underline"
        >
          New run
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {history.length === 0 ? (
        <div className="stadium-inset mt-6 flex flex-1 flex-col items-center justify-center rounded-xl border-dashed px-4 py-8 text-center">
          <p className="text-sm font-medium text-[var(--text-secondary)]">No saved evaluations yet</p>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Select any player in Franchise Fit to compute real-time suitability scores across all 10 teams.
          </p>
          <Link
            to="/prediction"
            className="mt-4 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-solid)] px-3.5 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--brand-primary)] no-underline"
          >
            Open Franchise Fit
          </Link>
        </div>
      ) : (
        <ul className="mt-4 divide-y divide-[var(--border-hairline)]">
          {history.slice(0, 6).map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-3 py-3 first:pt-1 last:pb-0">
              <div className="flex min-w-0 items-center gap-3">
                <TeamCrest code={item.best_team} size="sm" />
                <div className="min-w-0">
                  <Link
                    to={`/players/${encodeURIComponent(item.player_id)}`}
                    className="block truncate text-sm font-semibold text-[var(--text-primary)] hover:text-[var(--brand-primary)] no-underline"
                  >
                    {item.player_name}
                  </Link>
                  <div className="flex items-center gap-2 text-[11px] text-[var(--text-muted)]">
                    <span>Best fit: {item.best_team}</span>
                    <span>·</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      {formatTimestamp(item.created_at)}
                    </span>
                  </div>
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div className="font-mono text-sm font-bold tabular-nums text-[var(--brand-success)]">
                  {Number(item.best_score).toFixed(1)}%
                </div>
                <div className="font-mono text-[11px] text-[var(--text-muted)]">
                  Conf {Math.round(Number(item.confidence || 0) * 100)}%
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
