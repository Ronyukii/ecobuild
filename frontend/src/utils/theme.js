export const THEME_STORAGE_KEY = "ecobuild_theme";
export const DEFAULT_THEME = "sage";

export const THEMES = [
  {
    id: "sage",
    label: "Sage Horizon",
    shortLabel: "Sage",
    description: "Navy & botanical sage engineering theme (hex mesh)",
    swatches: ["#0E1A31", "#7C9FC4", "#6F965B"],
  },
  {
    id: "aurora",
    label: "Aurora Dark",
    shortLabel: "Aurora",
    description: "Deep pine dark telemetry mode (LED matrix)",
    swatches: ["#050807", "#487F48", "#8AAEDB"],
  },
  {
    id: "classic",
    label: "Classic Light",
    shortLabel: "Classic",
    description: "Original EcoBuild slate & emerald theme",
    swatches: ["#0F172A", "#10B981", "#F8FAFC"],
  },
];

export const VALID_THEME_IDS = new Set(THEMES.map((t) => t.id));

/**
 * Resolve the initial UI theme safely in both browser and SSR contexts.
 */
export function getInitialTheme() {
  if (typeof window === "undefined") {
    return DEFAULT_THEME;
  }
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved && VALID_THEME_IDS.has(saved)) {
      return saved;
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
  return DEFAULT_THEME;
}

/**
 * Apply and persist the selected UI theme onto the root document element.
 */
export function applyTheme(themeId) {
  const resolved = VALID_THEME_IDS.has(themeId) ? themeId : DEFAULT_THEME;
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = resolved;
  }
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, resolved);
    } catch {
      // Ignore storage access errors in restricted environments
    }
  }
  return resolved;
}
