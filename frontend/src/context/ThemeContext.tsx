import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';

export type DisplayMode = 'normal' | 'high-contrast' | 'dark';

interface ThemeContextValue {
  mode: DisplayMode;
  setMode: (mode: DisplayMode) => void;
  fontScale: number;
  decreaseFont: () => void;
  resetFont: () => void;
  increaseFont: () => void;
}

const FONT_MIN = 90;
const FONT_MAX = 125;
const FONT_STEP = 10;

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<DisplayMode>(() => {
    const saved = window.localStorage.getItem('fleet-display-mode');
    if (saved === 'dark' || saved === 'high-contrast' || saved === 'normal') return saved;
    return 'normal';
  });

  const [fontScale, setFontScale] = useState<number>(() => {
    const saved = Number(window.localStorage.getItem('fleet-font-scale'));
    return Number.isFinite(saved) && saved >= FONT_MIN && saved <= FONT_MAX ? saved : 100;
  });

  useEffect(() => {
    const root = document.documentElement;
    root.classList.remove('dark', 'high-contrast');
    if (mode === 'dark') {
      root.classList.add('dark');
    } else if (mode === 'high-contrast') {
      root.classList.add('high-contrast');
    }
    window.localStorage.setItem('fleet-display-mode', mode);
  }, [mode]);

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontScale}%`;
    window.localStorage.setItem('fleet-font-scale', String(fontScale));
  }, [fontScale]);

  const decreaseFont = () => setFontScale((prev) => Math.max(FONT_MIN, prev - FONT_STEP));
  const resetFont = () => setFontScale(100);
  const increaseFont = () => setFontScale((prev) => Math.min(FONT_MAX, prev + FONT_STEP));

  return (
    <ThemeContext.Provider
      value={{ mode, setMode, fontScale, decreaseFont, resetFont, increaseFont }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used within ThemeProvider');
  }
  return ctx;
}
