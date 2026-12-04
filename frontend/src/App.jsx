import { useState, useEffect } from "react";
import { BrowserRouter as Router, Routes, Route } from "react-router-dom";

// Layout Components
import Navigation from "./components/Navigation";
import Footer from "./components/Footer";
import FeedbackModal from "./components/FeedbackModal";

// Page Views
import Home from "./pages/Home";
import Builder from "./pages/Builder";
import Optimize from "./pages/Optimize";
import Catalog from "./pages/Catalog";
import Diagnostics from "./pages/Diagnostics";
import AnnouncementBar from "./components/AnnouncementBar";
import Energy from "./pages/Energy";
import Validation from "./pages/Validation";
import {
  API_STATUS,
  checkBackendHealth,
  extractApiErrorMessage,
  resolveSimulationTransition,
} from "./utils/uiStateHelpers";
import { applyTheme, getInitialTheme } from "./utils/theme";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://localhost:8000";

function App() {
  const urlParams = new URLSearchParams(window.location.search);
  const [dbComponents, setDbComponents] = useState({});
  const [currentBuild, setCurrentBuild] = useState({
    cpu: urlParams.get("cpu") || "i5_12400F",
    mobo: urlParams.get("mobo") || "b660m_ds3h",
    gpu: urlParams.get("gpu") || "rtx_4060_twin",
    cooler: urlParams.get("cooler") || "air_ag400",
    case: urlParams.get("case") || "atx_mesh",
    ram: urlParams.get("ram") || "ddr4_16gb",
    psu: urlParams.get("psu") || "psu_550w",
    storage: urlParams.get("storage") || "ssd_500gb",
  });
  const [simState, setSimState] = useState({
    status: "idle",
    result: null,
    error: null,
  });
  const [apiStatus, setApiStatus] = useState(API_STATUS.CHECKING);
  const [dbError, setDbError] = useState(null);
  const [retryCounter, setRetryCounter] = useState(0);

  const [targetGame, setTargetGame] = useState(urlParams.get("game") || "Cyberpunk 2077");
  const [targetResolution, setTargetResolution] = useState(urlParams.get("res") || "1080p");
  const [ambientTemp, setAmbientTemp] = useState(Number(urlParams.get("temp")) || 30.0);
  const [isDbLoaded, setIsDbLoaded] = useState(false);
  const [isFeedbackOpen, setIsFeedbackOpen] = useState(false);
  const [theme, setTheme] = useState(getInitialTheme);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  // Single startup health check + catalog fetch (no polling)
  useEffect(() => {
    const controller = new AbortController();
    let isCancelled = false;

    const loadCatalogAndHealth = async () => {
      await Promise.resolve();
      if (isCancelled) return;
      setApiStatus(API_STATUS.CHECKING);
      setDbError(null);

      const health = await checkBackendHealth(BACKEND_URL, (url) =>
        fetch(url, { signal: controller.signal })
      );
      if (isCancelled) return;

      if (health !== API_STATUS.CONNECTED) {
        setApiStatus(health);
        setDbError(
          health === API_STATUS.DISCONNECTED
            ? "Cannot reach the EcoBuild backend API. Check your network connection or backend service."
            : "EcoBuild backend health check returned an unavailable status."
        );
        return;
      }

      try {
        const endpoints = {
          cpu: "/cpus",
          mobo: "/motherboards",
          gpu: "/gpus",
          cooler: "/coolers",
          case: "/cases",
          ram: "/rams",
          storage: "/storages",
          psu: "/psus",
        };

        const tempDb = {};
        for (const type of Object.keys(endpoints)) {
          const res = await fetch(`${BACKEND_URL}${endpoints[type]}`, {
            signal: controller.signal,
          });
          if (!res.ok) {
            const errJson = await res.json().catch(() => null);
            const msg = extractApiErrorMessage(
              errJson,
              `Catalog endpoint ${endpoints[type]} returned HTTP ${res.status}`
            );
            const err = new Error(msg);
            err.httpStatus = res.status;
            throw err;
          }
          const data = await res.json();

          tempDb[type] = {};
          data.forEach((item) => {
            const idKey =
              item[`${type}_id`] ||
              item["mobo_id"] ||
              item["cooler_id"] ||
              item["case_id"] ||
              item["ram_id"] ||
              item["storage_id"] ||
              item["psu_id"];
            tempDb[type][idKey] = item;
          });
        }
        if (isCancelled) return;
        setDbComponents(tempDb);
        setApiStatus(API_STATUS.CONNECTED);
        setIsDbLoaded(true);
      } catch (err) {
        if (err?.name === "AbortError" || isCancelled) return;
        console.error("Failed to load catalog from backend:", err);
        setApiStatus(err?.httpStatus ? API_STATUS.UNAVAILABLE : API_STATUS.DISCONNECTED);
        setDbError(err?.message || "Failed to retrieve hardware catalog from backend.");
      }
    };

    loadCatalogAndHealth();

    // Silent analytics ping (non-blocking)
    fetch(`${BACKEND_URL}/analytics/visit`, { method: "POST", signal: controller.signal }).catch(
      () => {}
    );

    return () => {
      isCancelled = true;
      controller.abort();
    };
  }, [retryCounter]);

  // Trigger simulation engine and clear stale results on any failed request
  useEffect(() => {
    if (!isDbLoaded) return;

    const controller = new AbortController();
    let isCancelled = false;

    const runSimulation = async () => {
      await Promise.resolve();
      if (isCancelled) return;
      setSimState((prev) => resolveSimulationTransition(prev, { type: "start" }));

      try {
        const response = await fetch(`${BACKEND_URL}/simulate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: controller.signal,
          body: JSON.stringify({
            cpu_id: currentBuild.cpu,
            mobo_id: currentBuild.mobo,
            gpu_id: currentBuild.gpu,
            cooler_id: currentBuild.cooler,
            case_id: currentBuild.case,
            ram_id: currentBuild.ram,
            psu_id: currentBuild.psu,
            storage_id: currentBuild.storage,
            game_name: targetGame,
            resolution: targetResolution,
            ambient_temp: ambientTemp,
          }),
        });
        if (isCancelled) return;

        if (response.ok) {
          const data = await response.json();
          if (isCancelled) return;
          setSimState((prev) =>
            resolveSimulationTransition(prev, { type: "success", result: data })
          );
          setApiStatus(API_STATUS.CONNECTED);
        } else {
          const errJson = await response.json().catch(() => null);
          if (isCancelled) return;
          const detail = extractApiErrorMessage(
            errJson,
            `Simulation request failed (HTTP ${response.status})`
          );
          setSimState((prev) =>
            resolveSimulationTransition(prev, { type: "error", error: detail })
          );
          if (response.status >= 500) {
            setApiStatus(API_STATUS.UNAVAILABLE);
          }
        }
      } catch (err) {
        if (err?.name === "AbortError" || isCancelled) return;
        console.error("Simulation request failed:", err);
        setSimState((prev) =>
          resolveSimulationTransition(prev, {
            type: "error",
            error: "Unable to reach EcoBuild simulation API. Stale simulation results cleared.",
          })
        );
        setApiStatus(API_STATUS.DISCONNECTED);
      }
    };

    runSimulation();

    return () => {
      isCancelled = true;
      controller.abort();
    };
  }, [currentBuild, targetGame, targetResolution, ambientTemp, isDbLoaded]);

  if (!isDbLoaded) {
    return (
      <Router>
        <div className="eb-app-shell min-h-screen bg-slate-50 flex flex-col justify-between">
          <div>
            <AnnouncementBar apiStatus={apiStatus} />
            <Navigation result={null} apiStatus={apiStatus} theme={theme} setTheme={setTheme} />
          </div>
          <div className="flex flex-col items-center justify-center px-4 py-16 space-y-4">
            {dbError ? (
              <div className="max-w-md w-full bg-white border border-red-200 rounded-2xl p-6 shadow-sm text-center space-y-3">
                <span className="inline-block text-xs font-bold uppercase tracking-wider text-red-700 bg-red-50 border border-red-200 px-2.5 py-1 rounded-full">
                  {apiStatus === API_STATUS.DISCONNECTED ? "Backend Disconnected" : "Backend Unavailable"}
                </span>
                <h2 className="text-slate-900 font-extrabold text-base">
                  Unable to Load EcoBuild Catalog
                </h2>
                <p className="text-slate-600 text-xs leading-relaxed">{dbError}</p>
                <button
                  type="button"
                  onClick={() => {
                    setDbError(null);
                    setApiStatus(API_STATUS.CHECKING);
                    setRetryCounter((c) => c + 1);
                  }}
                  className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-lg transition"
                >
                  Retry Connection
                </button>
              </div>
            ) : (
              <>
                <div className="w-12 h-12 border-4 border-slate-200 border-t-emerald-600 rounded-full animate-spin"></div>
                <h2 className="text-slate-600 font-bold tracking-widest text-sm uppercase animate-pulse">
                  Connecting to EcoBuild API...
                </h2>
                <h3 className="text-slate-400 text-xs tracking-wide text-center max-w-xs">
                  Verifying backend health and retrieving catalog data. Hosted cold starts may take up to 40 seconds.
                </h3>
              </>
            )}
          </div>
          <Footer />
        </div>
      </Router>
    );
  }

  return (
    <Router>
      <div className="eb-app-shell bg-slate-50 text-slate-800 min-h-screen flex flex-col justify-between selection:bg-emerald-100 selection:text-emerald-900">
        {/* Top Status & Schedule Banner */}
        <AnnouncementBar apiStatus={apiStatus} />
        <Navigation
          result={simState.result}
          apiStatus={apiStatus}
          theme={theme}
          setTheme={setTheme}
        />

        <div className="flex-grow pb-20">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route
              path="/builder"
              element={
                <Builder
                  db={dbComponents}
                  build={currentBuild}
                  setBuild={setCurrentBuild}
                  result={simState.result}
                  simulationStatus={simState.status}
                  simulationError={simState.error}
                  game={targetGame}
                  setGame={setTargetGame}
                  res={targetResolution}
                  setRes={setTargetResolution}
                  ambientTemp={ambientTemp}
                  setAmbientTemp={setAmbientTemp}
                  backendUrl={BACKEND_URL}
                />
              }
            />
            <Route
              path="/optimize"
              element={
                <Optimize
                  setBuild={setCurrentBuild}
                  setGame={setTargetGame}
                  setRes={setTargetResolution}
                  backendUrl={BACKEND_URL}
                />
              }
            />
            <Route path="/catalog" element={<Catalog db={dbComponents} />} />
            <Route
              path="/diagnostics"
              element={
                <Diagnostics
                  build={currentBuild}
                  db={dbComponents}
                  result={simState.result}
                  simulationStatus={simState.status}
                  simulationError={simState.error}
                  ambientTemp={ambientTemp}
                />
              }
            />
            <Route
              path="/energy"
              element={
                <Energy
                  build={currentBuild}
                  db={dbComponents}
                />
              }
            />
            <Route
              path="/validation"
              element={
                <Validation
                  backendUrl={BACKEND_URL}
                  db={dbComponents}
                  apiStatus={apiStatus}
                  result={simState.result}
                />
              }
            />
          </Routes>
        </div>

        {/* Floating Feedback Trigger */}
        <button
          onClick={() => setIsFeedbackOpen(true)}
          className="fixed bottom-3.5 right-3.5 sm:bottom-5 sm:right-5 z-40 bg-slate-900/90 hover:bg-slate-900 text-white text-[11px] sm:text-xs font-semibold px-3 sm:px-3.5 py-2 rounded-full shadow-lg backdrop-blur-md border border-slate-700/60 flex items-center gap-1.5 sm:gap-2 transition-all hover:scale-105"
        >
          <span className="text-sm">💬</span>
          <span>Feedback / Report</span>
        </button>

        <FeedbackModal
          isOpen={isFeedbackOpen}
          onClose={() => setIsFeedbackOpen(false)}
          currentBuild={currentBuild}
          backendUrl={BACKEND_URL}
        />

        <Footer />
      </div>
    </Router>
  );
}

export default App;
