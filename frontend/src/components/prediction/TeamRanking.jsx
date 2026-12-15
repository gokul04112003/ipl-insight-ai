import { motion } from 'framer-motion';
import { Trophy } from 'lucide-react';
import TeamCrest from '../common/TeamCrest';
import { rankBarVariants } from '../../animations/motionVariants';

export default function TeamRanking({ rankings = [] }) {
  if (!rankings.length) return null;

  return (
    <section aria-labelledby="team-ranking-heading" className="stadium-panel p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 id="team-ranking-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
            10-Franchise Suitability Ranking
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Composite score across role need, squad balance, recent form, and venue fit
          </p>
        </div>
      </div>

      <ol className="mt-5 space-y-3">
        {rankings.map((team, index) => {
          const isTop = index === 0;
          const score = Number(team.suitability_score || 0);
          return (
            <li
              key={team.team_code}
              className={`rounded-xl border p-3.5 transition ${
                isTop
                  ? 'border-[var(--brand-success)]/45 bg-[var(--surface-solid)] shadow-sm'
                  : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--border-accent)]'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md font-mono text-xs font-bold ${
                      isTop
                        ? 'bg-[var(--brand-gold)] text-[#2A1B02]'
                        : 'bg-[var(--surface-card)] text-[var(--text-secondary)] border border-[var(--border-hairline)]'
                    }`}
                  >
                    {index + 1}
                  </span>
                  <TeamCrest code={team.team_code} size="sm" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-display text-sm font-bold text-[var(--text-primary)]">
                        {team.team_name}
                      </span>
                      {isTop && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--brand-success)]/15 px-2 py-0.5 text-[10px] font-semibold text-[var(--brand-success)]">
                          <Trophy className="h-3 w-3" aria-hidden="true" />
                          Best Match
                        </span>
                      )}
                    </div>
                    <p className="truncate text-xs text-[var(--text-muted)]">{team.rationale}</p>
                  </div>
                </div>

                <div className="text-right">
                  <div
                    className={`font-mono text-base font-bold tabular-nums ${
                      isTop ? 'text-[var(--brand-success)]' : 'text-[var(--brand-cyan-text)]'
                    }`}
                  >
                    {score.toFixed(1)}%
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Role Fit {Number(team.role_fit || 0).toFixed(0)}% · Venue {Number(team.venue_fit || 0).toFixed(0)}%
                  </div>
                </div>
              </div>

              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-card)]">
                <motion.div
                  custom={index}
                  variants={rankBarVariants}
                  initial="hidden"
                  animate="visible"
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.min(100, Math.max(4, score))}%`,
                    background: isTop
                      ? 'linear-gradient(90deg, var(--brand-cyan), var(--brand-success))'
                      : 'linear-gradient(90deg, var(--brand-primary), var(--brand-accent))',
                  }}
                />
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
