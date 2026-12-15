import { createContext, useContext, useEffect, useState, useCallback } from 'react';

const THEME_STORAGE_KEY = 'ipl_insight_theme';

function resolveInitialTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === 'light' || saved === 'dark') {
      return { theme: saved, hasUserChoice: true };
    }
  } catch {
    // ignore storage errors
  }
  const prefersDark =
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-color-scheme: dark)').matches;
  return { theme: prefersDark ? 'dark' : 'light', hasUserChoice: false };
}

function applyThemeToDom(theme) {
  const root = document.documentElement;
  root.setAttribute('data-theme', theme);
  root.style.colorScheme = theme;
  if (theme === 'dark') {
    root.classList.add('dark');
  } else {
    root.classList.remove('dark');
  }
}

const ThemeContext = createContext(null);

export function ThemeProvider({ children }) {
  const [state, setState] = useState(resolveInitialTheme);

  useEffect(() => {
    applyThemeToDom(state.theme);
  }, [state.theme]);

  // Respect system preference changes ONLY for first-time users before any manual selection
  useEffect(() => {
    if (state.hasUserChoice || !window.matchMedia) return undefined;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const listener = (e) => {
      setState((prev) =>
        prev.hasUserChoice ? prev : { theme: e.matches ? 'dark' : 'light', hasUserChoice: false }
      );
    };
    mq.addEventListener('change', listener);
    return () => mq.removeEventListener('change', listener);
  }, [state.hasUserChoice]);

  const setTheme = useCallback((nextTheme) => {
    if (nextTheme !== 'light' && nextTheme !== 'dark') return;
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      // ignore storage errors
    }
    setState({ theme: nextTheme, hasUserChoice: true });
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme(state.theme === 'dark' ? 'light' : 'dark');
  }, [state.theme, setTheme]);

  return (
    <ThemeContext.Provider
      value={{
        theme: state.theme,
        isDark: state.theme === 'dark',
        isLight: state.theme === 'light',
        hasUserChoice: state.hasUserChoice,
        setTheme,
        toggleTheme,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useTheme must be used inside ThemeProvider');
  return ctx;
}
