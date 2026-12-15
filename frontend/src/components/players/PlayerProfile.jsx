import {
  Bar,
  BarChart,
  CartesianGrid,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowLeft, Crosshair, GitCompare } from 'lucide-react';
import { Link } from 'react-router-dom';
import Badge from '../common/Badge';
import TeamCrest from '../common/TeamCrest';
import { useTheme } from '../../context/ThemeContext';
import { getRechartsTooltipStyle, getThemeColors } from '../../theme/auroraTheme';
import { formatEconomy, formatNumber, formatStrikeRate, getInitials } from '../../utils/formatters';

export default function PlayerProfile({ profile }) {
  const { theme } = useTheme();
  if (!profile) return null;

  const colors = getThemeColors(theme);
  const tooltipStyle = getRechartsTooltipStyle(theme);
  const seasons = profile.season_history || [];
  const phases = profile.phase_splits || [];
  const displayName = profile.full_name || profile.name;

  const radarData = [
    { metric: 'Boundary Power', value: Math.round(profile.radar?.boundary_power || 0) },
    { metric: 'Consistency', value: Math.round(profile.radar?.consistency || 0) },
    { metric: 'Death Tempo', value: Math.round(profile.radar?.death_tempo || 0) },
    { metric: 'Bowling Control', value: Math.round(profile.radar?.bowling_control || 0) },
    { metric: 'Strike Threat', value: Math.round(profile.radar?.strike_threat || 0) },
    { metric: 'Recent Form', value: Math.round(profile.radar?.recent_form || 0) },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/players"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--brand-primary)] no-underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Player Explorer
        </Link>
        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            to={`/comparison?a=${encodeURIComponent(profile.player_id)}`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--border-cyan)] no-underline"
          >
            <GitCompare className="h-3.5 w-3.5 text-[var(--brand-cyan-text)]" aria-hidden="true" />
            Compare Player
          </Link>
          <Link
            to={`/prediction?player=${encodeURIComponent(profile.player_id)}`}
            className="stadium-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold no-underline"
          >
            <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
            Evaluate Franchise Fit
          </Link>
        </div>
      </div>

      <section className="stadium-card relative overflow-hidden p-6 sm:p-8">
        <div
          className="absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-[var(--brand-cyan)] via-[var(--brand-primary)] to-[var(--brand-accent)]"
          aria-hidden="true"
        />
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="flex items-start gap-4 sm:gap-5">
            <div className="stadium-inset flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl border border-[var(--border-cyan)] font-display text-xl font-bold text-[var(--brand-primary)] sm:h-20 sm:w-20 sm:text-2xl">
              {getInitials(displayName)}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <Badge tone="cyan">{profile.role}</Badge>
                <Badge tone={profile.is_overseas ? 'accent' : 'neutral'}>
                  {profile.nationality || 'India'}{profile.age ? ` · ${profile.age} yrs` : ''}
                </Badge>
                {profile.current_team && (
                  <span className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--text-secondary)]">
                    <TeamCrest code={profile.current_team} size="sm" />
                    Latest Franchise: {profile.current_team}
                  </span>
                )}
              </div>
              <h1 className="mt-2 font-display text-2xl font-bold text-[var(--text-primary)] sm:text-4xl">
                {displayName}
              </h1>
              <p className="mt-1 text-sm text-[var(--text-muted)]">
                {profile.full_name && profile.full_name !== profile.name ? `Scorecard: ${profile.name} · ` : ''}
                {formatNumber(profile.matches)} IPL appearances · Seasons {profile.seasons_active || '—'} ·{' '}
                {profile.teams_played?.join(', ') || 'Historical IPL'}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 sm:gap-4">
            <div className="stadium-inset rounded-xl px-4 py-3 text-center">
              <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Impact</div>
              <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-success)]">
                {Number(profile.impact_score || 0).toFixed(1)}
              </div>
            </div>
            <div className="stadium-inset rounded-xl px-4 py-3 text-center">
              <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Recent Form</div>
              <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-gold-text)]">
                {Number(profile.recent_form_score || 0).toFixed(1)}
              </div>
            </div>
            <div className="stadium-inset rounded-xl px-4 py-3 text-center">
              <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Consistency</div>
              <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-cyan-text)]">
                {Number(profile.consistency_score || 0).toFixed(1)}
              </div>
            </div>
          </div>
        </div>

        <dl className="mt-6 grid grid-cols-2 gap-3 border-t border-[var(--border-hairline)] pt-5 sm:grid-cols-4 lg:grid-cols-8">
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Runs</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">{formatNumber(profile.runs)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Bat Avg</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">{Number(profile.batting_average || 0).toFixed(1)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Strike Rate</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--brand-cyan-text)]">{formatStrikeRate(profile.strike_rate)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">4s / 6s</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--brand-gold-text)]">{formatNumber(profile.fours)} / {formatNumber(profile.sixes)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Wickets</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--brand-accent-soft)]">{formatNumber(profile.wickets)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Economy</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--brand-success)]">{formatEconomy(profile.economy)}</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Dot %</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-secondary)]">{Number(profile.dot_ball_pct || 0).toFixed(1)}%</dd>
          </div>
          <div>
            <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Boundary %</dt>
            <dd className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-secondary)]">{Number(profile.boundary_pct || 0).toFixed(1)}%</dd>
          </div>
        </dl>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="stadium-panel p-5 sm:p-6 lg:col-span-5">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">T20 Skill Fingerprint</h2>
          <p className="text-xs text-[var(--text-muted)]">Normalized percentile profile across IPL cohorts</p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke={colors.gridLine} />
                <PolarAngleAxis dataKey="metric" tick={{ fill: colors.textSecondary, fontSize: 11 }} />
                <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                <Radar
                  name={displayName}
                  dataKey="value"
                  stroke={colors.cyberCyan}
                  fill={colors.primary}
                  fillOpacity={0.32}
                  strokeWidth={2}
                />
                <Tooltip contentStyle={tooltipStyle} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="stadium-panel p-5 sm:p-6 lg:col-span-7">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">Season-by-Season Output</h2>
          <p className="text-xs text-[var(--text-muted)]">Verified runs &amp; wickets across IPL seasons</p>
          <div className="mt-4 h-72 w-full">
            {seasons.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-[var(--text-muted)]">
                No season breakdown available.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={seasons} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="season" stroke={colors.textMuted} fontSize={12} tickLine={false} />
                  <YAxis yAxisId="left" stroke={colors.textMuted} fontSize={12} tickLine={false} />
                  <YAxis yAxisId="right" orientation="right" stroke={colors.textMuted} fontSize={12} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar yAxisId="left" dataKey="runs" name="Runs" fill={colors.cyberCyan} radius={[4, 4, 0, 0]} />
                  <Bar yAxisId="right" dataKey="wickets" name="Wickets" fill={colors.accent} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>
      </div>

      <section className="stadium-panel p-5 sm:p-6">
        <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">Match Phase Splits</h2>
        <p className="text-xs text-[var(--text-muted)]">Powerplay (1-6), Middle (7-15), and Death (16-20) telemetry</p>
        <div className="table-wrapper mt-4" tabIndex={0} role="region" aria-label="Match Phase Splits">
          <table className="stadium-table text-left text-sm">
            <thead>
              <tr className="text-xs uppercase tracking-wider text-[var(--text-secondary)]">
                <th scope="col" className="px-4 py-3">Phase</th>
                <th scope="col" className="px-4 py-3">Bat Runs</th>
                <th scope="col" className="px-4 py-3">Bat SR</th>
                <th scope="col" className="px-4 py-3">Boundary %</th>
                <th scope="col" className="px-4 py-3">Bowl Wkts</th>
                <th scope="col" className="px-4 py-3">Bowl Econ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {phases.map((p) => (
                <tr key={p.phase}>
                  <th scope="row" className="px-4 py-3 font-semibold text-[var(--text-primary)]">{p.phase}</th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-primary)]">{formatNumber(p.runs)}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-cyan-text)]">{formatStrikeRate(p.strike_rate)}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-gold-text)]">{Number(p.boundary_pct || 0).toFixed(1)}%</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-accent-soft)]">{formatNumber(p.wickets)}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-success)]">{formatEconomy(p.economy)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {profile.transactions && profile.transactions.length > 0 && (
        <section className="stadium-panel p-5 sm:p-6">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            Verified Trade &amp; Franchise Transfer History
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Chronological franchise transitions and confirmed squad updates
          </p>
          <ul className="mt-4 space-y-2.5">
            {profile.transactions.map((tx) => (
              <li
                key={tx.id}
                className="stadium-inset flex flex-wrap items-center justify-between gap-3 rounded-xl px-4 py-3 text-xs"
              >
                <div className="flex items-center gap-2.5">
                  <TeamCrest code={tx.previous_team || 'IPL'} size="sm" />
                  <span className="text-[var(--text-muted)]">→</span>
                  <TeamCrest code={tx.new_team} size="sm" />
                  <div>
                    <div className="font-semibold text-[var(--text-primary)]">
                      {tx.transaction_type} · {tx.transaction_date}
                    </div>
                    <div className="text-[var(--text-muted)]">{tx.source}</div>
                  </div>
                </div>
                <Badge tone={tx.transaction_status === 'confirmed' ? 'success' : 'gold'}>
                  {tx.transaction_status}
                </Badge>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
