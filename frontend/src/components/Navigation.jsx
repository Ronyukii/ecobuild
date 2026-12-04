import "react";
import { Link, useLocation } from "react-router-dom";
import { API_STATUS, getNavigationApiBadge, toFiniteNumber } from "../utils/uiStateHelpers";

export default function Navigation({ result, apiStatus = API_STATUS.CHECKING }) {
  const location = useLocation();
  const badge = getNavigationApiBadge(apiStatus);
  const totalPrice = toFiniteNumber(result?.total_price_rm);

  const navLinks = [
    { name: "Overview", path: "/" },
    { name: "System Builder", path: "/builder" },
    { name: "Auto-Optimizer", path: "/optimize" },
    { name: "Hardware Catalog", path: "/catalog" },
    { name: "Diagnostics", path: "/diagnostics" },
    { name: "TNB & Energy", path: "/energy" },
    { name: "Verification", path: "/validation" },
  ];

  return (
    <header className="border-b border-slate-200 bg-white/95 backdrop-blur sticky top-0 z-40 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-2">
        <Link to="/" className="flex items-center gap-2.5 shrink-0">
          <div className="bg-emerald-600 text-white w-9 h-9 rounded-xl flex items-center justify-center font-black text-lg shadow-sm">
            EB
          </div>
          <div>
            <h1 className="font-extrabold text-slate-900 leading-none tracking-tight">EcoBuild</h1>
            <span className="hidden xl:block text-[11px] text-slate-500 font-medium whitespace-nowrap">
              PC Performance &amp; Thermal DSS
            </span>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-0.5 xl:gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200">
          {navLinks.map((link) => {
            const isActive = location.pathname === link.path;
            return (
              <Link
                key={link.path}
                to={link.path}
                className={`px-2 xl:px-2.5 py-1.5 rounded-lg text-[11px] xl:text-xs font-bold transition-colors whitespace-nowrap ${
                  isActive
                    ? "bg-white text-emerald-700 shadow-sm border border-slate-200/60"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {link.name}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2 shrink-0">
          {totalPrice !== null && (
            <div className="hidden sm:flex items-baseline gap-1.5 bg-slate-100 border border-slate-200 px-2.5 py-1 rounded-lg whitespace-nowrap">
              <span className="text-xs text-slate-500 font-semibold">Total:</span>
              <span className="text-sm font-extrabold text-slate-900">
                RM {totalPrice.toFixed(2)}
              </span>
            </div>
          )}
          <div
            data-api-status={badge.status}
            className={`flex items-center gap-1.5 text-[11px] border px-2.5 py-1.5 rounded-full whitespace-nowrap ${badge.badgeClass}`}
          >
            <span className={`w-2 h-2 rounded-full ${badge.dotClass}`}></span>
            <span className="font-bold">{badge.label}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
