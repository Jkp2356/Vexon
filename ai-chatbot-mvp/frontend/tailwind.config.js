import typography from "@tailwindcss/typography";

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        // Theme tokens live in index.css (--color-*) and flip with [data-theme].
        base: "var(--color-base)",
        panel: "var(--color-panel)",
        panel2: "var(--color-panel2)",
        side: "var(--color-side)",
        line: "var(--color-line)",
        accent: "var(--color-accent)",
        accent2: "var(--color-accent)",
        accentbg: "var(--color-accentbg)",
        text: "var(--color-text)",
        subtext: "var(--color-subtext)",
        "danger-bg": "var(--color-danger-bg)",
        "danger-border": "var(--color-danger-border)",
        "danger-text": "var(--color-danger-text)",
      },
      fontFamily: {
        display: ["'IBM Plex Sans'", "system-ui", "sans-serif"],
        body: ["'IBM Plex Sans'", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "monospace"],
      },
    },
  },
  plugins: [typography],
};
