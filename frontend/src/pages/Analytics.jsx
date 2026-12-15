import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import { useAsyncData } from '../hooks/useAsyncData';
import { predictionService } from '../services/predictionService';
import { getRechartsTooltipStyle, getThemeColors } from '../theme/auroraTheme';
import { useTheme } from '../context/ThemeContext';

export default function Analytics() {
  const { theme } = useTheme();
  const colors = getThemeColors(theme);
  const tooltipStyle = getRechartsTooltipStyle(theme);

  const { data, loading, error, refetch } = useAsyncData(async () => {
    const [seasons, venues] = await Promise.all([
      predictionService.getSeasonTrends(),
      predictionService.getVenueMatrix(),
    ]);
    return { seasons: seasons?.seasons || [], venues: venues?.venues || [] };
  }, []);

  if (loading) return <LoadingPanel label="Aggregating venue and phase analytics..." />;

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-primary)]">
          Historical Ball-by-Ball Intelligence
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
          Performance Analytics Lab
        </h1>
      </div>

      <ErrorBanner message={error} onRetry={refetch} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="stadium-panel p-5 sm:p-6">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            Season Scoring Rate Trajectory
          </h2>
          <p className="text-xs text-[var(--text-muted)]">Average run rate and boundary density across IPL editions</p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data?.seasons || []} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="season" stroke={colors.textMuted} fontSize={12} tickLine={false} />
                <YAxis stroke={colors.textMuted} fontSize={12} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line
                  type="monotone"
                  dataKey="avg_run_rate"
                  name="Avg Run Rate"
                  stroke={colors.cyberCyan}
                  strokeWidth={2.5}
                  dot={{ r: 3, fill: colors.cyberCyan }}
                />
                <Line
                  type="monotone"
                  dataKey="boundary_pct"
                  name="Boundary %"
                  stroke={colors.premiumGold}
                  strokeWidth={2.2}
                  dot={{ r: 3, fill: colors.premiumGold }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="stadium-panel p-5 sm:p-6">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            Top Venues — Scoring vs Bowling Bias
          </h2>
          <p className="text-xs text-[var(--text-muted)]">Average 1st-innings run rate by major IPL stadiums</p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={(data?.venues || []).slice(0, 8)}
                layout="vertical"
                margin={{ top: 4, right: 16, left: 20, bottom: 0 }}
              >
                <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" stroke={colors.textMuted} fontSize={11} />
                <YAxis
                  type="category"
                  dataKey="short_name"
                  width={110}
                  stroke={colors.textMuted}
                  fontSize={11}
                />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="avg_run_rate" name="Run Rate" fill={colors.primary} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Venue Conditions Matrix Table */}
      <section className="stadium-panel p-5 sm:p-6">
        <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">Venue Telemetry Matrix</h2>
        <div className="table-wrapper mt-4 max-h-96" tabIndex={0} role="region" aria-label="IPL Venues">
          <table className="stadium-table text-left text-sm">
            <thead>
              <tr className="text-xs uppercase tracking-wider text-[var(--text-secondary)]">
                <th scope="col" className="px-4 py-3">Venue</th>
                <th scope="col" className="px-4 py-3">Matches</th>
                <th scope="col" className="px-4 py-3">Avg Run Rate</th>
                <th scope="col" className="px-4 py-3">Boundary %</th>
                <th scope="col" className="px-4 py-3">Dot Ball %</th>
                <th scope="col" className="px-4 py-3">Wkts / Match</th>
                <th scope="col" className="px-4 py-3">Profile</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {(data?.venues || []).map((v) => (
                <tr key={v.venue} className="hover:bg-[var(--row-hover-bg)]">
                  <th scope="row" className="px-4 py-3 font-medium text-[var(--text-primary)]">{v.venue}</th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-secondary)]">{v.matches}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-cyan-text)]">{Number(v.avg_run_rate).toFixed(2)}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-gold-text)]">{Number(v.boundary_pct).toFixed(1)}%</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--brand-accent-soft)]">{Number(v.dot_ball_pct).toFixed(1)}%</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-secondary)]">{Number(v.wickets_per_match).toFixed(1)}</td>
                  <td className="px-4 py-3 text-xs font-semibold text-[var(--brand-success)]">{v.surface_profile}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
