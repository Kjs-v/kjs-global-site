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
        // The old names read a variable that only the new portal look sets (src/shared/ui/tokens.css, under
        // .portal-new). Everywhere else (the website, the portal with new_look off) the fallback after the comma
        // is used: the same colours as before. Forest stays fixed: it means "productive" in Monitoring.
        gold: {
          DEFAULT: "rgb(var(--kjs-gold, 217 169 48) / <alpha-value>)", // #D9A930
          light: "rgb(var(--kjs-gold-light, 242 210 122) / <alpha-value>)", // #F2D27A
          dark: "rgb(var(--kjs-gold-dark, 168 126 20) / <alpha-value>)", // #A87E14
        },
        ink: {
          DEFAULT: "rgb(var(--kjs-ink, 17 23 20) / <alpha-value>)", // #111714
          soft: "rgb(var(--kjs-ink-soft, 30 40 35) / <alpha-value>)", // #1E2823
        },
        forest: { DEFAULT: "#123A2B", light: "#1E5641" },
        paper: "rgb(var(--kjs-paper, 247 245 240) / <alpha-value>)", // #F7F5F0
        // The new portal look's own names (Phase 1 kit, shared/ui/ui.tsx): values in src/shared/ui/tokens.css
        portal: {
          "bg": "rgb(var(--portal-bg) / <alpha-value>)",
          "card": "rgb(var(--portal-card) / <alpha-value>)",
          "line": "rgb(var(--portal-line) / <alpha-value>)",
          "line-soft": "rgb(var(--portal-line-soft) / <alpha-value>)",
          "ink": "rgb(var(--portal-ink) / <alpha-value>)",       // headings, numbers
          "text": "rgb(var(--portal-text) / <alpha-value>)",     // body text
          "muted": "rgb(var(--portal-muted) / <alpha-value>)",   // labels, hints
          "navy": "rgb(var(--portal-navy) / <alpha-value>)",     // sidebar, dark buttons
          "navy-2": "rgb(var(--portal-navy-2) / <alpha-value>)",
          "gold": "rgb(var(--portal-gold) / <alpha-value>)",     // accent, primary button
          "gold-2": "rgb(var(--portal-gold-2) / <alpha-value>)", // primary button, lighter top
          "gold-text": "rgb(var(--portal-gold-text) / <alpha-value>)", // gold-ish text on white (passes contrast)
        },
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
      // Plus Jakarta Sans, loaded once in [locale]/layout.tsx (next/font)
      fontFamily: { display: ["var(--font-display)", "system-ui", "sans-serif"] },
      borderRadius: { site: "var(--site-radius)" },
      boxShadow: { site: "var(--site-shadow)", portal: "var(--portal-shadow)" },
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
  plugins: [
    animate,
    // newlook:… = only while the new portal look is on (config/portal.ini new_look; PortalShell adds .portal-new).
    // body:has(), so popups placed straight on <body> follow it too. Drop the prefix when the switch goes.
    function ({ addVariant }: { addVariant: (name: string, selector: string) => void }) {
      addVariant("newlook", "body:has(.portal-new) &");
    },
  ],
};
export default config;
