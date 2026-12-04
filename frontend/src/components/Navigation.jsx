import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { API_STATUS, getNavigationApiBadge, toFiniteNumber } from "../utils/uiStateHelpers";
import { DEFAULT_THEME, THEMES } from "../utils/theme";

export default function Navigation({
  result,
  apiStatus = API_STATUS.CHECKING,
  theme = DEFAULT_THEME,
  setTheme = () => {},
}) {
  const location = useLocation();
  const badge = getNavigationApiBadge(apiStatus);
  const totalPrice = toFiniteNumber(result?.total_price_rm);
  const [isThemeMenuOpen, setIsThemeMenuOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const themeMenuRef = useRef(null);

  const activeTheme = THEMES.find((item) => item.id === theme) || THEMES[0];

  useEffect(() => {
    if ((!isThemeMenuOpen && !isMobileMenuOpen) || typeof document === "undefined") return;

    const handlePointerDown = (event) => {
      if (isThemeMenuOpen && themeMenuRef.current && !themeMenuRef.current.contains(event.target)) {
        setIsThemeMenuOpen(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setIsThemeMenuOpen(false);
        setIsMobileMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isThemeMenuOpen, isMobileMenuOpen]);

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
      <div className="max-w-7xl mx-auto px-3 sm:px-4 h-16 flex items-center justify-between gap-1.5 sm:gap-2">
        <Link to="/" className="flex items-center gap-2 shrink-0">
          <div className="eb-brand-mark bg-emerald-600 text-white w-8 h-8 sm:w-9 sm:h-9 rounded-xl flex items-center justify-center font-black text-base sm:text-lg shadow-sm">
            EB
          </div>
          <div>
            <h1 className="font-extrabold text-slate-900 leading-none tracking-tight text-sm sm:text-base">
              EcoBuild
            </h1>
            <span className="hidden 2xl:block text-[11px] text-slate-500 font-medium whitespace-nowrap">
              PC Performance &amp; Thermal DSS
            </span>
          </div>
        </Link>

        <nav className="hidden md:flex items-center gap-0.5 bg-slate-100 p-1 rounded-xl border border-slate-200">
          {navLinks.map((link) => {
            const isActive = location.pathname === link.path;
            return (
              <Link
                key={link.path}
                to={link.path}
                className={`px-2 py-1.5 rounded-lg text-[11px] font-bold transition-colors whitespace-nowrap ${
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

        <div className="flex items-center gap-1.5 shrink-0">
          {totalPrice !== null && (
            <div className="hidden lg:flex items-baseline gap-1 bg-slate-100 border border-slate-200 px-2 py-1 rounded-lg whitespace-nowrap">
              <span className="hidden 2xl:inline text-xs text-slate-500 font-semibold">Total:</span>
              <span className="text-xs font-extrabold text-slate-900">
                RM {totalPrice.toFixed(2)}
              </span>
            </div>
          )}

          {/* Theme Switcher */}
          <div className="sm:relative" ref={themeMenuRef}>
            <button
              type="button"
              data-testid="theme-switcher-button"
              aria-expanded={isThemeMenuOpen}
              aria-haspopup="menu"
              onClick={() => setIsThemeMenuOpen((prev) => !prev)}
              title={`Theme: ${activeTheme.label} (click to switch)`}
              className="flex items-center gap-1.5 text-[11px] font-bold bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 px-2 py-1.5 sm:px-2.5 rounded-full transition whitespace-nowrap"
            >
              <span className="flex items-center -space-x-1" aria-hidden="true">
                <span
                  className="w-2.5 h-2.5 rounded-full border border-white/80"
                  style={{ backgroundColor: activeTheme.swatches[0] }}
                />
                <span
                  className="w-2.5 h-2.5 rounded-full border border-white/80"
                  style={{ backgroundColor: activeTheme.swatches[2] }}
                />
              </span>
              <span className="hidden sm:inline">{activeTheme.shortLabel}</span>
              <span className="text-[9px] text-slate-400 leading-none">
                {isThemeMenuOpen ? "▲" : "▼"}
              </span>
            </button>

            {isThemeMenuOpen && (
              <div
                data-testid="theme-switcher-menu"
                role="menu"
                aria-label="Choose UI Theme"
                className="absolute inset-x-3 top-full -mt-1 sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-64 bg-white border border-slate-200 rounded-2xl shadow-lg p-1.5 z-50 space-y-1"
              >
                <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Visual Theme
                </div>
                {THEMES.map((option) => {
                  const isSelected = option.id === activeTheme.id;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      role="menuitemradio"
                      aria-checked={isSelected}
                      data-theme-option={option.id}
                      onClick={() => {
                        setTheme(option.id);
                        setIsThemeMenuOpen(false);
                      }}
                      className={`w-full text-left px-2.5 py-2 rounded-xl flex items-start justify-between gap-2 transition ${
                        isSelected
                          ? "bg-emerald-50 border border-emerald-200"
                          : "hover:bg-slate-50 border border-transparent"
                      }`}
                    >
                      <div className="space-y-0.5 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="flex items-center gap-1 shrink-0" aria-hidden="true">
                            {option.swatches.map((hex) => (
                              <span
                                key={hex}
                                className="w-2.5 h-2.5 rounded-full border border-slate-300/70"
                                style={{ backgroundColor: hex }}
                              />
                            ))}
                          </span>
                          <span className="text-xs font-extrabold text-slate-900">
                            {option.label}
                          </span>
                        </div>
                        <p className="text-[10px] text-slate-500 leading-snug">
                          {option.description}
                        </p>
                      </div>
                      {isSelected && (
                        <span className="text-xs font-black text-emerald-700 shrink-0">✓</span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div
            data-api-status={badge.status}
            className={`flex items-center gap-1.5 text-[10px] sm:text-[11px] border px-2 py-1 sm:px-2.5 sm:py-1.5 rounded-full whitespace-nowrap ${badge.badgeClass}`}
          >
            <span className={`w-2 h-2 rounded-full ${badge.dotClass}`}></span>
            <span className="font-bold">{badge.label}</span>
          </div>

          {/* Mobile Menu Toggle */}
          <button
            type="button"
            data-testid="mobile-menu-button"
            aria-expanded={isMobileMenuOpen}
            aria-controls="mobile-nav-drawer"
            aria-label="Toggle navigation menu"
            onClick={() => setIsMobileMenuOpen((prev) => !prev)}
            className="md:hidden w-8 h-8 flex items-center justify-center rounded-lg border border-slate-200 bg-slate-100 hover:bg-slate-200 text-slate-700 text-sm font-bold transition"
          >
            {isMobileMenuOpen ? "✕" : "☰"}
          </button>
        </div>
      </div>

      {/* Collapsible Mobile Navigation Drawer */}
      {isMobileMenuOpen && (
        <div
          id="mobile-nav-drawer"
          data-testid="mobile-nav-drawer"
          className="md:hidden border-t border-slate-200 bg-white px-4 py-3 space-y-2.5 shadow-lg"
        >
          {totalPrice !== null && (
            <div className="flex items-center justify-between bg-slate-100 border border-slate-200 px-3 py-2 rounded-xl text-xs">
              <span className="text-slate-500 font-semibold">Total Build Estimate</span>
              <span className="font-extrabold text-slate-900">RM {totalPrice.toFixed(2)}</span>
            </div>
          )}
          <nav className="grid grid-cols-2 gap-1.5" aria-label="Mobile Navigation">
            {navLinks.map((link) => {
              const isActive = location.pathname === link.path;
              return (
                <Link
                  key={link.path}
                  to={link.path}
                  onClick={() => setIsMobileMenuOpen(false)}
                  className={`min-h-[42px] px-3 py-2 rounded-xl border text-xs font-bold flex items-center transition ${
                    isActive
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200 shadow-sm"
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {link.name}
                </Link>
              );
            })}
          </nav>
        </div>
      )}
    </header>
  );
}
