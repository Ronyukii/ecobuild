import "react";
import { formatPricingPresentation, formatPsuDimensions } from "../utils/uiStateHelpers";

export default function Catalog({ db = {} }) {
  const categories = Object.keys(db || {});

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      <div>
        <h2 className="text-2xl font-extrabold text-slate-900">Hardware Specification Catalog</h2>
        <p className="text-xs text-slate-500">
          Component specifications, catalog MSRP baselines (MYR), and verified marketplace prices when available
        </p>
      </div>

      {categories.map((catKey) => {
        const items = Object.values(db[catKey] || {});
        const isPsuCategory = catKey === "psu";

        return (
          <div key={catKey} className="space-y-3">
            <h3 className="font-bold text-sm text-slate-700 uppercase tracking-wider">
              {catKey.toUpperCase()} Registry ({items.length} items)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {items.map((item, idx) => {
                const pricing = formatPricingPresentation(item);

                return (
                  <div
                    key={idx}
                    className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-2"
                  >
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <h4 className="font-bold text-slate-900 text-sm">{item.name}</h4>
                        <div className="text-[10px] text-slate-500 font-medium space-y-0.5 mt-0.5">
                          {item.canonical_model_name && (
                            <span className="block">
                              Canonical Model:{" "}
                              <strong className="text-slate-700">{item.canonical_model_name}</strong>
                            </span>
                          )}
                          <span className="block text-slate-400">
                            {item.brand ? `Manufacturer / Brand: ${item.brand}` : "Retail Component"}
                            {pricing.isReferenceOnly && (
                              <span className="ml-1.5 inline-block bg-amber-50 text-amber-800 border border-amber-200 px-1.5 py-0.2 rounded font-bold">
                                Reference Only
                              </span>
                            )}
                          </span>
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <span
                          className={`text-xs font-bold px-2 py-0.5 rounded block ${
                            pricing.tone === "emerald"
                              ? "font-black text-emerald-700 bg-emerald-50 border border-emerald-200"
                              : pricing.tone === "amber"
                                ? "text-amber-800 bg-amber-50 border border-amber-200"
                                : "text-slate-800 bg-slate-100"
                          }`}
                        >
                          {pricing.priceText}
                        </span>
                        <span
                          className={`text-[9px] font-bold block mt-0.5 ${
                            pricing.isLive
                              ? "text-emerald-600"
                              : pricing.tone === "amber"
                                ? "text-amber-700"
                                : "text-slate-400 uppercase tracking-wider"
                          }`}
                        >
                          {pricing.isLive
                            ? `● ${pricing.badgeText}${
                                pricing.sampleCount > 0 ? ` (${pricing.sampleCount} samples)` : ""
                              }`
                            : pricing.badgeText}
                        </span>
                      </div>
                    </div>

                    <div className="text-[11px] text-slate-500 space-y-0.5 pt-1 border-t border-slate-100">
                      {item.socket && (
                        <p>
                          Socket: <span className="font-semibold text-slate-700">{item.socket}</span>
                        </p>
                      )}
                      {item.tdp_watts != null && (
                        <p>
                          TDP: <span className="font-semibold text-slate-700">{item.tdp_watts}W</span>
                        </p>
                      )}
                      {(isPsuCategory ||
                        (item.form_factor && !item.socket && item.airflow_coef === undefined)) && (
                        <p>
                          PSU Specs:{" "}
                          <span className="font-semibold text-slate-700">
                            {item.form_factor || "Form Unknown"} • {formatPsuDimensions(item)}
                          </span>
                        </p>
                      )}
                      {item.canonical_base_score ? (
                        <p>
                          Canonical Model Index (Heuristic):{" "}
                          <span className="font-semibold text-slate-700">
                            {item.canonical_base_score}
                          </span>
                        </p>
                      ) : item.base_score ? (
                        <p>
                          Product Index (Heuristic Fallback):{" "}
                          <span className="font-semibold text-slate-700">{item.base_score}</span>
                        </p>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
