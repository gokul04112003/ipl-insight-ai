import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Shield } from 'lucide-react';
import OverviewCards from '../components/dashboard/OverviewCards';
import PerformanceChart from '../components/dashboard/PerformanceChart';
import RecentInsights from '../components/dashboard/RecentInsights';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import { useAppContext } from '../context/AppContext';
import { useAsyncData } from '../hooks/useAsyncData';
import { predictionService } from '../services/predictionService';
import { animateHeroEntrance } from '../animations/gsapEffects';

export default function Dashboard() {
  const { selectedSeason } = useAppContext();
  const rootRef = useRef(null);

  const { data, loading, error, refetch } = useAsyncData(async () => {
    const [overview, seasons, history, teams] = await Promise.all([
      predictionService.getAnalyticsOverview(selectedSeason === 'ALL' ? '' : selectedSeason),
      predictionService.getSeasonTrends(),
      predictionService.getHistory(6),
      predictionService.getTeams(),
    ]);
    return { overview, seasons, history, teams };
  }, [selectedSeason]);

  useEffect(() => {
    if (!loading && data && rootRef.current) {
      return animateHeroEntrance(rootRef.current);
    }
    return undefined;
  }, [loading, data]);

  if (loading) return <LoadingPanel label="Loading league command center..." />;

  return (
    <div ref={rootRef} className="space-y-6">
      <ErrorBanner message={error} onRetry={refetch} />

      <OverviewCards overview={data?.overview} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <PerformanceChart seasonTrends={data?.seasons?.seasons || []} />
        </div>
        <div className="xl:col-span-4">
          <RecentInsights history={data?.history?.items || []} />
        </div>
      </div>

      {/* Franchise Balance Strip */}
      <section aria-labelledby="franchise-balance-heading" className="stadium-panel p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="franchise-balance-heading" className="flex items-center gap-2 font-display text-lg font-bold text-[var(--text-primary)]">
              <Shield className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
              Franchise Squad Balance Snapshot
            </h2>
            <p className="text-xs text-[var(--text-muted)]">
              Verified squad coverage and primary scouting priority across all 10 IPL franchises
            </p>
          </div>
          <Link
            to="/teams"
            className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--brand-cyan-text)] hover:text-[var(--text-primary)] no-underline"
          >
            Inspect all squads
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {(data?.teams?.teams || []).map((team) => (
            <Link
              key={team.code}
              to={`/teams?code=${encodeURIComponent(team.code)}`}
              className="stadium-inset rounded-xl p-3.5 transition hover:border-[var(--border-accent)] no-underline"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <TeamCrest code={team.code} size="sm" />
                  <span className="font-display text-sm font-bold text-[var(--text-primary)]">{team.code}</span>
                </div>
                <span className="font-mono text-xs font-semibold tabular-nums text-[var(--brand-success)]">
                  {Number(team.balance_index || 0).toFixed(0)}/100
                </span>
              </div>
              <div className="mt-2.5 text-[11px] text-[var(--text-muted)]">
                Priority need:{' '}
                <span className="font-medium text-[var(--brand-gold-text)]">{team.top_need_role}</span>
              </div>
              <div className="mt-1 text-[11px] text-[var(--text-muted)]">
                Snapshot: IPL {team.snapshot_season} · {team.squad_size} players
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
