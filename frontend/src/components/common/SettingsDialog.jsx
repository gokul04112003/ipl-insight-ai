import { useEffect, useRef } from 'react';
import { Check, Moon, Sun, X } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';

const THEME_OPTIONS = [
  {
    id: 'light',
    title: 'Light Gradient — Pearl & Lavender',
    description: 'Pearl white, soft lavender & pink gradients with Royal Purple (#7C3AED) and Deep Plum text.',
    icon: Sun,
    swatches: ['#FFFFFF', '#F5F0FF', '#7C3AED', '#E34888', '#0EA5E9', '#F5B942'],
  },
  {
    id: 'dark',
    title: 'Dark Gradient — Midnight Aurora',
    description: 'Midnight violet & deep indigo surfaces with Electric Purple (#A855F7) and Cyber Cyan.',
    icon: Moon,
    swatches: ['#080817', '#171433', '#A855F7', '#EC4899', '#00D4FF', '#FFB547'],
  },
];

export default function SettingsDialog({ open, onClose }) {
  const { theme, setTheme } = useTheme();
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="settings-dialog-title"
      className="m-auto w-full max-w-lg rounded-2xl border border-[var(--border-accent)] bg-[var(--surface-solid)] p-6 text-[var(--text-primary)] shadow-2xl backdrop:bg-black/50"
    >
      <div className="flex items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h2 id="settings-dialog-title" className="font-display text-lg font-bold text-[var(--text-primary)]">
            Appearance &amp; Platform Settings
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Theme selection persists automatically across all pages and sessions
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close settings"
          className="rounded-lg border border-[var(--border-hairline)] p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-inset)]"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-5 space-y-3">
        <span className="block text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Theme Mode
        </span>

        {THEME_OPTIONS.map((opt) => {
          const active = theme === opt.id;
          const Icon = opt.icon;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => setTheme(opt.id)}
              aria-pressed={active}
              className={`flex w-full items-start justify-between gap-3 rounded-xl border p-4 text-left transition ${
                active
                  ? 'border-[var(--brand-primary)] bg-[var(--surface-inset)]'
                  : 'border-[var(--border-hairline)] bg-[var(--surface-solid)] hover:border-[var(--border-accent)]'
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 font-display text-sm font-bold text-[var(--text-primary)]">
                  <Icon className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
                  <span>{opt.title}</span>
                </div>
                <p className="text-xs leading-relaxed text-[var(--text-muted)]">{opt.description}</p>
                <div className="flex items-center gap-1.5 pt-1">
                  {opt.swatches.map((hex) => (
                    <span
                      key={hex}
                      className="h-4 w-4 rounded-full border border-black/15"
                      style={{ backgroundColor: hex }}
                      title={hex}
                    />
                  ))}
                </div>
              </div>
              {active && (
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--brand-primary)] text-white">
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="mt-6 flex justify-end">
        <button
          type="button"
          autoFocus
          onClick={onClose}
          className="stadium-btn-primary rounded-xl px-5 py-2 text-xs font-bold"
        >
          Done
        </button>
      </div>
    </dialog>
  );
}
