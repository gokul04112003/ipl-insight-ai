import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
import { FRANCHISE_META, getRechartsTooltipStyle, getThemeColors } from '../../theme/auroraTheme';
import { useTheme } from '../../context/ThemeContext';

export default function SuitabilityChart({ rankings = [], bestTeam }) {
  const { theme } = useTheme();
  const colors = getThemeColors(theme);
  const tooltipStyle = getRechartsTooltipStyle(theme);

  if (!rankings.length) return null;

  const barData = rankings.map((r) => ({
    team: r.team_code,
    score: Number(r.suitability_score || 0),
    roleFit: Number(r.role_fit || 0),
    venueFit: Number(r.venue_fit || 0),
  }));

  const top = bestTeam || rankings[0];
  const radarFactors = [
    { factor: 'Performance', value: Number(top.performance_component || 0) },
    { factor: 'Role Need', value: Number(top.role_fit || 0) },
    { factor: 'Squad Balance', value: Number(top.squad_balance || 0) },
    { factor: 'Recent Form', value: Number(top.recent_form || 0) },
    { factor: 'Venue Fit', value: Number(top.venue_fit || 0) },
  ];

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <section className="stadium-panel p-5 lg:col-span-7">
        <h3 className="font-display text-base font-bold text-[var(--text-primary)]">
          Franchise Compatibility Comparison
        </h3>
        <p className="text-xs text-[var(--text-muted)]">Suitability score (%) across all 10 IPL franchises</p>
        <div className="mt-4 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={barData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid stroke={colors.gridLine} strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="team" stroke={colors.textMuted} fontSize={11} tickLine={false} />
              <YAxis domain={[0, 100]} stroke={colors.textMuted} fontSize={11} tickLine={false} />
              <Tooltip contentStyle={tooltipStyle} />
              <Bar dataKey="score" name="Suitability %" radius={[5, 5, 0, 0]}>
                {barData.map((entry, idx) => (
                  <Cell
                    key={entry.team}
                    fill={
                      idx === 0
                        ? colors.success
                        : FRANCHISE_META[entry.team]?.accent || colors.primary
                    }
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="stadium-panel p-5 lg:col-span-5">
        <h3 className="font-display text-base font-bold text-[var(--text-primary)]">
          {top.team_code} Compatibility Dimensions
        </h3>
        <p className="text-xs text-[var(--text-muted)]">5-factor breakdown for top matching franchise</p>
        <div className="mt-4 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={radarFactors}>
              <PolarGrid stroke={colors.gridLine} />
              <PolarAngleAxis dataKey="factor" tick={{ fill: colors.textSecondary, fontSize: 11 }} />
              <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
              <Radar
                name={top.team_code}
                dataKey="value"
                stroke={colors.cyberCyan}
                fill={colors.cyberCyan}
                fillOpacity={0.28}
                strokeWidth={2}
              />
              <Tooltip contentStyle={tooltipStyle} />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
