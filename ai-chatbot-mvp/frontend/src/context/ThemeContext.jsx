import { createContext, useCallback, useContext, useEffect, useState } from "react";

const ThemeContext = createContext(null);
const THEME_KEY = "signal_theme"; // "dark" | "light" | "system"

function systemPrefersDark() {
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function resolveTheme(mode) {
  return mode === "system" ? (systemPrefersDark() ? "dark" : "light") : mode;
}

export function ThemeProvider({ children }) {
  const [mode, setMode] = useState(() => localStorage.getItem(THEME_KEY) || "system");
  const [resolved, setResolved] = useState(() => resolveTheme(mode));

  // Apply the resolved theme to <html data-theme="..."> whenever the mode
  // changes. The index.html inline script already set an initial value
  // before mount, so this never causes a flash -- it just keeps things in
  // sync going forward.
  useEffect(() => {
    const next = resolveTheme(mode);
    setResolved(next);
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, mode);
  }, [mode]);

  // When mode is "system", follow OS-level theme changes live.
  useEffect(() => {
    if (mode !== "system") return undefined;
    const mql = window.matchMedia("(prefers-color-scheme: dark)");
    const handler = () => {
      const next = resolveTheme("system");
      setResolved(next);
      document.documentElement.setAttribute("data-theme", next);
    };
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, [mode]);

  const cycleTheme = useCallback(() => {
    setMode((prev) => (prev === "dark" ? "light" : prev === "light" ? "system" : "dark"));
  }, []);

  const value = { mode, resolvedTheme: resolved, setMode, cycleTheme };

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within a ThemeProvider");
  return ctx;
}
