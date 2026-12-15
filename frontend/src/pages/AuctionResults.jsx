import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, RefreshCw, Trophy } from 'lucide-react';
import Badge from '../components/common/Badge';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import TeamCrest from '../components/common/TeamCrest';
import { useAsyncData } from '../hooks/useAsyncData';
import { auctionService } from '../services/auctionService';
import { formatCurrencyCr } from '../utils/formatters';

export default function AuctionResults() {
  const { roomId } = useParams();
  const navigate = useNavigate();
  const [startingUnsold, setStartingUnsold] = useState(false);
  const [roundError, setRoundError] = useState(null);
  const { data, loading, error, refetch } = useAsyncData(
    () => auctionService.getResults(roomId),
    [roomId]
  );

  const handleUnsoldRound = async () => {
    setStartingUnsold(true);
    setRoundError(null);
    try {
      await auctionService.startUnsoldRound(roomId);
      navigate(`/auction/room/${encodeURIComponent(roomId)}/live`);
    } catch (err) {
      setRoundError(err.message || 'Only the room host can start an unsold player round.');
    } finally {
      setStartingUnsold(false);
    }
  };

  if (loading) return <LoadingPanel label="Compiling final auction ledger..." />;
  if (error) return <ErrorBanner message={error} onRetry={refetch} />;
  if (!data) return null;

  const sold = (data.results || []).filter((r) => r.status === 'SOLD');
  const unsold = (data.results || []).filter((r) => r.status === 'UNSOLD');
  const topBuys = [...sold].sort((a, b) => b.winning_bid_cr - a.winning_bid_cr).slice(0, 5);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to="/auction"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-primary)] no-underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Auction Hub
          </Link>
          <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
            {data.title} — Auction Results
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="success">{sold.length} SOLD</Badge>
          <Badge tone="gold">{unsold.length} UNSOLD</Badge>
          {unsold.length > 0 && (
            <button
              type="button"
              disabled={startingUnsold}
              onClick={handleUnsoldRound}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--brand-gold)] px-3.5 py-2 text-xs font-bold text-[#2A1B02] transition hover:opacity-90 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${startingUnsold ? 'animate-spin' : ''}`} aria-hidden="true" />
              {startingUnsold ? 'Launching...' : `Unsold Player Round (${unsold.length})`}
            </button>
          )}
        </div>
      </div>

      <ErrorBanner message={roundError} />

      {topBuys.length > 0 && (
        <section className="stadium-card p-5 sm:p-6">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-[var(--text-primary)]">
            <Trophy className="h-4 w-4 text-[var(--brand-gold-text)]" aria-hidden="true" />
            Top Acquisitions
          </h2>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {topBuys.map((item) => (
              <div key={item.player_id} className="stadium-inset rounded-xl border-[var(--brand-gold)]/40 p-3.5">
                <div className="flex items-center justify-between">
                  <TeamCrest code={item.winning_team} size="sm" />
                  <span className="font-mono text-sm font-bold text-[var(--brand-gold-text)]">
                    {formatCurrencyCr(item.winning_bid_cr)}
                  </span>
                </div>
                <div className="mt-2 truncate font-display text-sm font-bold text-[var(--text-primary)]">
                  {item.player_name}
                </div>
                <div className="text-[11px] text-[var(--text-muted)]">{item.role}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(data.teams || []).map((t) => (
          <div key={t.team_code} className="stadium-panel p-5">
            <div className="flex items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-3">
              <div className="flex items-center gap-3">
                <TeamCrest code={t.team_code} size="md" />
                <div>
                  <h3 className="font-display text-base font-bold text-[var(--text-primary)]">{t.team_name}</h3>
                  <p className="text-xs text-[var(--text-muted)]">
                    {t.squad_count} signed · {t.overseas_count} overseas · {t.controller}
                  </p>
                </div>
              </div>
              <div className="text-right">
                <div className="text-[10px] uppercase text-[var(--text-muted)]">Purse Left</div>
                <div className="font-mono text-sm font-bold text-[var(--brand-success)]">
                  {formatCurrencyCr(t.remaining_purse_cr)}
                </div>
              </div>
            </div>

            <ul className="mt-3 space-y-1.5 text-xs">
              {(t.squad || []).length === 0 ? (
                <li className="text-[var(--text-muted)]">No players acquired yet.</li>
              ) : (
                t.squad.map((m) => (
                  <li key={m.player_id} className="stadium-inset flex items-center justify-between rounded-lg px-3 py-1.5">
                    <span className="font-medium text-[var(--text-primary)]">
                      {m.name} <span className="text-[var(--text-muted)]">({m.role}{m.is_overseas ? ' · OS' : ''})</span>
                    </span>
                    <span className="font-mono font-semibold text-[var(--brand-gold-text)]">{formatCurrencyCr(m.price_cr)}</span>
                  </li>
                ))
              )}
            </ul>
          </div>
        ))}
      </section>
    </div>
  );
}
