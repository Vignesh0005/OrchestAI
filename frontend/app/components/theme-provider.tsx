"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

type ThemeContextValue = {
  dark: boolean;
  toggle: () => void;
};
const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDark(localStorage.getItem("orchest-theme") === "dark");
      setHydrated(true);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (!hydrated) return;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.dataset.palette = "indigo";
    localStorage.setItem("orchest-theme", dark ? "dark" : "light");
    localStorage.removeItem("orchest-palette");
  }, [dark, hydrated]);
  return (
    <ThemeContext.Provider
      value={{ dark, toggle: () => setDark((x) => !x) }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function ThemeControls({ compact = false }: { compact?: boolean }) {
  const value = useContext(ThemeContext);
  if (!value) return null;
  const { dark, toggle } = value;
  return (
    <div className={`themeControls ${compact ? "compact" : ""}`}>
      <button
        type="button"
        className="themeToggle"
        onClick={toggle}
        aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      >
        <span>{dark ? "☀" : "☾"}</span>
        {!compact && (dark ? "Light" : "Dark")}
      </button>
    </div>
  );
}
