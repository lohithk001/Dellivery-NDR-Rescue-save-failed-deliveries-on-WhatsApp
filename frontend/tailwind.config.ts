import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F6F6F4",
        surface: "#FFFFFF",
        ink: "#202020",
        muted: "#6B6B6B",
        subtle: "#858585",
        accent: {
          DEFAULT: "#EB6840",
          soft: "#FCE9E1",
          hover: "#D95932",
        },
        line: "#ECECE9",
        ok: {
          DEFAULT: "#2F7D57",
          soft: "#EDF6F0",
        },
        warn: {
          DEFAULT: "#A36714",
          soft: "#FCF5EA",
        },
        crit: {
          DEFAULT: "#B8443A",
          soft: "#FBEFED",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          "sans-serif",
        ],
        mono: [
          '"JetBrains Mono"',
          '"Cascadia Code"',
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      keyframes: {
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
        "menu-in": {
          "0%": { opacity: "0", transform: "translateY(-4px) scale(0.98)" },
          "100%": { opacity: "1", transform: "translateY(0) scale(1)" },
        },
        "typing-dot": {
          "0%, 60%, 100%": { opacity: "0.25", transform: "translateY(0)" },
          "30%": { opacity: "0.9", transform: "translateY(-2px)" },
        },
      },
      animation: {
        shimmer: "shimmer 1.4s infinite ease-in-out",
        "menu-in": "menu-in 140ms cubic-bezier(0.22, 1, 0.36, 1) both",
      },
    },
  },
  plugins: [],
};

export default config;
