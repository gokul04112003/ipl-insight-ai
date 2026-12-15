import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import PlayerSearch from '../components/players/PlayerSearch';
import PlayerCard from '../components/players/PlayerCard';
import ErrorBanner from '../components/common/ErrorBanner';
import EmptyState from '../components/common/EmptyState';
import LoadingPanel from '../components/common/LoadingPanel';
import { useAsyncData } from '../hooks/useAsyncData';
import { playerService } from '../services/playerService';
import { staggerContainerVariants, staggerItemVariants } from '../animations/motionVariants';

export default function Players() {
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [role, setRole] = useState('ALL');
  const [team, setTeam] = useState('ALL');
  const [sortBy, setSortBy] = useState('impact_score');
  const [limit, setLimit] = useState(24);

  useEffect(() => {
    const q = searchParams.get('search');
    if (q !== null) setSearch(q);
  }, [searchParams]);

  const { data, loading, error, refetch } = useAsyncData(
    () =>
      playerService.listPlayers({
        search,
        role,
        team,
        sort_by: sortBy,
        limit,
      }),
    [search, role, team, sortBy, limit]
  );

  const players = data?.players || [];
  const total = data?.total || 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--brand-cyan-text)]">
            Verified Player Database
          </p>
          <h1 className="mt-1 font-display text-2xl font-bold text-[var(--text-primary)]">
            Player Explorer
          </h1>
        </div>
        <div className="font-mono text-xs text-[var(--text-secondary)]">
          Showing {players.length} of {total} indexed IPL players
        </div>
      </div>

      <PlayerSearch
        search={search}
        onSearchChange={(val) => {
          setSearch(val);
          setLimit(24);
        }}
        role={role}
        onRoleChange={(val) => {
          setRole(val);
          setLimit(24);
        }}
        team={team}
        onTeamChange={(val) => {
          setTeam(val);
          setLimit(24);
        }}
        sortBy={sortBy}
        onSortChange={setSortBy}
      />

      <ErrorBanner message={error} onRetry={refetch} />

      {loading ? (
        <LoadingPanel label="Querying verified IPL player index..." />
      ) : players.length === 0 ? (
        <EmptyState
          title="No matching players found"
          description="Adjust your search query or clear the role/franchise filters."
          action={
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setRole('ALL');
                setTeam('ALL');
              }}
              className="stadium-btn-primary rounded-lg px-4 py-2 text-xs font-semibold"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <>
          <motion.div
            variants={staggerContainerVariants}
            initial="hidden"
            animate="visible"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
          >
            {players.map((player) => (
              <motion.div key={player.player_id} variants={staggerItemVariants}>
                <PlayerCard player={player} />
              </motion.div>
            ))}
          </motion.div>

          {players.length < total && (
            <div className="flex justify-center pt-2">
              <button
                type="button"
                onClick={() => setLimit((prev) => prev + 24)}
                className="stadium-card rounded-xl border border-[var(--border-accent)] px-5 py-2.5 text-sm font-semibold text-[var(--text-primary)] transition hover:border-[var(--brand-cyan)]"
              >
                Load More Players ({total - players.length} remaining)
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
