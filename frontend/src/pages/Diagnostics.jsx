import "react";
import { Link } from "react-router-dom";
import {
  buildDiagnosticsViewModel,
  toFiniteNumber,
  toPositiveFiniteNumber,
} from "../utils/uiStateHelpers";

export default function Diagnostics({
  build = {},
  db = {},
  result = null,
  ambientTemp = 30,
  simulationStatus = "idle",
  simulationError = null,
}) {
  const cpu = db.cpu?.[build.cpu] || {};
  const gpu = db.gpu?.[build.gpu] || {};
  const cooler = db.cooler?.[build.cooler] || {};
  const cs = db.case?.[build.case] || {};

  const cpuName = cpu.name || build.cpu || "Selected CPU";
  const gpuName = gpu.name || build.gpu || "Selected GPU";
  const coolerName = cooler.name || build.cooler || "Selected Cooler";
  const caseName = cs.name || build.case || "Selected Case";

  const vm = buildDiagnosticsViewModel(result);

  const telemetry = result?.telemetry || result?.algorithmic_telemetry || null;
  const inputs = telemetry?.inputs || null;
  const latencies = telemetry?.pipeline_latencies_ms || null;
  const penalties = telemetry?.active_penalties || null;
  const finals = telemetry?.final_outputs || null;
  const thermalMeta = telemetry?.thermal_assumptions || null;

  const gpuScore = toFiniteNumber(inputs?.gpu_score);
  const cpuScore = toFiniteNumber(inputs?.cpu_score);
  const gpuVramGb = toFiniteNumber(inputs?.gpu_vram_gb);
  const ramChannels = toFiniteNumber(inputs?.ram_channels);
  const caseAirflow = toFiniteNumber(inputs?.case_airflow_coef ?? cs.airflow_coef);

  const cpuTdp = toFiniteNumber(cpu.tdp_watts);
  const gpuTdp = toFiniteNumber(gpu.tdp_watts);
  const coolerMaxTdp = toFiniteNumber(cooler.max_tdp ?? cooler.max_tdp_watts ?? cooler.tdp_rating);

  const tGpu = toFiniteNumber(latencies?.t_gpu ?? result?.t_gpu_ms);
  const tCpu = toFiniteNumber(latencies?.t_cpu ?? result?.t_cpu_ms);
  const tSync = toFiniteNumber(latencies?.t_sync);
  const tPipe = toFiniteNumber(latencies?.t_pipeline_base ?? result?.t_frame_ms);
  const dominantStage = latencies?.dominant_stage ?? result?.bottleneck_status ?? null;
  const baseFps = toFiniteNumber(telemetry?.unconstrained_base_fps);

  const vramMult = toFiniteNumber(penalties?.vram_avg_multiplier);
  const vramLowMult = toFiniteNumber(penalties?.vram_1pct_multiplier);
  const thermalMult = toFiniteNumber(penalties?.thermal_clock_multiplier);
  const ramMult = toFiniteNumber(penalties?.ram_channel_multiplier);
  const ramStutterMult = toFiniteNumber(penalties?.ram_stutter_multiplier);
  const bottleneckStutter = toFiniteNumber(penalties?.bottleneck_stutter_penalty);

  const predictedAvgFps = toFiniteNumber(finals?.predicted_avg_fps ?? result?.predicted_fps);
  const validPositiveAvgFps = toPositiveFiniteNumber(predictedAvgFps);
  const effectiveFrameMs =
    toFiniteNumber(finals?.effective_frame_time_ms ?? result?.effective_frame_time_ms) ??
    (validPositiveAvgFps !== null ? Number((1000 / validPositiveAvgFps).toFixed(2)) : null);
  const predicted1pctLow = toFiniteNumber(finals?.predicted_1pct_low_fps ?? result?.fps_1pct_low);

  const totalCaseWatts = toFiniteNumber(thermalMeta?.total_watts_in_case);
  const chassisConductance = toFiniteNumber(thermalMeta?.chassis_conductance_w_per_c) ?? 22.0;
  const caseAirDelta = toFiniteNumber(thermalMeta?.internal_air_delta_c);
  const cpuJunctionRise = toFiniteNumber(thermalMeta?.cpu_junction_rise_c);
  const gpuJunctionRise = toFiniteNumber(thermalMeta?.gpu_junction_rise_c);

  const isCpuHot =
    (vm.cpuTempC !== null && vm.cpuTempC > 90) ||
    Boolean(vm.thermalStatus && vm.thermalStatus.includes("CPU"));
  const isGpuHot =
    (vm.gpuTempC !== null && vm.gpuTempC > 86) ||
    Boolean(vm.thermalStatus && vm.thermalStatus.includes("GPU"));

  let thermalAlertMessage;
  if (vm.cpuTempC === null || vm.gpuTempC === null) {
    thermalAlertMessage =
      "Analytical temperature estimates are unavailable because simulation thermal telemetry is missing.";
  } else if (vm.isThermalWarning) {
    if (isCpuHot && isGpuHot) {
      thermalAlertMessage = `Thermal Alert (${vm.thermalStatus}): Analytical estimate indicates elevated CPU (${Math.round(vm.cpuTempC)}°C under ${coolerName}) and GPU (${Math.round(vm.gpuTempC)}°C for ${gpuName}) temperatures inside ${caseName} at ${ambientTemp}°C ambient.`;
    } else if (isCpuHot) {
      thermalAlertMessage = `Thermal Alert (${vm.thermalStatus}): Analytical estimate indicates elevated CPU temperature (${Math.round(vm.cpuTempC)}°C) under ${coolerName} inside ${caseName} at ${ambientTemp}°C ambient.`;
    } else if (isGpuHot) {
      thermalAlertMessage = `Thermal Alert (${vm.thermalStatus}): Analytical estimate indicates elevated GPU temperature (${Math.round(vm.gpuTempC)}°C) for ${gpuName} inside ${caseName} at ${ambientTemp}°C ambient — review case airflow and GPU power load.`;
    } else {
      thermalAlertMessage = `Thermal Alert (${vm.thermalStatus}): Analytical estimate indicates elevated thermal load (CPU ${Math.round(vm.cpuTempC)}°C, GPU ${Math.round(vm.gpuTempC)}°C) inside ${caseName} at ${ambientTemp}°C ambient.`;
    }
  } else {
    thermalAlertMessage = `Analytical estimate within limits: LETM convection model projects temperatures below throttle ceilings inside ${caseName} at ${ambientTemp}°C ambient (not physically measured).`;
  }

  const bottleneckBadgeClass = !vm.bottleneckStatus
    ? "bg-slate-100 text-slate-600"
    : vm.bottleneckPct !== null && vm.bottleneckPct > 0
      ? "bg-red-100 text-red-700"
      : "bg-emerald-100 text-emerald-700";

  const thermalBadgeClass =
    vm.thermalTone === "red"
      ? "bg-red-100 text-red-700"
      : vm.thermalTone === "amber"
        ? "bg-amber-100 text-amber-800"
        : vm.thermalTone === "emerald"
          ? "bg-emerald-100 text-emerald-700"
          : "bg-slate-100 text-slate-600";

  return (
    <div className="max-w-5xl mx-auto px-3 sm:px-4 py-6 sm:py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900">
            Explainable Hardware Diagnostics
          </h2>
          <p className="text-xs text-slate-500">
            Analytical Heuristic &amp; LETM Telemetry • Ambient Baseline: {ambientTemp}°C
          </p>
        </div>
        <Link
          to="/builder"
          className="text-xs font-bold text-slate-600 hover:text-slate-900 bg-white border border-slate-200 px-3 py-1.5 rounded-lg shadow-sm"
        >
          ← Back to Builder
        </Link>
      </div>

      {simulationError && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-2xl p-4 text-xs space-y-1">
          <p className="font-bold">Simulation Request Failed — Diagnostics Unavailable</p>
          <p>{simulationError}</p>
        </div>
      )}

      {!simulationError && !result && (
        <div className="bg-slate-100 border border-slate-200 text-slate-700 rounded-2xl p-4 text-xs">
          {simulationStatus === "loading"
            ? "Running hardware simulation for the current configuration..."
            : "Diagnostic telemetry is unavailable until a valid simulation completes."}
        </div>
      )}

      {/* Top High-Level Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* CPU-GPU Pipeline Synergy Card */}
        <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4 hover:shadow-md transition">
          <div className="flex justify-between items-center border-b border-slate-100 pb-3">
            <h3 className="font-bold text-sm text-slate-900">CPU-GPU Pipeline Synergy</h3>
            <span className={`text-xs font-bold px-2 py-0.5 rounded ${bottleneckBadgeClass}`}>
              {vm.bottleneckStatus ?? "Unavailable"}
            </span>
          </div>

          <div className="space-y-1">
            <div className="flex justify-between text-xs font-semibold text-slate-500">
              <span>GPU Pipeline Saturation</span>
              <span>{vm.gpuSaturationPct !== null ? `${vm.gpuSaturationPct}%` : "Unavailable"}</span>
            </div>
            <div className="w-full bg-slate-100 h-2.5 rounded-full overflow-hidden">
              <div
                className={`h-full ${
                  vm.gpuSaturationPct === null
                    ? "bg-slate-300"
                    : vm.bottleneckPct > 0
                      ? "bg-red-500"
                      : "bg-emerald-500"
                } transition-all duration-700`}
                style={{
                  width:
                    vm.gpuSaturationPct !== null ? `${Math.max(10, vm.gpuSaturationPct)}%` : "0%",
                }}
              ></div>
            </div>
          </div>

          <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 text-xs text-slate-600 space-y-1">
            <p>
              <strong>Frametime Stability:</strong>{" "}
              {vm.frametimeStabilityPct !== null ? `${vm.frametimeStabilityPct}%` : "Unavailable"}
            </p>
            <p>
              {!result || vm.bottleneckPct === null
                ? "Pipeline synergy and 1% low stability cannot be evaluated until a valid simulation completes."
                : vm.bottleneckPct > 0
                  ? `${cpuName} creates an estimated ${vm.bottleneckPct}% bottleneck on ${gpuName}. Estimated 1% low framerate drops to ${vm.fps1pctLow !== null ? `${vm.fps1pctLow} FPS` : "Unavailable"}.`
                  : `Balanced throughput estimate: ${cpuName} keeps frame queues supplied for ${gpuName}.`}
            </p>
          </div>
        </div>

        {/* Analytical Thermal Headroom Card */}
        <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4 hover:shadow-md transition">
          <div className="flex justify-between items-center border-b border-slate-100 pb-3">
            <div>
              <h3 className="font-bold text-sm text-slate-900">Dual Thermal Headroom</h3>
              <span className="text-[10px] font-medium text-slate-400">
                Analytical LETM Estimate (Not Measured)
              </span>
            </div>
            <span className={`text-xs font-bold px-2 py-0.5 rounded ${thermalBadgeClass}`}>
              {vm.thermalStatus ?? "Unavailable"}
            </span>
          </div>

          <div className="space-y-1">
            <div className="flex justify-between text-xs font-semibold text-slate-500">
              <span>Estimated CPU Temp / Throttle Ceiling</span>
              <span>
                {vm.cpuTempC !== null ? `${Math.round(vm.cpuTempC)}°C / 90°C` : "Unavailable / 90°C"}
              </span>
            </div>
            <div className="w-full bg-slate-100 h-2.5 rounded-full overflow-hidden relative">
              <div
                className={`h-full ${
                  vm.cpuTempC === null
                    ? "bg-slate-300"
                    : vm.cpuTempC > 90
                      ? "bg-red-500"
                      : "bg-amber-500"
                } transition-all duration-700`}
                style={{
                  width: vm.cpuTempC !== null ? `${Math.min(100, (vm.cpuTempC / 100) * 100)}%` : "0%",
                }}
              ></div>
            </div>
          </div>

          <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 text-xs text-slate-600 space-y-1">
            <p>
              <strong>GPU Temp (Est.):</strong>{" "}
              {vm.gpuTempC !== null ? `${Math.round(vm.gpuTempC)}°C` : "Unavailable"} •{" "}
              <strong>Internal Case Air (Est.):</strong>{" "}
              {vm.caseInternalTempC !== null ? `${Math.round(vm.caseInternalTempC)}°C` : "Unavailable"}
            </p>
            <p>{thermalAlertMessage}</p>
          </div>
        </div>

        {/* VRAM Capacity & Texture Memory Card */}
        <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3 md:col-span-2">
          <div className="flex justify-between items-center border-b border-slate-100 pb-2">
            <h3 className="font-bold text-sm text-slate-900">Video Memory (VRAM) Assessment</h3>
            <span className={`text-xs font-bold px-2 py-0.5 rounded ${vm.vramAssessment.badgeClass}`}>
              {vm.vramAssessment.label}
            </span>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">{vm.vramAssessment.detail}</p>
        </div>
      </div>

      {/* Technical Section 1: Backend FPS Prediction Engine Architecture */}
      <section
        data-testid="diagnostics-fps-engine"
        className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-sm space-y-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="space-y-1">
            <span className="inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-mono">
              real_engine.calculate_heuristic_performance()
            </span>
            <h3 className="text-base sm:text-lg font-extrabold text-slate-900">
              Backend FPS Prediction Engine — Decoupled Dual-Pipeline Model
            </h3>
            <p className="text-xs text-slate-500">
              Mathematical frame-time arbitration (`t_frame = max(t_CPU, t_GPU) + t_sync`),
              non-linear resolution elasticity, and 1% low stability synthesis.
            </p>
          </div>
          <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-slate-100 border border-slate-200 text-slate-700">
            {inputs?.game_name && inputs?.resolution
              ? `${inputs.game_name} • ${inputs.resolution}`
              : "Awaiting Simulation"}
          </span>
        </div>

        {/* Live Engine Input Parameters Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              GPU Benchmark Index
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {gpuScore !== null ? gpuScore.toLocaleString() : "Unavailable"}
            </span>
            <span className="text-[10px] text-slate-400 block">Ref anchor: 18,000</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              CPU Benchmark Index
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {cpuScore !== null ? cpuScore.toLocaleString() : "Unavailable"}
            </span>
            <span className="text-[10px] text-slate-400 block">Ref anchor: 42,000</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              VRAM &amp; RAM Topology
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {gpuVramGb !== null ? `${gpuVramGb} GB` : "Unavailable"} •{" "}
              {ramChannels !== null ? `${ramChannels}-Ch` : "--"}
            </span>
            <span className="text-[10px] text-slate-400 block">Bus width &amp; paging budget</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              Dominant Pipeline Stage
            </span>
            <span className="text-sm font-black text-slate-900">
              {dominantStage ?? "Unavailable"}
            </span>
            <span className="text-[10px] text-slate-400 block">
              15% latency hysteresis rule
            </span>
          </div>
        </div>

        {/* 6 Technical FPS Pipeline Stages */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
          {/* Stage 1 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                1. Workload Resolution Elasticity (res_scale)
              </h4>
              <span className="text-[10px] font-mono font-bold text-slate-600 bg-white px-2 py-0.5 rounded border border-slate-200">
                Target: {inputs?.resolution ?? "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>1080p: res_scale = 1.00</div>
              <div>1440p: res_scale = 0.72 + (0.18 × cpu_sensitivity)</div>
              <div>4K: res_scale = 0.44 + (0.12 × cpu_sensitivity)</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Couples pixel count scaling to each engine&apos;s CPU sensitivity factor (range{" "}
              <span className="font-mono">0.28–0.85</span>): GPU-heavy AAA titles lose ~23–25%
              throughput stepping to 1440p and ~51–53% at 4K, whereas CPU-bound esports engines drop
              less sharply.
            </p>
          </div>

          {/* Stage 2 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-emerald-700">
                2. Non-Linear GPU Pipeline Latency (t_GPU)
              </h4>
              <span className="text-[10px] font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                t_GPU = {tGpu !== null ? `${tGpu} ms` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>FPS_GPU = gpu_anchor × (gpu_score / 18000)^α × res_scale</div>
              <div>t_GPU = 1000 / max(1.0, FPS_GPU)</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Applies resolution-specific power-law elasticity constants:{" "}
              <span className="font-mono font-semibold">α(1080p)=0.88</span>,{" "}
              <span className="font-mono font-semibold">α(1440p)=0.95</span>,{" "}
              <span className="font-mono font-semibold">α(4K)=1.00</span> against an RTX 4070
              Time Spy anchor of <span className="font-mono">18,000</span>.
            </p>
          </div>

          {/* Stage 3 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-sky-700">
                3. CPU &amp; Memory Channel Pipeline (t_CPU)
              </h4>
              <span className="text-[10px] font-mono font-bold text-sky-700 bg-sky-50 px-2 py-0.5 rounded border border-sky-200">
                t_CPU = {tCpu !== null ? `${tCpu} ms` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>M_RAM = 1.00 (ch ≥ 2) or 1.00 − (0.14 × s)</div>
              <div>FPS_CPU = cpu_anchor × (cpu_score / 42000)^0.78 × M_RAM</div>
              <div>t_CPU = 1000 / max(1.0, FPS_CPU)</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Resolution-invariant draw-call, physics, and AI simulation stage normalized to a
              Ryzen 7 7800X3D reference (<span className="font-mono">42,000</span>) with{" "}
              <span className="font-mono">0.78</span> sub-linear scaling. Live RAM multiplier:{" "}
              <span className="font-mono font-bold">
                {ramMult !== null ? `${ramMult}×` : "Unavailable"}
              </span>
              .
            </p>
          </div>

          {/* Stage 4 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-amber-800">
                4. Asynchronous Pipeline Arbitration (t_pipeline)
              </h4>
              <span className="text-[10px] font-mono font-bold text-amber-800 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                t_pipeline = {tPipe !== null ? `${tPipe} ms` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>t_pipeline = max(t_GPU, t_CPU) + t_sync (t_sync = {tSync ?? "0.5"} ms)</div>
              <div>FPS_base = 1000 / t_pipeline</div>
              <div>CPU Bottleneck if t_CPU &gt; 1.15 × t_GPU</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Models parallel CPU/GPU execution: frame period is bounded by the slower stage plus
              fixed driver/sync overhead. Current unconstrained base speed:{" "}
              <span className="font-mono font-bold">
                {baseFps !== null ? `${baseFps} FPS` : "Unavailable"}
              </span>
              .
            </p>
          </div>

          {/* Stage 5 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                5. VRAM Paging &amp; Thermal Derating → Final FPS
              </h4>
              <span className="text-[10px] font-mono font-bold text-slate-900 bg-white px-2 py-0.5 rounded border border-slate-200">
                Final = {predictedAvgFps !== null ? `${predictedAvgFps} FPS` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>M_VRAM_avg = max(0.75, 1.0 − 0.055 × max(0, demand − VRAM))</div>
              <div>FPS_avg = FPS_base × M_VRAM_avg × M_thermal</div>
              <div>t_eff = 1000 / max(1.0, FPS_avg)</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Evaluated multipliers — VRAM Avg:{" "}
              <span className="font-mono font-bold">
                {vramMult !== null ? `${vramMult}×` : "Unavailable"}
              </span>{" "}
              (0.75× floor), Thermal Clock:{" "}
              <span className="font-mono font-bold">
                {thermalMult !== null ? `${thermalMult}×` : "Unavailable"}
              </span>
              , Effective Frame Time:{" "}
              <span className="font-mono font-bold">
                {effectiveFrameMs !== null ? `${effectiveFrameMs} ms` : "Unavailable"}
              </span>
              .
            </p>
          </div>

          {/* Stage 6 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                6. 1% Low Micro-Stutter Stability Model
              </h4>
              <span className="text-[10px] font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                1% Low = {predicted1pctLow !== null ? `${predicted1pctLow} FPS` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>M_stutter = min(1.0, t_GPU / max(0.1, t_CPU))^1.4</div>
              <div>M_VRAM_1% = max(0.55, 1.0 − 0.13 × ΔVRAM)</div>
              <div>FPS_1% = FPS_avg × R_base1% × M_stutter × M_VRAM_1% × M_RAM_1%</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Amplifies frame-time variance from CPU starvation (<span className="font-mono">^1.4</span>
              ), PCIe VRAM spillover (0.55× floor), and single-channel DDR bottlenecks (
              <span className="font-mono">0.22×s</span>). Live terms:{" "}
              <span className="font-mono font-semibold">
                M_stutter={bottleneckStutter !== null ? `${bottleneckStutter}×` : "--"}
              </span>
              ,{" "}
              <span className="font-mono font-semibold">
                M_VRAM_1%={vramLowMult !== null ? `${vramLowMult}×` : "--"}
              </span>
              ,{" "}
              <span className="font-mono font-semibold">
                M_RAM_1%={ramStutterMult !== null ? `${ramStutterMult}×` : "--"}
              </span>
              .
            </p>
          </div>
        </div>
      </section>

      {/* Technical Section 2: Backend Thermal Prediction Engine (LETM) */}
      <section
        data-testid="diagnostics-thermal-engine"
        className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-sm space-y-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="space-y-1">
            <span className="inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-mono">
              real_engine.calculate_lumped_thermals()
            </span>
            <h3 className="text-base sm:text-lg font-extrabold text-slate-900">
              Backend Thermal Prediction Engine — Dual-Source Lumped-Element Thermal Model (LETM)
            </h3>
            <p className="text-xs text-slate-500">
              Multi-chamber steady-state heat convection model solving chassis air rise and dual
              silicon junction temperatures via Ohm&apos;s Law of Heat (`ΔT = Q · R_th`).
            </p>
          </div>
          <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800">
            Uncalibrated Analytical Heuristic
          </span>
        </div>

        {/* Live Thermal Parameters Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              Heat Sources (TDP)
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {cpuTdp ?? "--"}W + {gpuTdp ?? "--"}W
            </span>
            <span className="text-[10px] text-slate-400 block">+ 35.0 W auxiliary board</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              Total Case Heat (Q_total)
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {totalCaseWatts !== null ? `${totalCaseWatts} W` : "Unavailable"}
            </span>
            <span className="text-[10px] text-slate-400 block">
              Conductance: {chassisConductance} W/°C
            </span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              Cooler &amp; Airflow (k_air)
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {coolerMaxTdp ?? "--"}W • {caseAirflow ?? "--"}×
            </span>
            <span className="text-[10px] text-slate-400 block">
              Ambient baseline: {ambientTemp}°C
            </span>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              Thermal Clock Multiplier
            </span>
            <span className="text-sm font-black font-mono text-slate-900">
              {thermalMult !== null ? `${thermalMult}×` : "Unavailable"}
            </span>
            <span className="text-[10px] text-slate-400 block">
              Status: {vm.thermalStatus ?? "Unavailable"}
            </span>
          </div>
        </div>

        {/* 4 Technical LETM Stages */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
          {/* LETM Stage 1 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                1. Lumped Chassis Heat Load (Q_total)
              </h4>
              <span className="text-[10px] font-mono font-bold text-slate-700 bg-white px-2 py-0.5 rounded border border-slate-200">
                {totalCaseWatts !== null ? `${totalCaseWatts} W` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words">
              Q_total = TDP_CPU + TDP_GPU + 35.0 W
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Sums rated CPU TDP, GPU TBP/TDP, and a constant <span className="font-mono">35.0 W</span>{" "}
              lumped auxiliary dissipation representing motherboard VRMs, chipset, DDR memory, and
              NVMe controller heat inside the enclosure.
            </p>
          </div>

          {/* LETM Stage 2 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                2. Internal Chassis Convection (T_case)
              </h4>
              <span className="text-[10px] font-mono font-bold text-slate-700 bg-white px-2 py-0.5 rounded border border-slate-200">
                {vm.caseInternalTempC !== null ? `${vm.caseInternalTempC}°C` : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>ΔT_case = (Q_total / {chassisConductance} W/°C) / max(0.1, k_air)</div>
              <div>T_case = T_ambient + ΔT_case</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Models chamber air temperature rise using an effective chassis conductance of{" "}
              <span className="font-mono">{chassisConductance} W/°C</span> divided by the case
              airflow coefficient <span className="font-mono">k_air</span>. Live rise:{" "}
              <span className="font-mono font-bold">
                {caseAirDelta !== null ? `+${caseAirDelta}°C` : "Unavailable"}
              </span>{" "}
              above {ambientTemp}°C ambient.
            </p>
          </div>

          {/* LETM Stage 3 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                3. Dual-Chamber Junction Rises (T_CPU, T_GPU)
              </h4>
              <span className="text-[10px] font-mono font-bold text-slate-700 bg-white px-2 py-0.5 rounded border border-slate-200">
                {vm.cpuTempC !== null && vm.gpuTempC !== null
                  ? `${vm.cpuTempC}°C / ${vm.gpuTempC}°C`
                  : "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>ΔT_CPU = (TDP_CPU / max(1.0, Cooler_Max_TDP)) × 38.0°C</div>
              <div>T_CPU = T_case + ΔT_CPU</div>
              <div>ΔT_GPU = (TDP_GPU / 280.0 W) × 32.0°C; T_GPU = T_case + ΔT_GPU</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Couples both dies to heated internal chassis air (<span className="font-mono">T_case</span>
              ) rather than external room ambient. Evaluated rises: CPU{" "}
              <span className="font-mono font-bold">
                {cpuJunctionRise !== null ? `+${cpuJunctionRise}°C` : "Unavailable"}
              </span>{" "}
              • GPU{" "}
              <span className="font-mono font-bold">
                {gpuJunctionRise !== null ? `+${gpuJunctionRise}°C` : "Unavailable"}
              </span>
              .
            </p>
          </div>

          {/* LETM Stage 4 */}
          <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                4. Throttle Ceilings &amp; Boost-Clock Derating
              </h4>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${thermalBadgeClass}`}>
                {vm.thermalStatus ?? "Unavailable"}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 break-words space-y-0.5">
              <div>If T_CPU &gt; 90.0°C: M *= max(0.70, 1.0 − 0.025 × (T_CPU − 90.0))</div>
              <div>If T_GPU &gt; 86.0°C: M *= max(0.75, 1.0 − 0.020 × (T_GPU − 86.0))</div>
              <div>Warn (no derate): T_CPU &gt; 80.0°C or T_GPU &gt; 78.0°C</div>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              Above silicon limits (90°C CPU / 86°C GPU), boost-clock multipliers scale down
              smoothly (floors <span className="font-mono">0.70×</span> CPU,{" "}
              <span className="font-mono">0.75×</span> GPU) and feed directly into{" "}
              <span className="font-mono">FPS_avg</span>. Transitions:{" "}
              <span className="font-mono">Stable → High Thermal Load → THROTTLING → CRITICAL</span>.
            </p>
          </div>
        </div>
      </section>

      {/* Analytical Thermal Model (LETM) Disclosure Card */}
      <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 sm:p-5 text-xs text-slate-500 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-amber-500"></span>
            <p className="font-semibold text-slate-700">Analytical Thermal Model Disclosure</p>
          </div>
          <p className="leading-relaxed">
            Operating and exhaust temperatures are theoretical estimates calculated using an analytical
            Lumped-Element Thermal Model (LETM) from manufacturer TDP ratings, cooler rated thermal
            capacities, and chassis airflow constants at a {ambientTemp}°C tropical ambient. They are
            not physical thermocouple measurements and have not been empirically calibrated in a
            thermal chamber.
          </p>
        </div>
        <Link
          to="/validation"
          className="shrink-0 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition text-center whitespace-nowrap"
        >
          View Accuracy &amp; Provenance →
        </Link>
      </div>
    </div>
  );
}
