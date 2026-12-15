import { useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useTheme } from '../../context/ThemeContext';
import { getRechartsTooltipStyle, getThemeColors } from '../../theme/auroraTheme';

export default function PerformanceChart({ seasonTrends = [] }) {
  const [metricView, setMetricView] = useState('scoring');
  const { theme } = useTheme();
  const colors = getThemeColors(theme);
  const tooltipStyle = getRechartsTooltipStyle(theme);

  return (
    <section aria-labelledby="league-tempo-heading" className="stadium-panel p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="league-tempo-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
            Season Scoring &amp; Boundary Tempo
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Historical IPL phase progression derived from ball-by-ball deliveries
          </p>
        </div>

        <div className="stadium-inset inline-flex rounded-xl p-1" role="group" aria-label="Chart metric view">
          <button
            type="button"
            onClick={() => setMetricView('scoring')}
            aria-pressed={metricView === 'scoring'}
            className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
              metricView === 'scoring'
                ? 'bg-[var(--brand-primary)] text-white shadow-sm'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            }`}
          >
            Run Rate &amp; Sixes
          </button>
          <button
            type="button"
            onClick={() => setMetricView('boundaries')}
            aria-pressed={metricView === 'boundaries'}
            className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
              metricView === 'boundaries'
                ? 'bg-[var(--brand-cyan)] text-white shadow-sm'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            }`}
          >
            Matches &amp; Wickets
          </button>
        </div>
      </div>

      <div className="mt-5 h-72 w-full">
        {seasonTrends.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-[var(--text-muted)]">
            No season aggregates available yet.
          </div>
        ) : metricView === 'scoring' ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={seasonTrends} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
              <defs>
                <linearGradient id="auroraRunRateGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={colors.cyberCyan} stopOpacity={0.35} />
                  <stop offset="95%" stopColor={colors.cyberCyan} stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="auroraBoundaryGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={colors.accent} stopOpacity={0.28} />
                  <stop offset="95%" stopColor={colors.accent} stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="season" stroke={colors.textMuted} fontSize={12} tickLine={false} />
              <YAxis yAxisId="left" stroke={colors.textMuted} fontSize={12} tickLine={false} />
              <YAxis yAxisId="right" orientation="right" stroke={colors.textMuted} fontSize={12} tickLine={false} />
              <Tooltip contentStyle={tooltipStyle} />
              <Area
                yAxisId="left"
                type="monotone"
                dataKey="avg_run_rate"
                name="Avg Run Rate"
                stroke={colors.cyberCyan}
                strokeWidth={2.4}
                fill="url(#auroraRunRateGrad)"
              />
              <Area
                yAxisId="right"
                type="monotone"
                dataKey="sixes_per_match"
                name="Sixes / Match"
                stroke={colors.accent}
                strokeWidth={2}
                fill="url(#auroraBoundaryGrad)"
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={seasonTrends} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="season" stroke={colors.textMuted} fontSize={12} tickLine={false} />
              <YAxis stroke={colors.textMuted} fontSize={12} tickLine={false} />
              <Tooltip contentStyle={tooltipStyle} />
              <Bar dataKey="matches" name="Matches" fill={colors.primary} radius={[4, 4, 0, 0]} />
              <Bar dataKey="total_wickets" name="Total Wickets" fill={colors.premiumGold} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
