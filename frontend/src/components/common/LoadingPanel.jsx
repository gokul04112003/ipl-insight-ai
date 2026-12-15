export default function LoadingPanel({ label = 'Loading match intelligence...' }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="stadium-panel flex flex-col items-center justify-center gap-3 px-6 py-14"
    >
      <div className="h-7 w-7 animate-spin rounded-full border-2 border-[var(--border-accent)] border-t-[var(--brand-cyan)]" />
      <p className="text-sm font-medium text-[var(--text-secondary)]">{label}</p>
    </div>
  );
}
