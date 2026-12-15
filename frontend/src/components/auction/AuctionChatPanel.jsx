import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  Bell,
  Check,
  CheckCheck,
  ChevronRight,
  Clock,
  Megaphone,
  MessageSquare,
  RotateCw,
  Send,
  Smile,
} from 'lucide-react';
import { FRANCHISE_META } from '../../theme/auroraTheme';
import Badge from '../common/Badge';

const QUICK_MESSAGES = [
  'Interested in this player!',
  'Too expensive!',
  'Need a fast bowler!',
  'Need a spinner!',
  'Hold the bid!',
  'Good purchase!',
  'Pass this player!',
];

const QUICK_EMOJIS = ['🔥', '🏏', '💰', '⚡', '👏', '🎯'];

function formatChatTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export default function AuctionChatPanel({
  messages = [],
  participants = [],
  viewer,
  onSendMessage,
  onRetryMessage,
  isCollapsed = false,
  onToggleCollapse,
}) {
  const [draft, setDraft] = useState('');
  const [asAnnouncement, setAsAnnouncement] = useState(false);
  const [showEmojiBar, setShowEmojiBar] = useState(false);
  const [localError, setLocalError] = useState(null);
  const feedRef = useRef(null);

  const isHost = Boolean(viewer?.is_host);
  const canSend = Boolean(viewer?.participant_id);
  const myPid = viewer?.participant_id;

  const onlineParticipants = useMemo(
    () => participants.filter((p) => Boolean(p.is_connected)),
    [participants]
  );

  useEffect(() => {
    if (feedRef.current && !isCollapsed) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [messages.length, isCollapsed]);

  const submitText = async (text, type = asAnnouncement && isHost ? 'host_announcement' : 'user') => {
    const cleaned = String(text || '').trim();
    if (!cleaned || !canSend) return;
    if (cleaned.length > 280) {
      setLocalError('Message cannot exceed 280 characters.');
      return;
    }
    setLocalError(null);
    const res = await onSendMessage(cleaned, type);
    if (res?.ok) {
      setDraft('');
      setAsAnnouncement(false);
    } else if (res?.error) {
      setLocalError(res.error);
    }
  };

  const handleFormSubmit = async (e) => {
    e.preventDefault();
    await submitText(draft);
  };

  return (
    <section
      aria-label="Live Auction Chat"
      className="stadium-panel flex flex-col overflow-hidden"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--brand-primary)]/15 text-[var(--brand-primary)]">
            <MessageSquare className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              Live Auction Chat
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              {onlineParticipants.length}/{participants.length || 1} online
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Badge tone="success">{onlineParticipants.length} Online</Badge>
          {onToggleCollapse && (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-expanded={!isCollapsed}
              title={isCollapsed ? 'Expand chat panel' : 'Collapse chat panel'}
              className="hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--surface-solid)] p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)] xl:inline-flex"
            >
              <ChevronRight
                className={`h-4 w-4 transition-transform ${isCollapsed ? 'rotate-180' : ''}`}
                aria-hidden="true"
              />
            </button>
          )}
        </div>
      </div>

      {!isCollapsed && (
        <>
          {/* Online / Offline Participant Status Strip */}
          {participants.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border-hairline)] bg-[var(--surface-inset)]/65 px-3.5 py-2">
              {participants.map((p) => {
                const meta = FRANCHISE_META[p.assigned_team];
                return (
                  <span
                    key={p.participant_id}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-2 py-0.5 text-[10px] font-semibold text-[var(--text-secondary)]"
                    title={`${p.username} (${p.assigned_team || 'Unassigned'}) — ${p.is_connected ? 'Online' : 'Offline'}`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        p.is_connected ? 'bg-[var(--brand-success)]' : 'bg-[var(--text-muted)]/45'
                      }`}
                    />
                    {meta && (
                      <span
                        className="rounded px-1 font-mono text-[9px] font-bold"
                        style={{ backgroundColor: meta.badgeBg, color: meta.badgeText }}
                      >
                        {meta.code}
                      </span>
                    )}
                    <span className="max-w-[76px] truncate">{p.username}</span>
                  </span>
                );
              })}
            </div>
          )}

          {/* Message Feed */}
          <div
            ref={feedRef}
            className="flex-1 space-y-2.5 overflow-y-auto px-3.5 py-3"
            style={{ maxHeight: '340px', minHeight: '220px' }}
          >
            {messages.length === 0 ? (
              <div className="flex h-full min-h-[160px] flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-hairline)] p-4 text-center text-xs text-[var(--text-muted)]">
                Room chat is live. Send a message or quick strategy note to the auction floor.
              </div>
            ) : (
              <AnimatePresence initial={false}>
                {messages.map((m) => {
                  const key = m.id || m.client_msg_id;
                  if (m.message_type === 'system') {
                    const teamMeta = FRANCHISE_META[m.team_code];
                    return (
                      <motion.div
                        key={key}
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] px-2.5 py-1.5 text-[11px] text-[var(--text-secondary)]"
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          <Bell className="h-3 w-3 shrink-0 text-[var(--brand-cyan-text)]" aria-hidden="true" />
                          {teamMeta && (
                            <span
                              className="shrink-0 rounded px-1 py-0.5 font-mono text-[9px] font-bold"
                              style={{ backgroundColor: teamMeta.badgeBg, color: teamMeta.badgeText }}
                            >
                              {teamMeta.code}
                            </span>
                          )}
                          <span className="truncate font-medium">{m.message}</span>
                        </div>
                        <span className="shrink-0 font-mono text-[9px] text-[var(--text-muted)]">
                          {formatChatTime(m.created_at)}
                        </span>
                      </motion.div>
                    );
                  }

                  if (m.message_type === 'host_announcement') {
                    return (
                      <motion.div
                        key={key}
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="rounded-2xl border border-[var(--brand-gold)]/55 bg-gradient-to-r from-[var(--brand-gold)]/15 via-[var(--brand-primary)]/12 to-[var(--brand-accent)]/12 p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold uppercase tracking-wider text-[var(--brand-gold-text)]">
                            <Megaphone className="h-3 w-3" aria-hidden="true" />
                            Host Announcement · {m.sender_name}
                          </span>
                          <span className="font-mono text-[10px] text-[var(--text-muted)]">
                            {formatChatTime(m.created_at)}
                          </span>
                        </div>
                        <p className="mt-1 font-medium text-[var(--text-primary)]">{m.message}</p>
                      </motion.div>
                    );
                  }

                  const isMine = Boolean(myPid && m.participant_id === myPid);
                  const teamMeta = FRANCHISE_META[m.team_code] || {
                    code: m.team_code || 'IPL',
                    badgeBg: '#7C3AED',
                    badgeText: '#FFFFFF',
                  };
                  const avatarInitial = (m.sender_name || 'P').slice(0, 2).toUpperCase();

                  return (
                    <motion.div
                      key={key}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      className={`flex gap-2 ${isMine ? 'flex-row-reverse' : 'flex-row'}`}
                    >
                      <span
                        className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-display text-[10px] font-bold shadow-sm"
                        style={{ backgroundColor: teamMeta.badgeBg, color: teamMeta.badgeText }}
                        title={`${m.sender_name}${m.team_code ? ` (${m.team_code})` : ''}`}
                      >
                        {avatarInitial}
                      </span>

                      <div className={`flex max-w-[82%] flex-col ${isMine ? 'items-end' : 'items-start'}`}>
                        <div className="mb-0.5 flex items-center gap-1.5 text-[10px] text-[var(--text-muted)]">
                          <span className="font-semibold text-[var(--text-secondary)]">{m.sender_name}</span>
                          {m.team_code && (
                            <span
                              className="rounded px-1 font-mono text-[9px] font-bold"
                              style={{ backgroundColor: teamMeta.badgeBg, color: teamMeta.badgeText }}
                            >
                              {m.team_code}
                            </span>
                          )}
                          <span className="font-mono text-[9px]">{formatChatTime(m.created_at)}</span>
                        </div>

                        <div
                          className={`rounded-2xl px-3 py-2 text-xs leading-relaxed shadow-sm ${
                            isMine
                              ? 'rounded-tr-sm bg-gradient-to-r from-[var(--brand-primary)] to-[var(--brand-accent)] text-white'
                              : 'rounded-tl-sm border border-[var(--border-hairline)] bg-[var(--surface-solid)] text-[var(--text-primary)]'
                          }`}
                        >
                          {m.message}
                        </div>

                        {isMine && m.delivery_status && (
                          <div className="mt-0.5 flex items-center gap-1 text-[10px]">
                            {m.delivery_status === 'sending' && (
                              <span className="inline-flex items-center gap-0.5 text-[var(--text-muted)]">
                                <Clock className="h-2.5 w-2.5" aria-hidden="true" />
                                Sending...
                              </span>
                            )}
                            {m.delivery_status === 'sent' && (
                              <span className="inline-flex items-center gap-0.5 text-[var(--brand-success)]">
                                <CheckCheck className="h-2.5 w-2.5" aria-hidden="true" />
                                Sent
                              </span>
                            )}
                            {m.delivery_status === 'failed' && (
                              <span className="inline-flex items-center gap-1 text-[var(--brand-danger)]">
                                <AlertCircle className="h-2.5 w-2.5" aria-hidden="true" />
                                Failed
                                {onRetryMessage && (
                                  <button
                                    type="button"
                                    onClick={() => onRetryMessage(m)}
                                    className="inline-flex items-center gap-0.5 font-semibold underline"
                                  >
                                    <RotateCw className="h-2.5 w-2.5" aria-hidden="true" />
                                    Retry
                                  </button>
                                )}
                              </span>
                            )}
                          </div>
                        )}
                        {isMine && !m.delivery_status && m.id && (
                          <div className="mt-0.5 inline-flex items-center gap-0.5 text-[9px] text-[var(--text-muted)]">
                            <Check className="h-2.5 w-2.5 text-[var(--brand-success)]" aria-hidden="true" />
                            Sent
                          </div>
                        )}
                      </div>
                    </motion.div>
                  );
                })}
              </AnimatePresence>
            )}
          </div>

          {/* Quick Chat Chips */}
          {canSend && (
            <div className="border-t border-[var(--border-hairline)] bg-[var(--surface-inset)]/55 px-3 py-2">
              <div className="flex gap-1.5 overflow-x-auto pb-1">
                {QUICK_MESSAGES.map((qm) => (
                  <button
                    key={qm}
                    type="button"
                    onClick={() => submitText(qm, 'user')}
                    className="shrink-0 rounded-full border border-[var(--border-hairline)] bg-[var(--surface-solid)] px-2.5 py-1 text-[10px] font-semibold text-[var(--text-secondary)] transition hover:border-[var(--brand-primary)] hover:text-[var(--brand-primary)]"
                  >
                    {qm}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Emoji Picker Row */}
          {showEmojiBar && canSend && (
            <div className="flex items-center gap-1.5 border-t border-[var(--border-hairline)] bg-[var(--surface-solid)] px-3 py-1.5">
              {QUICK_EMOJIS.map((em) => (
                <button
                  key={em}
                  type="button"
                  onClick={() => setDraft((prev) => `${prev}${em}`)}
                  className="rounded-lg px-2 py-0.5 text-sm hover:bg-[var(--surface-inset)]"
                >
                  {em}
                </button>
              ))}
            </div>
          )}

          {localError && (
            <div className="bg-[var(--brand-danger)]/12 px-3 py-1.5 text-[11px] font-medium text-[var(--brand-danger)]">
              {localError}
            </div>
          )}

          {/* Message Composer */}
          {canSend ? (
            <form
              onSubmit={handleFormSubmit}
              className="border-t border-[var(--border-hairline)] bg-[var(--surface-solid)] p-3"
            >
              <div className="mb-1.5 flex items-center justify-between gap-2 text-[10px]">
                {isHost ? (
                  <label className="inline-flex cursor-pointer items-center gap-1 font-semibold text-[var(--brand-gold-text)]">
                    <input
                      type="checkbox"
                      checked={asAnnouncement}
                      onChange={(e) => setAsAnnouncement(e.target.checked)}
                      className="accent-[var(--brand-gold)]"
                    />
                    Host Announcement
                  </label>
                ) : (
                  <span className="text-[var(--text-muted)]">
                    Chatting as {viewer.assigned_team || viewer.username}
                  </span>
                )}
                <span className="font-mono text-[var(--text-muted)]">{draft.length}/280</span>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setShowEmojiBar((v) => !v)}
                  aria-label="Toggle emoji picker"
                  className="rounded-xl border border-[var(--border-hairline)] bg-[var(--surface-inset)] p-2 text-[var(--text-secondary)] hover:text-[var(--brand-primary)]"
                >
                  <Smile className="h-4 w-4" aria-hidden="true" />
                </button>
                <input
                  type="text"
                  maxLength={280}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder={asAnnouncement ? 'Broadcast host announcement...' : 'Message auction table...'}
                  aria-label="Auction chat message"
                  className="stadium-input flex-1 rounded-xl px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  disabled={!draft.trim()}
                  aria-label="Send chat message"
                  className="stadium-btn-primary inline-flex items-center gap-1 rounded-xl px-3 py-2 text-xs font-bold disabled:opacity-40"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  Send
                </button>
              </div>
            </form>
          ) : (
            <div className="border-t border-[var(--border-hairline)] bg-[var(--surface-inset)] px-4 py-2.5 text-center text-[11px] text-[var(--text-muted)]">
              Spectator view — join via room invite to participate in chat.
            </div>
          )}
        </>
      )}
    </section>
  );
}
