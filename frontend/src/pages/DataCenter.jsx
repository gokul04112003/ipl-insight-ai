import { useState } from 'react';
import { CheckCircle2, Database, Moon, Palette, RefreshCw, RotateCcw, Sun } from 'lucide-react';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import Badge from '../components/common/Badge';
import TradesPanel from '../components/trades/TradesPanel';
import { useAsyncData } from '../hooks/useAsyncData';
import { predictionService } from '../services/predictionService';
import { useAppContext } from '../context/AppContext';
import { useTheme } from '../context/ThemeContext';
import { formatNumber, formatTimestamp } from '../utils/formatters';

export default function DataCenter() {
  const { refreshDataStatus } = useAppContext();
  const { theme, hasExplicitPreference, setTheme, resetToSystem } = useTheme();
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState(null);
  const [syncError, setSyncError] = useState(null);

  const { data: status, loading, error, refetch } = useAsyncData(
    async () => {
      const [mainStatus, syncStatus] = await Promise.all([
        predictionService.getDataStatus(),
        predictionService.getSyncStatus().catch(() => null),
      ]);
      return { ...mainStatus, syncStatus };
    },
    []
  );

  const handleSync = async () => {
    setSyncing(true);
    setSyncError(null);
    setSyncMessage(null);
    try {
      const res = await predictionService.triggerSync({ download_latest: true });
      setSyncMessage(res.message || 'Synchronization completed.');
      await refetch();
      await refreshDataStatus();
    } catch (err) {
      setSyncError(err.message || 'Synchronization failed');
    } finally {
      setSyncing(false);
    }
  };

  if (loading) return <LoadingPanel label="Inspecting data pipeline & model registry..." />;

  const metrics = status?.model_metrics || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-success)]">
            Pipeline Governance &amp; Provenance
          </p>
          <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
            Data Center &amp; Model Registry
          </h1>
        </div>

        <button
          type="button"
          onClick={handleSync}
          disabled={syncing}
          className="inline-flex items-center gap-2 rounded-xl bg-[var(--brand-cyan)] px-4 py-2.5 text-xs font-bold text-[#08121E] shadow-sm transition hover:opacity-90 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} aria-hidden="true" />
          {syncing ? 'Syncing Cricsheet Dataset...' : 'Sync Cricsheet & Refresh Cache'}
        </button>
      </div>

      <ErrorBanner message={error || syncError} onRetry={refetch} />

      {syncMessage && (
        <div
          role="status"
          className="flex items-center gap-2.5 rounded-xl border border-[var(--brand-success)]/40 bg-[var(--brand-success)]/12 px-4 py-3 text-sm text-[var(--brand-success)]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{syncMessage}</span>
        </div>
      )}

      {/* Theme Appearance Card */}
      <section className="stadium-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--brand-primary)]/15 text-[var(--brand-primary)]">
              <Palette className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
                Platform Theme Mode
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Dual gradient system persisted across sessions ({hasExplicitPreference ? 'Saved preference' : 'System default'})
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setTheme('light')}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                theme === 'light'
                  ? 'border-[var(--brand-primary)] bg-[var(--brand-primary)] text-white shadow-sm'
                  : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
              }`}
            >
              <Sun className="h-3.5 w-3.5" aria-hidden="true" />
              Light Gradient
            </button>
            <button
              type="button"
              onClick={() => setTheme('dark')}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                theme === 'dark'
                  ? 'border-[var(--brand-primary)] bg-[var(--brand-primary)] text-white shadow-sm'
                  : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
              }`}
            >
              <Moon className="h-3.5 w-3.5" aria-hidden="true" />
              Dark Gradient
            </button>
            {hasExplicitPreference && (
              <button
                type="button"
                onClick={resetToSystem}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--border-hairline)] px-3 py-2 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                System
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Ingestion Metrics */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="stadium-card p-5">
          <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">Indexed Players</div>
          <div className="mt-1.5 font-mono text-2xl font-bold tabular-nums text-[var(--text-primary)]">
            {formatNumber(status?.total_players)}
          </div>
          <div className="mt-1 text-xs text-[var(--text-secondary)]">Normalized Cricsheet identities</div>
        </div>

        <div className="stadium-card p-5">
          <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">Ball-by-Ball Deliveries</div>
          <div className="mt-1.5 font-mono text-2xl font-bold tabular-nums text-[var(--brand-cyan-text)]">
            {formatNumber(status?.total_deliveries)}
          </div>
          <div className="mt-1 text-xs text-[var(--text-secondary)]">{formatNumber(status?.total_matches)} verified matches</div>
        </div>

        <div className="stadium-card p-5">
          <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">Duplicate &amp; Alias Hygiene</div>
          <div className="mt-1.5 font-mono text-2xl font-bold tabular-nums text-[var(--brand-gold-text)]">
            {formatNumber(status?.duplicates_resolved)}
          </div>
          <div className="mt-1 text-xs text-[var(--text-secondary)]">Deduplicated match / player entries</div>
        </div>

        <div className="stadium-card p-5">
          <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">Last Pipeline Sync</div>
          <div className="mt-1.5 font-mono text-sm font-bold text-[var(--brand-success)]">
            {formatTimestamp(status?.last_updated)}
          </div>
          <div className="mt-1 text-xs text-[var(--text-secondary)]">
            Source: {status?.source_attribution || 'Cricsheet'} ·{' '}
            {status?.syncStatus?.ranked_players ? `${status.syncStatus.ranked_players} AI Ranked · ` : ''}
            {status?.syncStatus?.scheduler?.scheduled_sync_enabled
              ? `Auto Sync ${status.syncStatus.scheduler.scheduled_interval_hours}h`
              : 'Manual Sync'}
          </div>
        </div>
      </section>

      {/* ML Validation Metrics + Sync Audit Log */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="stadium-panel p-5 sm:p-6 lg:col-span-5">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-[var(--text-primary)]">
            <Database className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
            Season-Split ML Validation
          </h2>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Temporal holdout validation (no future season leakage)
          </p>

          <dl className="mt-4 space-y-3">
            <div className="stadium-inset flex items-center justify-between rounded-lg px-4 py-3">
              <dt className="text-xs text-[var(--text-secondary)]">XGBoost Performance R²</dt>
              <dd className="font-mono text-sm font-bold text-[var(--brand-cyan-text)]">
                {metrics.xgb_r2 !== undefined ? Number(metrics.xgb_r2).toFixed(3) : '—'}
              </dd>
            </div>
            <div className="stadium-inset flex items-center justify-between rounded-lg px-4 py-3">
              <dt className="text-xs text-[var(--text-secondary)]">Random Forest Performance R²</dt>
              <dd className="font-mono text-sm font-bold text-[var(--brand-primary)]">
                {metrics.rf_r2 !== undefined ? Number(metrics.rf_r2).toFixed(3) : '—'}
              </dd>
            </div>
            <div className="stadium-inset flex items-center justify-between rounded-lg px-4 py-3">
              <dt className="text-xs text-[var(--text-secondary)]">Ensemble MAE (Impact Units)</dt>
              <dd className="font-mono text-sm font-bold text-[var(--brand-gold-text)]">
                {metrics.ensemble_mae !== undefined ? Number(metrics.ensemble_mae).toFixed(2) : '—'}
              </dd>
            </div>
            <div className="stadium-inset flex items-center justify-between rounded-lg px-4 py-3">
              <dt className="text-xs text-[var(--text-secondary)]">Validation Split</dt>
              <dd className="font-mono text-xs font-semibold text-[var(--brand-success)]">
                {metrics.validation_split || 'Temporal Season Holdout'}
              </dd>
            </div>
          </dl>
        </section>

        <section className="stadium-panel p-5 sm:p-6 lg:col-span-7">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            Source Attribution &amp; Sync Log
          </h2>
          <div className="table-wrapper mt-4 max-h-72" tabIndex={0} role="region" aria-label="Sync History">
            <table className="stadium-table text-left text-xs">
              <thead>
                <tr className="uppercase tracking-wider text-[var(--text-secondary)]">
                  <th scope="col" className="px-3 py-2.5">Source</th>
                  <th scope="col" className="px-3 py-2.5">Records</th>
                  <th scope="col" className="px-3 py-2.5">Status</th>
                  <th scope="col" className="px-3 py-2.5">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {(status?.sync_logs || []).map((log, i) => (
                  <tr key={`${log.timestamp}-${i}`} className="hover:bg-[var(--row-hover-bg)]">
                    <th scope="row" className="px-3 py-2.5 font-medium text-[var(--text-primary)]">{log.source}</th>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-[var(--text-secondary)]">{formatNumber(log.records)}</td>
                    <td className="px-3 py-2.5">
                      <Badge tone={log.status === 'success' ? 'success' : 'gold'}>{log.status}</Badge>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[var(--text-muted)]">{formatTimestamp(log.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <TradesPanel onTradeApplied={refetch} />
    </div>
  );
}
