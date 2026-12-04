import { useState } from "react";
import { API_STATUS, getAnnouncementStatusBadge } from "../utils/uiStateHelpers";

export default function AnnouncementBar({ apiStatus = API_STATUS.CHECKING }) {
  const [isVisible, setIsVisible] = useState(() => {
    if (typeof sessionStorage === "undefined") return true;
    return sessionStorage.getItem("ecobuild_announcement_closed") !== "true";
  });

  if (!isVisible) return null;

  const badge = getAnnouncementStatusBadge(apiStatus);

  const handleDismiss = () => {
    setIsVisible(false);
    if (typeof sessionStorage !== "undefined") {
      sessionStorage.setItem("ecobuild_announcement_closed", "true");
    }
  };

  return (
    <div className="bg-slate-900 text-slate-200 border-b border-slate-800 text-[11px] py-2 px-4 relative z-50">
      <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2 pr-6 text-center sm:text-left">
        <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2">
          <span
            data-api-status={badge.status}
            className={`inline-flex items-center gap-1 border px-2 py-0.5 rounded-full font-bold text-[10px] ${badge.badgeClass}`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${badge.dotClass}`}></span>
            {badge.label}
          </span>
          <span>
            <strong>Hosted Cold Starts:</strong> Off-peak cloud visits (00:00 – 07:59 MYT) may experience a ~30s backend warm-up.
          </span>
        </div>

        <div className="hidden sm:flex items-center gap-3 text-slate-400 text-[10px]">
          <span>🔄 <strong>Scheduled Price Refresh:</strong> 02:00 MYT (when available; MSRP fallback otherwise)</span>
        </div>
      </div>

      <button
        onClick={handleDismiss}
        title="Dismiss announcement"
        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white text-xs font-bold px-1.5 py-0.5 rounded transition"
      >
        ✕
      </button>
    </div>
  );
}
