import { Link } from "react-router-dom";
import AlgorithmicInspector from "../components/AlgorithmicInspector";
import EmbeddedValidationSection from "../components/EmbeddedValidationSection";
import HoldoutValidationSection from "../components/HoldoutValidationSection";
import ProvenanceExplorerSection from "../components/ProvenanceExplorerSection";
import { API_STATUS } from "../utils/uiStateHelpers";

/**
 * Live backend verification dashboard exposing benchmark provenance, DB parity,
 * marketplace pricing status, in-sample calibration metrics, and engine telemetry.
 */
export default function Validation({
  backendUrl = "",
  db = {},
  apiStatus = API_STATUS.CHECKING,
  result = null,
}) {
  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-slate-900 text-white">
            FYP System Proof &amp; Transparency
          </span>
          <h1 className="text-2xl font-black text-slate-900 mt-1">
            Live Backend Verification Dashboard
          </h1>
          <p className="text-xs text-slate-600 max-w-3xl">
            Interactive proof of EcoBuild&apos;s live FastAPI engine: canonical benchmark provenance
            (52/52 CPUs &amp; GPUs), database synchronization state, Malaysian pricing provenance,
            out-of-sample holdout validation, decoupled heuristic math, and live in-sample
            calibration metrics.
          </p>
        </div>

        <Link
          to="/builder"
          className="px-4 py-2 text-xs font-bold rounded-xl bg-emerald-600 text-white hover:bg-emerald-700 transition shadow-sm"
        >
          Open Live PC Builder →
        </Link>
      </div>

      {/* 1. Canonical Provenance & Live DB Sync Audit */}
      <ProvenanceExplorerSection
        backendUrl={backendUrl}
        db={db}
        apiStatus={apiStatus}
      />

      {/* 2. Live Independent Out-of-Sample Holdout Validation (/evaluation/holdout) */}
      <HoldoutValidationSection backendUrl={backendUrl} />

      {/* 3. Active Simulation Telemetry Inspector (live derivation from /simulate) */}
      <section className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-black text-slate-900">
              Live Simulation Engine Derivation (<code>POST /simulate</code>)
            </h2>
            <p className="text-xs text-slate-500">
              Inspect exact frame latencies (<code>t_GPU</code>, <code>t_CPU</code>,{" "}
              <code>t_sync</code>), multipliers, and Lumped-Element Thermal Model (LETM) assumptions
              computed for the currently selected configuration.
            </p>
          </div>
          {!result?.telemetry && (
            <Link
              to="/builder"
              className="text-xs font-bold text-emerald-700 hover:underline"
            >
              Run a simulation in System Builder →
            </Link>
          )}
        </div>

        {result?.telemetry ? (
          <AlgorithmicInspector telemetry={result.telemetry} />
        ) : (
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600">
            No simulation telemetry cached yet in this session. Select components in{" "}
            <Link to="/builder" className="font-bold text-emerald-700 hover:underline">
              System Builder
            </Link>{" "}
            to inspect live per-frame calculation formulas here.
          </div>
        )}
      </section>

      {/* 4. Live In-Sample Calibration Audit (/evaluation/metrics) */}
      <EmbeddedValidationSection backendUrl={backendUrl} />
    </div>
  );
}
