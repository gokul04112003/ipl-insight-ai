import { ArrowUpRight, Crosshair, Pencil, Trash2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import Badge from '../common/Badge';
import StatChip from '../common/StatChip';
import TeamCrest from '../common/TeamCrest';
import { formatEconomy, formatNumber, formatStrikeRate, getInitials } from '../../utils/formatters';

const ROLE_TONE = {
  Batter: 'cyan',
  Bowler: 'accent',
  'All-Rounder': 'primary',
  Wicketkeeper: 'gold',
};

export default function PlayerCard({ player, isAdmin = false, onEdit, onDelete }) {
  const isBowlerHeavy = player.role === 'Bowler';
  const displayName = player.full_name || player.name;

  return (
    <article className="stadium-card stadium-card-interactive flex flex-col justify-between p-5">
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="stadium-inset flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[var(--border-accent)] font-display text-sm font-bold text-[var(--brand-primary)]">
              {getInitials(displayName)}
            </div>
            <div className="min-w-0">
              <Link
                to={`/players/${encodeURIComponent(player.player_id)}`}
                className="block truncate font-display text-base font-bold text-[var(--text-primary)] hover:text-[var(--brand-primary)] no-underline"
              >
                {displayName}
              </Link>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                <Badge tone={ROLE_TONE[player.role] || 'neutral'}>{player.role}</Badge>
                {player.is_overseas && <Badge tone="accent">OS</Badge>}
                <span className="font-mono text-xs text-[var(--text-muted)]">
                  {formatNumber(player.matches)}m
                </span>
              </div>
            </div>
          </div>

          {player.current_team && <TeamCrest code={player.current_team} size="sm" />}
        </div>

        <div className="mt-4 grid grid-cols-3 gap-2">
          {isBowlerHeavy ? (
            <>
              <StatChip label="Wickets" value={formatNumber(player.wickets)} highlight="cyan" />
              <StatChip label="Econ" value={formatEconomy(player.economy)} highlight="gold" />
              <StatChip label="Impact" value={Number(player.impact_score || 0).toFixed(1)} highlight="success" />
            </>
          ) : (
            <>
              <StatChip label="Runs" value={formatNumber(player.runs)} highlight="cyan" />
              <StatChip label="Strike Rate" value={formatStrikeRate(player.strike_rate)} highlight="gold" />
              <StatChip label="Impact" value={Number(player.impact_score || 0).toFixed(1)} highlight="success" />
            </>
          )}
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-3.5">
        <Link
          to={`/players/${encodeURIComponent(player.player_id)}`}
          className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)] no-underline"
        >
          Full Scouting Profile
          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>

        <div className="flex items-center gap-1.5">
          {isAdmin && onEdit && (
            <button
              type="button"
              onClick={() => onEdit(player)}
              aria-label={`Edit ${displayName}`}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-2 py-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:border-[var(--border-cyan)] hover:text-[var(--brand-cyan-text)]"
            >
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              Edit
            </button>
          )}
          {isAdmin && onDelete && (
            <button
              type="button"
              onClick={() => onDelete(player)}
              aria-label={`Delete ${displayName}`}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--brand-danger)]/40 bg-[var(--surface-solid)] px-2 py-1.5 text-xs font-semibold text-[var(--brand-danger)] hover:bg-[var(--brand-danger)]/10"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Delete
            </button>
          )}
          <Link
            to={`/prediction?player=${encodeURIComponent(player.player_id)}`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-accent)] bg-[var(--surface-inset)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text-primary)] transition hover:border-[var(--brand-primary)] no-underline"
          >
            <Crosshair className="h-3.5 w-3.5 text-[var(--brand-cyan-text)]" aria-hidden="true" />
            Fit Check
          </Link>
        </div>
      </div>
    </article>
  );
}
