import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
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
      },
    },
  },
  plugins: [],
} satisfies Config;
