import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Award,
  Check,
  CheckCheck,
  Flame,
  Layers,
  Orbit,
  RefreshCw,
  Shield,
  Sparkles,
  Trash2,
  Users,
  X,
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

export default function CategorySelectionModal({ isOpen, onClose, state, onPoolConfirmed }) {
  const { data: catalog, loading } = useAsyncData(() => auctionService.getCategories(), []);
  const categories = catalog?.categories || [];

  const [modeTab, setModeTab] = useState(
    (state?.auction_sets || []).length > 0 ? 'sets' : 'sets'
  );
  const [selectedCats, setSelectedCats] = useState(state?.selected_categories || []);
  const [selectedSubs, setSelectedSubs] = useState(state?.selected_subcategories || []);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  // Mega Auction Sets state
  const [topK, setTopK] = useState(10);
  const [generatedSets, setGeneratedSets] = useState(state?.auction_sets || []);
  const [selectedSetIds, setSelectedSetIds] = useState([]);
  const [previewSetCode, setPreviewSetCode] = useState('SET_01');
  const [generatingSets, setGeneratingSets] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setSelectedCats(state?.selected_categories || []);
      setSelectedSubs(state?.selected_subcategories || []);
      const existingSets = state?.auction_sets || [];
      setGeneratedSets(existingSets);
      const confirmedIds = existingSets
        .filter((s) => s.status === 'confirmed' || s.total_players > 0)
        .map((s) => s.set_id);
      setSelectedSetIds(confirmedIds);
      if (existingSets.length > 0) {
        setPreviewSetCode(existingSets[0].set_code);
      }
      setErrorMsg(null);
    }
  }, [isOpen, state?.selected_categories, state?.selected_subcategories, state?.auction_sets]);

  useEffect(() => {
    if (!isOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !saving && !generatingSets) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, saving, generatingSets, onClose]);

  const selectedPlayerCount = useMemo(() => {
    if (!categories.length) return 0;
    if (selectedCats.length === 0 && selectedSubs.length === 0) return 0;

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

  const selectedSetsTotalPlayers = useMemo(
    () =>
      generatedSets
        .filter((s) => selectedSetIds.includes(s.set_id))
        .reduce((acc, s) => acc + Number(s.total_players || 0), 0),
    [generatedSets, selectedSetIds]
  );

  const focusedSet = useMemo(
    () => generatedSets.find((s) => s.set_code === previewSetCode) || generatedSets[0] || null,
    [generatedSets, previewSetCode]
  );

  const toggleCategory = (catId) => {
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

  const toggleSubcategory = (subId, parentCatId) => {
    setErrorMsg(null);
    setSelectedSubs((prev) => {
      const exists = prev.includes(subId);
      if (!exists && parentCatId && !selectedCats.includes(parentCatId)) {
        setSelectedCats((cats) => (cats.includes(parentCatId) ? cats : [...cats, parentCatId]));
      }
      return exists ? prev.filter((s) => s !== subId) : [...prev, subId];
    });
  };

  const handleSelectAll = () => {
    setErrorMsg(null);
    setSelectedCats(categories.map((c) => c.id));
    setSelectedSubs(categories.flatMap((c) => (c.subcategories || []).map((s) => s.id)));
  };

  const handleClearAll = () => {
    setErrorMsg(null);
    setSelectedCats([]);
    setSelectedSubs([]);
  };

  const handleConfirmCategories = async () => {
    if (!state?.room_id) return;
    setSaving(true);
    setErrorMsg(null);
    try {
      const next = await auctionService.updateRoomCategories(state.room_id, {
        selected_categories: selectedCats,
        selected_subcategories: selectedSubs,
      });
      if (onPoolConfirmed) onPoolConfirmed(next);
      onClose();
    } catch (err) {
      setErrorMsg(err.message || 'Could not update player pool.');
    } finally {
      setSaving(false);
    }
  };

  const handleGenerateMegaSets = async () => {
    if (!state?.room_id) return;
    setGeneratingSets(true);
    setErrorMsg(null);
    try {
      const res = await auctionService.generateAuctionSets({
        room_id: state.room_id,
        top_k: Number(topK),
        accelerated_limit: Math.max(15, Number(topK) * 2),
      });
      const sets = res.sets || [];
      setGeneratedSets(sets);
      setSelectedSetIds(sets.filter((s) => s.total_players > 0).map((s) => s.set_id));
      if (sets.length > 0) setPreviewSetCode(sets[0].set_code);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to generate AI Mega Auction sets.');
    } finally {
      setGeneratingSets(false);
    }
  };

  const toggleSetPick = (setId) => {
    setSelectedSetIds((prev) =>
      prev.includes(setId) ? prev.filter((id) => id !== setId) : [...prev, setId]
    );
  };

  const handleConfirmMegaSets = async () => {
    if (!generatedSets.length || !selectedSetIds.length) {
      setErrorMsg('Generate sets and select at least one Mega Auction set first.');
      return;
    }
    setSaving(true);
    setErrorMsg(null);
    try {
      const anchorId = selectedSetIds[0];
      const res = await auctionService.confirmAuctionSet(
        anchorId,
        {
          confirm_all_room_sets: false,
          selected_set_ids: selectedSetIds,
        },
        state.room_id
      );
      if (res?.state && onPoolConfirmed) {
        onPoolConfirmed(res.state);
      }
      onClose();
    } catch (err) {
      setErrorMsg(err.message || 'Could not confirm Mega Auction sets.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-labelledby="configure-pool-modal-title"
          onClick={(e) => {
            if (e.target === e.currentTarget && !saving && !generatingSets) onClose();
          }}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 12 }}
            transition={{ duration: 0.2 }}
            className="stadium-card flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden border-[var(--border-accent)] shadow-2xl"
          >
            {/* Header */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-6 py-4">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[var(--brand-primary)] to-[var(--brand-accent)] text-white">
                  <Award className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2
                      id="configure-pool-modal-title"
                      className="font-display text-lg font-bold text-[var(--text-primary)]"
                    >
                      Configure Mega Auction Sets &amp; Player Pool
                    </h2>
                    <Badge tone="cyan">Host Control</Badge>
                  </div>
                  <p className="text-xs text-[var(--text-muted)]">
                    Generate AI-ranked mixed Indian &amp; Overseas sets (SET 01–10) or filter custom role categories.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <div className="stadium-inset flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs">
                  <Users className="h-3.5 w-3.5 text-[var(--brand-cyan-text)]" aria-hidden="true" />
                  <span className="font-mono font-bold text-[var(--brand-cyan-text)]">
                    {modeTab === 'sets' ? selectedSetsTotalPlayers : selectedPlayerCount} Selected
                  </span>
                  <span className="text-[var(--text-muted)]">/ {catalog?.total_players || 0} Eligible</span>
                </div>
                <button
                  type="button"
                  disabled={saving || generatingSets}
                  onClick={onClose}
                  aria-label="Close configure player pool modal"
                  className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>

            {/* Mode Switcher Tabs */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] bg-[var(--surface-inset)]/60 px-6 py-2.5">
              <div className="flex rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setModeTab('sets')}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-bold transition ${
                    modeTab === 'sets'
                      ? 'bg-gradient-to-r from-[var(--brand-primary)] to-[var(--brand-accent)] text-white'
                      : 'text-[var(--text-secondary)]'
                  }`}
                >
                  <Award className="h-3.5 w-3.5" aria-hidden="true" />
                  AI Mega Auction Sets (SET 01–10)
                </button>
                <button
                  type="button"
                  onClick={() => setModeTab('categories')}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-bold transition ${
                    modeTab === 'categories'
                      ? 'bg-gradient-to-r from-[var(--brand-primary)] to-[var(--brand-accent)] text-white'
                      : 'text-[var(--text-secondary)]'
                  }`}
                >
                  <Layers className="h-3.5 w-3.5" aria-hidden="true" />
                  Custom Role Categories
                </button>
              </div>

              {modeTab === 'sets' && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label className="font-semibold text-[var(--text-secondary)]">
                    Top Players / Group:
                    <select
                      value={topK}
                      onChange={(e) => setTopK(Number(e.target.value))}
                      className="stadium-input ml-2 rounded-lg px-2 py-1 font-mono text-xs font-bold"
                    >
                      <option value={5}>Top 5</option>
                      <option value={10}>Top 10</option>
                      <option value={15}>Top 15</option>
                    </select>
                  </label>
                  <button
                    type="button"
                    disabled={generatingSets}
                    onClick={handleGenerateMegaSets}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--brand-cyan)] px-3.5 py-1.5 text-xs font-bold text-[#08121E] transition hover:opacity-90 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${generatingSets ? 'animate-spin' : ''}`} aria-hidden="true" />
                    {generatingSets ? 'Generating AI Sets...' : 'Generate AI-Ranked Sets'}
                  </button>
                </div>
              )}
            </div>

            {/* Body */}
            <div className="flex-1 space-y-4 overflow-y-auto p-6">
              {modeTab === 'sets' ? (
                generatedSets.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-[var(--border-accent)] bg-[var(--surface-inset)] p-8 text-center">
                    <Award className="mx-auto h-10 w-10 text-[var(--brand-gold-text)]" aria-hidden="true" />
                    <h3 className="mt-2 font-display text-base font-bold text-[var(--text-primary)]">
                      Generate Official 10-Set AI Mega Auction
                    </h3>
                    <p className="mx-auto mt-1 max-w-xl text-xs text-[var(--text-muted)]">
                      Builds SET 01 Marquee through SET 10 Accelerated Round using explainable AI rankings, mixed Indian &amp; Overseas pools, Capped/Uncapped verification, and zero duplicates.
                    </p>
                    <button
                      type="button"
                      disabled={generatingSets}
                      onClick={handleGenerateMegaSets}
                      className="stadium-btn-primary mt-4 inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-xs font-bold"
                    >
                      <Sparkles className="h-4 w-4" aria-hidden="true" />
                      {generatingSets ? 'Ranking Players...' : `Generate SET 01–10 (Top ${topK} / Group)`}
                    </button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                    <div className="space-y-2 lg:col-span-6">
                      {generatedSets.map((s) => {
                        const checked = selectedSetIds.includes(s.set_id);
                        const isPreview = focusedSet?.set_code === s.set_code;
                        return (
                          <div
                            key={s.set_id}
                            className={`flex items-center justify-between gap-2 rounded-xl border p-3 transition ${
                              isPreview
                                ? 'border-[var(--brand-primary)] bg-[var(--surface-solid)] shadow-sm'
                                : 'border-[var(--border-hairline)] bg-[var(--surface-inset)]'
                            }`}
                          >
                            <div className="flex min-w-0 items-center gap-2.5">
                              <input
                                type="checkbox"
                                checked={checked}
                                disabled={s.total_players === 0}
                                onChange={() => toggleSetPick(s.set_id)}
                                aria-label={`Include ${s.set_name}`}
                                className="h-4 w-4 accent-[var(--brand-primary)]"
                              />
                              <button
                                type="button"
                                onClick={() => setPreviewSetCode(s.set_code)}
                                className="min-w-0 text-left"
                              >
                                <div className="truncate font-display text-xs font-bold text-[var(--text-primary)]">
                                  {s.set_name}
                                </div>
                                <div className="font-mono text-[10px] text-[var(--text-muted)]">
                                  {s.total_players} players · {s.indian_count} IND · {s.overseas_count} OS
                                </div>
                              </button>
                            </div>
                            <Badge tone={s.total_players > 0 ? 'cyan' : 'neutral'}>
                              {s.total_players}
                            </Badge>
                          </div>
                        );
                      })}
                    </div>

                    <div className="stadium-inset flex flex-col rounded-2xl p-4 lg:col-span-6">
                      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-2.5">
                        <div>
                          <div className="font-display text-sm font-bold text-[var(--text-primary)]">
                            {focusedSet?.set_name || 'Set Preview'}
                          </div>
                          <div className="text-[11px] text-[var(--text-muted)]">
                            Mixed Indian &amp; Overseas · AI Rank Order
                          </div>
                        </div>
                        <Badge tone="gold">{focusedSet?.total_players || 0} Players</Badge>
                      </div>

                      <ul className="mt-3 max-h-[360px] flex-1 space-y-2 overflow-y-auto pr-1">
                        {(focusedSet?.players || []).map((p) => (
                          <li
                            key={p.player_id}
                            className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span className="font-mono text-[10px] font-bold text-[var(--brand-cyan-text)]">
                                  #{p.ai_rank}
                                </span>
                                <span className="truncate font-semibold text-[var(--text-primary)]">
                                  {p.full_name || p.name}
                                </span>
                              </div>
                              <div className="truncate text-[10px] text-[var(--text-muted)]">
                                {p.display_role} · {p.capped_status} · {p.nationality} · Score {p.overall_score}
                              </div>
                            </div>
                            <span className="shrink-0 font-mono text-[11px] font-bold text-[var(--brand-gold-text)]">
                              ₹{p.base_price_cr} Cr
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )
              ) : loading ? (
                <div className="py-10 text-center text-xs text-[var(--text-muted)]">
                  Loading verified IPL category catalog...
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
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
                            onClick={() => toggleCategory(cat.id)}
                            className="flex w-full cursor-pointer items-start justify-between gap-2 text-left"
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
                                  {cat.player_count} eligible players
                                </div>
                              </div>
                            </div>
                            {active && (
                              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--brand-success)] text-white">
                                <Check className="h-3 w-3" aria-hidden="true" />
                              </span>
                            )}
                          </button>

                          <p className="mt-2 text-[11px] leading-relaxed text-[var(--text-muted)]">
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
                                onClick={() => toggleSubcategory(sub.id, cat.id)}
                                className={`rounded-lg border px-2 py-1 text-[10px] font-semibold transition ${
                                  subSelected
                                    ? 'border-[var(--brand-cyan)] bg-[var(--brand-cyan)]/16 text-[var(--brand-cyan-text)]'
                                    : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-secondary)] hover:border-[var(--border-accent)]'
                                }`}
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

              {errorMsg && (
                <div className="rounded-xl border border-[var(--brand-danger)]/45 bg-[var(--brand-danger)]/12 px-4 py-2.5 text-xs font-medium text-[var(--brand-danger)]">
                  {errorMsg}
                </div>
              )}
            </div>

            {/* Footer Controls */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-hairline)] bg-[var(--surface-inset)]/70 px-6 py-4">
              {modeTab === 'categories' ? (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={saving || loading}
                    onClick={handleSelectAll}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--border-accent)] disabled:opacity-50"
                  >
                    <CheckCheck className="h-3.5 w-3.5 text-[var(--brand-success)]" aria-hidden="true" />
                    Select All
                  </button>
                  <button
                    type="button"
                    disabled={saving || loading}
                    onClick={handleClearAll}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-danger)] disabled:opacity-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Clear All
                  </button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={saving || generatedSets.length === 0}
                    onClick={() => setSelectedSetIds(generatedSets.filter((s) => s.total_players > 0).map((s) => s.set_id))}
                    className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-50"
                  >
                    Select All Sets
                  </button>
                  <button
                    type="button"
                    disabled={saving || generatedSets.length === 0}
                    onClick={() => setSelectedSetIds([])}
                    className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-2 text-xs font-semibold text-[var(--text-secondary)] disabled:opacity-50"
                  >
                    Clear Sets
                  </button>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  disabled={saving || generatingSets}
                  onClick={onClose}
                  className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-4 py-2 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={saving || generatingSets || (modeTab === 'sets' && selectedSetIds.length === 0)}
                  onClick={modeTab === 'sets' ? handleConfirmMegaSets : handleConfirmCategories}
                  className="stadium-btn-primary inline-flex items-center gap-2 rounded-xl px-5 py-2 text-xs font-bold shadow-sm disabled:opacity-50"
                >
                  <Check className="h-4 w-4" aria-hidden="true" />
                  {saving
                    ? 'Applying Pool...'
                    : modeTab === 'sets'
                    ? 'Confirm Mega Auction Sets'
                    : 'Confirm Player Pool'}
                </button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
