import { Moon, Sun } from 'lucide-react';
import { motion } from 'framer-motion';
import { useTheme } from '../../context/ThemeContext';

export default function ThemeToggle({ compact = false }) {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === 'dark';

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={`Switch to ${isDark ? 'Light Gradient' : 'Dark Gradient'} theme`}
      title={`Switch to ${isDark ? 'Light' : 'Dark'} theme`}
      className="group relative inline-flex items-center gap-2 rounded-xl border border-[var(--border-accent)] bg-[var(--surface-solid)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] shadow-sm transition hover:border-[var(--brand-primary)]"
    >
      <motion.span
        key={theme}
        initial={{ rotate: -25, opacity: 0, scale: 0.85 }}
        animate={{ rotate: 0, opacity: 1, scale: 1 }}
        transition={{ duration: 0.22 }}
        className="flex h-5 w-5 items-center justify-center rounded-lg bg-gradient-to-br from-[var(--brand-primary)] to-[var(--brand-accent)] text-white"
      >
        {isDark ? (
          <Moon className="h-3 w-3" aria-hidden="true" />
        ) : (
          <Sun className="h-3 w-3" aria-hidden="true" />
        )}
      </motion.span>
      {!compact && (
        <span className="hidden sm:inline">
          {isDark ? 'Dark Gradient' : 'Light Gradient'}
        </span>
      )}
    </button>
  );
}
