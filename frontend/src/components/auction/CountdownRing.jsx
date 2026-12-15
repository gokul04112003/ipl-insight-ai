import { useTheme } from '../../context/ThemeContext';
import { getThemeColors } from '../../theme/auroraTheme';

export default function CountdownRing({ remaining = 0, total = 18 }) {
  const { theme } = useTheme();
  const colors = getThemeColors(theme);
  const safeTotal = Math.max(1, total);
  const clamped = Math.max(0, Math.min(safeTotal, remaining));
  const pct = Math.round((clamped / safeTotal) * 100);
  const urgent = clamped > 0 && clamped <= 6;

  const trackColor = theme === 'light' ? 'rgba(124, 58, 237, 0.14)' : 'rgba(245, 243, 255, 0.12)';
  const ringColor = urgent ? colors.accent : colors.cyberCyan;

  return (
    <div className="relative inline-flex items-center justify-center">
      <progress
        value={pct}
        max={100}
        aria-label={`Auction countdown: ${Math.ceil(clamped)} seconds remaining`}
        className="visually-hidden"
      />
      <div
        aria-hidden="true"
        className="flex h-20 w-20 items-center justify-center rounded-full p-1.5 transition-all"
        style={{
          background: `conic-gradient(${ringColor} ${pct * 3.6}deg, ${trackColor} 0deg)`,
        }}
      >
        <div className="flex h-full w-full flex-col items-center justify-center rounded-full bg-[var(--surface-solid)]">
          <span
            className="font-mono text-2xl font-bold tabular-nums leading-none"
            style={{ color: urgent ? colors.accent : colors.cyberCyan }}
          >
            {Math.ceil(clamped)}
          </span>
          <span className="mt-0.5 text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
            sec
          </span>
        </div>
      </div>
    </div>
  );
}
