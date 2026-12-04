/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--eb-font-sans)"],
        mono: ["var(--eb-font-mono)"],
      },
      colors: {
        brand: {
          50: "#f0fdf4",
          100: "#dcfce7",
          500: "#10b981",
          600: "#059669",
          700: "#047857",
        },
        slate: {
          50: "rgb(var(--eb-slate-50) / <alpha-value>)",
          100: "rgb(var(--eb-slate-100) / <alpha-value>)",
          200: "rgb(var(--eb-slate-200) / <alpha-value>)",
          300: "rgb(var(--eb-slate-300) / <alpha-value>)",
          400: "rgb(var(--eb-slate-400) / <alpha-value>)",
          500: "rgb(var(--eb-slate-500) / <alpha-value>)",
          600: "rgb(var(--eb-slate-600) / <alpha-value>)",
          700: "rgb(var(--eb-slate-700) / <alpha-value>)",
          800: "rgb(var(--eb-slate-800) / <alpha-value>)",
          900: "rgb(var(--eb-slate-900) / <alpha-value>)",
          950: "rgb(var(--eb-slate-950) / <alpha-value>)",
        },
        emerald: {
          50: "rgb(var(--eb-emerald-50) / <alpha-value>)",
          100: "rgb(var(--eb-emerald-100) / <alpha-value>)",
          200: "rgb(var(--eb-emerald-200) / <alpha-value>)",
          300: "rgb(var(--eb-emerald-300) / <alpha-value>)",
          400: "rgb(var(--eb-emerald-400) / <alpha-value>)",
          500: "rgb(var(--eb-emerald-500) / <alpha-value>)",
          600: "rgb(var(--eb-emerald-600) / <alpha-value>)",
          700: "rgb(var(--eb-emerald-700) / <alpha-value>)",
          800: "rgb(var(--eb-emerald-800) / <alpha-value>)",
          900: "rgb(var(--eb-emerald-900) / <alpha-value>)",
        },
        sky: {
          50: "rgb(var(--eb-sky-50) / <alpha-value>)",
          100: "rgb(var(--eb-sky-100) / <alpha-value>)",
          200: "rgb(var(--eb-sky-200) / <alpha-value>)",
          300: "rgb(var(--eb-sky-300) / <alpha-value>)",
          400: "rgb(var(--eb-sky-400) / <alpha-value>)",
          500: "rgb(var(--eb-sky-500) / <alpha-value>)",
          600: "rgb(var(--eb-sky-600) / <alpha-value>)",
          700: "rgb(var(--eb-sky-700) / <alpha-value>)",
          800: "rgb(var(--eb-sky-800) / <alpha-value>)",
          900: "rgb(var(--eb-sky-900) / <alpha-value>)",
        },
      },
    },
  },
  plugins: [],
};
