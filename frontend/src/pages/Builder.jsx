import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { GAMES, GAME_META, RESOLUTIONS } from "../constants";
import {
  calculateEnergyEstimate,
  extractApiErrorMessage,
  formatPricingPresentation,
  formatPsuDimensions,
  getCompatibilityPresentation,
  toFiniteNumber,
  toPositiveFiniteNumber,
} from "../utils/uiStateHelpers";

function buildShareUrl(build, game, res, ambientTemp) {
  const params = new URLSearchParams();
  params.set("cpu", build.cpu);
  params.set("mobo", build.mobo);
  params.set("gpu", build.gpu);
  params.set("cooler", build.cooler);
  params.set("case", build.case);
  params.set("ram", build.ram);
  params.set("psu", build.psu);
  params.set("storage", build.storage);
  params.set("game", game);
  params.set("res", res);
  params.set("temp", ambientTemp);

  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return `${origin}/builder?${params.toString()}`;
}

function getPlayabilityVerdict(fps) {
  if (fps === null || fps === undefined) {
    return {
      label: "Checking...",
      badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
      barClass: "bg-slate-300",
      summary: "Waiting for performance simulation results.",
    };
  }
  if (fps >= 240) {
    return {
      label: "Esports Ready (240+ FPS)",
      badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
      barClass: "bg-emerald-500",
      summary: "Ultra-responsive frame rates ideal for high-refresh competitive monitors.",
    };
  }
  if (fps >= 100) {
    return {
      label: "Ultra Smooth (100+ FPS)",
      badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
      barClass: "bg-emerald-500",
      summary: "Very fluid gameplay with plenty of speed for 120Hz–165Hz screens.",
    };
  }
  if (fps >= 60) {
    return {
      label: "Smooth (60+ FPS)",
      badgeClass: "bg-sky-50 text-sky-700 border-sky-200",
      barClass: "bg-sky-500",
      summary: "Comfortable, smooth everyday gameplay at native settings.",
    };
  }
  if (fps >= 30) {
    return {
      label: "Playable (30–59 FPS)",
      badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
      barClass: "bg-amber-500",
      summary: "Playable frame rate; lowering presets or enabling upscaling will boost smoothness.",
    };
  }
  return {
    label: "Heavy Load (<30 FPS)",
    badgeClass: "bg-red-50 text-red-700 border-red-200",
    barClass: "bg-red-500",
    summary: "Demanding workload for this graphics card at the chosen resolution.",
  };
}

function getFriendlyMonitorMatch(scaling) {
  const f1080 = toFiniteNumber(scaling?.["1080p"]?.predicted_fps);
  const f1440 = toFiniteNumber(scaling?.["1440p"]?.predicted_fps);
  const f4k = toFiniteNumber(scaling?.["4K"]?.predicted_fps);

  if (f4k !== null && f4k >= 60) {
    return {
      title: "4K Ultra HD Gaming Ready",
      detail: `Reaches ~${f4k} FPS at 4K — pairs nicely with a 4K 60Hz–144Hz monitor.`,
    };
  }
  if (f1440 !== null && f1440 >= 100) {
    return {
      title: "1440p High-Refresh Sweet Spot",
      detail: `Delivers ~${f1440} FPS at 1440p — great match for a crisp 144Hz QHD monitor.`,
    };
  }
  if (f1440 !== null && f1440 >= 60) {
    return {
      title: "1440p 60Hz+ All-Rounder",
      detail: `Hits ~${f1440} FPS at 1440p and ~${f1080 ?? "--"} FPS at 1080p.`,
    };
  }
  if (f1080 !== null && f1080 >= 120) {
    return {
      title: "1080p High-Refresh Esports",
      detail: `Built for speed at Full HD (~${f1080} FPS) on 144Hz–240Hz monitors.`,
    };
  }
  if (f1080 !== null && f1080 >= 60) {
    return {
      title: "1080p Full HD 60Hz Gaming",
      detail: `Smooth ~${f1080} FPS at 1080p for standard Full HD monitors.`,
    };
  }
  if (f1080 !== null) {
    return {
      title: "1080p Optimized Settings",
      detail: "Recommended to play at 1080p Medium–High settings for steadier frame rates.",
    };
  }
  return {
    title: "Evaluating Monitor Fit...",
    detail: "Waiting for multi-resolution simulation metrics.",
  };
}

function getFriendlyThermalLabel(thermalStatus, ambientTemp) {
  const roomLabel = ambientTemp >= 30 ? `${ambientTemp}°C Warm Room` : `${ambientTemp}°C Cool Room`;
  if (!thermalStatus) {
    return {
      title: "Checking Cooling...",
      toneClass: "bg-slate-100 text-slate-600 border-slate-200",
      detail: `Evaluating heat output for a ${roomLabel}.`,
    };
  }
  if (thermalStatus.includes("THROTTLING") || thermalStatus.includes("CRITICAL")) {
    return {
      title: "Runs Hot — Upgrade Cooling",
      toneClass: "bg-red-50 text-red-700 border-red-200",
      detail: `High heat detected in a ${roomLabel}. A stronger cooler or mesh case is advised.`,
    };
  }
  if (thermalStatus.toLowerCase().includes("high thermal")) {
    return {
      title: "Warm Under Heavy Gaming",
      toneClass: "bg-amber-50 text-amber-800 border-amber-200",
      detail: `Stays safe without slowdown in a ${roomLabel}, though fans will spin faster.`,
    };
  }
  return {
    title: "Cool & Comfortable",
    toneClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
    detail: `Comfortable operating temperatures expected inside a ${roomLabel}.`,
  };
}

function getThermalBarColor(temp, warnAt, limitAt) {
  if (temp === null || temp === undefined) return "bg-slate-300";
  if (temp >= limitAt) return "bg-red-500";
  if (temp >= warnAt) return "bg-amber-500";
  return "bg-emerald-500";
}

function getFriendlyVramLabel(vramStatus) {
  if (!vramStatus) return { title: "Checking...", summary: "Waiting for GPU memory check." };
  const lower = vramStatus.toLowerCase();
  if (lower.includes("deficit")) {
    return {
      title: "Memory Tight",
      summary: "High textures at this resolution exceed GPU video memory; lower texture quality slightly.",
    };
  }
  if (lower.includes("unverified")) {
    return {
      title: "Memory Unverified",
      summary: "Video memory capacity could not be confirmed for this GPU.",
    };
  }
  return {
    title: "Plenty of Video Memory",
    summary: "Enough graphics memory for smooth textures without stuttering.",
  };
}

export default function Builder({
  db = {},
  build = {},
  setBuild,
  result = null,
  simulationStatus = "idle",
  simulationError = null,
  game,
  setGame,
  res,
  setRes,
  ambientTemp,
  setAmbientTemp,
  backendUrl,
  initialDrawer = null,
  initialBomData = null,
}) {
  const [activeDrawer, setActiveDrawer] = useState(initialDrawer);
  const [showDerivation, setShowDerivation] = useState(true);
  const [bomData, setBomData] = useState(initialBomData);
  const [isBomLoading, setIsBomLoading] = useState(false);
  const [showBomModal, setShowBomModal] = useState(Boolean(initialBomData));
  const [copiedLink, setCopiedLink] = useState(false);

  const [isConfigExpanded, setIsConfigExpanded] = useState(true);
  const [isScrolledPastConfig, setIsScrolledPastConfig] = useState(false);
  const [gameCategoryFilter, setGameCategoryFilter] = useState("ALL");
  const configSectionRef = useRef(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    let frameId = null;

    const updateTrayVisibility = () => {
      frameId = null;
      const target = configSectionRef.current;
      if (!target) return;
      const rect = target.getBoundingClientRect();
      setIsScrolledPastConfig((prev) => {
        if (!prev && rect.bottom < 72) return true;
        if (prev && rect.bottom > 128) return false;
        return prev;
      });
    };

    const handleScrollOrResize = () => {
      if (frameId !== null) return;
      frameId = window.requestAnimationFrame(updateTrayVisibility);
    };

    updateTrayVisibility();
    window.addEventListener("scroll", handleScrollOrResize, { passive: true });
    window.addEventListener("resize", handleScrollOrResize, { passive: true });

    return () => {
      if (frameId !== null) window.cancelAnimationFrame(frameId);
      window.removeEventListener("scroll", handleScrollOrResize);
      window.removeEventListener("resize", handleScrollOrResize);
    };
  }, [isConfigExpanded]);

  const handleExportBOM = async () => {
    setIsBomLoading(true);
    const apiUrl = backendUrl || "http://localhost:8000";

    try {
      const response = await fetch(`${apiUrl}/export/bom`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cpu_id: build.cpu,
          mobo_id: build.mobo,
          gpu_id: build.gpu,
          cooler_id: build.cooler,
          case_id: build.case,
          ram_id: build.ram,
          psu_id: build.psu,
          storage_id: build.storage,
          game_name: game || "Cyberpunk 2077",
          resolution: res || "1080p",
          ambient_temp: Number(ambientTemp) || 30.0,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => null);
        throw new Error(
          extractApiErrorMessage(errData, `Server returned HTTP ${response.status}`)
        );
      }

      const data = await response.json();
      setBomData(data);
      setShowBomModal(true);
    } catch (err) {
      console.error("BOM Export Error:", err);
      alert(`Could not generate Bill of Materials:\n${err.message}`);
    } finally {
      setIsBomLoading(false);
    }
  };

  useEffect(() => {
    if (typeof window !== "undefined" && window.location.pathname.includes("/builder")) {
      const newUrl = buildShareUrl(build, game, res, ambientTemp);
      window.history.replaceState(null, "", newUrl);
    }
  }, [build, game, res, ambientTemp]);

  const handleCopyShareLink = async () => {
    const shareUrl = buildShareUrl(build, game, res, ambientTemp);
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(shareUrl);
      } else {
        const textArea = document.createElement("textarea");
        textArea.value = shareUrl;
        document.body.appendChild(textArea);
        textArea.select();
        document.execCommand("copy");
        document.body.removeChild(textArea);
      }
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2500);
    } catch (err) {
      console.error("Failed to copy link:", err);
      prompt("Copy your build link below:", shareUrl);
    }
  };

  const categories = [
    { key: "cpu", label: "Processor (CPU)", short: "CPU" },
    { key: "mobo", label: "Motherboard", short: "Board" },
    { key: "gpu", label: "Graphics Card (GPU)", short: "GPU" },
    { key: "cooler", label: "CPU Cooler", short: "Cooler" },
    { key: "case", label: "PC Case (Chassis)", short: "Case" },
    { key: "ram", label: "RAM Memory", short: "RAM" },
    { key: "storage", label: "Primary Storage", short: "SSD" },
    { key: "psu", label: "Power Supply Unit (PSU)", short: "PSU" },
  ];

  const compat = getCompatibilityPresentation(result?.compatibility);
  const totalBuildPrice = toPositiveFiniteNumber(result?.total_price_rm);
  const predictedFps = toFiniteNumber(result?.predicted_fps);
  const fps1pctLow = toFiniteNumber(result?.fps_1pct_low);
  const stabilityPct = toFiniteNumber(result?.frametime_stability_pct);
  const cpuTemp = toFiniteNumber(result?.cpu_temp_c);
  const gpuTemp = toFiniteNumber(result?.gpu_temp_c);
  const caseTemp = toFiniteNumber(result?.case_internal_temp_c);

  const telemetry = result?.telemetry || result?.algorithmic_telemetry || null;
  const tGpu = toFiniteNumber(telemetry?.pipeline_latencies_ms?.t_gpu ?? result?.t_gpu_ms);
  const tCpu = toFiniteNumber(telemetry?.pipeline_latencies_ms?.t_cpu ?? result?.t_cpu_ms);
  const tSync = toFiniteNumber(telemetry?.pipeline_latencies_ms?.t_sync);
  const tPipe = toFiniteNumber(telemetry?.pipeline_latencies_ms?.t_pipeline_base ?? result?.t_frame_ms);
  const dominantStage =
    telemetry?.pipeline_latencies_ms?.dominant_stage ?? result?.bottleneck_status ?? null;
  const baseFps = toFiniteNumber(telemetry?.unconstrained_base_fps);
  const gpuScoreInput = toFiniteNumber(telemetry?.inputs?.gpu_score);
  const cpuScoreInput = toFiniteNumber(telemetry?.inputs?.cpu_score);
  const vramMult = toFiniteNumber(telemetry?.active_penalties?.vram_avg_multiplier);
  const vramLowMult = toFiniteNumber(telemetry?.active_penalties?.vram_1pct_multiplier);
  const ramMult = toFiniteNumber(telemetry?.active_penalties?.ram_channel_multiplier);
  const ramStutterMult = toFiniteNumber(telemetry?.active_penalties?.ram_stutter_multiplier);
  const thermalMult = toFiniteNumber(telemetry?.active_penalties?.thermal_clock_multiplier);
  const bottleneckStutter = toFiniteNumber(telemetry?.active_penalties?.bottleneck_stutter_penalty);
  const validPositiveFps = toPositiveFiniteNumber(result?.predicted_fps);
  const effectiveFrameMs =
    toFiniteNumber(telemetry?.final_outputs?.effective_frame_time_ms ?? result?.effective_frame_time_ms) ??
    (validPositiveFps !== null ? Number((1000 / validPositiveFps).toFixed(2)) : null);

  const totalCaseWatts = toFiniteNumber(telemetry?.thermal_assumptions?.total_watts_in_case);
  const caseAirDelta = toFiniteNumber(telemetry?.thermal_assumptions?.internal_air_delta_c);
  const cpuJunctionRise = toFiniteNumber(telemetry?.thermal_assumptions?.cpu_junction_rise_c);
  const gpuJunctionRise = toFiniteNumber(telemetry?.thermal_assumptions?.gpu_junction_rise_c);

  const energyEst = calculateEnergyEstimate({
    cpu: db.cpu?.[build.cpu],
    gpu: db.gpu?.[build.gpu],
    psu: db.psu?.[build.psu],
  });

  const playability = getPlayabilityVerdict(predictedFps);
  const monitorMatch = getFriendlyMonitorMatch(result?.resolution_scaling);
  const friendlyThermal = getFriendlyThermalLabel(result?.thermal_status, ambientTemp);
  const friendlyVram = getFriendlyVramLabel(result?.vram_status);

  const checkBadgeClass = (status) => {
    if (status === "INCOMPATIBLE") return "bg-red-100 text-red-700 border-red-200";
    if (status === "UNVERIFIED") return "bg-sky-100 text-sky-800 border-sky-200";
    if (status === "WARNING") return "bg-amber-100 text-amber-800 border-amber-200";
    return "bg-emerald-100 text-emerald-700 border-emerald-200";
  };

  const allGamesPerf = Array.isArray(result?.all_games_performance)
    ? result.all_games_performance
    : [];
  const aaaCount = allGamesPerf.filter((g) => g.category === "AAA").length;
  const esportsCount = allGamesPerf.filter((g) => g.category === "Esports").length;
  const filteredGamesPerf = allGamesPerf.filter(
    (g) => gameCategoryFilter === "ALL" || g.category === gameCategoryFilter
  );

  const coreGames = GAMES.filter((g) => GAME_META[g]?.calibrated);
  const expandedGames = GAMES.filter((g) => !GAME_META[g]?.calibrated);

  return (
    <div className="max-w-6xl mx-auto px-3 sm:px-4 py-4 sm:py-6 space-y-6">
      {/* Out-of-Flow Fixed Mini Configuration Tray (zero layout shift when scrolling) */}
      <div className="fixed top-16 left-0 right-0 z-30 px-3 sm:px-4 pointer-events-none">
        <div
          data-testid="sticky-config-tray"
          data-visible={isScrolledPastConfig ? "true" : "false"}
          aria-hidden={!isScrolledPastConfig}
          className={`max-w-6xl mx-auto bg-white/95 backdrop-blur border border-slate-200 rounded-2xl px-3 sm:px-4 py-2 sm:py-2.5 shadow-md flex flex-wrap items-center justify-between gap-2 transition-all duration-200 ease-out ${
            isScrolledPastConfig
              ? "opacity-100 translate-y-0 pointer-events-auto"
              : "opacity-0 -translate-y-2 pointer-events-none"
          }`}
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="hidden sm:inline text-[10px] font-black uppercase tracking-wider text-slate-400 mr-1">
              Active Rig:
            </span>
            {[
              { key: "cpu", label: "CPU" },
              { key: "gpu", label: "GPU" },
              { key: "ram", label: "RAM" },
              { key: "case", label: "Case" },
            ].map((chip) => {
              const itemName = db[chip.key]?.[build[chip.key]]?.name || "Select...";
              const mobileVisibility =
                chip.key === "ram" || chip.key === "case" ? "hidden sm:inline-block" : "";
              return (
                <button
                  key={chip.key}
                  type="button"
                  tabIndex={isScrolledPastConfig ? 0 : -1}
                  onClick={() => setActiveDrawer(chip.key)}
                  title={`Click to swap ${chip.label}: ${itemName}`}
                  className={`${mobileVisibility} px-2 py-1 rounded-lg bg-slate-100 hover:bg-emerald-50 hover:border-emerald-300 border border-slate-200 text-xs transition max-w-[105px] sm:max-w-[155px] truncate text-left`}
                >
                  <span className="font-bold text-slate-500 mr-1">{chip.label}:</span>
                  <span className="font-semibold text-slate-900">{itemName}</span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <span className="text-xs font-black text-slate-900 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-lg">
              {totalBuildPrice !== null ? `RM ${totalBuildPrice.toFixed(2)}` : "Unavailable"}
            </span>
            <button
              type="button"
              tabIndex={isScrolledPastConfig ? 0 : -1}
              onClick={() => {
                setIsConfigExpanded(true);
                if (typeof window !== "undefined") {
                  const top = configSectionRef.current
                    ? Math.max(
                        0,
                        configSectionRef.current.getBoundingClientRect().top + window.scrollY - 84
                      )
                    : 0;
                  window.scrollTo({ top, behavior: "smooth" });
                }
              }}
              className="px-2.5 sm:px-3 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition whitespace-nowrap"
            >
              <span className="sm:hidden">Edit ↑</span>
              <span className="hidden sm:inline">Edit All 8 Parts ↑</span>
            </button>
          </div>
        </div>
      </div>

      {/* 1. Top Collapsible Hardware Configurator (Vertical Layout) */}
      <section
        ref={configSectionRef}
        className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 shadow-sm space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h2 className="font-extrabold text-slate-900 text-lg">Your PC Build Configuration</h2>
            <p className="text-xs text-slate-500">
              Click any part to swap hardware, or hide this tray while exploring game performance below
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/optimize"
              className="text-xs font-bold text-emerald-700 hover:text-emerald-800 bg-emerald-50 px-3 py-1.5 rounded-lg border border-emerald-200 transition"
            >
              Need Auto-Pick? →
            </Link>
            <button
              type="button"
              onClick={handleCopyShareLink}
              className={`text-xs font-bold px-3 py-1.5 rounded-lg border transition ${
                copiedLink
                  ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                  : "bg-white hover:bg-slate-50 border-slate-200 text-slate-700"
              }`}
            >
              {copiedLink ? "✓ Link Copied" : "🔗 Share Link"}
            </button>
            <button
              type="button"
              onClick={handleExportBOM}
              disabled={isBomLoading}
              className="text-xs font-bold px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white transition"
            >
              {isBomLoading ? "Generating..." : "📄 Export BOM"}
            </button>
            <button
              type="button"
              onClick={() => setIsConfigExpanded((v) => !v)}
              className="text-xs font-bold px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 transition"
            >
              {isConfigExpanded ? "Hide Parts ▲" : "Show All 8 Parts ▼"}
            </button>
          </div>
        </div>

        {isConfigExpanded ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {categories.map((cat) => {
              const currentId = build[cat.key];
              const rawItem = db[cat.key]?.[currentId];
              const item = rawItem || { name: "Select component..." };
              const pricing = formatPricingPresentation(rawItem || {});

              return (
                <div
                  key={cat.key}
                  onClick={() => setActiveDrawer(cat.key)}
                  className="p-3 rounded-xl border border-slate-200 hover:border-emerald-300 hover:bg-slate-50/80 flex items-center justify-between gap-3 cursor-pointer transition"
                >
                  <div className="min-w-0">
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                      {cat.label}
                    </span>
                    <span className="font-bold text-slate-800 text-xs sm:text-sm block truncate">
                      {item.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-2.5 shrink-0">
                    <div className="text-right">
                      <span
                        className={`text-xs font-bold px-2 py-0.5 rounded block ${
                          pricing.tone === "emerald"
                            ? "text-emerald-700 bg-emerald-50 border border-emerald-200"
                            : pricing.tone === "amber"
                              ? "text-amber-800 bg-amber-50 border border-amber-200"
                              : "text-slate-700 bg-slate-100"
                        }`}
                      >
                        {pricing.priceText}
                      </span>
                      <span
                        className={`text-[9px] font-semibold uppercase ${
                          pricing.isLive
                            ? "text-emerald-600"
                            : pricing.tone === "amber"
                              ? "text-amber-700"
                              : "text-slate-400"
                        }`}
                      >
                        {pricing.isLive ? `● ${pricing.badgeText}` : pricing.badgeText}
                      </span>
                    </div>
                    <span className="text-slate-400 text-xs font-bold">Swap</span>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-100 rounded-xl px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-black uppercase tracking-wider text-slate-400 mr-1">
                Quick Swap:
              </span>
              {[
                { key: "cpu", label: "CPU" },
                { key: "gpu", label: "GPU" },
                { key: "ram", label: "RAM" },
                { key: "case", label: "Case" },
              ].map((chip) => {
                const itemName = db[chip.key]?.[build[chip.key]]?.name || build[chip.key] || "Select...";
                return (
                  <button
                    key={chip.key}
                    type="button"
                    onClick={() => setActiveDrawer(chip.key)}
                    title={`Click to swap ${chip.label}: ${itemName}`}
                    className="px-2.5 py-1 rounded-lg bg-white hover:bg-emerald-50 hover:border-emerald-300 border border-slate-200 text-xs transition max-w-[200px] truncate text-left"
                  >
                    <span className="font-bold text-slate-500 mr-1">{chip.label}:</span>
                    <span className="font-semibold text-slate-900">{itemName}</span>
                  </button>
                );
              })}
            </div>
            <span className="text-xs font-black text-slate-900 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-lg">
              {totalBuildPrice !== null ? `RM ${totalBuildPrice.toFixed(2)}` : "Unavailable"}
            </span>
          </div>
        )}
      </section>

      {/* 2. Extensive Performance & Machine Capability Dashboard (Full-Width) */}
      <section className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-6 shadow-sm space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <h3 className="font-black text-slate-900 text-xl">
              Gaming Performance &amp; Machine Capability
            </h3>
            <p className="text-xs text-slate-500">
              Explore expected frame rates across {GAMES.length} popular games, monitor resolutions,
              cooling comfort, and compatibility
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {result?.pricing_source && (
              <span className="text-[10px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full">
                {result.pricing_source}
              </span>
            )}
            <span
              className={`text-[10px] font-bold px-2.5 py-1 rounded-full border ${
                simulationError
                  ? "bg-red-50 text-red-700 border-red-200"
                  : simulationStatus === "loading"
                    ? "bg-slate-100 text-slate-600 border-slate-200"
                    : "bg-emerald-50 text-emerald-700 border-emerald-200"
              }`}
            >
              {simulationError
                ? "SIMULATION FAILED"
                : simulationStatus === "loading"
                  ? "UPDATING ESTIMATES..."
                  : "PERFORMANCE MODEL ACTIVE"}
            </span>
          </div>
        </div>

        {simulationError && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-3.5 text-red-700 text-xs space-y-1">
            <span className="font-bold block">Simulation Error (Stale Results Cleared)</span>
            <p className="text-[11px]">{simulationError}</p>
          </div>
        )}

        {/* Controls Bar: Game, Resolution, Room Condition, Estimated Build Total */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 bg-slate-50 border border-slate-100 rounded-2xl p-4">
          <div className="md:col-span-4">
            <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1.5">
              Focus Game
            </label>
            <select
              value={game}
              onChange={(e) => setGame(e.target.value)}
              className="w-full bg-white border border-slate-200 text-xs font-bold rounded-xl p-2.5 outline-none focus:border-emerald-500"
            >
              <optgroup label={`Calibrated Core (${coreGames.length})`}>
                {coreGames.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </optgroup>
              <optgroup label={`Expanded Library (${expandedGames.length})`}>
                {expandedGames.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </optgroup>
            </select>
          </div>

          <div className="md:col-span-3">
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1.5">
              Screen Resolution
            </span>
            <div className="grid grid-cols-3 gap-1.5">
              {RESOLUTIONS.map((r) => (
                <button
                  key={r.value}
                  type="button"
                  onClick={() => setRes(r.value)}
                  className={`py-2 px-2 text-xs font-bold rounded-xl border transition ${
                    res === r.value
                      ? "bg-slate-900 text-white border-slate-900 shadow-sm"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {r.value}
                </button>
              ))}
            </div>
          </div>

          <div className="md:col-span-3">
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1.5">
              Room Environment
            </span>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => setAmbientTemp(32.0)}
                className={`py-2 px-2 text-xs font-bold rounded-xl border transition ${
                  ambientTemp >= 30
                    ? "bg-amber-50 border-amber-300 text-amber-900 shadow-sm"
                    : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                }`}
              >
                ☀️ Warm (32°C)
              </button>
              <button
                type="button"
                onClick={() => setAmbientTemp(24.0)}
                className={`py-2 px-2 text-xs font-bold rounded-xl border transition ${
                  ambientTemp < 30
                    ? "bg-sky-50 border-sky-300 text-sky-900 shadow-sm"
                    : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                }`}
              >
                ❄️ AC (24°C)
              </button>
            </div>
          </div>

          <div className="md:col-span-2 flex flex-col justify-center md:items-end">
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">
              Estimated Total
            </span>
            <span className="text-xl font-black text-slate-900">
              {totalBuildPrice !== null ? `RM ${totalBuildPrice.toFixed(2)}` : "Unavailable"}
            </span>
          </div>
        </div>

        {/* Selected Game Spotlight + Multi-Resolution Scaling */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="eb-spotlight-panel lg:col-span-6 bg-slate-900 text-white rounded-2xl p-5 flex flex-col justify-between space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                  Focus Game Performance • {res}
                </span>
                <h4 className="text-xl font-black mt-0.5">{game}</h4>
                <p className="text-xs text-slate-400">
                  {GAME_META[game]?.subtitle || "High quality native settings"}
                </p>
              </div>
              <span
                className={`text-[11px] font-bold px-2.5 py-1 rounded-full border ${playability.badgeClass}`}
              >
                {playability.label}
              </span>
            </div>

            <div className="flex items-end justify-between gap-4 border-y border-slate-800 py-4">
              <div>
                <span className="text-xs text-slate-400 block">Expected Average Speed</span>
                <span className="text-4xl font-black tracking-tight">
                  {predictedFps !== null ? predictedFps : "--"}{" "}
                  <span className="text-base font-bold text-slate-400">FPS</span>
                </span>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400 block">Lowest Dip (Smoothness Floor)</span>
                <span className="text-2xl font-black text-emerald-400">
                  {fps1pctLow !== null ? fps1pctLow : "--"}{" "}
                  <span className="text-xs font-bold text-slate-400">FPS</span>
                </span>
                {stabilityPct !== null && (
                  <span className="text-[11px] text-slate-400 block">
                    Frame Steadiness: {stabilityPct}%
                  </span>
                )}
              </div>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed">{playability.summary}</p>
          </div>

          <div className="lg:col-span-6 flex flex-col justify-between space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-600">
                How {game} Scales Across Screen Sizes
              </span>
              <span className="text-[11px] text-slate-400">Click any screen size to switch</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 flex-grow">
              {RESOLUTIONS.map((r) => {
                const rData = result?.resolution_scaling?.[r.value];
                const rFps = toFiniteNumber(rData?.predicted_fps);
                const rLow = toFiniteNumber(rData?.fps_1pct_low);
                const rVerdict = getPlayabilityVerdict(rFps);
                const isSelected = res === r.value;

                return (
                  <button
                    key={r.value}
                    type="button"
                    onClick={() => setRes(r.value)}
                    className={`text-left p-4 rounded-2xl border transition flex flex-col justify-between space-y-3 ${
                      isSelected
                        ? "bg-emerald-50/70 border-emerald-400 shadow-sm ring-1 ring-emerald-300"
                        : "bg-slate-50 border-slate-200 hover:bg-slate-100/80"
                    }`}
                  >
                    <div>
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
                        {r.label}
                      </span>
                      <div className="text-2xl font-black text-slate-900 mt-1">
                        {rFps !== null ? rFps : "--"}{" "}
                        <span className="text-xs font-bold text-slate-400">FPS</span>
                      </div>
                      <div className="text-[11px] text-slate-500">
                        Smoothness floor: {rLow !== null ? `${rLow} FPS` : "--"}
                      </div>
                    </div>
                    <span
                      className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded border w-fit ${rVerdict.badgeClass}`}
                    >
                      {rVerdict.label.split(" (")[0]}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Transparent Step-by-Step FPS Calculation Panel */}
        <div
          data-testid="fps-calculation-panel"
          className="border border-slate-200 rounded-2xl bg-slate-50/70 overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5 bg-white border-b border-slate-100">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex items-center justify-center w-7 h-7 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 font-mono text-xs font-bold shrink-0">
                ƒ(x)
              </span>
              <div>
                <h4 className="text-sm font-black text-slate-900">
                  How Your FPS Is Calculated (Step-by-Step)
                </h4>
                <p className="text-[11px] text-slate-500">
                  Transparent breakdown from hardware scores to frame time and final FPS
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowDerivation((v) => !v)}
              className="text-xs font-bold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 px-3 py-1.5 rounded-lg transition"
            >
              {showDerivation ? "Hide Breakdown ▲" : "Show Breakdown ▼"}
            </button>
          </div>

          {showDerivation && (
            <div className="p-5 space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {/* Step 1 */}
                <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700 block">
                    1. Graphics Speed (t_GPU)
                  </span>
                  <div className="text-lg font-black text-slate-900 font-mono">
                    {tGpu !== null ? `${tGpu} ms` : "--"}
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed">
                    Time GPU takes to draw 1 frame at {res} (GPU Score{" "}
                    <span className="font-mono font-semibold">{gpuScoreInput ?? "--"}</span> vs
                    18,000 ref).
                  </p>
                </div>

                {/* Step 2 */}
                <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-sky-700 block">
                    2. Processor Speed (t_CPU)
                  </span>
                  <div className="text-lg font-black text-slate-900 font-mono">
                    {tCpu !== null ? `${tCpu} ms` : "--"}
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed">
                    Time CPU prepares 1 frame (CPU Score{" "}
                    <span className="font-mono font-semibold">{cpuScoreInput ?? "--"}</span> vs
                    42,000 ref; RAM Bus{" "}
                    <span className="font-mono font-semibold">
                      {ramMult !== null ? `${ramMult}×` : "--"}
                    </span>
                    ).
                  </p>
                </div>

                {/* Step 3 */}
                <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-amber-700 block">
                    3. Bottleneck Pacing (t_pipeline)
                  </span>
                  <div className="text-lg font-black text-slate-900 font-mono">
                    {tPipe !== null ? `${tPipe} ms` : "--"}{" "}
                    <span className="text-xs font-bold text-slate-500">
                      ({baseFps !== null ? `${baseFps} FPS` : "--"} base)
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed">
                    <span className="font-mono">
                      max({tGpu ?? "--"}, {tCpu ?? "--"}) + {tSync ?? "--"}ms
                    </span>{" "}
                    sync • Limiter:{" "}
                    <span className="font-semibold text-slate-800">{dominantStage ?? "--"}</span>.
                  </p>
                </div>

                {/* Step 4 */}
                <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-600 block">
                    4. Real-World Modifiers → Final
                  </span>
                  <div className="text-lg font-black text-slate-900 font-mono">
                    {predictedFps !== null ? `${predictedFps} FPS` : "--"}{" "}
                    <span className="text-xs font-bold text-slate-500">
                      ({effectiveFrameMs !== null ? `${effectiveFrameMs} ms/frame` : "Unavailable"})
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed">
                    VRAM:{" "}
                    <span className="font-mono font-semibold">
                      {vramMult !== null ? `${vramMult}×` : "--"}
                    </span>{" "}
                    • Thermal:{" "}
                    <span className="font-mono font-semibold">
                      {thermalMult !== null ? `${thermalMult}×` : "--"}
                    </span>
                    .
                  </p>
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-white border border-slate-200 text-[11px] text-slate-600 space-y-1 font-mono">
                <div>
                  Avg FPS = Base ({baseFps ?? "--"}) × VRAM ({vramMult ?? "--"}×) × Thermal (
                  {thermalMult ?? "--"}×) ={" "}
                  <span className="font-bold text-slate-900">
                    {predictedFps !== null ? `${predictedFps} FPS` : "--"}
                  </span>{" "}
                  • Frame Time ={" "}
                  {validPositiveFps !== null
                    ? `1000 ÷ ${validPositiveFps} = ${effectiveFrameMs ?? (1000 / validPositiveFps).toFixed(2)} ms`
                    : "Unavailable"}
                </div>
                <div className="text-slate-500">
                  1% Low Smoothness Floor ={" "}
                  <span className="font-bold text-slate-800">
                    {fps1pctLow !== null ? `${fps1pctLow} FPS` : "--"}
                  </span>{" "}
                  (Bottleneck stutter {bottleneckStutter ?? "--"}× • VRAM 1% {vramLowMult ?? "--"}×
                  • RAM 1% {ramStutterMult ?? "--"}×)
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Dedicated Thermal Prediction & Cooling Headroom Card */}
        <div
          data-testid="thermal-prediction-card"
          className="border border-slate-200 rounded-2xl bg-slate-50/70 p-5 space-y-4"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h4 className="text-sm font-black text-slate-900">
                Thermal Prediction &amp; Cooling Headroom
              </h4>
              <p className="text-xs text-slate-600">{friendlyThermal.detail}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-white border border-slate-200 text-slate-700">
                Room Ambient: {ambientTemp}°C
              </span>
              <span
                className={`text-[11px] font-bold px-2.5 py-1 rounded-full border ${friendlyThermal.toneClass}`}
              >
                {result?.thermal_status
                  ? `${result.thermal_status} — ${friendlyThermal.title}`
                  : friendlyThermal.title}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {/* CPU Temperature Gauge */}
            <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  CPU Temperature
                </span>
                <span className="text-[10px] font-semibold text-slate-500">Throttle Limit: 90°C</span>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-2xl font-black text-slate-900">
                  {cpuTemp !== null ? `${cpuTemp}°C` : "Unavailable"}
                </span>
                <span className="text-[11px] font-semibold text-slate-500">
                  {cpuTemp !== null
                    ? cpuTemp >= 90
                      ? `${(cpuTemp - 90).toFixed(1)}°C over limit`
                      : `${(90 - cpuTemp).toFixed(1)}°C headroom`
                    : "Waiting for simulation"}
                </span>
              </div>
              <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${getThermalBarColor(
                    cpuTemp,
                    75,
                    90
                  )}`}
                  style={{
                    width: `${
                      cpuTemp !== null ? Math.min(100, Math.max(4, Math.round((cpuTemp / 100) * 100))) : 0
                    }%`,
                  }}
                />
              </div>
            </div>

            {/* GPU Temperature Gauge */}
            <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  GPU Temperature
                </span>
                <span className="text-[10px] font-semibold text-slate-500">Throttle Limit: 86°C</span>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-2xl font-black text-slate-900">
                  {gpuTemp !== null ? `${gpuTemp}°C` : "Unavailable"}
                </span>
                <span className="text-[11px] font-semibold text-slate-500">
                  {gpuTemp !== null
                    ? gpuTemp >= 86
                      ? `${(gpuTemp - 86).toFixed(1)}°C over limit`
                      : `${(86 - gpuTemp).toFixed(1)}°C headroom`
                    : "Waiting for simulation"}
                </span>
              </div>
              <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${getThermalBarColor(
                    gpuTemp,
                    72,
                    86
                  )}`}
                  style={{
                    width: `${
                      gpuTemp !== null ? Math.min(100, Math.max(4, Math.round((gpuTemp / 100) * 100))) : 0
                    }%`,
                  }}
                />
              </div>
            </div>

            {/* Internal Case Air Gauge */}
            <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Internal Case Air
                </span>
                <span className="text-[10px] font-semibold text-slate-500">
                  Room Baseline: {ambientTemp}°C
                </span>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-2xl font-black text-slate-900">
                  {caseTemp !== null ? `${caseTemp}°C` : "Unavailable"}
                </span>
                <span className="text-[11px] font-semibold text-slate-500">
                  {caseAirDelta !== null
                    ? `+${caseAirDelta}°C above ${ambientTemp}°C room`
                    : `Room baseline: ${ambientTemp}°C`}
                </span>
              </div>
              <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${getThermalBarColor(
                    caseTemp,
                    42,
                    50
                  )}`}
                  style={{
                    width: `${
                      caseTemp !== null ? Math.min(100, Math.max(4, Math.round((caseTemp / 60) * 100))) : 0
                    }%`,
                  }}
                />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-200/80 text-[11px]">
            <div className="space-y-0.5">
              <div className="font-bold text-slate-700">
                Heat Estimate (LETM): Total Case Heat {totalCaseWatts ?? "--"}W (CPU + GPU + 35W
                board) → +{caseAirDelta ?? "--"}°C case rise • CPU rise +{cpuJunctionRise ?? "--"}
                °C • GPU rise +{gpuJunctionRise ?? "--"}°C
              </div>
              <div className="text-amber-700 font-medium">
                Analytical Lumped-Element Thermal Model (LETM) from manufacturer TDP ratings — not
                calibrated against physical laboratory thermocouple measurements.
              </div>
            </div>
            <Link
              to="/diagnostics"
              className="text-xs font-bold text-emerald-700 hover:underline whitespace-nowrap"
            >
              Inspect Full Thermal Diagnostics →
            </Link>
          </div>
        </div>

        {/* Plain-English Machine Capability Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {/* Card 1: Monitor Match */}
          <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
              Best Monitor Match
            </span>
            <div className="text-sm font-black text-slate-900">{monitorMatch.title}</div>
            <p className="text-[11px] text-slate-600 leading-relaxed">{monitorMatch.detail}</p>
          </div>

          {/* Card 2: CPU + GPU Balance */}
          <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5 flex flex-col justify-between">
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                Parts Balance
              </span>
              <div className="text-sm font-black text-slate-900">
                {!result?.bottleneck_status
                  ? "Checking..."
                  : result.bottleneck_status === "CPU Bottleneck"
                    ? "Processor Limiting Speed"
                    : "Well-Balanced PC"}
              </div>
              <p className="text-[11px] text-slate-600 leading-relaxed">
                {!result?.bottleneck_status
                  ? "Evaluating CPU and graphics card teamwork."
                  : result.bottleneck_status === "CPU Bottleneck"
                    ? "Your processor is holding back the graphics card slightly in fast-paced games."
                    : "Your processor and graphics card work smoothly together with minimal wasted speed."}
              </p>
            </div>
            <Link to="/diagnostics" className="text-[11px] font-bold text-emerald-700 hover:underline">
              Open Full Diagnostics →
            </Link>
          </div>

          {/* Card 3: Video Memory & Electricity Preview */}
          <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5 flex flex-col justify-between">
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                Memory &amp; Power Estimate
              </span>
              <div className="text-sm font-black text-slate-900">{friendlyVram.title}</div>
              <p className="text-[11px] text-slate-600 leading-relaxed">
                {energyEst.isComplete
                  ? `Uses ~${energyEst.wallLoadWatts}W from wall (~RM ${energyEst.monthlyCostRm}/mo TNB est.).`
                  : friendlyVram.summary}
              </p>
            </div>
            <Link to="/energy" className="text-[11px] font-bold text-emerald-700 hover:underline">
              ⚡ View TNB Power Calculator →
            </Link>
          </div>
        </div>

        {/* Full 15-Game Performance Matrix */}
        {allGamesPerf.length > 0 && (
          <div className="space-y-3 pt-2 border-t border-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h4 className="text-sm font-black text-slate-900">
                  Full Game Library Capability ({res})
                </h4>
                <p className="text-xs text-slate-500">
                  Click any game below to inspect its 1080p / 1440p / 4K scaling above
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: "ALL", label: `All Games (${allGamesPerf.length})` },
                  { id: "AAA", label: `AAA Blockbusters (${aaaCount})` },
                  { id: "Esports", label: `Esports & Competitive (${esportsCount})` },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setGameCategoryFilter(tab.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition ${
                      gameCategoryFilter === tab.id
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredGamesPerf.map((gItem) => {
                const gFps = toFiniteNumber(gItem.predicted_fps);
                const gLow = toFiniteNumber(gItem.fps_1pct_low);
                const verdict = getPlayabilityVerdict(gFps);
                const isActive = gItem.game === game;
                const fillPct =
                  gFps !== null ? Math.max(6, Math.min(100, Math.round((gFps / 240) * 100))) : 0;

                return (
                  <button
                    key={gItem.game}
                    type="button"
                    onClick={() => setGame(gItem.game)}
                    className={`text-left p-3.5 rounded-xl border transition space-y-2 ${
                      isActive
                        ? "bg-emerald-50/60 border-emerald-400 shadow-sm"
                        : "bg-slate-50/70 border-slate-200 hover:bg-slate-100/70"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-bold text-slate-900 text-xs sm:text-sm">
                            {gItem.game}
                          </span>
                          <span
                            className={`text-[9px] font-bold px-1.5 py-0.5 rounded border ${
                              gItem.calibration_status === "calibrated_core"
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-white text-slate-600 border-slate-200"
                            }`}
                          >
                            {gItem.calibration_status === "calibrated_core"
                              ? "Calibrated Core"
                              : gItem.category}
                          </span>
                        </div>
                        <span className="text-[11px] text-slate-500 block">
                          {gItem.preset_note || GAME_META[gItem.game]?.subtitle || ""}
                        </span>
                      </div>

                      <div className="text-right shrink-0">
                        <span className="text-sm font-black text-slate-900 block">
                          {gFps !== null ? `${gFps} FPS` : "--"}
                        </span>
                        <span className="text-[10px] text-slate-500 block">
                          1% Low: {gLow !== null ? `${gLow} FPS` : "--"}
                        </span>
                      </div>
                    </div>

                    <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${verdict.barClass}`}
                        style={{ width: `${fillPct}%` }}
                      />
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* 3. Compatibility, Direct Retail Links & Notices */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Compatibility Panel */}
        <div className={`lg:col-span-7 p-5 rounded-2xl border space-y-3 ${compat.panelClass}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-extrabold uppercase tracking-wider">
              Hardware Compatibility Check
            </span>
            <span
              data-compatibility-status={compat.status}
              className={`text-[10px] font-extrabold px-2.5 py-0.5 rounded border ${compat.badgeClass}`}
            >
              {compat.status} • {compat.label}
            </span>
          </div>
          <p className="text-xs leading-relaxed">{compat.summary}</p>
          {compat.counts && (
            <div className="flex flex-wrap gap-3 text-[11px] font-semibold">
              <span>Compatible: {compat.counts.compatible}</span>
              <span>• Warning: {compat.counts.warning}</span>
              <span>• Unverified: {compat.counts.unverified}</span>
              <span>• Incompatible: {compat.counts.incompatible}</span>
            </div>
          )}
          {compat.nonCompatibleChecks.length > 0 && (
            <ul className="space-y-1.5 pt-2 border-t border-black/10 text-xs">
              {compat.nonCompatibleChecks.map((chk, idx) => (
                <li key={chk.check_id || idx} className="flex items-start gap-2">
                  <span
                    className={`text-[9px] font-bold px-1.5 py-0.5 rounded border shrink-0 mt-0.5 ${checkBadgeClass(
                      chk.status
                    )}`}
                  >
                    {chk.status}
                  </span>
                  <span>{chk.message}</span>
                </li>
              ))}
            </ul>
          )}
          {result?.warnings?.length > 0 && (
            <div className="bg-amber-50/90 border border-amber-200 rounded-xl p-3 text-amber-900 text-xs space-y-1">
              <span className="font-bold block">Notices:</span>
              <ul className="list-disc list-inside space-y-0.5 text-[11px]">
                {result.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {/* Right Side: Buy Links + Quick Links */}
        <div className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col justify-between space-y-4">
          <div className="space-y-2.5">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
              Direct Retail Purchasing Channels
            </span>
            {(() => {
              const selectedGpu = db.gpu?.[build.gpu];
              const gpuQueryName =
                typeof selectedGpu?.name === "string" ? selectedGpu.name.trim() : "";

              if (selectedGpu?.is_reference_only) {
                return (
                  <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3 font-medium">
                    Reference benchmark GPU only — select a retail GPU SKU to enable marketplace
                    links.
                  </div>
                );
              }

              if (!selectedGpu || !gpuQueryName) {
                return (
                  <div className="text-xs text-slate-500 bg-slate-50 border border-slate-200 rounded-xl p-3 font-medium">
                    Marketplace search links unavailable — select a valid retail GPU SKU.
                  </div>
                );
              }

              const encodedGpuQuery = encodeURIComponent(gpuQueryName);
              return (
                <div className="grid grid-cols-2 gap-2.5">
                  <a
                    href={`https://shopee.com.my/search?keyword=${encodedGpuQuery}`}
                    target="_blank"
                    rel="noreferrer"
                    className="bg-[#ee4d2d] hover:bg-[#d74325] text-white text-xs font-bold py-2.5 rounded-xl text-center transition shadow-sm"
                  >
                    Buy on Shopee →
                  </a>
                  <a
                    href={`https://www.lazada.com.my/catalog/?q=${encodedGpuQuery}`}
                    target="_blank"
                    rel="noreferrer"
                    className="bg-[#0f146d] hover:bg-[#0b0f54] text-white text-xs font-bold py-2.5 rounded-xl text-center transition shadow-sm"
                  >
                    Buy on Lazada →
                  </a>
                </div>
              );
            })()}
          </div>

          <div className="space-y-2 pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={handleExportBOM}
              disabled={isBomLoading}
              className="w-full bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white font-bold py-2.5 px-4 rounded-xl text-xs transition shadow-sm"
            >
              {isBomLoading
                ? "Generating Official Receipt..."
                : "📄 Export Full Bill of Materials (BOM) Receipt"}
            </button>
            <div className="grid grid-cols-2 gap-2">
              <Link
                to="/diagnostics"
                className="text-center bg-slate-900 hover:bg-slate-800 text-white font-bold py-2.5 px-3 rounded-xl text-xs transition"
              >
                Diagnostics →
              </Link>
              <Link
                to="/energy"
                className="text-center bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 font-bold py-2.5 px-3 rounded-xl text-xs transition"
              >
                ⚡ TNB Energy →
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* 4. Verification Dashboard Callout Card */}
      <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <span className="inline-block px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
            Live Backend Verification
          </span>
          <h3 className="text-base font-black text-slate-900">
            Benchmark Provenance, Holdout Validation &amp; Engine Telemetry
          </h3>
          <p className="text-xs text-slate-600 max-w-3xl">
            Inspect 52/52 canonical CPU/GPU benchmark sources, 12-case out-of-sample holdout
            validation, and 19-case in-sample calibration metrics on the dedicated Verification
            dashboard.
          </p>
        </div>
        <Link
          to="/validation"
          className="shrink-0 px-4 py-2.5 text-xs font-bold rounded-xl bg-slate-900 text-white hover:bg-slate-800 transition shadow-sm text-center whitespace-nowrap"
        >
          Open Verification Dashboard →
        </Link>
      </section>

      {/* Component Drawer (Modal) */}
      {activeDrawer && (
        <div className="fixed inset-0 bg-slate-950/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 w-full max-w-lg rounded-2xl p-6 shadow-xl space-y-4 max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="font-bold text-slate-900 text-base uppercase">
                Select {activeDrawer}
              </h3>
              <button
                onClick={() => setActiveDrawer(null)}
                className="text-slate-400 hover:text-slate-600 text-sm font-bold"
              >
                ✕ Close
              </button>
            </div>

            <div className="divide-y divide-slate-100 overflow-y-auto flex-grow pr-1">
              {Object.values(db[activeDrawer] || {}).map((item) => {
                const itemId =
                  item[`${activeDrawer}_id`] ||
                  item.mobo_id ||
                  item.cooler_id ||
                  item.case_id ||
                  item.ram_id ||
                  item.storage_id ||
                  item.psu_id;

                const isCurrent = build[activeDrawer] === itemId;
                const isPsuRow =
                  activeDrawer === "psu" ||
                  (item.form_factor && !item.socket && item.airflow_coef === undefined);
                const drawerPricing = formatPricingPresentation(item);
                const metaParts = [];
                if (item.socket) metaParts.push(`Socket: ${item.socket}`);
                if (item.tdp_watts) metaParts.push(`TDP: ${item.tdp_watts}W`);
                if (item.canonical_base_score) {
                  metaParts.push(`Model Index: ${item.canonical_base_score}`);
                } else if (item.base_score) {
                  metaParts.push(`Product Index: ${item.base_score}`);
                }
                if (isPsuRow) {
                  metaParts.push(
                    `Form: ${item.form_factor || "Unknown"} (${formatPsuDimensions(item)})`
                  );
                }
                if (item.wattage) {
                  metaParts.push(`${item.wattage}W ${item.efficiency || ""}`.trim());
                }

                return (
                  <div
                    key={itemId}
                    onClick={() => {
                      setBuild((prev) => ({ ...prev, [activeDrawer]: itemId }));
                      setActiveDrawer(null);
                    }}
                    className={`py-3 px-2 flex items-center justify-between cursor-pointer rounded-lg transition ${
                      isCurrent ? "bg-emerald-50 border border-emerald-200" : "hover:bg-slate-50"
                    }`}
                  >
                    <div>
                      <h4 className="font-bold text-slate-900 text-xs">{item.name}</h4>
                      {metaParts.length > 0 && (
                        <p className="text-[10px] text-slate-400 font-medium">
                          {metaParts.join(" | ")}
                        </p>
                      )}
                    </div>
                    <div className="text-right shrink-0 ml-2">
                      <span
                        className={`text-xs font-bold px-2 py-0.5 rounded block ${
                          drawerPricing.tone === "emerald"
                            ? "text-emerald-700 bg-emerald-50 border border-emerald-200"
                            : drawerPricing.tone === "amber"
                              ? "text-amber-800 bg-amber-50 border border-amber-200"
                              : "text-slate-700 bg-slate-100"
                        }`}
                      >
                        {drawerPricing.priceText}
                      </span>
                      <span className="text-[9px] text-slate-400 font-semibold block">
                        {drawerPricing.badgeText}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* BOM Receipt Modal */}
      {showBomModal && bomData && (
        <div className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 w-full max-w-2xl rounded-2xl p-6 shadow-2xl space-y-4 max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="font-extrabold text-slate-900 text-lg">{bomData.report_title}</h3>
                <p className="text-xs text-slate-500">
                  Target: {bomData.workload_target} • Est. FPS:{" "}
                  {toFiniteNumber(bomData.system_telemetry?.predicted_fps) ?? "--"} (1% Low:{" "}
                  {toFiniteNumber(bomData.system_telemetry?.fps_1pct_low) ?? "--"} FPS)
                  {bomData.compatibility?.overall_status
                    ? ` • Compatibility: ${bomData.compatibility.overall_status}`
                    : ""}
                </p>
              </div>
              <button
                onClick={() => setShowBomModal(false)}
                className="text-slate-400 hover:text-slate-600 font-bold text-sm"
              >
                ✕ Close
              </button>
            </div>

            {bomData.warnings?.length > 0 && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 space-y-1 max-h-28 overflow-y-auto">
                <span className="text-[10px] font-bold text-amber-800 uppercase tracking-wider block">
                  Compatibility &amp; Engineering Notices ({bomData.warnings.length})
                </span>
                {bomData.warnings.map((w, i) => (
                  <p key={i} className="text-[11px] text-amber-900">
                    • {w}
                  </p>
                ))}
              </div>
            )}

            <div className="overflow-y-auto flex-grow divide-y divide-slate-100 pr-1">
              {bomData.components.map((item, idx) => {
                const bomPricing = formatPricingPresentation(item);
                return (
                  <div key={idx} className="py-2.5 flex items-center justify-between gap-4">
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                        {item.category}
                      </span>
                      <span className="font-bold text-slate-800 text-xs">{item.name}</span>
                      {bomPricing.isReferenceOnly ? (
                        <span className="text-[10px] ml-2 text-amber-700 font-semibold">
                          (Reference Identity — Non-Purchasable)
                        </span>
                      ) : bomPricing.isLive && bomPricing.bestPlatform ? (
                        <span className="text-[10px] ml-2 text-emerald-600 font-semibold">
                          (Live Best: {bomPricing.bestPlatform})
                        </span>
                      ) : (
                        <span className="text-[10px] ml-2 text-slate-500 font-semibold">
                          ({bomPricing.badgeText})
                        </span>
                      )}
                      {!bomPricing.isReferenceOnly &&
                        item.is_purchasable &&
                        item.name &&
                        (item.shopee_link || item.lazada_link) && (
                          <div className="flex gap-2 mt-1">
                            {item.shopee_link && (
                              <a
                                href={item.shopee_link}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[10px] text-[#ee4d2d] hover:underline font-semibold"
                              >
                                Shopee →
                              </a>
                            )}
                            {item.lazada_link && (
                              <a
                                href={item.lazada_link}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[10px] text-[#0f146d] hover:underline font-semibold"
                              >
                                Lazada →
                              </a>
                            )}
                          </div>
                        )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-extrabold text-slate-900">
                        {bomPricing.priceText}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="border-t border-slate-200 pt-3 flex justify-between items-center bg-slate-50 p-4 rounded-xl">
              {(() => {
                const rawBomTotal =
                  bomData.financials?.purchasable_total_rm !== undefined &&
                  bomData.financials?.purchasable_total_rm !== null
                    ? bomData.financials.purchasable_total_rm
                    : bomData.financials?.total_cost_rm;
                const bomTotal = toPositiveFiniteNumber(rawBomTotal);
                const refOnlyValue = toPositiveFiniteNumber(
                  bomData.financials?.reference_only_value_rm
                );

                return (
                  <div>
                    <span className="text-[11px] font-bold text-slate-500 block uppercase">
                      {bomData.has_reference_only_components
                        ? "Purchasable Hardware Subtotal"
                        : "Total Estimated Hardware Cost"}
                    </span>
                    <span className="text-2xl font-black text-slate-900">
                      {bomTotal !== null ? `RM ${bomTotal.toFixed(2)}` : "Price Unavailable"}
                    </span>
                    <span className="text-[10px] text-slate-500 block">
                      {bomData.financials?.pricing_source || "Catalog MSRP Fallback"}
                      {refOnlyValue !== null
                        ? ` • Excludes RM ${refOnlyValue.toFixed(2)} reference-only value`
                        : ""}
                    </span>
                  </div>
                );
              })()}
              <button
                onClick={() => window.print()}
                className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold px-4 py-2.5 rounded-lg shadow-sm"
              >
                Print / Save PDF
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
