export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#070B12",
        surface: "#0B121E",
        surfaceAlt: "#0F1828",
        panel: "#0E1623",
        panelBorder: "#1E2D45",
        fire: "#F97316",
        ember: "#EF4444",
        contained: "#38BDF8",
        forest: "#1E3A2F",
      },
      fontSize: {
        xs: ["0.75rem", { lineHeight: "1.1rem" }],     // 12px floor
        sm: ["0.875rem", { lineHeight: "1.35rem" }],   // 14px body
        base: ["0.9375rem", { lineHeight: "1.45rem" }],
      },
    },
  },
  plugins: [],
};
