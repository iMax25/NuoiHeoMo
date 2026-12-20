import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      colors: {
        // Viet Delta Corporate Blue scale derived from logo (#4F83FE / #0403B2)
        brand: {
          50: "#eef4ff",
          100: "#dce7ff",
          200: "#bdd3ff",
          300: "#90b5ff",
          400: "#6798ff",
          500: "#4f83fe",
          600: "#3366f0",
          700: "#234dd8",
          800: "#1c3cb0",
          900: "#152a7a",
          950: "#0c1a4d",
        },
        surface: {
          canvas: "#F4F7FE",
          card: "#FFFFFF",
          subtle: "#F8FAFF",
        },
      },
      boxShadow: {
        bento: "0 1px 2px 0 rgba(15, 23, 42, 0.04), 0 6px 20px -8px rgba(15, 23, 42, 0.06)",
        "bento-hover":
          "0 4px 12px -2px rgba(35, 77, 216, 0.08), 0 12px 28px -10px rgba(15, 23, 42, 0.09)",
      },
    },
  },
  plugins: [],
} satisfies Config;
