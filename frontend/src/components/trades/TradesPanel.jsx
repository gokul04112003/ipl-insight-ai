import { useState } from 'react';
import { ArrowRightLeft, CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react';
import Badge from '../common/Badge';
import TeamCrest from '../common/TeamCrest';
import ErrorBanner from '../common/ErrorBanner';
import { useAsyncData } from '../../hooks/useAsyncData';
import { playerService } from '../../services/playerService';
import { tradeService } from '../../services/tradeService';
import { FRANCHISE_META } from '../../theme/auroraTheme';
import { formatTimestamp } from '../../utils/formatters';

export default function TradesPanel({ teamFilter = 'ALL', onTradeApplied }) {
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [selectedTeam, setSelectedTeam] = useState(teamFilter);
  const [syncing, setSyncing] = useState(false);

  const [playerSearch, setPlayerSearch] = useState('');
  const [selectedPlayerId, setSelectedPlayerId] = useState('');
  const [newTeam, setNewTeam] = useState('CSK');
  const [txType, setTxType] = useState('Trade');
  const [sourceNote, setSourceNote] = useState('Official IPL Trade Window');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [errMsg, setErrMsg] = useState(null);

  const { data: tradesData, loading, error, refetch } = useAsyncData(
    () => tradeService.listTrades({ team: selectedTeam, status: statusFilter, limit: 40 }),
    [selectedTeam, statusFilter]
  );

  const { data: playersData } = useAsyncData(
    () => playerService.listPlayers({ search: playerSearch, limit: 40, sort_by: 'impact_score' }),
    [playerSearch]
  );

  const handleSync = async () => {
    setSyncing(true);
    setErrMsg(null);
    setFeedback(null);
    try {
      const res = await tradeService.syncTrades();
      setFeedback(`Verified transfer sync completed (${res.detected_transfers} new transfers recorded).`);
      await refetch();
      if (onTradeApplied) onTradeApplied();
    } catch (err) {
      setErrMsg(err.message || 'Transfer sync failed');
    } finally {
      setSyncing(false);
    }
  };

  const handleApplyTrade = async (e) => {
    e.preventDefault();
    const pid = selectedPlayerId || playersData?.players?.[0]?.player_id;
    if (!pid) return;
    setSubmitting(true);
    setErrMsg(null);
    setFeedback(null);
    try {
      const tx = await tradeService.createTrade({
        player_id: pid,
        new_team: newTeam,
        transaction_type: txType,
        transaction_status: 'confirmed',
        source: sourceNote || 'Admin Correction',
        notes: `Updated atomically via Squad Trade Desk (${txType} to ${newTeam}).`,
      });
      setFeedback(`Confirmed ${tx.transaction_type}: ${tx.player_name} moved from ${tx.previous_team} to ${tx.new_team}.`);
      await refetch();
      if (onTradeApplied) onTradeApplied();
    } catch (err) {
      setErrMsg(err.message || 'Trade update failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevert = async (txId) => {
    setErrMsg(null);
    setFeedback(null);
    try {
      await tradeService.correctTrade(txId, {
        transaction_status: 'reverted',
        source: 'Admin Correction (Reverted)',
      });
      setFeedback(`Transaction #${txId} reverted cleanly.`);
      await refetch();
      if (onTradeApplied) onTradeApplied();
    } catch (err) {
      setErrMsg(err.message || 'Could not revert transaction');
    }
  };

  const transactions = tradesData?.transactions || [];
  const candidatePlayers = playersData?.players || [];

  return (
    <section aria-labelledby="trades-desk-heading" className="space-y-5">
      <div className="stadium-panel p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 id="trades-desk-heading" className="flex items-center gap-2 font-display text-lg font-bold text-[var(--text-primary)]">
              <ArrowRightLeft className="h-4 w-4 text-[var(--brand-cyan-text)]" aria-hidden="true" />
              Live Player Trade &amp; Squad Transfer Desk
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Last synchronization: {formatTimestamp(tradesData?.last_sync_at)} · Atomic DB updates preserve historical stats
            </p>
          </div>

          <button
            type="button"
            onClick={handleSync}
            disabled={syncing}
            className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3.5 py-2 text-xs font-semibold text-[var(--brand-cyan-text)] transition hover:bg-[var(--surface-inset)] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} aria-hidden="true" />
            {syncing ? 'Checking Transfers...' : 'Verify Season Transfers'}
          </button>
        </div>

        <div className="mt-4">
          <ErrorBanner message={error || errMsg} onRetry={refetch} />
        </div>

        {feedback && (
          <div
            role="status"
            className="mt-4 flex items-center gap-2 rounded-xl border border-[var(--brand-success)]/45 bg-[var(--brand-success)]/12 px-4 py-2.5 text-xs font-medium text-[var(--brand-success)]"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{feedback}</span>
          </div>
        )}

        <form onSubmit={handleApplyTrade} className="stadium-inset mt-5 rounded-xl p-4">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--brand-primary)]">
            <ShieldCheck className="h-4 w-4 text-[var(--brand-success)]" aria-hidden="true" />
            Record Verified Trade / Admin Squad Correction
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <label htmlFor="trade-player-search" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Search Player
              </label>
              <input
                id="trade-player-search"
                type="search"
                value={playerSearch}
                onChange={(e) => {
                  setPlayerSearch(e.target.value);
                  setSelectedPlayerId('');
                }}
                placeholder="e.g. Khaleel Ahmed..."
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              />
            </div>

            <div className="lg:col-span-3">
              <label htmlFor="trade-player-select" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Player
              </label>
              <select
                id="trade-player-select"
                value={selectedPlayerId || candidatePlayers[0]?.player_id || ''}
                onChange={(e) => setSelectedPlayerId(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                {candidatePlayers.map((p) => (
                  <option key={p.player_id} value={p.player_id}>
                    {p.full_name || p.name} ({p.current_team || 'FA'})
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-2">
              <label htmlFor="trade-dest-team" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                New Franchise
              </label>
              <select
                id="trade-dest-team"
                value={newTeam}
                onChange={(e) => setNewTeam(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                {Object.keys(FRANCHISE_META).map((code) => (
                  <option key={code} value={code}>{code}</option>
                ))}
                <option value="FREE_AGENT">FREE_AGENT (Release)</option>
              </select>
            </div>

            <div className="lg:col-span-2">
              <label htmlFor="trade-type" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Transaction Type
              </label>
              <select
                id="trade-type"
                value={txType}
                onChange={(e) => setTxType(e.target.value)}
                className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
              >
                <option value="Trade">Trade</option>
                <option value="Transfer">Transfer</option>
                <option value="Admin Correction">Admin Correction</option>
                <option value="Release">Release</option>
              </select>
            </div>

            <div className="flex items-end lg:col-span-2">
              <button
                type="submit"
                disabled={submitting || candidatePlayers.length === 0}
                className="stadium-btn-primary w-full rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50"
              >
                {submitting ? 'Applying...' : 'Confirm Transfer'}
              </button>
            </div>

            <div className="sm:col-span-2 lg:col-span-12">
              <label htmlFor="trade-source-input" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                Verification Source Attribution
              </label>
              <input
                id="trade-source-input"
                type="text"
                value={sourceNote}
                onChange={(e) => setSourceNote(e.target.value)}
                required
                className="stadium-input mt-1 w-full rounded-lg px-3 py-1.5 text-xs"
              />
            </div>
          </div>
        </form>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-display text-sm font-bold text-[var(--text-primary)]">
            Centralized Player Transaction Ledger ({transactions.length})
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter trades by franchise"
              value={selectedTeam}
              onChange={(e) => setSelectedTeam(e.target.value)}
              className="stadium-input rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="ALL">All Teams</option>
              {Object.keys(FRANCHISE_META).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <select
              aria-label="Filter trades by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="stadium-input rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="ALL">All Statuses</option>
              <option value="confirmed">Confirmed</option>
              <option value="reverted">Reverted</option>
            </select>
          </div>
        </div>

        <div className="table-wrapper mt-3 max-h-80" tabIndex={0} role="region" aria-label="Player Transaction History">
          <table className="stadium-table text-left text-xs">
            <thead>
              <tr className="uppercase tracking-wider text-[var(--text-secondary)]">
                <th scope="col" className="px-3 py-2.5">Player</th>
                <th scope="col" className="px-3 py-2.5">Movement</th>
                <th scope="col" className="px-3 py-2.5">Type</th>
                <th scope="col" className="px-3 py-2.5">Date</th>
                <th scope="col" className="px-3 py-2.5">Status</th>
                <th scope="col" className="px-3 py-2.5">Source</th>
                <th scope="col" className="px-3 py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-[var(--text-muted)]">
                    Loading transaction history...
                  </td>
                </tr>
              ) : transactions.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-[var(--text-muted)]">
                    No player transactions matched the selected filters.
                  </td>
                </tr>
              ) : (
                transactions.map((tx) => (
                  <tr key={tx.id}>
                    <th scope="row" className="px-3 py-2.5 font-semibold text-[var(--text-primary)]">
                      {tx.player_name}
                    </th>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <TeamCrest code={tx.previous_team || 'IPL'} size="sm" />
                        <span className="text-[var(--text-muted)]">→</span>
                        <TeamCrest code={tx.new_team} size="sm" />
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-[var(--text-secondary)]">{tx.transaction_type}</td>
                    <td className="px-3 py-2.5 font-mono text-[var(--text-muted)]">{tx.transaction_date}</td>
                    <td className="px-3 py-2.5">
                      <Badge tone={tx.transaction_status === 'confirmed' ? 'success' : 'gold'}>
                        {tx.transaction_status}
                      </Badge>
                    </td>
                    <td className="max-w-[220px] truncate px-3 py-2.5 text-[var(--text-muted)]">{tx.source}</td>
                    <td className="px-3 py-2.5">
                      {tx.transaction_status === 'confirmed' && !tx.source.startsWith('Cricsheet Season Transition') ? (
                        <button
                          type="button"
                          onClick={() => handleRevert(tx.id)}
                          className="rounded border border-[var(--brand-danger)]/45 px-2 py-1 text-[11px] font-semibold text-[var(--brand-danger)] hover:bg-[var(--brand-danger)]/10"
                        >
                          Revert
                        </button>
                      ) : (
                        <span className="text-[var(--text-muted)]">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
