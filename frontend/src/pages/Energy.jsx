import { useState, useMemo } from "react";
import { Link } from "react-router-dom";
import {
  ASSUMED_IDLE_LOAD_WATTS,
  LETM_AUXILIARY_LOAD_WATTS,
  calculateEnergyEstimate,
} from "../utils/uiStateHelpers";

export default function Energy({ build = {}, db = {} }) {
  // Usage Habit Sliders
  const [gamingHours, setGamingHours] = useState(3.5);
  const [idleHours, setIdleHours] = useState(4.5);
  // Default to TNB Tier 3 (301 - 600 kWh) as the standard marginal rate for Malaysian urban households
  const [tnbRateTier, setTnbRateTier] = useState(0.516);

  // Hardware specs extraction
  const cpu = useMemo(() => db.cpu?.[build.cpu] || {}, [db.cpu, build.cpu]);
  const gpu = useMemo(() => db.gpu?.[build.gpu] || {}, [db.gpu, build.gpu]);
  const psu = useMemo(() => db.psu?.[build.psu] || {}, [db.psu, build.psu]);

  const estimate = useMemo(
    () =>
      calculateEnergyEstimate({
        cpu,
        gpu,
        psu,
        gamingHours,
        idleHours,
        tnbRateTier,
      }),
    [cpu, gpu, psu, gamingHours, idleHours, tnbRateTier]
  );

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full uppercase tracking-wider">
            TNB Domestic Tariff A Model
          </span>
          <h1 className="text-2xl sm:text-3xl font-black text-slate-900 mt-2">
            Energy Consumption &amp; Carbon Telemetry
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Estimates electrical grid draw and operating electricity costs under Tenaga Nasional
            Berhad residential rates using rated component TDP inputs and disclosed model assumptions.
          </p>
        </div>
        <Link
          to="/builder"
          className="text-xs font-bold text-slate-700 hover:text-slate-900 bg-white border border-slate-200 px-3.5 py-2 rounded-xl shadow-sm transition"
        >
          ← Back to System Builder
        </Link>
      </div>

      {!estimate.isComplete && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 rounded-2xl p-4 text-xs space-y-1">
          <p className="font-bold">Energy Calculation Incomplete — Missing Hardware TDP Input(s)</p>
          <p>
            Cannot compute wattage, monthly electricity bill, or carbon impact because{" "}
            <strong>{estimate.missingInputs.join(" and ")}</strong> is unavailable for the selected
            build. Missing hardware specifications are never substituted with default TDP values.
          </p>
        </div>
      )}

      {/* Primary KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-1">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
            Estimated Monthly Bill
          </span>
          <div className="text-3xl font-black text-slate-900">
            {estimate.isComplete ? `RM ${estimate.monthlyCostRm}` : "Unavailable"}
          </div>
          <span className="text-[11px] text-slate-500 block">
            {estimate.isComplete
              ? `~RM ${estimate.annualCostRm} / year`
              : "Requires valid CPU & GPU TDP"}
          </span>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-1">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
            Monthly Grid Consumption
          </span>
          <div className="text-3xl font-black text-slate-900">
            {estimate.isComplete ? (
              <>
                {estimate.monthlyKwh}{" "}
                <span className="text-sm font-semibold text-slate-400">kWh</span>
              </>
            ) : (
              "Unavailable"
            )}
          </div>
          <span className="text-[11px] text-slate-500 block">
            {estimate.isComplete ? `${estimate.dailyKwh} kWh per day` : "Input TDP missing"}
          </span>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-1">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
            Wall Power Draw (Est. Peak TDP)
          </span>
          <div className="text-3xl font-black text-emerald-700">
            {estimate.isComplete ? (
              <>
                {estimate.wallLoadWatts}{" "}
                <span className="text-sm font-semibold text-slate-400">Watts</span>
              </>
            ) : (
              "Unavailable"
            )}
          </div>
          <span className="text-[11px] text-slate-500 block">
            {estimate.isComplete
              ? `Assumed Idle: ~${estimate.wallIdleWatts}W (${
                  psu.efficiency || "Assumed 82% Eff."
                } • ${Math.round(estimate.psuEfficiency * 100)}%)`
              : "Requires valid CPU & GPU TDP"}
          </span>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-1">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
            Annual Carbon Footprint
          </span>
          <div className="text-3xl font-black text-slate-900">
            {estimate.isComplete ? (
              <>
                {estimate.annualCo2Kg}{" "}
                <span className="text-sm font-semibold text-slate-400">kg CO₂</span>
              </>
            ) : (
              "Unavailable"
            )}
          </div>
          <span className="text-[11px] text-emerald-600 font-semibold block">
            {estimate.isComplete
              ? `🌲 ~${estimate.treesRequired} tree-years equiv. (21.8 kg CO₂/yr)`
              : "Requires complete power estimate"}
          </span>
        </div>
      </div>

      {/* Interactive Controls & Hardware Breakdown Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left Column: Interactive Usage Habit Sliders */}
        <section className="lg:col-span-6 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-6">
          <div className="border-b border-slate-100 pb-3">
            <h2 className="font-extrabold text-slate-900 text-base">Usage Habit Customization</h2>
            <p className="text-xs text-slate-500">
              Adjust daily duty cycle parameters to reflect your routine
            </p>
          </div>

          {/* Gaming / Heavy Workload Slider */}
          <div className="space-y-2">
            <div className="flex justify-between items-center text-xs">
              <label className="font-bold text-slate-700">Gaming / Heavy GPU Load:</label>
              <span className="font-extrabold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded">
                {gamingHours} hours / day
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="16"
              step="0.5"
              value={gamingHours}
              onChange={(e) => setGamingHours(parseFloat(e.target.value))}
              className="w-full accent-emerald-600 cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>0h (Casual)</span>
              <span>4h (Average Gamer)</span>
              <span>12h+ (Hardcore / Streamer)</span>
            </div>
          </div>

          {/* Idle / Browsing / Workload Slider */}
          <div className="space-y-2">
            <div className="flex justify-between items-center text-xs">
              <label className="font-bold text-slate-700">
                Idle / Video Streaming / Office Work:
              </label>
              <span className="font-extrabold text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                {idleHours} hours / day
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="16"
              step="0.5"
              value={idleHours}
              onChange={(e) => setIdleHours(parseFloat(e.target.value))}
              className="w-full accent-slate-800 cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>0h</span>
              <span>8h (Full Workday)</span>
              <span>16h</span>
            </div>
          </div>

          {/* TNB Tariff Tier Selector */}
          <div className="space-y-2 pt-2 border-t border-slate-100">
            <label className="text-xs font-bold text-slate-700 block">
              Household TNB Baseline Tier (Marginal Rate):
            </label>
            <select
              value={tnbRateTier}
              onChange={(e) => setTnbRateTier(parseFloat(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 text-xs font-bold rounded-xl p-3 outline-none focus:border-emerald-600"
            >
              <option value={0.516}>Tier 3: 301 - 600 kWh (RM 0.516/kWh - Standard Urban Home)</option>
              <option value={0.218}>Tier 1: 1 - 200 kWh (RM 0.218/kWh - Minimum Lifeline)</option>
              <option value={0.334}>Tier 2: 201 - 300 kWh (RM 0.334/kWh - Low Consumption)</option>
              <option value={0.546}>Tier 4: 601 - 900 kWh (RM 0.546/kWh - High Consumption)</option>
              <option value={0.571}>Tier 5: 901+ kWh (RM 0.571/kWh - Ultra-High / Multi-AC)</option>
            </select>
            <p className="text-[10px] text-slate-400 leading-tight">
              TNB uses a progressive stepped tariff. Selecting the marginal rate reflects the
              incremental electricity cost added on top of existing household appliances.
            </p>
          </div>
        </section>

        {/* Right Column: Actual Hardware Inputs vs. Model Assumptions */}
        <section className="lg:col-span-6 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="border-b border-slate-100 pb-3">
            <h2 className="font-extrabold text-slate-900 text-base">
              Hardware TDP Inputs &amp; Model Assumptions
            </h2>
            <p className="text-xs text-slate-500">
              Rated component TDP specs separated cleanly from assumed baseline constants
            </p>
          </div>

          {/* Section 1: Actual Hardware Specs */}
          <div className="space-y-1">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
              Actual Hardware TDP Inputs
            </span>
            <div className="divide-y divide-slate-100 text-xs">
              <div className="py-2.5 flex justify-between items-center">
                <div>
                  <span className="font-bold text-slate-800 block">
                    {cpu.name || build.cpu || "Processor"}
                  </span>
                  <span className="text-[10px] text-slate-400">Rated CPU TDP (Database Spec)</span>
                </div>
                <span
                  className={`font-extrabold ${
                    estimate.cpuTdp !== null ? "text-slate-900" : "text-red-600"
                  }`}
                >
                  {estimate.cpuTdp !== null ? `${estimate.cpuTdp}W` : "Unavailable"}
                </span>
              </div>

              <div className="py-2.5 flex justify-between items-center">
                <div>
                  <span className="font-bold text-slate-800 block">
                    {gpu.name || build.gpu || "Graphics Card"}
                  </span>
                  <span className="text-[10px] text-slate-400">
                    Rated GPU Board Power / TDP (Database Spec)
                  </span>
                </div>
                <span
                  className={`font-extrabold ${
                    estimate.gpuTdp !== null ? "text-slate-900" : "text-red-600"
                  }`}
                >
                  {estimate.gpuTdp !== null ? `${estimate.gpuTdp}W` : "Unavailable"}
                </span>
              </div>
            </div>
          </div>

          {/* Section 2: Explicitly Disclosed Assumptions */}
          <div className="space-y-1 pt-2 border-t border-slate-100">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
              Disclosed Model Assumptions
            </span>
            <div className="divide-y divide-slate-100 text-xs">
              <div className="py-2.5 flex justify-between items-center">
                <div>
                  <span className="font-bold text-slate-800 block">
                    Auxiliary Platform Load (LETM Aligned)
                  </span>
                  <span className="text-[10px] text-slate-400">
                    Fixed model assumption (matches LETM thermal model 35W allowance for motherboard, RAM, SSDs &amp; fans)
                  </span>
                </div>
                <span className="font-extrabold text-slate-900">
                  {LETM_AUXILIARY_LOAD_WATTS}W
                </span>
              </div>

              <div className="py-2.5 flex justify-between items-center">
                <div>
                  <span className="font-bold text-slate-800 block">Assumed Desktop Idle Draw</span>
                  <span className="text-[10px] text-slate-400">
                    Fixed internal DC idle baseline before PSU conversion loss
                  </span>
                </div>
                <span className="font-extrabold text-slate-900">{ASSUMED_IDLE_LOAD_WATTS}W</span>
              </div>

              <div className="py-2.5 flex justify-between items-center bg-slate-50 px-2 rounded-lg">
                <div>
                  <span className="font-bold text-slate-800 block">
                    PSU Conversion Efficiency Factor
                  </span>
                  <span className="text-[10px] text-slate-400">
                    {psu.name || build.psu || "PSU"} (
                    {estimate.efficiencyAssumed
                      ? "Assumed 82% baseline — efficiency rating unavailable"
                      : psu.efficiency}
                    )
                  </span>
                </div>
                <span className="font-extrabold text-emerald-700">
                  ~{Math.round(estimate.psuEfficiency * 100)}% Conversion
                </span>
              </div>
            </div>
          </div>

          {estimate.isComplete && (
            <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-900 text-xs space-y-1">
              <span className="font-bold block">💡 Energy Efficiency Note:</span>
              <p className="text-[11px] leading-relaxed">
                Moving from an ~85% efficiency (Bronze) to ~90% efficiency (Gold) unit reduces AC
                wall draw heat overhead by roughly{" "}
                <strong>~{estimate.goldUpgradeSavingsWatts}W</strong> under full component load (
                {estimate.componentLoadWatts}W DC).
              </p>
            </div>
          )}
        </section>
      </div>

      {/* Comprehensive Educational & Academic Reference Section */}
      <section className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200 shadow-sm space-y-6">
        <div>
          <h2 className="text-xl font-black text-slate-900">
            Mathematical Methodology &amp; Malaysian Grid Physics
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Transparent calculation basis and Suruhanjaya Tenaga / TNB Domestic Tariff A parameters.
          </p>
        </div>

        {/* TNB Tariff Table */}
        <div className="space-y-2">
          <h3 className="font-bold text-slate-800 text-xs uppercase tracking-wider">
            Official Tenaga Nasional Berhad (TNB) Tariff A – Domestic
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border border-slate-200 rounded-xl overflow-hidden">
              <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3">Tariff Block</th>
                  <th className="py-2.5 px-3">Consumption Range (kWh)</th>
                  <th className="py-2.5 px-3">Rate (sen / kWh)</th>
                  <th className="py-2.5 px-3">Rate (MYR / kWh)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                <tr>
                  <td className="py-2 px-3 font-semibold">Block 1</td>
                  <td className="py-2 px-3">First 200 kWh (1 - 200 kWh)</td>
                  <td className="py-2 px-3">21.80 sen</td>
                  <td className="py-2 px-3 font-bold text-slate-900">RM 0.218</td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-semibold">Block 2</td>
                  <td className="py-2 px-3">Next 100 kWh (201 - 300 kWh)</td>
                  <td className="py-2 px-3">33.40 sen</td>
                  <td className="py-2 px-3 font-bold text-slate-900">RM 0.334</td>
                </tr>
                <tr className="bg-emerald-50/50">
                  <td className="py-2 px-3 font-bold text-emerald-800">Block 3 (Standard)</td>
                  <td className="py-2 px-3 text-emerald-800">Next 300 kWh (301 - 600 kWh)</td>
                  <td className="py-2 px-3 text-emerald-800">51.60 sen</td>
                  <td className="py-2 px-3 font-extrabold text-emerald-700">RM 0.516</td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-semibold">Block 4</td>
                  <td className="py-2 px-3">Next 300 kWh (601 - 900 kWh)</td>
                  <td className="py-2 px-3">54.60 sen</td>
                  <td className="py-2 px-3 font-bold text-slate-900">RM 0.546</td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-semibold">Block 5</td>
                  <td className="py-2 px-3">Above 900 kWh (&gt;900 kWh)</td>
                  <td className="py-2 px-3">57.10 sen</td>
                  <td className="py-2 px-3 font-bold text-slate-900">RM 0.571</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {/* Formulas Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-xs space-y-2">
            <h4 className="font-bold text-slate-900">Formula: Monthly Electrical Duty Cycle</h4>
            <div className="bg-white p-2.5 rounded border border-slate-200 font-mono text-[11px] text-slate-700">
              P_dc_load = TDP_cpu + TDP_gpu + 35W | kWh_monthly = [ (P_wall_load × t_game) + (P_wall_idle × t_idle) ] / 1000 × 30.5
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Where <code>P_wall_load = P_dc_load / η_psu</code> includes PSU conversion loss and the
              <code> 35W</code> LETM-aligned auxiliary platform allowance.
            </p>
          </div>

          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-xs space-y-2">
            <h4 className="font-bold text-slate-900">Formula: Malaysian Carbon Emission Factor</h4>
            <div className="bg-white p-2.5 rounded border border-slate-200 font-mono text-[11px] text-slate-700">
              CO₂_annual = kWh_annual × 0.758 kg CO₂ / kWh
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Derived from the Energy Commission of Malaysia (Suruhanjaya Tenaga) Grid Emission
              Factor for the Peninsular Malaysia transmission network.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
