import "react";
import { Link } from "react-router-dom";

export default function Home() {
  return (
    <div className="max-w-7xl mx-auto px-4 py-16 space-y-16">
      <section className="eb-hero-surface text-center max-w-3xl mx-auto space-y-6">
        <span className="inline-block px-3.5 py-1 text-xs font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full">
          Pre-Purchase Decision Support System
        </span>
        <h2 className="text-4xl sm:text-5xl font-black text-slate-900 tracking-tight leading-tight">
          Simulate PC Performance &amp; Thermals <br />
          <span className="text-emerald-600">Before You Spend a Ringgit.</span>
        </h2>
        <p className="text-slate-600 text-sm sm:text-base leading-relaxed">
          EcoBuild is a Malaysian-market PC-building Decision Support System combining scheduled
          marketplace price lookups (with catalog MSRP fallbacks), heuristic FPS estimation, and
          analytical thermal modeling to evaluate performance-per-Ringgit before purchasing.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
          <Link
            to="/builder"
            className="px-6 py-3 bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm rounded-xl shadow-md transition"
          >
            Open System Builder →
          </Link>
          <Link
            to="/optimize"
            className="px-6 py-3 bg-white hover:bg-slate-50 text-slate-800 border border-slate-200 font-bold text-sm rounded-xl shadow-sm transition"
          >
            Auto-Optimize by Budget
          </Link>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3">
          <div className="text-2xl">⚡</div>
          <h3 className="font-bold text-slate-900 text-base">Heuristic FPS Prediction</h3>
          <p className="text-xs text-slate-500 leading-relaxed">
            Calculates CPU-GPU frame-time balance and resolution scaling to estimate in-game frame
            rates before purchase.
          </p>
        </div>
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3">
          <div className="text-2xl">🌡️</div>
          <h3 className="font-bold text-slate-900 text-base">Analytical Thermal Modeling</h3>
          <p className="text-xs text-slate-500 leading-relaxed">
            Estimates theoretical operating temperatures under tropical Malaysian ambient conditions
            (30°C) using a Lumped-Element Thermal Model.
          </p>
        </div>
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3">
          <div className="text-2xl">🎯</div>
          <h3 className="font-bold text-slate-900 text-base">
            Branch-and-Bound Build Optimization
          </h3>
          <p className="text-xs text-slate-500 leading-relaxed">
            Input your budget ceiling or natural-language request and let the constrained solver
            search compatible hardware combinations.
          </p>
        </div>
      </section>
    </div>
  );
}
