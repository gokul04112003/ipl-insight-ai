import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import PredictionForm from '../components/prediction/PredictionForm';
import TeamRanking from '../components/prediction/TeamRanking';
import SuitabilityChart from '../components/prediction/SuitabilityChart';
import ExplanationPanel from '../components/prediction/ExplanationPanel';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import Badge from '../components/common/Badge';
import { useAsyncData } from '../hooks/useAsyncData';
import { playerService } from '../services/playerService';
import { predictionService } from '../services/predictionService';
import { useAppContext } from '../context/AppContext';

export default function Prediction() {
  const [searchParams] = useSearchParams();
  const initialPlayer = searchParams.get('player') || '';
  const { refreshDataStatus } = useAppContext();

  const { data: playersData, loading: loadingPlayers, error: playersError, refetch: refetchPlayers } = useAsyncData(
    () => playerService.listPlayers({ limit: 2000, sort_by: 'impact_score' }),
    []
  );

  const [prediction, setPrediction] = useState(null);
  const [predicting, setPredicting] = useState(false);
  const [predictError, setPredictError] = useState(null);

  const players = playersData?.players || [];

  const runPrediction = async (payload) => {
    setPredicting(true);
    setPredictError(null);
    try {
      const result = await predictionService.predictPlayer(payload);
      setPrediction(result);
      refreshDataStatus();
    } catch (err) {
      setPredictError(err.message || 'Prediction inference failed');
    } finally {
      setPredicting(false);
    }
  };

  // Auto-run once if navigated from a player card with ?player=...
  useEffect(() => {
    if (initialPlayer && players.length > 0 && !prediction && !predicting) {
      runPrediction({
        player_id: initialPlayer,
        venue_profile: 'balanced',
        target_role: null,
        season: '2025',
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPlayer, players.length]);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-accent)]">
          Scouting &amp; Suitability Model
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
          Franchise Fit &amp; Performance Forecast
        </h1>
      </div>

      <ErrorBanner message={playersError || predictError} />

      {loadingPlayers ? (
        <LoadingPanel label="Loading player roster for inference..." />
      ) : (
        <PredictionForm
          players={players}
          initialPlayerId={initialPlayer}
          onSubmit={runPrediction}
          onPlayerAdded={refetchPlayers}
          loading={predicting}
        />
      )}

      {predicting && <LoadingPanel label="Running XGBoost + Random Forest & SHAP attribution..." />}

      {!predicting && prediction && (
        <div className="space-y-6">
          {/* Primary Forecast Banner */}
          <section className="stadium-card relative overflow-hidden p-6">
            <div
              className="absolute inset-x-0 top-0 h-[3px]"
              style={{
                background:
                  'linear-gradient(90deg, var(--brand-success), var(--brand-cyan), var(--brand-primary))',
              }}
              aria-hidden="true"
            />

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-center">
              <div className="lg:col-span-5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="success">Best Franchise Match</Badge>
                  <Badge tone="primary">{prediction.role_compatibility}</Badge>
                </div>
                <div className="mt-3 flex items-center gap-3.5">
                  <TeamCrest code={prediction.best_team} size="lg" />
                  <div>
                    <h2 className="font-display text-xl font-bold text-[var(--text-primary)] sm:text-2xl">
                      {prediction.best_team_name}
                    </h2>
                    <p className="text-sm text-[var(--text-secondary)]">
                      Target Player: <span className="font-semibold text-[var(--text-primary)]">{prediction.player_name}</span>
                    </p>
                  </div>
                </div>
              </div>

              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-7">
                <div className="stadium-inset rounded-xl border border-[var(--brand-success)]/35 p-3.5">
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Fit Score</dt>
                  <dd className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-success)]">
                    {Number(prediction.best_suitability_score).toFixed(1)}%
                  </dd>
                </div>
                <div className="stadium-inset rounded-xl p-3.5">
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Projected Impact</dt>
                  <dd className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-cyan-text)]">
                    {Number(prediction.predicted_performance_score).toFixed(1)}
                  </dd>
                </div>
                <div className="stadium-inset rounded-xl p-3.5">
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Expected Range</dt>
                  <dd className="mt-1 font-mono text-lg font-bold tabular-nums text-[var(--brand-gold-text)]">
                    {Number(prediction.expected_range?.low || 0).toFixed(0)}–
                    {Number(prediction.expected_range?.high || 0).toFixed(0)}
                  </dd>
                </div>
                <div className="stadium-inset rounded-xl p-3.5">
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Confidence</dt>
                  <dd className="mt-1 font-mono text-2xl font-bold tabular-nums text-[var(--brand-primary)]">
                    {Math.round(Number(prediction.confidence || 0) * 100)}%
                  </dd>
                </div>
              </dl>
            </div>
          </section>

          <SuitabilityChart
            rankings={prediction.team_rankings}
            bestTeam={prediction.team_rankings?.[0]}
          />

          <TeamRanking rankings={prediction.team_rankings} />

          <ExplanationPanel prediction={prediction} />
        </div>
      )}
    </div>
  );
}
