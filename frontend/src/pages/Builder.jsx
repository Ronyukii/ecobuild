import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { GAMES, RESOLUTIONS } from "../constants";
import {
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
  const [showDerivation, setShowDerivation] = useState(false);
  const [bomData, setBomData] = useState(initialBomData);
  const [isBomLoading, setIsBomLoading] = useState(false);
  const [showBomModal, setShowBomModal] = useState(Boolean(initialBomData));
  const [copiedLink, setCopiedLink] = useState(false);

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
    { key: "cpu", label: "Processor (CPU)" },
    { key: "mobo", label: "Motherboard" },
    { key: "gpu", label: "Graphics Card (GPU)" },
    { key: "cooler", label: "CPU Cooler" },
    { key: "case", label: "PC Case (Chassis)" },
    { key: "ram", label: "RAM Memory" },
    { key: "storage", label: "Primary Storage" },
    { key: "psu", label: "Power Supply Unit (PSU)" },
  ];

  const compat = getCompatibilityPresentation(result?.compatibility);
  const totalBuildPrice = toPositiveFiniteNumber(result?.total_price_rm);
  const predictedFps = toFiniteNumber(result?.predicted_fps);
  const fps1pctLow = toFiniteNumber(result?.fps_1pct_low);
  const stabilityPct = toFiniteNumber(result?.frametime_stability_pct);
  const cpuTemp = toFiniteNumber(result?.cpu_temp_c);
  const gpuTemp = toFiniteNumber(result?.gpu_temp_c);
  const caseTemp = toFiniteNumber(result?.case_internal_temp_c);

  const checkBadgeClass = (status) => {
    if (status === "INCOMPATIBLE") return "bg-red-100 text-red-700 border-red-200";
    if (status === "UNVERIFIED") return "bg-sky-100 text-sky-800 border-sky-200";
    if (status === "WARNING") return "bg-amber-100 text-amber-800 border-amber-200";
    return "bg-emerald-100 text-emerald-700 border-emerald-200";
  };

  const thermalBadgeClass = !result?.thermal_status
    ? "bg-slate-100 text-slate-600"
    : result.thermal_status.includes("THROTTLING") || result.thermal_status.includes("CRITICAL")
      ? "bg-red-100 text-red-700"
      : result.thermal_status.toLowerCase().includes("high thermal")
        ? "bg-amber-100 text-amber-800"
        : "bg-emerald-100 text-emerald-700";

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      {/* 1. Main System Configurator & Telemetry Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left: Component Selection List */}
        <section className="lg:col-span-7 space-y-6">
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="font-bold text-slate-900 text-lg">System Configurator</h2>
                <p className="text-xs text-slate-500">Click any row to swap hardware</p>
              </div>
              <Link
                to="/optimize"
                className="text-xs font-bold text-emerald-600 hover:text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-lg border border-emerald-200"
              >
                Need Auto-Pick? →
              </Link>
            </div>

            <div className="divide-y divide-slate-100">
              {categories.map((cat) => {
                const currentId = build[cat.key];
                const rawItem = db[cat.key]?.[currentId];
                const item = rawItem || { name: "Select component..." };
                const pricing = formatPricingPresentation(rawItem || {});

                return (
                  <div
                    key={cat.key}
                    onClick={() => setActiveDrawer(cat.key)}
                    className="py-3.5 flex items-center justify-between cursor-pointer hover:bg-slate-50 px-2 rounded-xl transition"
                  >
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                        {cat.label}
                      </span>
                      <span className="font-bold text-slate-800 text-sm hover:text-emerald-600">
                        {item.name}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="text-right">
                        <span
                          className={`text-xs font-bold px-2.5 py-1 rounded block ${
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
                      <span className="text-slate-400 text-sm">→</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Right: Telemetry & Prediction Dashboard */}
        <section className="lg:col-span-5 space-y-6">
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5 sticky top-24">
            <div className="border-b border-slate-100 pb-3 flex items-center justify-between">
              <h3 className="font-bold text-slate-900 text-base">Physics Telemetry Dashboard</h3>
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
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
                    ? "SIMULATING..."
                    : "LETM + PIPELINE MODEL"}
              </span>
            </div>

            {simulationError && (
              <div className="bg-red-50 border border-red-200 rounded-xl p-3 text-red-700 text-xs space-y-1">
                <span className="font-bold block">Simulation Error (Stale Results Cleared)</span>
                <p className="text-[11px]">{simulationError}</p>
              </div>
            )}

            {/* Pricing Box */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-100">
              <div className="flex justify-between items-center">
                <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">
                  Estimated Build Total
                </span>
                {result?.pricing_source && (
                  <span className="text-[10px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                    {result.pricing_source}
                  </span>
                )}
              </div>
              <div className="text-3xl font-extrabold text-slate-900 mt-1">
                {totalBuildPrice !== null ? `RM ${totalBuildPrice.toFixed(2)}` : "Unavailable"}
              </div>
            </div>

            {/* Ambient Environment Toggle */}
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-100 space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                  Room Environment ({ambientTemp}°C)
                </span>
                <span className="text-[10px] text-slate-400 font-medium">
                  Ambient Delta Simulation
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setAmbientTemp(32.0)}
                  className={`py-2 px-3 text-xs font-bold rounded-lg border transition flex items-center justify-center gap-1.5 ${
                    ambientTemp >= 30
                      ? "bg-amber-50 border-amber-300 text-amber-900 shadow-sm"
                      : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  <span>☀️</span> Tropical Room (32°C)
                </button>
                <button
                  type="button"
                  onClick={() => setAmbientTemp(24.0)}
                  className={`py-2 px-3 text-xs font-bold rounded-lg border transition flex items-center justify-center gap-1.5 ${
                    ambientTemp < 30
                      ? "bg-sky-50 border-sky-300 text-sky-900 shadow-sm"
                      : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  <span>❄️</span> Air-Conditioned (24°C)
                </button>
              </div>
            </div>

            {/* Game & Resolution Selectors */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                  Target Game
                </label>
                <select
                  value={game}
                  onChange={(e) => setGame(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 text-xs font-bold rounded-lg p-2 outline-none"
                >
                  {GAMES.map((g) => (
                    <option key={g} value={g}>
                      {g}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                  Resolution
                </label>
                <select
                  value={res}
                  onChange={(e) => setRes(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 text-xs font-bold rounded-lg p-2 outline-none"
                >
                  {RESOLUTIONS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* FPS Gauge (Average + 1% Lows) */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-100 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs text-slate-400 font-semibold block">
                    Predicted Framerate
                  </span>
                  <span className="text-3xl font-black text-slate-900">
                    {predictedFps !== null ? predictedFps : "--"}{" "}
                    <span className="text-sm font-bold text-slate-400">FPS</span>
                  </span>
                </div>
                <div className="text-right">
                  <span className="text-xs text-slate-400 font-semibold block">
                    1% Low (Stability)
                  </span>
                  <span className="text-2xl font-black text-slate-700">
                    {fps1pctLow !== null ? fps1pctLow : "--"}{" "}
                    <span className="text-xs font-bold text-slate-400">FPS</span>
                  </span>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-slate-200 text-xs">
                <span className="text-slate-500 font-medium">
                  Frametime Consistency:{" "}
                  <strong className="text-slate-800">
                    {stabilityPct !== null ? `${stabilityPct}%` : "Unavailable"}
                  </strong>
                </span>
                <span
                  className={`font-bold px-2 py-0.5 rounded text-[11px] ${
                    !result?.bottleneck_status
                      ? "bg-slate-100 text-slate-600"
                      : result.bottleneck_status === "CPU Bottleneck"
                        ? "bg-red-100 text-red-700"
                        : "bg-emerald-100 text-emerald-700"
                  }`}
                >
                  {result?.bottleneck_status ||
                    (simulationStatus === "loading" ? "Checking..." : "Unavailable")}
                </span>
              </div>
            </div>

            {/* Temperatures (Analytical LETM Estimate) */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-100 space-y-3">
              <div className="flex justify-between items-center">
                <span className="text-xs text-slate-400 font-semibold uppercase tracking-wider">
                  Thermal Estimate (LETM)
                </span>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${thermalBadgeClass}`}>
                  {result?.thermal_status ||
                    (simulationStatus === "loading" ? "Checking..." : "Unavailable")}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">
                    CPU Est.
                  </span>
                  <span className="text-base font-black text-slate-800">
                    {cpuTemp !== null ? `${Math.round(cpuTemp)}°C` : "--"}
                  </span>
                </div>
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">
                    GPU Est.
                  </span>
                  <span className="text-base font-black text-slate-800">
                    {gpuTemp !== null ? `${Math.round(gpuTemp)}°C` : "--"}
                  </span>
                </div>
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">
                    Chassis Est.
                  </span>
                  <span className="text-base font-black text-slate-800">
                    {caseTemp !== null ? `${Math.round(caseTemp)}°C` : "--"}
                  </span>
                </div>
              </div>
            </div>

            {/* Explicit 4-State Compatibility Audit Panel */}
            <div className={`p-4 rounded-xl border space-y-2.5 ${compat.panelClass}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider">
                  Hardware Compatibility
                </span>
                <span
                  data-compatibility-status={compat.status}
                  className={`text-[10px] font-extrabold px-2 py-0.5 rounded border ${compat.badgeClass}`}
                >
                  {compat.status} • {compat.label}
                </span>
              </div>
              <p className="text-[11px] leading-relaxed">{compat.summary}</p>
              {compat.counts && (
                <div className="flex flex-wrap gap-2 text-[10px] font-semibold">
                  <span>Compatible: {compat.counts.compatible}</span>
                  <span>• Warning: {compat.counts.warning}</span>
                  <span>• Unverified: {compat.counts.unverified}</span>
                  <span>• Incompatible: {compat.counts.incompatible}</span>
                </div>
              )}
              {compat.nonCompatibleChecks.length > 0 && (
                <ul className="space-y-1.5 pt-1 border-t border-black/10 text-[11px]">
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
            </div>

            {/* Algorithmic Derivation & Latency Drawer (Academic Transparency) */}
            {(() => {
              const t = result?.telemetry || result?.algorithmic_telemetry;
              const tGpu = toFiniteNumber(t?.pipeline_latencies_ms?.t_gpu ?? result?.t_gpu_ms);
              const tCpu = toFiniteNumber(t?.pipeline_latencies_ms?.t_cpu ?? result?.t_cpu_ms);
              const tSync = toFiniteNumber(t?.pipeline_latencies_ms?.t_sync);
              const tPipe = toFiniteNumber(
                t?.pipeline_latencies_ms?.t_pipeline_base ?? result?.t_frame_ms
              );
              const vramMult = toFiniteNumber(t?.active_penalties?.vram_avg_multiplier);
              const ramMult = toFiniteNumber(t?.active_penalties?.ram_channel_multiplier);
              const thermalMult = toFiniteNumber(t?.active_penalties?.thermal_clock_multiplier);
              const validPositiveFps = toPositiveFiniteNumber(result?.predicted_fps);

              return (
                <div className="border border-slate-200 rounded-xl bg-white overflow-hidden shadow-sm text-xs">
                  <button
                    type="button"
                    onClick={() => setShowDerivation(!showDerivation)}
                    className="w-full flex justify-between items-center p-3.5 bg-slate-50 hover:bg-slate-100 transition text-slate-800 font-bold"
                  >
                    <span className="flex items-center gap-2">
                      <span className="text-emerald-600 font-mono text-sm">ƒ(x)</span>
                      <span>Inspect Algorithmic Frame-Time Derivation</span>
                    </span>
                    <span className="text-slate-400">{showDerivation ? "Hide ▲" : "Inspect ▼"}</span>
                  </button>

                  {showDerivation && (
                    <div className="p-4 space-y-4 border-t border-slate-200 text-slate-600 bg-white">
                      {/* Latency Pipeline */}
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                          1. Asynchronous Frame-Time Pipeline (Pre-Penalty)
                        </span>
                        <div className="grid grid-cols-4 gap-1.5 text-center font-mono">
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">t_GPU</span>
                            <span className="text-xs font-bold text-emerald-600">
                              {tGpu !== null ? `${tGpu}ms` : "--"}
                            </span>
                          </div>
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">t_CPU</span>
                            <span className="text-xs font-bold text-sky-600">
                              {tCpu !== null ? `${tCpu}ms` : "--"}
                            </span>
                          </div>
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">t_sync</span>
                            <span className="text-xs font-bold text-slate-600">
                              {tSync !== null ? `${tSync}ms` : "--"}
                            </span>
                          </div>
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">Stage</span>
                            <span className="text-[10px] font-bold text-amber-600 font-sans">
                              {t?.pipeline_latencies_ms?.dominant_stage ??
                                (result?.bottleneck_status || "--")}
                            </span>
                          </div>
                        </div>
                        <p className="text-[10px] text-slate-400 mt-1 font-mono">
                          t_pipeline = max(t_GPU, t_CPU) + t_sync ={" "}
                          {tPipe !== null ? `${tPipe}ms` : "--"} (
                          {t?.unconstrained_base_fps ?? "--"} unthrottled FPS)
                        </p>
                      </div>

                      {/* Penalties Applied */}
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                          2. Heuristic Penalty Multipliers Applied
                        </span>
                        <div className="grid grid-cols-3 gap-1.5 text-center font-mono">
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">
                              VRAM Paging
                            </span>
                            <span className="text-xs font-bold text-slate-700">
                              {vramMult !== null ? `${vramMult}x` : "--"}
                            </span>
                          </div>
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">
                              RAM Bus
                            </span>
                            <span className="text-xs font-bold text-slate-700">
                              {ramMult !== null ? `${ramMult}x` : "--"}
                            </span>
                          </div>
                          <div className="p-2 bg-slate-50 rounded-lg border border-slate-100">
                            <span className="text-[9px] text-slate-400 font-sans block">
                              Thermal Clock
                            </span>
                            <span className="text-xs font-bold text-slate-700">
                              {thermalMult !== null ? `${thermalMult}x` : "--"}
                            </span>
                          </div>
                        </div>
                        <p className="text-[10px] text-slate-400 mt-1 font-mono">
                          Effective Frame Time:{" "}
                          {validPositiveFps !== null
                            ? `1000 / ${validPositiveFps} FPS = ${(1000 / validPositiveFps).toFixed(2)}ms`
                            : "Unavailable"}
                        </p>
                      </div>

                      {/* Thermal Assumptions */}
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-[10px] space-y-1">
                        <div className="font-bold text-slate-700">
                          Thermal Heuristic Assumptions (LETM):
                        </div>
                        <div className="text-slate-500">
                          Total Case Dissipation: {t?.thermal_assumptions?.total_watts_in_case ?? "--"}
                          W • Chassis Equilibrium: +
                          {t?.thermal_assumptions?.internal_air_delta_c ?? "--"}°C above{" "}
                          {ambientTemp}°C ambient.
                        </div>
                        <div className="text-amber-700 font-semibold italic">
                          Positioning: Analytical Lumped-Element Model (Not experimentally
                          calibrated with laboratory thermocouples).
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })()}

            {/* Warnings */}
            {result?.warnings?.length > 0 && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-amber-900 text-xs space-y-1">
                <span className="font-bold block">Simulation &amp; Compatibility Notices:</span>
                <ul className="list-disc list-inside space-y-0.5 text-[11px]">
                  {result.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Action Links */}
            <div className="space-y-2">
              <Link
                to="/diagnostics"
                className="block text-center w-full bg-slate-900 hover:bg-slate-800 text-white font-bold py-3 px-4 rounded-xl text-xs transition shadow-sm"
              >
                View Full Diagnostic &amp; MCDM Report →
              </Link>
              <Link
                to="/energy"
                className="block text-center w-full bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 font-bold py-2.5 px-4 rounded-xl text-xs transition shadow-sm flex items-center justify-center gap-2"
              >
                <span>⚡</span>
                <span>View TNB Monthly Electric Bill &amp; Carbon Impact →</span>
              </Link>

              <button
                onClick={handleExportBOM}
                disabled={isBomLoading}
                className="block text-center w-full bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white font-bold py-3 px-4 rounded-xl text-xs transition shadow-sm"
              >
                {isBomLoading
                  ? "Generating Official Receipt..."
                  : "📄 Export Bill of Materials (BOM) Receipt"}
              </button>
              <button
                onClick={handleCopyShareLink}
                className={`block text-center w-full font-bold py-2.5 px-4 rounded-xl text-xs border transition shadow-sm flex items-center justify-center gap-2 ${
                  copiedLink
                    ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                    : "bg-white hover:bg-slate-50 border-slate-200 text-slate-700"
                }`}
              >
                <span>{copiedLink ? "✓" : "🔗"}</span>
                <span>{copiedLink ? "Link Copied to Clipboard!" : "Share Build Permalink"}</span>
              </button>
            </div>

            {/* Direct Marketplace Links */}
            <div className="pt-3 border-t border-slate-200 space-y-2">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block text-center">
                Direct Retail Purchasing Channels
              </span>
              {(() => {
                const selectedGpu = db.gpu?.[build.gpu];
                const gpuQueryName =
                  typeof selectedGpu?.name === "string" ? selectedGpu.name.trim() : "";

                if (selectedGpu?.is_reference_only) {
                  return (
                    <div className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2.5 text-center font-medium">
                      Reference benchmark GPU only — select a retail GPU SKU to enable marketplace
                      links.
                    </div>
                  );
                }

                if (!selectedGpu || !gpuQueryName) {
                  return (
                    <div className="text-[11px] text-slate-500 bg-slate-50 border border-slate-200 rounded-lg p-2.5 text-center font-medium">
                      Marketplace search links unavailable — select a valid retail GPU SKU.
                    </div>
                  );
                }

                const encodedGpuQuery = encodeURIComponent(gpuQueryName);
                return (
                  <div className="grid grid-cols-2 gap-2">
                    <a
                      href={`https://shopee.com.my/search?keyword=${encodedGpuQuery}`}
                      target="_blank"
                      rel="noreferrer"
                      className="bg-[#ee4d2d] hover:bg-[#d74325] text-white text-xs font-bold py-2 rounded-lg text-center transition shadow-sm"
                    >
                      Buy on Shopee →
                    </a>
                    <a
                      href={`https://www.lazada.com.my/catalog/?q=${encodedGpuQuery}`}
                      target="_blank"
                      rel="noreferrer"
                      className="bg-[#0f146d] hover:bg-[#0b0f54] text-white text-xs font-bold py-2 rounded-lg text-center transition shadow-sm"
                    >
                      Buy on Lazada →
                    </a>
                  </div>
                );
              })()}
            </div>
          </div>
        </section>
      </div>

      {/* 2. Verification Dashboard Callout Card */}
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
