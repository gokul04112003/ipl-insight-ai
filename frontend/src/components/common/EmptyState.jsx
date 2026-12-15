import { Database } from 'lucide-react';

export default function EmptyState({ title = 'No records available', description, action }) {
  return (
    <div className="stadium-panel flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-[var(--border-accent)] bg-[var(--surface-inset)] text-[var(--brand-primary)]">
        <Database className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="font-display text-base font-semibold text-[var(--text-primary)]">{title}</h3>
      {description && (
        <p className="mt-1.5 max-w-md text-sm text-[var(--text-muted)]">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
