/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./app.js"],
  theme: {
    extend: {
      colors: {
        bg: "#F8FAFC",
        card: "#FFFFFF",
        line: "#E2E8F0",
        ink: "#0F172A",
        muted: "#64748B",
        primary: { DEFAULT: "#2563EB", hover: "#1D4ED8", soft: "#EFF6FF" },
        danger: "#DC2626",
      },
      borderRadius: { xl: "12px", lg: "8px" },
      boxShadow: { sm: "0 1px 2px 0 rgba(15,23,42,0.04)" },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "Microsoft YaHei", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};