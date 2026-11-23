/**
 * frontend/src/utils/uiStateHelpers.js
 *
 * Pure state, formatting, compatibility, pricing, diagnostics, and energy helpers
 * ensuring EcoBuild never fabricates missing telemetry, specifications, or prices.
 */

export const API_STATUS = Object.freeze({
  CHECKING: "checking",
  CONNECTED: "connected",
  DISCONNECTED: "disconnected",
  UNAVAILABLE: "unavailable",
});

export const LETM_AUXILIARY_LOAD_WATTS = 35;
export const ASSUMED_IDLE_LOAD_WATTS = 45;

const COMPAT_CHECK_SEVERITY_ORDER = Object.freeze({
  INCOMPATIBLE: 0,
  UNVERIFIED: 1,
  WARNING: 2,
  COMPATIBLE: 3,
});

export function toFiniteNumber(value) {
  if (value === null || value === undefined || value === "" || typeof value === "boolean") {
    return null;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function toPositiveFiniteNumber(value) {
  const parsed = toFiniteNumber(value);
  return parsed !== null && parsed > 0 ? parsed : null;
}

function _formatApiErrorItem(item, depth = 0) {
  if (item === null || item === undefined || depth > 3) {
    return "";
  }
  if (typeof item === "string") {
    return item.trim();
  }
  if (typeof item === "number" || typeof item === "boolean") {
    return String(item);
  }
  if (Array.isArray(item)) {
    const parts = item.map((sub) => _formatApiErrorItem(sub, depth + 1)).filter(Boolean);
    return parts.join("; ");
  }
  if (typeof item === "object") {
    if (typeof item.msg === "string" && item.msg.trim()) {
      const locParts = Array.isArray(item.loc)
        ? item.loc
            .filter((seg) => seg !== "body" && seg !== null && seg !== undefined && seg !== "")
            .map((seg) => String(seg))
        : [];
      return locParts.length > 0 ? `${locParts.join(".")}: ${item.msg.trim()}` : item.msg.trim();
    }
    for (const key of ["message", "error", "reason", "detail"]) {
      if (item[key] !== undefined && item[key] !== null) {
        const formatted = _formatApiErrorItem(item[key], depth + 1);
        if (formatted) return formatted;
      }
    }
    const primitiveEntries = Object.entries(item)
      .filter(
        ([k, v]) =>
          k !== "input" &&
          (typeof v === "string" || typeof v === "number" || typeof v === "boolean") &&
          String(v).trim() !== ""
      )
      .map(([k, v]) => `${k}: ${String(v).trim()}`);
    return primitiveEntries.join(", ");
  }
  return "";
}

export function extractApiErrorMessage(payload, fallbackMessage = "Request failed.") {
  const safeFallback =
    typeof fallbackMessage === "string" && fallbackMessage.trim()
      ? fallbackMessage.trim()
      : "Request failed.";

  if (payload === null || payload === undefined) {
    return safeFallback;
  }

  let candidate = payload;
  if (typeof payload === "object" && !Array.isArray(payload)) {
    if (Object.prototype.hasOwnProperty.call(payload, "detail")) {
      candidate = payload.detail;
    } else if (payload.message !== undefined) {
      candidate = payload.message;
    } else if (payload.error !== undefined) {
      candidate = payload.error;
    }
  }

  if (
    candidate === null ||
    candidate === undefined ||
    (typeof candidate !== "string" && typeof candidate !== "object")
  ) {
    return safeFallback;
  }

  const formatted = _formatApiErrorItem(candidate);
  if (!formatted || formatted === "[object Object]") {
    return safeFallback;
  }
  return formatted;
}

export async function checkBackendHealth(backendUrl, fetchImpl = fetch) {
  if (typeof fetchImpl !== "function") {
    return API_STATUS.UNAVAILABLE;
  }
  const base = String(backendUrl || "").replace(/\/+$/, "");
  try {
    const res = await fetchImpl(`${base}/ping`);
    return res && res.ok ? API_STATUS.CONNECTED : API_STATUS.UNAVAILABLE;
  } catch {
    return API_STATUS.DISCONNECTED;
  }
}

export function getNavigationApiBadge(apiStatus) {
  switch (apiStatus) {
    case API_STATUS.CONNECTED:
      return {
        status: API_STATUS.CONNECTED,
        label: "API Connected",
        dotClass: "bg-emerald-500",
        badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-700",
      };
    case API_STATUS.UNAVAILABLE:
      return {
        status: API_STATUS.UNAVAILABLE,
        label: "API Unavailable",
        dotClass: "bg-amber-500",
        badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
      };
    case API_STATUS.DISCONNECTED:
      return {
        status: API_STATUS.DISCONNECTED,
        label: "API Disconnected",
        dotClass: "bg-red-500",
        badgeClass: "border-red-200 bg-red-50 text-red-700",
      };
    default:
      return {
        status: API_STATUS.CHECKING,
        label: "Checking API...",
        dotClass: "bg-slate-400 animate-pulse",
        badgeClass: "border-slate-200 bg-slate-50 text-slate-600",
      };
  }
}

export function getAnnouncementStatusBadge(apiStatus) {
  switch (apiStatus) {
    case API_STATUS.CONNECTED:
      return {
        status: API_STATUS.CONNECTED,
        label: "Backend Online",
        dotClass: "bg-emerald-400",
        badgeClass: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
      };
    case API_STATUS.UNAVAILABLE:
      return {
        status: API_STATUS.UNAVAILABLE,
        label: "Backend Unavailable",
        dotClass: "bg-amber-400",
        badgeClass: "bg-amber-500/20 text-amber-300 border-amber-500/30",
      };
    case API_STATUS.DISCONNECTED:
      return {
        status: API_STATUS.DISCONNECTED,
        label: "Backend Offline",
        dotClass: "bg-red-400",
        badgeClass: "bg-red-500/20 text-red-300 border-red-500/30",
      };
    default:
      return {
        status: API_STATUS.CHECKING,
        label: "Checking Status",
        dotClass: "bg-slate-400 animate-pulse",
        badgeClass: "bg-slate-700/60 text-slate-300 border-slate-600",
      };
  }
}

function _resolveAsyncRequestTransition(prevState, event, defaultErrorMessage) {
  if (!event || !event.type) return prevState;

  if (event.type === "start") {
    return {
      status: "loading",
      result: null,
      error: null,
    };
  }

  if (event.type === "success") {
    return {
      status: "success",
      result: event.result ?? null,
      error: null,
    };
  }

  if (event.type === "error") {
    return {
      status: "error",
      result: null,
      error: event.error || defaultErrorMessage,
    };
  }

  return prevState;
}

export function resolveSimulationTransition(prevState, event) {
  return _resolveAsyncRequestTransition(prevState, event, "Simulation request failed.");
}

export function resolveOptimizationTransition(prevState, event) {
  return _resolveAsyncRequestTransition(prevState, event, "Optimization request failed.");
}

export function assessVramStatus(vramStatusRaw) {
  const text = typeof vramStatusRaw === "string" ? vramStatusRaw.trim() : "";
  if (!text) {
    return {
      state: "unavailable",
      label: "Unavailable",
      badgeClass: "bg-slate-100 text-slate-600",
      detail:
        "VRAM adequacy is unavailable because no current simulation result is loaded.",
    };
  }

  const lower = text.toLowerCase();
  if (lower.includes("unverified")) {
    return {
      state: "unverified",
      label: text,
      badgeClass: "bg-sky-100 text-sky-800",
      detail:
        "VRAM adequacy cannot be verified because GPU memory capacity is unavailable. Missing VRAM specifications are never assumed adequate.",
    };
  }

  if (lower.includes("deficit")) {
    return {
      state: "deficit",
      label: text,
      badgeClass: "bg-amber-100 text-amber-800",
      detail:
        "Estimated workload demand exceeds the GPU's video memory capacity. Texture paging over the PCIe bus may degrade 1% low frame consistency.",
    };
  }

  return {
    state: "adequate",
    label: text,
    badgeClass: "bg-emerald-100 text-emerald-800",
    detail:
      "Estimated GPU video memory capacity is sufficient for the selected workload without PCIe texture paging.",
  };
}

export function buildDiagnosticsViewModel(result) {
  const cpuTempC = toFiniteNumber(result?.cpu_temp_c);
  const gpuTempC = toFiniteNumber(result?.gpu_temp_c);
  const caseInternalTempC = toFiniteNumber(result?.case_internal_temp_c);
  const frametimeStabilityPct = toFiniteNumber(result?.frametime_stability_pct);
  const bottleneckPct = toFiniteNumber(result?.bottleneck_percentage);
  const fps1pctLow = toFiniteNumber(result?.fps_1pct_low);

  const gpuSaturationPct =
    bottleneckPct !== null ? Math.max(0, Math.min(100, Math.round(100 - bottleneckPct))) : null;

  const bottleneckStatus =
    typeof result?.bottleneck_status === "string" && result.bottleneck_status.trim()
      ? result.bottleneck_status.trim()
      : null;

  const thermalStatus =
    typeof result?.thermal_status === "string" && result.thermal_status.trim()
      ? result.thermal_status.trim()
      : null;

  const hasThermalTelemetry =
    cpuTempC !== null || gpuTempC !== null || caseInternalTempC !== null || thermalStatus !== null;

  let thermalTone = "slate";
  if (thermalStatus) {
    if (thermalStatus.includes("THROTTLING") || thermalStatus.includes("CRITICAL")) {
      thermalTone = "red";
    } else if (thermalStatus.toLowerCase().includes("high thermal")) {
      thermalTone = "amber";
    } else {
      thermalTone = "emerald";
    }
  }

  const isThermalWarning =
    (cpuTempC !== null && cpuTempC > 90) ||
    (gpuTempC !== null && gpuTempC > 86) ||
    (thermalStatus && thermalStatus.includes("THROTTLING"));

  return {
    cpuTempC,
    gpuTempC,
    caseInternalTempC,
    frametimeStabilityPct,
    bottleneckPct,
    gpuSaturationPct,
    fps1pctLow,
    bottleneckStatus,
    thermalStatus,
    thermalTone,
    isThermalWarning,
    hasThermalTelemetry,
    vramAssessment: assessVramStatus(result?.vram_status),
  };
}

export function getCompatibilityPresentation(compatibility) {
  const rawStatus =
    typeof compatibility?.overall_status === "string"
      ? compatibility.overall_status.trim().toUpperCase()
      : "";

  const metaByStatus = {
    COMPATIBLE: {
      status: "COMPATIBLE",
      label: "Compatible",
      badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
      panelClass: "bg-emerald-50/70 border-emerald-200 text-emerald-900",
      summary: "Evaluated hardware compatibility and clearance checks passed.",
    },
    WARNING: {
      status: "WARNING",
      label: "Compatible with Warnings",
      badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
      panelClass: "bg-amber-50 border-amber-200 text-amber-900",
      summary:
        "No hard blocking conflicts were found, but advisory compatibility warnings require review.",
    },
    UNVERIFIED: {
      status: "UNVERIFIED",
      label: "Unverified Specifications",
      badgeClass: "bg-sky-50 text-sky-800 border-sky-200",
      panelClass: "bg-sky-50 border-sky-200 text-sky-900",
      summary:
        "One or more required hardware specifications are missing; full compatibility cannot be confirmed.",
    },
    INCOMPATIBLE: {
      status: "INCOMPATIBLE",
      label: "Incompatible",
      badgeClass: "bg-red-50 text-red-700 border-red-200",
      panelClass: "bg-red-50 border-red-200 text-red-900",
      summary: "One or more physical or electrical compatibility conflicts were detected.",
    },
  };

  const baseMeta = metaByStatus[rawStatus] || {
    status: "UNAVAILABLE",
    label: "Compatibility Unavailable",
    badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
    panelClass: "bg-slate-50 border-slate-200 text-slate-700",
    summary: "Compatibility status is unavailable until a valid simulation completes.",
  };

  const checks = Array.isArray(compatibility?.checks) ? compatibility.checks : [];
  const nonCompatibleChecks = checks
    .filter((chk) => chk && chk.status && chk.status !== "COMPATIBLE")
    .slice()
    .sort(
      (a, b) =>
        (COMPAT_CHECK_SEVERITY_ORDER[a.status] ?? 99) -
        (COMPAT_CHECK_SEVERITY_ORDER[b.status] ?? 99)
    );

  const warnings = Array.isArray(compatibility?.warnings)
    ? compatibility.warnings
    : nonCompatibleChecks.map((c) => c.message).filter(Boolean);

  const rawCounts = compatibility?.counts || null;
  const counts = rawCounts
    ? {
        total: rawCounts.total ?? rawCounts.TOTAL ?? checks.length,
        compatible: rawCounts.compatible ?? rawCounts.COMPATIBLE ?? 0,
        warning: rawCounts.warning ?? rawCounts.WARNING ?? 0,
        unverified: rawCounts.unverified ?? rawCounts.UNVERIFIED ?? 0,
        incompatible: rawCounts.incompatible ?? rawCounts.INCOMPATIBLE ?? 0,
      }
    : null;

  return {
    ...baseMeta,
    counts,
    checks,
    nonCompatibleChecks,
    warnings,
  };
}

export function formatPricingPresentation(item) {
  const status = String(item?.data_status || "UNAVAILABLE").trim().toUpperCase();
  const isReferenceOnly = Boolean(item?.is_reference_only) || status === "REFERENCE_ONLY";

  const rawMsrpPrice =
    item && Object.prototype.hasOwnProperty.call(item, "msrp_rm")
      ? item.msrp_rm
      : item && Object.prototype.hasOwnProperty.call(item, "msrp")
        ? item.msrp
        : item?.price;
  const msrpPrice = toPositiveFiniteNumber(rawMsrpPrice);

  const rawLivePrice =
    item && Object.prototype.hasOwnProperty.call(item, "market_price")
      ? item.market_price
      : item && Object.prototype.hasOwnProperty.call(item, "price_rm")
        ? item.price_rm
        : item?.price;
  const liveCandidatePrice = toPositiveFiniteNumber(rawLivePrice);

  if (isReferenceOnly) {
    return {
      status: "REFERENCE_ONLY",
      isLive: false,
      isReferenceOnly: true,
      bestPlatform: null,
      priceValue: msrpPrice,
      priceText: msrpPrice !== null ? `RM ${msrpPrice.toFixed(2)}` : "Price Unavailable",
      label: "Reference Only (Non-Purchasable)",
      badgeText: "Reference Only",
      tone: "amber",
      sampleCount: 0,
    };
  }

  const hasPositiveLiveIndicator =
    item?.is_live_price === true || item?.is_available === true;
  const isVerifiedLive =
    status === "LIVE" &&
    item?.is_live_price !== false &&
    item?.is_available !== false &&
    hasPositiveLiveIndicator &&
    liveCandidatePrice !== null;

  if (isVerifiedLive) {
    const rawPlatform =
      item?.best_platform ||
      (item?.platform && !String(item.platform).includes("MSRP") ? item.platform : null);
    const bestPlatform =
      typeof rawPlatform === "string" && rawPlatform.trim() ? rawPlatform.trim() : null;
    const sampleCount = toFiniteNumber(item?.sample_count) ?? 0;

    return {
      status: "LIVE",
      isLive: true,
      isReferenceOnly: false,
      bestPlatform,
      priceValue: liveCandidatePrice,
      priceText: `RM ${liveCandidatePrice.toFixed(2)}`,
      label: bestPlatform ? `Live Market (${bestPlatform})` : "Live Marketplace Price",
      badgeText: bestPlatform ? `Live on ${bestPlatform}` : "Live Price",
      tone: "emerald",
      sampleCount,
    };
  }

  if (status === "ESTIMATED") {
    return {
      status: "ESTIMATED",
      isLive: false,
      isReferenceOnly: false,
      bestPlatform: null,
      priceValue: msrpPrice,
      priceText: msrpPrice !== null ? `RM ${msrpPrice.toFixed(2)}` : "Price Unavailable",
      label:
        msrpPrice !== null
          ? "Catalog MSRP (Estimated Listing Not Used)"
          : "Estimated Only (No Verified Price)",
      badgeText: msrpPrice !== null ? "MSRP Fallback (Est. Excluded)" : "Price Unavailable",
      tone: "amber",
      sampleCount: 0,
    };
  }

  return {
    status: "UNAVAILABLE",
    isLive: false,
    isReferenceOnly: false,
    bestPlatform: null,
    priceValue: msrpPrice,
    priceText: msrpPrice !== null ? `RM ${msrpPrice.toFixed(2)}` : "Price Unavailable",
    label:
      msrpPrice !== null
        ? "Catalog MSRP Baseline (No Live Listing)"
        : "Price Unavailable",
    badgeText: msrpPrice !== null ? "Catalog MSRP" : "Price Unavailable",
    tone: "slate",
    sampleCount: 0,
  };
}

export function formatPsuDimensions(item) {
  const len = toPositiveFiniteNumber(item?.length_mm);
  return len !== null ? `${Math.round(len)}mm` : "Length: Unknown";
}

export function calculateEnergyEstimate({
  cpu,
  gpu,
  psu,
  gamingHours = 3.5,
  idleHours = 4.5,
  tnbRateTier = 0.516,
}) {
  const cpuTdp = toPositiveFiniteNumber(cpu?.tdp_watts);
  const gpuTdp = toPositiveFiniteNumber(gpu?.tdp_watts);

  const effText = String(psu?.efficiency || "").trim().toLowerCase();
  let psuEfficiency = 0.82;
  let efficiencyAssumed = true;
  if (effText.includes("platinum")) {
    psuEfficiency = 0.92;
    efficiencyAssumed = false;
  } else if (effText.includes("gold")) {
    psuEfficiency = 0.90;
    efficiencyAssumed = false;
  } else if (effText.includes("bronze")) {
    psuEfficiency = 0.85;
    efficiencyAssumed = false;
  } else if (effText.includes("white")) {
    psuEfficiency = 0.80;
    efficiencyAssumed = false;
  }

  const missingInputs = [];
  if (cpuTdp === null) missingInputs.push("CPU rated TDP");
  if (gpuTdp === null) missingInputs.push("GPU rated TDP");

  if (missingInputs.length > 0) {
    return {
      isComplete: false,
      missingInputs,
      cpuTdp,
      gpuTdp,
      auxiliaryLoadWatts: LETM_AUXILIARY_LOAD_WATTS,
      idleLoadWatts: ASSUMED_IDLE_LOAD_WATTS,
      psuEfficiency,
      efficiencyAssumed,
      componentLoadWatts: null,
      wallLoadWatts: null,
      wallIdleWatts: null,
      dailyKwh: null,
      monthlyKwh: null,
      annualKwh: null,
      monthlyCostRm: null,
      annualCostRm: null,
      annualCo2Kg: null,
      treesRequired: null,
      goldUpgradeSavingsWatts: null,
    };
  }

  const componentLoadWatts = cpuTdp + gpuTdp + LETM_AUXILIARY_LOAD_WATTS;
  const wallLoadWatts = Math.round(componentLoadWatts / psuEfficiency);
  const wallIdleWatts = Math.round(ASSUMED_IDLE_LOAD_WATTS / psuEfficiency);

  const dailyKwh = (wallLoadWatts * gamingHours + wallIdleWatts * idleHours) / 1000;
  const monthlyKwh = dailyKwh * 30.5;
  const annualKwh = dailyKwh * 365;
  const monthlyCostRm = monthlyKwh * tnbRateTier;
  const annualCostRm = annualKwh * tnbRateTier;
  const annualCo2Kg = annualKwh * 0.758;
  const treesRequired = Math.ceil(annualCo2Kg / 21.8);

  return {
    isComplete: true,
    missingInputs: [],
    cpuTdp,
    gpuTdp,
    auxiliaryLoadWatts: LETM_AUXILIARY_LOAD_WATTS,
    idleLoadWatts: ASSUMED_IDLE_LOAD_WATTS,
    psuEfficiency,
    efficiencyAssumed,
    componentLoadWatts,
    wallLoadWatts,
    wallIdleWatts,
    dailyKwh: dailyKwh.toFixed(2),
    monthlyKwh: monthlyKwh.toFixed(1),
    annualKwh: annualKwh.toFixed(0),
    monthlyCostRm: monthlyCostRm.toFixed(2),
    annualCostRm: annualCostRm.toFixed(2),
    annualCo2Kg: annualCo2Kg.toFixed(1),
    treesRequired,
    goldUpgradeSavingsWatts: Math.round(componentLoadWatts * 0.05),
  };
}
