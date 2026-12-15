export default function StatChip({ label, value, highlight = 'default' }) {
  const valueColors = {
    default: 'text-[var(--text-primary)]',
    cyan: 'text-[#0284C7] dark:text-[#00D4FF]',
    gold: 'text-[#B45309] dark:text-[#FFB547]',
    success: 'text-[#047857] dark:text-[#00E5A8]',
    primary: 'text-[#7C3AED] dark:text-[#C084FC]',
    accent: 'text-[#DB2777] dark:text-[#F472B6]',
  };

  return (
    <div className="stadium-inset rounded-lg px-3 py-2">
      <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
        {label}
      </div>
      <div className={`mt-0.5 font-mono text-sm font-semibold tabular-nums ${valueColors[highlight] || valueColors.default}`}>
        {value}
      </div>
    </div>
  );
}
