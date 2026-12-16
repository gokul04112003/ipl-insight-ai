import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  Legend,
} from 'recharts';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import Badge from '../components/common/Badge';
import TeamCrest from '../components/common/TeamCrest';
import { useAsyncData } from '../hooks/useAsyncData';
import { playerService } from '../services/playerService';
import { getRechartsTooltipStyle, getThemeColors } from '../theme/auroraTheme';
import { useTheme } from '../context/ThemeContext';
import { formatEconomy, formatNumber, formatStrikeRate } from '../utils/formatters';

export default function Comparison() {
  const { theme } = useTheme();
  const colors = getThemeColors(theme);
  const tooltipStyle = getRechartsTooltipStyle(theme);
  const [searchParams] = useSearchParams();
  const [playerAId, setPlayerAId] = useState(searchParams.get('a') || '');
  const [playerBId, setPlayerBId] = useState(searchParams.get('b') || '');

  const { data: listData, loading: loadingList, error: listError } = useAsyncData(
    () => playerService.listPlayers({ limit: 2000, sort_by: 'impact_score' }),
    []
  );

  const players = listData?.players || [];

  useEffect(() => {
    if (players.length >= 2) {
      if (!playerAId) setPlayerAId(players[0].player_id);
      if (!playerBId) setPlayerBId(players[1].player_id);
    }
  }, [players, playerAId, playerBId]);

  const { data: comparison, loading: loadingCompare, error: compareError } = useAsyncData(
    () =>
      playerAId && playerBId
        ? playerService.getPlayerComparison(playerAId, playerBId)
        : Promise.resolve(null),
    [playerAId, playerBId]
  );

  const pA = comparison?.player_a;
  const pB = comparison?.player_b;

  const radarData =
    pA && pB
      ? [
          { metric: 'Boundary Power', A: Math.round(pA.radar?.boundary_power || 0), B: Math.round(pB.radar?.boundary_power || 0) },
          { metric: 'Consistency', A: Math.round(pA.radar?.consistency || 0), B: Math.round(pB.radar?.consistency || 0) },
          { metric: 'Death Tempo', A: Math.round(pA.radar?.death_tempo || 0), B: Math.round(pB.radar?.death_tempo || 0) },
          { metric: 'Bowling Control', A: Math.round(pA.radar?.bowling_control || 0), B: Math.round(pB.radar?.bowling_control || 0) },
          { metric: 'Strike Threat', A: Math.round(pA.radar?.strike_threat || 0), B: Math.round(pB.radar?.strike_threat || 0) },
          { metric: 'Recent Form', A: Math.round(pA.radar?.recent_form || 0), B: Math.round(pB.radar?.recent_form || 0) },
        ]
      : [];

  const metricRows =
    pA && pB
      ? [
          { label: 'Matches', a: formatNumber(pA.matches), b: formatNumber(pB.matches), rawA: pA.matches, rawB: pB.matches },
          { label: 'Runs', a: formatNumber(pA.runs), b: formatNumber(pB.runs), rawA: pA.runs, rawB: pB.runs },
          { label: 'Batting Avg', a: Number(pA.batting_average || 0).toFixed(1), b: Number(pB.batting_average || 0).toFixed(1), rawA: pA.batting_average, rawB: pB.batting_average },
          { label: 'Strike Rate', a: formatStrikeRate(pA.strike_rate), b: formatStrikeRate(pB.strike_rate), rawA: pA.strike_rate, rawB: pB.strike_rate },
          { label: 'Wickets', a: formatNumber(pA.wickets), b: formatNumber(pB.wickets), rawA: pA.wickets, rawB: pB.wickets },
          { label: 'Economy', a: formatEconomy(pA.economy), b: formatEconomy(pB.economy), rawA: pA.economy ? -pA.economy : -99, rawB: pB.economy ? -pB.economy : -99 },
          { label: 'Recent Form', a: Number(pA.recent_form_score || 0).toFixed(1), b: Number(pB.recent_form_score || 0).toFixed(1), rawA: pA.recent_form_score, rawB: pB.recent_form_score },
          { label: 'Impact Score', a: Number(pA.impact_score || 0).toFixed(1), b: Number(pB.impact_score || 0).toFixed(1), rawA: pA.impact_score, rawB: pB.impact_score },
        ]
      : [];

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
          Head-to-Head Scouting
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
          Player Comparison Matrix
        </h1>
      </div>

      <ErrorBanner message={listError || compareError} />

      <section className="stadium-panel p-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label htmlFor="compare-player-a" className="block text-xs font-semibold uppercase tracking-wider text-[var(--brand-cyan-text)]">
              Corner A (Cyan)
            </label>
            <select
              id="compare-player-a"
              value={playerAId}
              onChange={(e) => setPlayerAId(e.target.value)}
              disabled={loadingList}
              className="stadium-input mt-1.5 w-full rounded-xl border-[var(--border-cyan)] px-3 py-2.5 text-sm"
            >
              {players.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name || p.name} ({p.role} · {p.current_team || 'IPL'})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="compare-player-b" className="block text-xs font-semibold uppercase tracking-wider text-[var(--brand-accent-soft)]">
              Corner B (Magenta)
            </label>
            <select
              id="compare-player-b"
              value={playerBId}
              onChange={(e) => setPlayerBId(e.target.value)}
              disabled={loadingList}
              className="stadium-input mt-1.5 w-full rounded-xl border-[var(--brand-accent)]/40 px-3 py-2.5 text-sm"
            >
              {players.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name || p.name} ({p.role} · {p.current_team || 'IPL'})
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {loadingCompare ? (
        <LoadingPanel label="Computing head-to-head metrics..." />
      ) : pA && pB ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Radar Overlay */}
          <section className="stadium-card p-5 sm:p-6 lg:col-span-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {pA.current_team && <TeamCrest code={pA.current_team} size="sm" />}
                <span className="font-display text-sm font-bold text-[var(--brand-cyan-text)]">{pA.name}</span>
              </div>
              <span className="font-mono text-xs text-[var(--text-muted)]">VS</span>
              <div className="flex items-center gap-2">
                <span className="font-display text-sm font-bold text-[var(--brand-accent-soft)]">{pB.name}</span>
                {pB.current_team && <TeamCrest code={pB.current_team} size="sm" />}
              </div>
            </div>

            <div className="mt-4 h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radarData}>
                  <PolarGrid stroke={colors.gridLine} />
                  <PolarAngleAxis dataKey="metric" tick={{ fill: colors.textSecondary, fontSize: 11 }} />
                  <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar
                    name={pA.name}
                    dataKey="A"
                    stroke={colors.cyberCyan}
                    fill={colors.cyberCyan}
                    fillOpacity={0.25}
                    strokeWidth={2}
                  />
                  <Radar
                    name={pB.name}
                    dataKey="B"
                    stroke={colors.accent}
                    fill={colors.accent}
                    fillOpacity={0.25}
                    strokeWidth={2}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px', color: colors.textPrimary }} />
                  <Tooltip contentStyle={tooltipStyle} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Stat Duel Ledger */}
          <section className="stadium-panel p-5 sm:p-6 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
                Statistical Edge Breakdown
              </h2>
              <Badge tone="primary">
                Similarity {(Number(comparison.similarity_score || 0) * 100).toFixed(0)}%
              </Badge>
            </div>

            <div className="mt-4 space-y-2.5">
              {metricRows.map((row) => {
                const aWins = Number(row.rawA) > Number(row.rawB);
                const bWins = Number(row.rawB) > Number(row.rawA);
                return (
                  <div
                    key={row.label}
                    className="stadium-inset grid grid-cols-3 items-center rounded-xl px-4 py-3 text-sm"
                  >
                    <div
                      className={`font-mono font-bold tabular-nums ${
                        aWins ? 'text-[var(--brand-cyan-text)]' : 'text-[var(--text-secondary)]'
                      }`}
                    >
                      {row.a}
                    </div>
                    <div className="text-center text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                      {row.label}
                    </div>
                    <div
                      className={`text-right font-mono font-bold tabular-nums ${
                        bWins ? 'text-[var(--brand-accent-soft)]' : 'text-[var(--text-secondary)]'
                      }`}
                    >
                      {row.b}
                    </div>
                  </div>
                );
              })}
            </div>

            <p className="stadium-inset mt-4 rounded-xl p-3.5 text-xs leading-relaxed text-[var(--text-secondary)]">
              {comparison.summary}
            </p>
          </section>
        </div>
      ) : null}
    </div>
  );
}
