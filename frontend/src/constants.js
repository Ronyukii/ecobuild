// Single source of truth for values the backend actually supports.
// Keep this in sync with backend/app/real_engine.py — GAME_PROFILES and
// SUPPORTED_RESOLUTIONS are the authoritative lists.

export const GAMES = [
  "Cyberpunk 2077",
  "CS2",
  "Valorant",
  "Elden Ring",
  "Black Myth: Wukong",
  "Monster Hunter Wilds",
  "Alan Wake 2",
  "Kingdom Come: Deliverance II",
  "Red Dead Redemption 2",
  "Forza Horizon 5",
  "Baldur's Gate 3",
  "Fortnite",
  "Apex Legends",
  "Dota 2",
  "Call of Duty: Warzone",
];

export const GAME_META = {
  "Cyberpunk 2077": {
    category: "AAA",
    calibrated: true,
    subtitle: "Ultra preset, native rendering (Calibrated Core)",
  },
  CS2: {
    category: "Esports",
    calibrated: true,
    subtitle: "High settings, competitive shooter (Calibrated Core)",
  },
  Valorant: {
    category: "Esports",
    calibrated: true,
    subtitle: "High competitive settings, CPU-focused (Calibrated Core)",
  },
  "Elden Ring": {
    category: "AAA",
    calibrated: true,
    subtitle: "Maximum preset, uncapped (Calibrated Core)",
  },
  "Black Myth: Wukong": {
    category: "AAA",
    calibrated: false,
    subtitle: "High/Very High Unreal Engine 5 RPG",
  },
  "Monster Hunter Wilds": {
    category: "AAA",
    calibrated: false,
    subtitle: "Ultra settings, open-world action RPG",
  },
  "Alan Wake 2": {
    category: "AAA",
    calibrated: false,
    subtitle: "High raster settings, cinematic thriller",
  },
  "Kingdom Come: Deliverance II": {
    category: "AAA",
    calibrated: false,
    subtitle: "Ultra medieval open-world RPG",
  },
  "Red Dead Redemption 2": {
    category: "AAA",
    calibrated: false,
    subtitle: "Ultra DX12 open-world classic",
  },
  "Forza Horizon 5": {
    category: "AAA",
    calibrated: false,
    subtitle: "Ultra settings, open-world racing",
  },
  "Baldur's Gate 3": {
    category: "AAA",
    calibrated: false,
    subtitle: "Ultra settings, Act 3 CPU-intensive RPG",
  },
  Fortnite: {
    category: "Esports",
    calibrated: false,
    subtitle: "DX12 High/Competitive Battle Royale",
  },
  "Apex Legends": {
    category: "Esports",
    calibrated: false,
    subtitle: "High/Ultra fast-paced shooter",
  },
  "Dota 2": {
    category: "Esports",
    calibrated: false,
    subtitle: "Ultra Source 2 MOBA",
  },
  "Call of Duty: Warzone": {
    category: "Esports",
    calibrated: false,
    subtitle: "Extreme/High tactical shooter",
  },
};

export const RESOLUTIONS = [
  { value: "1080p", label: "1080p (FHD)" },
  { value: "1440p", label: "1440p (QHD)" },
  { value: "4K", label: "4K (UHD)" },
];

export const MIN_VIABLE_BUDGET = 2500;
