import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

// Design tokens. Gold + charcoal come from the KJS logo; forest green from the demo video.
const config: Config = {
  darkMode: ["class"],
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    // Feature folders (frontend/CLAUDE.md item 6): a file outside these globs would lose its Tailwind classes, silently.
    // (src/components and src/lib are gone; the boundaries test keeps them empty.)
    "./src/features/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/shells/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/shared/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        gold: { DEFAULT: "#D9A930", light: "#F2D27A", dark: "#A87E14" },
        ink: { DEFAULT: "#111714", soft: "#1E2823" },
        forest: { DEFAULT: "#123A2B", light: "#1E5641" },
        paper: "#F7F5F0",
        // The new website look: names only, the values are CSS variables in src/shells/site/tokens.css (set inside
        // .site-new, light and dark). New names only, so nothing existing changes.
        // RGB channels, so opacity forms work (bg-site-card/90)
        site: {
          "bg": "rgb(var(--site-bg) / <alpha-value>)",
          "card": "rgb(var(--site-card) / <alpha-value>)",
          "cream": "rgb(var(--site-cream) / <alpha-value>)",
          "navy": "rgb(var(--site-navy) / <alpha-value>)",
          "ink": "rgb(var(--site-ink) / <alpha-value>)",
          "muted": "rgb(var(--site-muted) / <alpha-value>)",
          "line": "rgb(var(--site-line) / <alpha-value>)",
          "accent": "rgb(var(--site-accent) / <alpha-value>)",
          "on-accent": "rgb(var(--site-on-accent) / <alpha-value>)",
          "gold": "rgb(var(--site-gold) / <alpha-value>)",
          "rust": "rgb(var(--site-rust) / <alpha-value>)",
        },
      },
      borderRadius: { site: "var(--site-radius)" },
      boxShadow: { site: "var(--site-shadow)" },
      maxWidth: { site: "var(--site-max)" },
      keyframes: {
        // Offers ticker: slide left by half its width (the list is doubled), then repeat
        ticker: { from: { transform: "translateX(0)" }, to: { transform: "translateX(-50%)" } },
        // Loading screen: a light sheen sweeping across placeholder cards
        shimmer: { from: { transform: "translateX(-100%)" }, to: { transform: "translateX(100%)" } },
        // Loading screen: the gold bar running along the top
        progress: { "0%": { transform: "translateX(-100%)" }, "100%": { transform: "translateX(400%)" } },
        // Loading screen: product packs bobbing up and down
        float: { "0%, 100%": { transform: "translateY(0) rotate(-3deg)" }, "50%": { transform: "translateY(-14px) rotate(3deg)" } },
        // Products page, Coffee card: a steam wisp rising, widening and fading out
        steam: {
          "0%": { transform: "translateY(0) scaleX(1)", opacity: "0" },
          "25%": { opacity: "0.7" },
          "100%": { transform: "translateY(-56px) scaleX(1.8)", opacity: "0" },
        },
        // Products page, category cards: a gold shine sweeping left to right on hover
        shine: { from: { transform: "translateX(0) skewX(-12deg)" }, to: { transform: "translateX(400%) skewX(-12deg)" } },
        // Home hero: the striped line filling up while a slide shows (duration from site_ui.ini)
        heroline: { from: { width: "0%" }, to: { width: "100%" } },
        // Home partner strip: slide left by one copy of the list (duration set from its width and speed)
        marquee: { from: { transform: "translateX(0)" }, to: { transform: "translateX(-50%)" } },
      },
      backgroundImage: {
        // Gold-and-charcoal stripes (the hero's loading line)
        hazard: "repeating-linear-gradient(-45deg, #D9A930 0 8px, #111714 8px 16px)",
      },
      animation: {
        ticker: "ticker 40s linear infinite",
        shimmer: "shimmer 1.6s ease-in-out infinite",
        progress: "progress 1.4s ease-in-out infinite",
        float: "float 2.2s ease-in-out infinite",
        steam: "steam 2.7s ease-out infinite",
        shine: "shine 0.9s ease-out",
        heroline: "heroline 6s linear forwards", // duration overridden from site_ui.ini
        marquee: "marquee 40s linear infinite", // duration overridden from the strip's width and speed
      },
    },
  },
  plugins: [animate],
};
export default config;
