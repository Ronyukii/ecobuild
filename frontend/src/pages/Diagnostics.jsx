import "react";
import { Link } from "react-router-dom";
import { buildDiagnosticsViewModel } from "../utils/uiStateHelpers";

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
    <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
      <div className="flex items-center justify-between border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900">Explainable Hardware Diagnostics</h2>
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* CPU-GPU Pipeline Synergy Card */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4 hover:shadow-md transition">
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
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4 hover:shadow-md transition">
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
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3 md:col-span-2">
          <div className="flex justify-between items-center border-b border-slate-100 pb-2">
            <h3 className="font-bold text-sm text-slate-900">Video Memory (VRAM) Assessment</h3>
            <span className={`text-xs font-bold px-2 py-0.5 rounded ${vm.vramAssessment.badgeClass}`}>
              {vm.vramAssessment.label}
            </span>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">{vm.vramAssessment.detail}</p>
        </div>

        {/* Analytical Thermal Model (LETM) Disclosure Card */}
        <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 text-xs text-slate-500 space-y-1.5 md:col-span-2">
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
      </div>
    </div>
  );
}
