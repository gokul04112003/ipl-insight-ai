import { useEffect, useState } from 'react';
import { ArrowRightLeft, CheckCircle2, Lock, RefreshCw, ShieldCheck, UserPlus } from 'lucide-react';
import Badge from '../common/Badge';
import TeamCrest from '../common/TeamCrest';
import ErrorBanner from '../common/ErrorBanner';
import { useAuth } from '../../context/AuthContext';
import { useAsyncData } from '../../hooks/useAsyncData';
import { playerService } from '../../services/playerService';
import { tradeService } from '../../services/tradeService';
import { FRANCHISE_META } from '../../theme/auroraTheme';
import { formatTimestamp } from '../../utils/formatters';

export default function TradesPanel({ teamFilter = 'ALL', onTradeApplied }) {
  const { isAdmin, openAuthModal } = useAuth();
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [txTypeFilter, setTxTypeFilter] = useState('ALL');
  const [selectedTeam, setSelectedTeam] = useState(teamFilter);
  const [syncing, setSyncing] = useState(false);

  const [playerSearch, setPlayerSearch] = useState('');
  const [selectedPlayerId, setSelectedPlayerId] = useState('');
  const [newTeam, setNewTeam] = useState(teamFilter && teamFilter !== 'ALL' ? teamFilter : 'CSK');
  const [txType, setTxType] = useState('Trade');
  const [sourceNote, setSourceNote] = useState('Official IPL Trade Window');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [errMsg, setErrMsg] = useState(null);

  const [showAddMissing, setShowAddMissing] = useState(false);
  const [missingName, setMissingName] = useState('');
  const [missingRole, setMissingRole] = useState('All-Rounder');
  const [missingNationality, setMissingNationality] = useState('India');
  const [missingPrevTeam, setMissingPrevTeam] = useState('');
  const [missingTargetTeam, setMissingTargetTeam] = useState(teamFilter && teamFilter !== 'ALL' ? teamFilter : 'CSK');
  const [missingTxType, setMissingTxType] = useState('Trade');
  const [addingMissing, setAddingMissing] = useState(false);

  useEffect(() => {
    setSelectedTeam(teamFilter);
    if (teamFilter && teamFilter !== 'ALL') {
      setNewTeam(teamFilter);
      setMissingTargetTeam(teamFilter);
    }
  }, [teamFilter]);

  const { data: tradesData, loading, error, refetch } = useAsyncData(
    () => tradeService.listTrades({ team: selectedTeam, status: statusFilter, tx_type: txTypeFilter, limit: 120 }),
    [selectedTeam, statusFilter, txTypeFilter]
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
      const res = await tradeService.syncCurrentIpl();
      setFeedback(
        `Current IPL sync complete (${res.players_added} new players, ${res.trades_added} trades, ${res.releases_added} releases).`
      );
      await refetch();
      if (onTradeApplied) onTradeApplied();
    } catch (err) {
      setErrMsg(err.message || 'Transfer sync failed');
    } finally {
      setSyncing(false);
    }
  };

  const handleAddMissingPlayer = async (e) => {
    e.preventDefault();
    const clean = (missingName || playerSearch).trim();
    if (clean.length < 2) {
      setErrMsg('Please enter the missing player name (at least 2 characters).');
      return;
    }
    setAddingMissing(true);
    setErrMsg(null);
    setFeedback(null);
    try {
      const res = await tradeService.registerMissingPlayer({
        name: clean,
        role: missingRole,
        nationality: missingNationality,
        team_code: missingTargetTeam,
        previous_team: missingPrevTeam || null,
        transaction_type: missingTxType,
        source: sourceNote || 'Team Intelligence Registry',
      });
      setFeedback(
        `${res.created ? 'Added new player' : 'Updated player'} ${res.player.full_name} in Team Intelligence (${res.player.current_team || 'FREE_AGENT'}).`
      );
      setMissingName('');
      setPlayerSearch(res.player.full_name);
      setSelectedPlayerId(res.player.player_id);
      setShowAddMissing(false);
      await refetch();
      if (onTradeApplied) onTradeApplied();
    } catch (err) {
      setErrMsg(err.message || 'Could not register missing player');
    } finally {
      setAddingMissing(false);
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

          {isAdmin && (
            <button
              type="button"
              onClick={handleSync}
              disabled={syncing}
              className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3.5 py-2 text-xs font-semibold text-[var(--brand-cyan-text)] transition hover:bg-[var(--surface-inset)] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} aria-hidden="true" />
              {syncing ? 'Checking Transfers...' : 'Verify Season Transfers'}
            </button>
          )}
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

        {!isAdmin && (
          <div className="stadium-inset mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-hairline)] px-4 py-3 text-xs text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-2">
              <Lock className="h-4 w-4 text-[var(--brand-gold-text)]" aria-hidden="true" />
              Only administrators can add, edit, trade, release, or delete players. Viewing verified ledger in read-only mode.
            </span>
            <button
              type="button"
              onClick={openAuthModal}
              className="rounded-lg border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3 py-1.5 font-semibold text-[var(--brand-cyan-text)] hover:bg-[var(--surface-inset)]"
            >
              Sign In as Admin
            </button>
          </div>
        )}

        {isAdmin && (
          <>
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
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="min-w-[240px] flex-1">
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
                <button
                  type="button"
                  onClick={() => {
                    if (!missingName && playerSearch.trim()) setMissingName(playerSearch.trim());
                    setShowAddMissing((prev) => !prev);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-cyan)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--brand-cyan-text)] hover:bg-[var(--surface-inset)]"
                >
                  <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                  {showAddMissing ? 'Hide Missing Player Form' : '+ Player Not Available? Add to Team Intelligence'}
                </button>
              </div>
            </div>
          </div>
        </form>

        {(showAddMissing || (playerSearch.trim().length >= 2 && candidatePlayers.length === 0)) && (
          <form
            onSubmit={handleAddMissingPlayer}
            className="stadium-inset mt-3 rounded-xl border border-[var(--border-cyan)]/45 p-4"
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--brand-cyan-text)]">
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                Add Unavailable Player Directly to Team Intelligence
              </span>
              {candidatePlayers.length === 0 && playerSearch.trim().length >= 2 && (
                <span className="text-[11px] text-[var(--text-muted)]">
                  No player matched &ldquo;{playerSearch.trim()}&rdquo; — register below
                </span>
              )}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
              <div className="lg:col-span-3">
                <label htmlFor="missing-player-name" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                  Player Name
                </label>
                <input
                  id="missing-player-name"
                  type="text"
                  value={missingName}
                  onChange={(e) => setMissingName(e.target.value)}
                  placeholder={playerSearch.trim() || 'e.g. Jack Edwards'}
                  className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
                />
              </div>
              <div className="lg:col-span-2">
                <label htmlFor="missing-player-role" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                  Role
                </label>
                <select
                  id="missing-player-role"
                  value={missingRole}
                  onChange={(e) => setMissingRole(e.target.value)}
                  className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
                >
                  <option value="Batter">Batter</option>
                  <option value="Bowler">Bowler</option>
                  <option value="All-Rounder">All-Rounder</option>
                </select>
              </div>
              <div className="lg:col-span-2">
                <label htmlFor="missing-player-nat" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                  Nationality
                </label>
                <input
                  id="missing-player-nat"
                  type="text"
                  value={missingNationality}
                  onChange={(e) => setMissingNationality(e.target.value)}
                  placeholder="India / Australia"
                  className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
                />
              </div>
              <div className="lg:col-span-1">
                <label htmlFor="missing-player-prev" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                  From
                </label>
                <select
                  id="missing-player-prev"
                  value={missingPrevTeam}
                  onChange={(e) => setMissingPrevTeam(e.target.value)}
                  className="stadium-input mt-1 w-full rounded-lg px-2 py-2 text-xs"
                >
                  <option value="">—</option>
                  {Object.keys(FRANCHISE_META).map((code) => (
                    <option key={code} value={code}>{code}</option>
                  ))}
                </select>
              </div>
              <div className="lg:col-span-2">
                <label htmlFor="missing-player-dest" className="block text-[11px] font-medium text-[var(--text-secondary)]">
                  Target / Status
                </label>
                <select
                  id="missing-player-dest"
                  value={missingTargetTeam}
                  onChange={(e) => {
                    setMissingTargetTeam(e.target.value);
                    if (e.target.value === 'FREE_AGENT') setMissingTxType('Release');
                  }}
                  className="stadium-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
                >
                  {Object.keys(FRANCHISE_META).map((code) => (
                    <option key={code} value={code}>{code}</option>
                  ))}
                  <option value="FREE_AGENT">FREE_AGENT (Release)</option>
                </select>
              </div>
              <div className="lg:col-span-2 flex items-end">
                <button
                  type="submit"
                  disabled={addingMissing}
                  className="stadium-btn-primary w-full rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  {addingMissing ? 'Adding...' : 'Add Player'}
                </button>
              </div>
            </div>
          </form>
        )}
          </>
        )}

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
              aria-label="Filter trades by type"
              value={txTypeFilter}
              onChange={(e) => setTxTypeFilter(e.target.value)}
              className="stadium-input rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="ALL">All Types</option>
              <option value="Trade">Trades Only</option>
              <option value="Release">Releases Only</option>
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
                      {isAdmin && tx.transaction_status === 'confirmed' && !tx.source.startsWith('Cricsheet Season Transition') ? (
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
