import { useEffect, useMemo, useState } from 'react';
import {
  Check,
  CheckCheck,
  Flame,
  Lock,
  Orbit,
  Shield,
  Sparkles,
  Trash2,
  Users,
  Zap,
} from 'lucide-react';
import Badge from '../common/Badge';
import { useAsyncData } from '../../hooks/useAsyncData';
import { auctionService } from '../../services/auctionService';

const CATEGORY_ICONS = {
  Batsman: Flame,
  Wicketkeeper: Shield,
  'Fast Bowler': Zap,
  'Spin Bowler': Orbit,
  'All-Rounder': Sparkles,
};

export default function CategorySelectionPanel({ state, isHost, onStateUpdated }) {
  const { data: catalog, loading } = useAsyncData(() => auctionService.getCategories(), []);
  const categories = catalog?.categories || [];

  const [selectedCats, setSelectedCats] = useState(state?.selected_categories || []);
  const [selectedSubs, setSelectedSubs] = useState(state?.selected_subcategories || []);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);

  useEffect(() => {
    setSelectedCats(state?.selected_categories || []);
    setSelectedSubs(state?.selected_subcategories || []);
  }, [state?.selected_categories, state?.selected_subcategories, state?.category_selection_updated_at]);

  const locked = Boolean(state?.category_selection_locked || state?.status === 'live');
  const canEdit = isHost && !locked;

  const estimatedPlayers = useMemo(() => {
    if (!categories.length) return 0;
    if (selectedCats.length === 0 && selectedSubs.length === 0) {
      return 0;
    }
    const subsByParent = new Map();
    categories.forEach((cat) => {
      const picked = (cat.subcategories || []).filter((s) => selectedSubs.includes(s.id));
      if (picked.length > 0) subsByParent.set(cat.id, picked);
    });
    const effectiveCats = new Set([...selectedCats, ...subsByParent.keys()]);
    let total = 0;
    categories.forEach((c) => {
      if (!effectiveCats.has(c.id)) return;
      const pickedSubs = subsByParent.get(c.id);
      if (pickedSubs && pickedSubs.length > 0) {
        total += pickedSubs.reduce((acc, s) => acc + (s.player_count || 0), 0);
      } else {
        total += c.player_count || 0;
      }
    });
    return Math.min(catalog?.total_players || total, total);
  }, [categories, catalog?.total_players, selectedCats, selectedSubs]);

  const toggleCategory = (catId) => {
    if (!canEdit) return;
    setFeedback(null);
    setErrorMsg(null);
    setSelectedCats((prev) => {
      const exists = prev.includes(catId);
      if (exists) {
        const catObj = categories.find((c) => c.id === catId);
        const subIds = new Set((catObj?.subcategories || []).map((s) => s.id));
        setSelectedSubs((subs) => subs.filter((s) => !subIds.has(s)));
        return prev.filter((c) => c !== catId);
      }
      return [...prev, catId];
    });
  };

  const toggleSubcategory = (subId) => {
    if (!canEdit) return;
    setFeedback(null);
    setErrorMsg(null);
    setSelectedSubs((prev) =>
      prev.includes(subId) ? prev.filter((s) => s !== subId) : [...prev, subId]
    );
  };

  const handleSelectAll = () => {
    if (!canEdit) return;
    setFeedback(null);
    setErrorMsg(null);
    setSelectedCats(categories.map((c) => c.id));
    setSelectedSubs(categories.flatMap((c) => (c.subcategories || []).map((s) => s.id)));
  };

  const handleClearAll = async () => {
    if (!canEdit) return;
    setFeedback(null);
    setErrorMsg(null);
    setSelectedCats([]);
    setSelectedSubs([]);
    setSaving(true);
    try {
      const next = await auctionService.updateRoomCategories(state.room_id, {
        selected_categories: [],
        selected_subcategories: [],
      });
      if (onStateUpdated) onStateUpdated(next);
      setErrorMsg('No categories selected. Choose at least one category and confirm to start the auction.');
    } catch (err) {
      setErrorMsg(err.message || 'Could not clear player categories.');
    } finally {
      setSaving(false);
    }
  };

  const handleConfirm = async () => {
    if (!canEdit) return;
    if (selectedCats.length === 0 && selectedSubs.length === 0) {
      setErrorMsg('Select at least one player category before confirming.');
      return;
    }
    setSaving(true);
    setFeedback(null);
    setErrorMsg(null);
    try {
      const next = await auctionService.updateRoomCategories(state.room_id, {
        selected_categories: selectedCats,
        selected_subcategories: selectedSubs,
      });
      if (onStateUpdated) onStateUpdated(next);
      setFeedback(
        `Player pool updated: ${next.total_players} eligible players synchronized across all participants.`
      );
    } catch (err) {
      setErrorMsg(err.message || 'Could not update player categories.');
    } finally {
      setSaving(false);
    }
  };

  const poolPreview = (state?.category_player_pool || []).slice(0, 8);

  return (
    <section
      aria-labelledby="category-selection-heading"
      className="stadium-panel space-y-5 p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="category-selection-heading"
              className="font-display text-lg font-bold text-[var(--text-primary)]"
            >
              Player Category Selection
            </h2>
            {locked ? (
              <Badge tone="gold">
                <Lock className="h-3 w-3" aria-hidden="true" />
                Locked (Auction Started)
              </Badge>
            ) : isHost ? (
              <Badge tone="cyan">Host Configurable</Badge>
            ) : (
              <Badge tone="neutral">Host Managed · Synced Live</Badge>
            )}
          </div>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            {canEdit
              ? 'Choose categories & specialist subcategories to curate the live auction pool for all 10 franchises.'
              : 'Viewing the synchronized auction categories and curated player pool configured by the room host.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="stadium-inset rounded-xl px-3 py-1.5 font-mono font-semibold text-[var(--text-primary)]">
            {selectedCats.length} Categories · {selectedSubs.length} Subtypes
          </span>
          <span className="stadium-inset inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-mono font-bold text-[var(--brand-cyan-text)]">
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            ~{estimatedPlayers} Eligible · Pool: {state?.total_players || 0}
          </span>
        </div>
      </div>

      {loading ? (
        <div className="text-xs text-[var(--text-muted)]">Loading verified category catalog...</div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          {categories.map((cat) => {
            const Icon = CATEGORY_ICONS[cat.id] || Sparkles;
            const active = selectedCats.includes(cat.id);
            return (
              <div
                key={cat.id}
                className={`flex flex-col justify-between rounded-2xl border p-4 transition ${
                  active
                    ? 'border-[var(--brand-primary)] bg-gradient-to-br from-[var(--brand-primary)]/14 via-[var(--surface-solid)] to-[var(--brand-accent)]/12 shadow-sm'
                    : 'border-[var(--border-hairline)] bg-[var(--surface-inset)] hover:border-[var(--border-accent)]'
                }`}
              >
                <div>
                  <button
                    type="button"
                    disabled={!canEdit}
                    onClick={() => toggleCategory(cat.id)}
                    className={`flex w-full items-start justify-between gap-2 text-left ${
                      !canEdit ? 'cursor-default' : 'cursor-pointer'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition ${
                          active
                            ? 'bg-gradient-to-br from-[var(--brand-primary)] to-[var(--brand-accent)] text-white'
                            : 'bg-[var(--surface-solid)] text-[var(--brand-cyan-text)]'
                        }`}
                      >
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </span>
                      <div>
                        <div className="font-display text-sm font-bold text-[var(--text-primary)]">
                          {cat.label}
                        </div>
                        <div className="font-mono text-[11px] font-semibold text-[var(--brand-gold-text)]">
                          {cat.player_count} players
                        </div>
                      </div>
                    </div>
                    {active && (
                      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--brand-success)] text-white">
                        <Check className="h-3 w-3" aria-hidden="true" />
                      </span>
                    )}
                  </button>

                  <p className="mt-2.5 text-[11px] leading-relaxed text-[var(--text-muted)]">
                    {cat.description}
                  </p>
                </div>

                <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[var(--border-hairline)] pt-3">
                  {(cat.subcategories || []).map((sub) => {
                    const subSelected = selectedSubs.includes(sub.id);
                    return (
                      <button
                        key={sub.id}
                        type="button"
                        disabled={!canEdit}
                        onClick={() => toggleSubcategory(sub.id)}
                        className={`rounded-lg border px-2 py-1 text-[10px] font-semibold transition ${
                          subSelected
                            ? 'border-[var(--brand-cyan)] bg-[var(--brand-cyan)]/16 text-[var(--brand-cyan-text)]'
                            : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
                        } ${!canEdit ? 'cursor-default opacity-85' : ''}`}
                      >
                        {sub.label} ({sub.player_count})
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {canEdit && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-hairline)] pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleSelectAll}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--border-accent)]"
            >
              <CheckCheck className="h-3.5 w-3.5 text-[var(--brand-success)]" aria-hidden="true" />
              Select All
            </button>
            <button
              type="button"
              onClick={handleClearAll}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-danger)]"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Clear All
            </button>
          </div>

          <button
            type="button"
            disabled={saving || (selectedCats.length === 0 && selectedSubs.length === 0)}
            onClick={handleConfirm}
            className="stadium-btn-primary inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-xs font-bold shadow-sm disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Check className="h-4 w-4" aria-hidden="true" />
            {saving ? 'Updating Auction Pool...' : 'Confirm Selection'}
          </button>
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className="rounded-xl border border-[var(--brand-success)]/45 bg-[var(--brand-success)]/12 px-3.5 py-2.5 text-xs font-medium text-[var(--brand-success)]"
        >
          {feedback}
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-[var(--brand-danger)]/45 bg-[var(--brand-danger)]/12 px-3.5 py-2.5 text-xs font-medium text-[var(--brand-danger)]">
          {errorMsg}
        </div>
      )}

      {poolPreview.length > 0 && (
        <div className="border-t border-[var(--border-hairline)] pt-4">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Curated Pool Preview ({state?.total_players || 0} players ready)
            </span>
            {state?.category_selection_updated_at && (
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                Updated {new Date(state.category_selection_updated_at).toLocaleTimeString()}
              </span>
            )}
          </div>
          <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {poolPreview.map((p) => (
              <div
                key={p.player_id}
                className="stadium-inset flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold text-[var(--text-primary)]">{p.name}</div>
                  <div className="truncate text-[10px] text-[var(--text-muted)]">
                    {p.primary_category} · {p.subcategory}
                  </div>
                </div>
                <span className="shrink-0 font-mono text-[11px] font-bold text-[var(--brand-gold-text)]">
                  ₹{p.base_price_cr} Cr
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
