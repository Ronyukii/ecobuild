import asyncio
import base64
import hashlib
import hmac
import json
import logging
import math
import os
import re
import sys
import threading
import urllib.parse
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from starlette.requests import Request

# Windows-specific asyncio policy patch for Playwright subprocesses
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from .compatibility import FORM_FACTOR_RANK, evaluate_build_compatibility
from .database import engine, get_db
from .evaluate_accuracy import compute_live_evaluation_metrics, evaluate_and_export_results
from .migrations import run_schema_migrations
from . import models, schemas
from .prompt_parser import parse_user_build_prompt
from .real_engine import (
    CORE_CALIBRATED_GAMES,
    GAME_PROFILES,
    REFERENCE_CPU_SCORE,
    REFERENCE_GPU_SCORE,
    SUPPORTED_RESOLUTIONS,
    calculate_ground_up_performance,
    calculate_heuristic_performance,
    check_physical_clearances,
)
from .score_provenance import PROVENANCE_FILENAME, load_score_provenance_file
from .scraper import run_global_scraper_pipeline
from .catalog_seeder import _seed_database_from_dir

logger = logging.getLogger(__name__)

# Robust data directory resolution for both local and Render Linux environments
def get_data_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parent.parent / "data",
        Path(__file__).resolve().parent / "data",
        Path.cwd() / "backend" / "data",
        Path.cwd() / "data",
    ]
    for p in candidates:
        if p.exists() and (p / "cpus.json").exists():
            return p
    return candidates[0]

DATA_DIR = get_data_dir()


def get_dev_secret_key() -> Optional[str]:
    """Reads developer dashboard secret from environment configuration without hardcoded fallbacks."""
    raw = os.getenv("ECOBUILD_DEV_SECRET_KEY") or os.getenv("DEV_SECRET_KEY")
    if raw is None:
        return None
    stripped = raw.strip()
    return stripped if stripped else None

class SimulationRequest(BaseModel):
    cpu_id: str
    mobo_id: str
    gpu_id: str
    cooler_id: str
    case_id: str
    ram_id: str
    psu_id: str
    storage_id: str
    game_name: str
    resolution: str
    ambient_temp: float = 30.0 # Default Malaysian tropical room temp (30°C)

class OptimizeRequest(BaseModel):
    budget: Optional[float] = None
    prompt: Optional[str] = None
    game_name: Optional[str] = None
    resolution: Optional[str] = "1080p"
    ambient_temp: Optional[float] = 30.0

# Create all tables first if connecting to a fresh database (like Neon or SQLite),
# then run non-destructive schema migrations to drop legacy spec defaults and enforce FKs.
try:
    models.Base.metadata.create_all(bind=engine)
    run_schema_migrations(engine, raise_on_orphans=False)
except Exception:
    logger.exception("[Database] Schema initialization or migration failed on startup.")

def resolve_gpu_vram_gb(gpu, canonical_gpu=None) -> Optional[int]:
    """
    Resolves VRAM capacity strictly from structured database fields:
    1) Product `gpu.vram_gb` when present and positive.
    2) Valid canonical `GPUModel.vram_gb` as fallback.
    Returns None when neither source provides VRAM (never fabricates 8GB or parses names via regex).
    """
    if gpu is not None:
        raw_vram = gpu.get("vram_gb") if isinstance(gpu, dict) else getattr(gpu, "vram_gb", None)
        if raw_vram is not None and int(raw_vram) > 0:
            return int(raw_vram)
    if canonical_gpu is not None:
        canon_vram = canonical_gpu.get("vram_gb") if isinstance(canonical_gpu, dict) else getattr(canonical_gpu, "vram_gb", None)
        if canon_vram is not None and int(canon_vram) > 0:
            return int(canon_vram)
    return None

def resolve_canonical_gpu_info(gpu, db: Optional[Session] = None, gpu_models: Optional[dict] = None) -> dict:
    """
    Resolves canonical baseline GPU score and identity metadata.
    Uses preloaded `gpu_models` dict when provided (zero SQL queries), or DB lookup if needed.
    Exposes explicit warning and 'product_fallback' source if canonical mapping is missing or broken.
    """
    if not gpu:
        return {
            "score": 0, "model_id": None, "canonical_name": None,
            "score_source": "missing", "canonical_resolved": False,
            "canonical_model": None, "warning": "Missing GPU object during score resolution."
        }
    gid = gpu.get("gpu_id") if isinstance(gpu, dict) else getattr(gpu, "gpu_id", None)
    gname = gpu.get("name", gid) if isinstance(gpu, dict) else getattr(gpu, "name", gid)
    model_id = gpu.get("model_id") if isinstance(gpu, dict) else getattr(gpu, "model_id", None)
    fallback_score = gpu.get("base_score", 0) if isinstance(gpu, dict) else getattr(gpu, "base_score", 0)

    c_model = None
    if model_id:
        if gpu_models is not None:
            c_model = gpu_models.get(model_id)
        elif db is not None:
            c_model = db.query(models.GPUModel).filter(models.GPUModel.model_id == model_id).first()

    if c_model is not None:
        c_score = c_model.get("base_score") if isinstance(c_model, dict) else getattr(c_model, "base_score", None)
        c_name = c_model.get("name") if isinstance(c_model, dict) else getattr(c_model, "name", None)
        if c_score and int(c_score) > 0:
            return {
                "score": int(c_score),
                "model_id": model_id,
                "canonical_name": c_name,
                "score_source": "canonical",
                "canonical_resolved": True,
                "canonical_model": c_model,
                "warning": None,
            }

    warn_msg = (
        f"Canonical Mapping Notice: GPU '{gname}' ({gid}) has unlinked or missing canonical model "
        f"'{model_id}'. Falling back to product score ({fallback_score})."
    )
    logger.warning(warn_msg)
    return {
        "score": int(fallback_score or 0),
        "model_id": model_id,
        "canonical_name": None,
        "score_source": "product_fallback",
        "canonical_resolved": False,
        "canonical_model": c_model,
        "warning": warn_msg,
    }

def resolve_canonical_cpu_info(cpu, db: Optional[Session] = None, cpu_models: Optional[dict] = None) -> dict:
    """
    Resolves canonical baseline CPU score and identity metadata.
    Uses preloaded `cpu_models` dict when provided (zero SQL queries), or DB lookup if needed.
    """
    if not cpu:
        return {
            "score": 0, "model_id": None, "canonical_name": None,
            "score_source": "missing", "canonical_resolved": False,
            "canonical_model": None, "warning": "Missing CPU object during score resolution."
        }
    cid = cpu.get("cpu_id") if isinstance(cpu, dict) else getattr(cpu, "cpu_id", None)
    cname = cpu.get("name", cid) if isinstance(cpu, dict) else getattr(cpu, "name", cid)
    model_id = cpu.get("model_id") if isinstance(cpu, dict) else getattr(cpu, "model_id", None)
    fallback_score = cpu.get("base_score", 0) if isinstance(cpu, dict) else getattr(cpu, "base_score", 0)

    c_model = None
    if model_id:
        if cpu_models is not None:
            c_model = cpu_models.get(model_id)
        elif db is not None:
            c_model = db.query(models.CPUModel).filter(models.CPUModel.model_id == model_id).first()

    if c_model is not None:
        c_score = c_model.get("base_score") if isinstance(c_model, dict) else getattr(c_model, "base_score", None)
        c_name = c_model.get("name") if isinstance(c_model, dict) else getattr(c_model, "name", None)
        if c_score and int(c_score) > 0:
            return {
                "score": int(c_score),
                "model_id": model_id,
                "canonical_name": c_name,
                "score_source": "canonical",
                "canonical_resolved": True,
                "canonical_model": c_model,
                "warning": None,
            }

    warn_msg = (
        f"Canonical Mapping Notice: CPU '{cname}' ({cid}) has unlinked or missing canonical model "
        f"'{model_id}'. Falling back to product score ({fallback_score})."
    )
    logger.warning(warn_msg)
    return {
        "score": int(fallback_score or 0),
        "model_id": model_id,
        "canonical_name": None,
        "score_source": "product_fallback",
        "canonical_resolved": False,
        "canonical_model": c_model,
        "warning": warn_msg,
    }

def resolve_canonical_gpu_score(gpu, db: Optional[Session] = None, gpu_models: Optional[dict] = None) -> int:
    """Backward-compatible wrapper returning canonical GPU score integer."""
    return resolve_canonical_gpu_info(gpu, db=db, gpu_models=gpu_models)["score"]

def resolve_canonical_cpu_score(cpu, db: Optional[Session] = None, cpu_models: Optional[dict] = None) -> int:
    """Backward-compatible wrapper returning canonical CPU score integer."""
    return resolve_canonical_cpu_info(cpu, db=db, cpu_models=cpu_models)["score"]

def get_effective_price_map(db: Session):
    """
    Returns a dictionary mapping model_key -> deterministic marketplace price candidates
    and availability metadata.
    - Only LIVE + is_available=True rows qualify as live candidates.
    - Candidates are deterministically sorted ascending by (price, platform) so DB
      insertion/query order never affects the selected marketplace price.
    - ESTIMATED and UNAVAILABLE rows never override valid LIVE prices.
    """
    scraped = db.query(models.ScrapedPrice).all()
    grouped: dict = {}
    for sp in scraped:
        key = sp.model_key
        curr_price = float(sp.price_rm)
        is_avail = bool(getattr(sp, "is_available", False))
        status = (getattr(sp, "data_status", None) or "UNAVAILABLE").strip().upper()
        samples = int(getattr(sp, "sample_count", 0) or 0)
        shipping = float(getattr(sp, "shipping_rm", 0.0) or 0.0)
        verified_at = getattr(sp, "last_verified_at", None)
        platform = getattr(sp, "platform", None)

        entry = {
            "price": curr_price,
            "platform": platform,
            "is_available": is_avail,
            "data_status": status,
            "sample_count": samples if (is_avail and status == "LIVE") else 0,
            "shipping": shipping,
            "last_verified_at": verified_at,
        }
        grouped.setdefault(key, []).append(entry)

    price_map = {}
    for key, entries in grouped.items():
        live_candidates = sorted(
            (
                e for e in entries
                if e["data_status"] == "LIVE"
                and e["is_available"] is True
                and math.isfinite(e["price"])
                and e["price"] > 0
            ),
            key=lambda e: (e["price"], (e["platform"] or "").lower(), e["platform"] or ""),
        )
        non_live = [e for e in entries if not (e["data_status"] == "LIVE" and e["is_available"])]
        has_estimated = any(e["data_status"] == "ESTIMATED" for e in non_live)
        fallback_status = "ESTIMATED" if has_estimated else "UNAVAILABLE"

        if live_candidates:
            best = dict(live_candidates[0])
            best["live_candidates"] = live_candidates
            best["fallback_status"] = fallback_status
            price_map[key] = best
        else:
            sorted_non_live = sorted(
                non_live,
                key=lambda e: (
                    0 if e["data_status"] == "ESTIMATED" else 1,
                    e["price"],
                    (e["platform"] or "").lower(),
                    e["platform"] or "",
                ),
            )
            rep = dict(sorted_non_live[0]) if sorted_non_live else {
                "price": 0.0,
                "platform": None,
                "is_available": False,
                "data_status": "UNAVAILABLE",
                "sample_count": 0,
                "shipping": 0.0,
                "last_verified_at": None,
            }
            rep["is_available"] = False
            rep["data_status"] = fallback_status
            rep["sample_count"] = 0
            rep["live_candidates"] = []
            rep["fallback_status"] = fallback_status
            price_map[key] = rep
    return price_map


def resolve_price_details(model_id: str, catalog_msrp: float, price_map: dict) -> dict:
    """
    Single unified price resolver shared by catalog, /simulate, /optimize, and /export/bom.
    Only `data_status == 'LIVE'` with `is_available == True` and realistic outlier bounds (>= 65% MSRP)
    qualifies as a verified live marketplace price. Among qualifying candidates across Shopee and
    Lazada, deterministically selects the lowest valid LIVE price regardless of row order.
    ESTIMATED, UNAVAILABLE, and sub-floor outlier rows never override a valid LIVE price.
    """
    msrp = float(catalog_msrp)
    outlier_floor = msrp * 0.65

    if model_id in price_map:
        item = price_map[model_id]
        raw_status = (item.get("data_status") or "UNAVAILABLE").strip().upper()
        fallback_status = (item.get("fallback_status") or ("ESTIMATED" if raw_status == "ESTIMATED" else "UNAVAILABLE")).strip().upper()

        if "live_candidates" in item:
            candidates = sorted(
                item["live_candidates"],
                key=lambda c: (float(c.get("price", 0.0)), (c.get("platform") or "").lower(), c.get("platform") or ""),
            )
        else:
            # Backward compatibility for callers passing a direct flat row dict
            if raw_status == "LIVE" and bool(item.get("is_available", False)):
                candidates = [item]
            else:
                candidates = []

        for cand in candidates:
            cand_status = (cand.get("data_status") or "UNAVAILABLE").strip().upper()
            cand_avail = bool(cand.get("is_available", False))
            cand_price = float(cand.get("price", msrp))
            if cand_status == "LIVE" and cand_avail and math.isfinite(cand_price) and cand_price > 0 and cand_price >= outlier_floor:
                platform_name = cand.get("platform") or "Marketplace"
                return {
                    "price": cand_price,
                    "msrp": msrp,
                    "is_available": True,
                    "is_live_price": True,
                    "data_status": "LIVE",
                    "platform": platform_name,
                    "best_platform": platform_name,
                    "sample_count": int(cand.get("sample_count", 1) or 1),
                }

        preserved_status = "ESTIMATED" if fallback_status == "ESTIMATED" else "UNAVAILABLE"
        return {
            "price": msrp,
            "msrp": msrp,
            "is_available": False,
            "is_live_price": False,
            "data_status": preserved_status,
            "platform": "Catalog MSRP (Scraped Unavailable)" if preserved_status == "UNAVAILABLE" else "Catalog MSRP (Estimated Listing Ignored)",
            "best_platform": None,
            "sample_count": 0,
        }

    return {
        "price": msrp,
        "msrp": msrp,
        "is_available": False,
        "is_live_price": False,
        "data_status": "UNAVAILABLE",
        "platform": "Catalog MSRP",
        "best_platform": None,
        "sample_count": 0,
    }

def run_scraper_in_background():
    """
    Spawns an isolated thread with a Windows Proactor event loop
    so Playwright can launch Chromium subprocesses without NotImplementedError.
    """
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    # Run the scraper coroutine inside this thread's new event loop
    asyncio.run(run_global_scraper_pipeline())

# --- BACKGROUND SCHEDULER ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = AsyncIOScheduler()
    # Schedules the thread-safe worker at 2:00 AM daily
    scheduler.add_job(lambda: threading.Thread(target=run_scraper_in_background, daemon=True).start(), 'cron', hour=2, minute=0)
    scheduler.start()
    logger.info("[System] Background Autonomous Scheduler Activated.")
    yield
    scheduler.shutdown()
    logger.info("[System] Background Scheduler Shutdown gracefully.")

# --- FASTAPI APP INITIALIZATION ---
app = FastAPI(
    title="EcoBuild API", 
    description="Heuristic PC Builder Simulation Engine",
    lifespan=lifespan  # <-- This hooks the scheduler to the server startup
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"status": "online", "message": "EcoBuild Prediction Engine Active"}

@app.get("/ping", response_model=schemas.PingResponse)
def ping():
    return {"status": "ok"}


def _serialize_column_value(value: Any) -> Any:
    """Converts SQLAlchemy Decimal values cleanly into Python floats for JSON responses."""
    if isinstance(value, Decimal):
        return float(value)
    return value


def _build_compatibility_summary(compat: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a uniform compatibility summary envelope shared across API endpoints."""
    checks = list(compat.get("checks") or [])
    incompatible_findings = [c for c in checks if c.get("status") == "INCOMPATIBLE"]
    unverified_findings = [c for c in checks if c.get("status") == "UNVERIFIED"]
    warning_findings = [c for c in checks if c.get("status") == "WARNING"]
    return {
        "overall_status": compat["overall_status"],
        "is_compatible": compat["is_compatible"],
        "has_known_incompatibility": compat.get("has_known_incompatibility", len(incompatible_findings) > 0),
        "has_unverified": compat.get("has_unverified", len(unverified_findings) > 0),
        "has_warnings": compat.get("has_warnings", len(warning_findings) > 0),
        "counts": compat["counts"],
        "warnings": list(compat.get("warnings") or []),
        "checks": checks,
    }


def _serialize_catalog_item(
    item: Any,
    price_details: Dict[str, Any],
    canonical_model_map: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Serializes an ORM component into a JSON-safe dictionary with standardized
    and backward-compatible pricing metadata (never mutating the ORM instance).
    """
    item_dict = {
        c.name: _serialize_column_value(getattr(item, c.name))
        for c in item.__table__.columns
    }
    msrp_val = round(float(price_details["msrp"]), 2)
    market_val = round(float(price_details["price"]), 2)

    item_dict["price"] = float(item.price)
    item_dict["msrp"] = float(item.price)
    item_dict["market_price"] = float(price_details["price"])
    item_dict["price_rm"] = market_val
    item_dict["msrp_rm"] = msrp_val
    item_dict["is_available"] = bool(price_details["is_available"])
    item_dict["is_live_price"] = bool(price_details["is_live_price"])
    item_dict["data_status"] = price_details.get("data_status", "UNAVAILABLE")
    item_dict["platform"] = price_details["platform"]
    item_dict["price_source"] = price_details["platform"]
    item_dict["best_platform"] = price_details["best_platform"]
    item_dict["sample_count"] = int(price_details.get("sample_count", 0) or 0)

    if canonical_model_map is not None:
        mid = getattr(item, "model_id", None)
        c_model = canonical_model_map.get(mid) if mid else None
        if c_model is not None and getattr(c_model, "base_score", None):
            item_dict["canonical_base_score"] = int(c_model.base_score)
            item_dict["canonical_model_name"] = getattr(c_model, "name", None)
            item_dict["score_source"] = "canonical"
        else:
            item_dict["canonical_base_score"] = int(getattr(item, "base_score", 0) or 0)
            item_dict["canonical_model_name"] = None
            item_dict["score_source"] = "product_fallback"

    return item_dict


_RECOGNIZED_NON_NVME_TYPES = {"sata", "sata_ssd", "sata_hdd", "2.5_sata", "sata3", "sata_iii", "hdd"}


def _is_recognized_non_nvme_storage(storage_type: Optional[str]) -> bool:
    """Identifies recognized non-NVMe SATA/HDD storage types without inventing compatibility for unknown buses."""
    if not storage_type:
        return False
    s_norm = str(storage_type).strip().lower()
    if not s_norm or s_norm == "nvme_m2":
        return False
    return s_norm in _RECOGNIZED_NON_NVME_TYPES or "sata" in s_norm


def _select_pareto_ram_candidates(candidate_rams: list, effective_prices: Dict[Any, float]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Computes catalog-driven Pareto-optimal RAM frontiers per RAM generation and channel mode.
    Retains the cheapest valid kit at each strictly shorter module height without a magic 35mm threshold.
    """
    ram_types = sorted({r.ram_type for r in candidate_rams if r.ram_type})
    ram_candidates_by_type: Dict[str, List[Dict[str, Any]]] = {}

    for rtype in ram_types:
        type_rams = [r for r in candidate_rams if r.ram_type == rtype]
        frontier: List[Dict[str, Any]] = []

        for is_dual_group in (1, 0):
            group = [
                r for r in type_rams
                if (1 if int(r.channels) >= 2 else 0) == is_dual_group
            ]
            group.sort(
                key=lambda r: (
                    float(effective_prices[("ram", r.ram_id)]),
                    int(r.height_mm),
                    -int(r.capacity_gb),
                    r.ram_id,
                )
            )
            min_height_seen = float("inf")
            for r in group:
                h_mm = int(r.height_mm)
                if h_mm < min_height_seen:
                    r_ch = int(r.channels)
                    frontier.append({
                        "obj": r,
                        "id": r.ram_id,
                        "ram_type": r.ram_type,
                        "ch": r_ch,
                        "is_dual": 1 if r_ch >= 2 else 0,
                        "height_mm": h_mm,
                        "price": float(effective_prices[("ram", r.ram_id)]),
                    })
                    min_height_seen = h_mm

        ram_candidates_by_type[rtype] = frontier

    return ram_candidates_by_type


@app.post("/seed", status_code=201)
def seed_database_from_fixtures(clean: bool = False, db: Session = Depends(get_db)):
    """
    Reads external JSON fixtures, validates canonical CPU/GPU references, and
    safely upserts parent canonical models before dependent components into the DB.
    """
    return _seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=clean)

@app.post("/simulate", response_model=schemas.SimulationResponse)
def simulate_build_configuration(request: SimulationRequest, db: Session = Depends(get_db)):
    if request.game_name not in GAME_PROFILES:
        supported = sorted(list(GAME_PROFILES.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported game '{request.game_name}'. Supported games: {supported}"
        )
    if request.resolution not in SUPPORTED_RESOLUTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported resolution '{request.resolution}'. Supported resolutions: {list(SUPPORTED_RESOLUTIONS)}"
        )

    cpu = db.query(models.CPU).filter(models.CPU.cpu_id == request.cpu_id).first()
    mobo = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == request.mobo_id).first()
    gpu = db.query(models.GPU).filter(models.GPU.gpu_id == request.gpu_id).first()
    cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == request.cooler_id).first()
    case = db.query(models.Case).filter(models.Case.case_id == request.case_id).first()
    ram = db.query(models.RAM).filter(models.RAM.ram_id == request.ram_id).first()
    psu = db.query(models.PSU).filter(models.PSU.psu_id == request.psu_id).first()
    storage = db.query(models.Storage).filter(models.Storage.storage_id == request.storage_id).first()

    if not all([cpu, mobo, gpu, cooler, case, ram, psu, storage]):
        missing = []
        if not cpu: missing.append(f"CPU: '{request.cpu_id}'")
        if not mobo: missing.append(f"Mobo: '{request.mobo_id}'")
        if not gpu: missing.append(f"GPU: '{request.gpu_id}'")
        if not cooler: missing.append(f"Cooler: '{request.cooler_id}'")
        if not case: missing.append(f"Case: '{request.case_id}'")
        if not ram: missing.append(f"RAM: '{request.ram_id}'")
        if not psu: missing.append(f"PSU: '{request.psu_id}'")
        if not storage: missing.append(f"Storage: '{request.storage_id}'")
        raise HTTPException(
            status_code=404,
            detail=f"Simulation failed. Missing components: {', '.join(missing)}"
        )

    gpu_info = resolve_canonical_gpu_info(gpu, db=db)
    cpu_info = resolve_canonical_cpu_info(cpu, db=db)

    # 1. Shared Compatibility & Clearance Verification
    compat = evaluate_build_compatibility(
        cpu=cpu, mobo=mobo, gpu=gpu, cooler=cooler, case=case, ram=ram, psu=psu, storage=storage,
        canonical_gpu=gpu_info["canonical_model"], canonical_cpu=cpu_info["canonical_model"],
    )
    warnings = list(compat["warnings"])

    if gpu_info["warning"]:
        warnings.append(gpu_info["warning"])
    if cpu_info["warning"]:
        warnings.append(cpu_info["warning"])

    # 2. Call Upgraded Heuristic Prediction Engine
    gpu_vram = resolve_gpu_vram_gb(gpu, gpu_info["canonical_model"])
    if gpu_vram is None:
        warnings.append(f"Unverified GPU VRAM: VRAM capacity unavailable for {gpu.name}; VRAM deficit penalties skipped.")
    ram_ch = getattr(ram, 'channels', 2) or 2

    engine_result = calculate_heuristic_performance(
        gpu_score=gpu_info["score"],
        cpu_score=cpu_info["score"],
        cpu_tdp=cpu.tdp_watts,
        gpu_tdp=gpu.tdp_watts,
        cooler_max_tdp=cooler.max_tdp,
        case_airflow_coef=float(case.airflow_coef),
        game_name=request.game_name,
        resolution=request.resolution,
        gpu_vram_gb=gpu_vram,
        ambient_temp=request.ambient_temp,
        ram_channels=ram_ch
    )

    engine_result["telemetry"]["inputs"].update({
        "gpu_model_id": gpu_info["model_id"],
        "cpu_model_id": cpu_info["model_id"],
        "gpu_score_source": gpu_info["score_source"],
        "cpu_score_source": cpu_info["score_source"],
        "gpu_canonical_resolved": gpu_info["canonical_resolved"],
        "cpu_canonical_resolved": cpu_info["canonical_resolved"],
    })

    if engine_result["bottleneck_detected"]:
        warnings.append(f"CPU Bottleneck: {cpu.name} limits {gpu.name} throughput by ~{engine_result['bottleneck_severity_pct']}%.")
    if "THROTTLING" in engine_result["thermal_status"]:
        warnings.append(f"Thermal Alarm: {engine_result['thermal_status']} detected inside {case.name} under {request.ambient_temp}°C ambient.")
    if "VRAM Deficit" in engine_result["vram_status"]:
        warnings.append(f"VRAM Bottleneck: {gpu.name} ({gpu_vram}GB) exceeds memory ceiling for {request.game_name} at {request.resolution}.")

    # Dynamic pricing from scraped market data (only count truly LIVE available prices)
    price_map = get_effective_price_map(db)
    price_items = [
        (cpu.cpu_id, cpu.price),
        (mobo.mobo_id, mobo.price),
        (gpu.gpu_id, gpu.price),
        (cooler.cooler_id, cooler.price),
        (case.case_id, case.price),
        (ram.ram_id, ram.price),
        (psu.psu_id, psu.price),
        (storage.storage_id, storage.price),
    ]
    resolved_details = [resolve_price_details(cid, cprice, price_map) for cid, cprice in price_items]
    total_price_rm = sum(d["price"] for d in resolved_details)
    live_count = sum(1 for d in resolved_details if d["is_live_price"])

    if live_count == len(resolved_details):
        pricing_source = "Live Scraped Market (Shopee/Lazada)"
    elif live_count > 0:
        pricing_source = f"Mixed ({live_count}/8 Live Market, {len(resolved_details) - live_count}/8 Catalog MSRP)"
    else:
        pricing_source = "Catalog MSRP Fallback"

    # Multi-resolution scaling for the active game & full 15-game capability matrix
    resolution_scaling: Dict[str, Dict[str, Any]] = {}
    for res_key in SUPPORTED_RESOLUTIONS:
        if res_key == request.resolution:
            r_perf = engine_result
        else:
            r_perf = calculate_heuristic_performance(
                gpu_score=gpu_info["score"],
                cpu_score=cpu_info["score"],
                cpu_tdp=cpu.tdp_watts,
                gpu_tdp=gpu.tdp_watts,
                cooler_max_tdp=cooler.max_tdp,
                case_airflow_coef=float(case.airflow_coef),
                game_name=request.game_name,
                resolution=res_key,
                gpu_vram_gb=gpu_vram,
                ambient_temp=request.ambient_temp,
                ram_channels=ram_ch,
            )
        resolution_scaling[res_key] = {
            "resolution": res_key,
            "predicted_fps": r_perf["predicted_fps"],
            "fps_1pct_low": r_perf["fps_1pct_low"],
            "frametime_stability_pct": r_perf["frametime_stability_pct"],
            "vram_status": r_perf["vram_status"],
            "bottleneck_status": "CPU Bottleneck" if r_perf["bottleneck_detected"] else "Balanced Synergy",
        }

    all_games_performance: List[Dict[str, Any]] = []
    for g_name, g_prof in GAME_PROFILES.items():
        if g_name == request.game_name:
            g_perf = engine_result
        else:
            g_perf = calculate_heuristic_performance(
                gpu_score=gpu_info["score"],
                cpu_score=cpu_info["score"],
                cpu_tdp=cpu.tdp_watts,
                gpu_tdp=gpu.tdp_watts,
                cooler_max_tdp=cooler.max_tdp,
                case_airflow_coef=float(case.airflow_coef),
                game_name=g_name,
                resolution=request.resolution,
                gpu_vram_gb=gpu_vram,
                ambient_temp=request.ambient_temp,
                ram_channels=ram_ch,
            )
        all_games_performance.append({
            "game": g_name,
            "category": g_prof.get("category", "AAA"),
            "calibration_status": g_prof.get("calibration_status", "reviewer_anchored"),
            "preset_note": g_prof.get("preset_note"),
            "predicted_fps": g_perf["predicted_fps"],
            "fps_1pct_low": g_perf["fps_1pct_low"],
            "frametime_stability_pct": g_perf["frametime_stability_pct"],
            "vram_status": g_perf["vram_status"],
            "bottleneck_status": "CPU Bottleneck" if g_perf["bottleneck_detected"] else "Balanced Synergy",
        })

    return {
        "total_price_rm": round(total_price_rm, 2),
        "predicted_fps": engine_result["predicted_fps"],
        "fps_1pct_low": engine_result["fps_1pct_low"],
        "frametime_stability_pct": engine_result["frametime_stability_pct"],
        "cpu_temp_c": engine_result["cpu_temp_c"],
        "gpu_temp_c": engine_result["gpu_temp_c"],
        "case_internal_temp_c": engine_result["case_internal_temp_c"],
        "ambient_temp_c": engine_result["ambient_temp_c"],
        "predicted_temp_c": engine_result["cpu_temp_c"],
        "thermal_status": engine_result["thermal_status"],
        "vram_status": engine_result["vram_status"],
        "bottleneck_status": "CPU Bottleneck" if engine_result["bottleneck_detected"] else "Balanced Synergy",
        "bottleneck_percentage": engine_result["bottleneck_severity_pct"],
        "warnings": warnings,
        "compatibility": _build_compatibility_summary(compat),
        "pricing_source": pricing_source,
        "live_priced_components": live_count,
        "telemetry": engine_result["telemetry"],
        "algorithmic_telemetry": engine_result.get("telemetry"),
        "resolution_scaling": resolution_scaling,
        "all_games_performance": all_games_performance,
    }

@app.post("/optimize", response_model=schemas.OptimizeResponse)
def optimize_build_configuration(request: OptimizeRequest, db: Session = Depends(get_db)):
    """
    Branch-and-Bound Constrained PC Build Optimizer with Natural Language Intent.
    Preloads canonical models, precomputes deterministic clearances and lossless dominance pruning,
    and verifies winning candidates through the shared 19-check compatibility service.
    """
    active_resolution = request.resolution or "1080p"
    if active_resolution not in SUPPORTED_RESOLUTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported resolution '{active_resolution}'. Supported resolutions: {list(SUPPORTED_RESOLUTIONS)}"
        )
    if request.game_name is not None and request.game_name not in GAME_PROFILES:
        supported = sorted(list(GAME_PROFILES.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported game '{request.game_name}'. Supported games: {supported}"
        )
    active_ambient = float(request.ambient_temp if request.ambient_temp is not None else 30.0)

    # 1. Preload catalog, canonical models, and scraped market pricing ONCE (zero in-loop DB queries)
    cpus = db.query(models.CPU).filter(models.CPU.is_reference_only == False).all()
    mobos = db.query(models.Motherboard).all()
    gpus = db.query(models.GPU).filter(models.GPU.is_reference_only == False).all()
    coolers = db.query(models.Cooler).all()
    cases = db.query(models.Case).all()
    rams = db.query(models.RAM).all()
    storages = db.query(models.Storage).all()
    psus = db.query(models.PSU).all()

    if not all([cpus, mobos, gpus, coolers, cases, rams, storages, psus]):
        raise HTTPException(
            status_code=400,
            detail="Hardware catalog is empty. Please run POST /seed first."
        )

    gpu_model_map = {m.model_id: m for m in db.query(models.GPUModel).all()}
    cpu_model_map = {m.model_id: m for m in db.query(models.CPUModel).all()}
    price_map = get_effective_price_map(db)
    price_details_lookup: Dict[Any, Dict[str, Any]] = {}
    effective_prices: Dict[Any, float] = {}

    for cat_key, item_list, id_attr in [
        ("cpu", cpus, "cpu_id"), ("mobo", mobos, "mobo_id"), ("gpu", gpus, "gpu_id"),
        ("cooler", coolers, "cooler_id"), ("case", cases, "case_id"), ("ram", rams, "ram_id"),
        ("storage", storages, "storage_id"), ("psu", psus, "psu_id")
    ]:
        for item in item_list:
            item_id = getattr(item, id_attr)
            p_det = resolve_price_details(item_id, item.price, price_map)
            price_details_lookup[(cat_key, item_id)] = p_det
            effective_prices[(cat_key, item_id)] = float(p_det["price"])

    gpu_info_map = {
        g.gpu_id: resolve_canonical_gpu_info(g, db=None, gpu_models=gpu_model_map)
        for g in gpus
    }
    cpu_info_map = {
        c.cpu_id: resolve_canonical_cpu_info(c, db=None, cpu_models=cpu_model_map)
        for c in cpus
    }
    gpu_vram_map = {
        g.gpu_id: resolve_gpu_vram_gb(g, gpu_info_map[g.gpu_id]["canonical_model"])
        for g in gpus
    }

    # 2. Parse User Prompt & Resolve Active Constraints
    parsed = parse_user_build_prompt(
        request.prompt or "", cpus, gpus,
        gpu_models=gpu_model_map, cpu_models=cpu_model_map
    )
    if parsed.get("extracted_resolution") in SUPPORTED_RESOLUTIONS:
        active_resolution = parsed["extracted_resolution"]
    active_game = request.game_name or (
        parsed.get("extracted_game") if parsed.get("extracted_game") in GAME_PROFILES else None
    )

    active_budget = request.budget if request.budget is not None else parsed["extracted_budget"]
    pinned_cpu = parsed["pinned_cpu"]
    pinned_gpu = parsed["pinned_gpu"]
    pinned_gpus = parsed.get("pinned_gpus") or ([pinned_gpu] if pinned_gpu else [])
    ram_pref = parsed["ram_capacity_gb"]
    storage_pref = parsed.get("storage_capacity_gb")
    ff_pref = parsed["form_factor_pref"]

    if not active_budget:
        base_cpu = effective_prices[("cpu", pinned_cpu.cpu_id)] if pinned_cpu else 650.0
        base_gpu = (
            min(effective_prices[("gpu", g.gpu_id)] for g in pinned_gpus)
            if pinned_gpus
            else (effective_prices[("gpu", pinned_gpu.gpu_id)] if pinned_gpu else 1400.0)
        )
        active_budget = round(base_cpu + base_gpu + 1600.0, 2)

    if pinned_cpu:
        eval_cpus_orm = [pinned_cpu]
    elif parsed.get("brand_cpu"):
        b_cpu = parsed["brand_cpu"]
        filtered_cpus = [
            c for c in cpus
            if b_cpu in str((cpu_model_map.get(c.model_id).brand if c.model_id in cpu_model_map else c.brand) or c.name).lower()
        ]
        eval_cpus_orm = filtered_cpus or cpus
    else:
        eval_cpus_orm = cpus

    if pinned_gpus:
        eval_gpus_orm = pinned_gpus
    elif parsed.get("brand_gpu"):
        b_gpu = parsed["brand_gpu"]
        filtered_gpus = [
            g for g in gpus
            if b_gpu in str((gpu_model_map.get(g.model_id).brand if g.model_id in gpu_model_map else g.brand) or g.name).lower()
        ]
        eval_gpus_orm = filtered_gpus or gpus
    else:
        eval_gpus_orm = gpus

    # 3. Extract plain Python attributes once (avoids ORM mutation and loop overhead)
    cpus_rec = sorted(
        [
            {
                "obj": c,
                "id": c.cpu_id,
                "price": effective_prices[("cpu", c.cpu_id)],
                "socket": c.socket,
                "tdp": c.tdp_watts,
                "score": cpu_info_map[c.cpu_id]["score"],
                "canon": cpu_info_map[c.cpu_id]["canonical_model"],
                "pcie_gen": getattr(c, "pcie_gen", None),
            }
            for c in eval_cpus_orm
        ],
        key=lambda r: (-r["score"], r["price"], r["id"]),
    )

    gpus_rec = []
    for g in eval_gpus_orm:
        g_info = gpu_info_map[g.gpu_id]
        g_power_type = str(getattr(g, "power_connector", "") or "").lower()
        gpus_rec.append({
            "obj": g,
            "id": g.gpu_id,
            "price": effective_prices[("gpu", g.gpu_id)],
            "score": g_info["score"],
            "canon": g_info["canonical_model"],
            "vram": gpu_vram_map[g.gpu_id],
            "tdp": g.tdp_watts,
            "slot_thickness": float(g.slot_thickness) if getattr(g, "slot_thickness", None) is not None else None,
            "length_mm": getattr(g, "length_mm", None),
            "power_type": g_power_type,
            "is_16pin": any(tok in g_power_type for tok in ("12v-2x6", "12vhpwr", "16-pin")),
            "min_pcie_cables": getattr(g, "min_pcie_cables", None),
            "pcie_lanes": getattr(g, "pcie_lanes", None),
        })
    gpus_rec.sort(key=lambda r: (-r["score"], r["price"], r["id"]))

    sorted_storages = sorted(
        storages,
        key=lambda s: (
            0 if (not storage_pref or (getattr(s, "capacity_gb", 0) or 0) >= storage_pref) else 1,
            effective_prices[("storage", s.storage_id)],
            s.storage_id,
        ),
    )
    nvme_storages = [s for s in sorted_storages if getattr(s, "type", None) == "NVMe_M2"]
    non_nvme_storages = [
        s for s in sorted_storages
        if _is_recognized_non_nvme_storage(getattr(s, "type", None))
    ]
    cheapest_nvme_orm = nvme_storages[0] if nvme_storages else None
    cheapest_non_nvme_orm = non_nvme_storages[0] if non_nvme_storages else None

    cheapest_nvme_rec = (
        {
            "obj": cheapest_nvme_orm,
            "id": cheapest_nvme_orm.storage_id,
            "type": cheapest_nvme_orm.type,
            "price": effective_prices[("storage", cheapest_nvme_orm.storage_id)],
        }
        if cheapest_nvme_orm is not None else None
    )
    cheapest_non_nvme_rec = (
        {
            "obj": cheapest_non_nvme_orm,
            "id": cheapest_non_nvme_orm.storage_id,
            "type": cheapest_non_nvme_orm.type,
            "price": effective_prices[("storage", cheapest_non_nvme_orm.storage_id)],
        }
        if cheapest_non_nvme_orm is not None else None
    )

    def _select_storage_for_mobo(mobo_rec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if mobo_rec["has_m2"] and cheapest_nvme_rec is not None:
            return cheapest_nvme_rec
        if mobo_rec["m2_slots"] is not None and cheapest_non_nvme_rec is not None:
            return cheapest_non_nvme_rec
        return None

    complete_rams = [
        r for r in rams
        if r.ram_type is not None
        and r.capacity_gb is not None and int(r.capacity_gb) > 0
        and r.speed_mhz is not None and int(r.speed_mhz) > 0
        and r.channels is not None and int(r.channels) >= 1
        and r.height_mm is not None and int(r.height_mm) > 0
    ]

    candidate_rams = [r for r in complete_rams if int(r.capacity_gb) == ram_pref] if ram_pref else complete_rams
    if not candidate_rams:
        candidate_rams = complete_rams

    ram_candidates_by_type = _select_pareto_ram_candidates(candidate_rams, effective_prices)

    psus_rec = sorted(
        [
            {
                "obj": p,
                "id": p.psu_id,
                "price": effective_prices[("psu", p.psu_id)],
                "wattage": p.wattage,
                "form_factor": getattr(p, "form_factor", None),
                "length_mm": getattr(p, "length_mm", None),
                "has_12vhpwr": getattr(p, "has_12vhpwr", None),
                "pcie_8pin_count": getattr(p, "pcie_8pin_count", None),
            }
            for p in psus
        ],
        key=lambda p: (p["price"], p["id"]),
    )

    eval_cases_orm = [c for c in cases if c.form_factor == "ITX"] if ff_pref == "ITX" else cases
    eval_mobos_orm = [m for m in mobos if m.form_factor == "ITX"] if ff_pref == "ITX" else mobos

    cases_rec = [
        {
            "obj": cs,
            "id": cs.case_id,
            "name": cs.name,
            "form_factor": cs.form_factor,
            "ff_rank": FORM_FACTOR_RANK.get(cs.form_factor, 0),
            "psu_ffs": {s.strip() for s in str(getattr(cs, "supported_psu_form_factors", "") or "").split(",") if s.strip()},
            "max_psu_len": getattr(cs, "max_psu_len_mm", None),
            "max_gpu_slots": float(cs.max_gpu_slots) if getattr(cs, "max_gpu_slots", None) is not None else None,
            "max_gpu_len_mm": getattr(cs, "max_gpu_len_mm", None),
            "max_cooler_height_mm": getattr(cs, "max_cooler_height_mm", None),
            "max_radiator_mm": getattr(cs, "max_radiator_mm", None),
            "airflow_coef": float(cs.airflow_coef),
            "price": effective_prices[("case", cs.case_id)],
        }
        for cs in eval_cases_orm
    ]

    mobos_rec = [
        {
            "obj": m,
            "id": m.mobo_id,
            "socket": m.socket,
            "form_factor": m.form_factor,
            "ff_rank": FORM_FACTOR_RANK.get(m.form_factor, 99),
            "ram_type": m.ram_type,
            "m2_slots": m.m2_slots_count,
            "has_m2": m.m2_slots_count is not None and int(m.m2_slots_count) > 0,
            "max_tdp": m.max_recommended_cpu_tdp,
            "pcie_gen": getattr(m, "pcie_gen", None),
            "has_usb_c": getattr(m, "has_usb_c_header", None),
            "price": effective_prices[("mobo", m.mobo_id)],
            "compat_complete": (
                m.socket is not None
                and m.form_factor in FORM_FACTOR_RANK
                and m.ram_type is not None
                and m.m2_slots_count is not None
                and m.max_recommended_cpu_tdp is not None
                and getattr(m, "pcie_gen", None) is not None
                and getattr(m, "has_usb_c_header", None) is not None
            ),
        }
        for m in eval_mobos_orm
    ]

    coolers_rec = sorted(
        [
            {
                "obj": cl,
                "id": cl.cooler_id,
                "sockets": {s.strip() for s in str(getattr(cl, "socket_list", "") or "").split(",") if s.strip()},
                "max_tdp": cl.max_tdp,
                "ram_limit": getattr(cl, "max_ram_clearance_mm", None),
                "type": getattr(cl, "type", None),
                "height_mm": getattr(cl, "height_mm", None),
                "rad_size_mm": getattr(cl, "rad_size_mm", None),
                "price": effective_prices[("cooler", cl.cooler_id)],
            }
            for cl in coolers
        ],
        key=lambda cl: (cl["price"], cl["id"]),
    )

    # 4. Precompute GPU x Case and Cooler x Case physical clearances with exact rejection reasons
    gpu_case_ok = {}
    gpu_case_reason = {}
    for g in gpus_rec:
        gid = g["id"]
        g_slots = g["slot_thickness"]
        for cs in cases_rec:
            csid = cs["id"]
            if g_slots is None or cs["max_gpu_slots"] is None:
                gpu_case_ok[(gid, csid)] = False
                gpu_case_reason[(gid, csid)] = "missing"
                continue
            if g_slots > cs["max_gpu_slots"]:
                gpu_case_ok[(gid, csid)] = False
                gpu_case_reason[(gid, csid)] = "clearance"
                continue
            clr_g = check_physical_clearances(
                gpu_id=gid, cooler_id="", case_id=csid,
                gpu_length_mm=g["length_mm"],
                case_name=cs["name"],
                case_max_gpu_len_mm=cs["max_gpu_len_mm"],
            )
            has_gpu_conflict = any(m.startswith("GPU Collision") for m in clr_g["conflicts"])
            has_gpu_unverified = any("GPU Clearance" in m for m in clr_g["unverified"])
            if has_gpu_conflict:
                gpu_case_ok[(gid, csid)] = False
                gpu_case_reason[(gid, csid)] = "clearance"
            elif has_gpu_unverified:
                gpu_case_ok[(gid, csid)] = False
                gpu_case_reason[(gid, csid)] = "missing"
            else:
                gpu_case_ok[(gid, csid)] = True
                gpu_case_reason[(gid, csid)] = "ok"

    cooler_case_ok = {}
    cooler_case_reason = {}
    for cl in coolers_rec:
        clid = cl["id"]
        for cs in cases_rec:
            csid = cs["id"]
            clr_c = check_physical_clearances(
                gpu_id="", cooler_id=clid, case_id=csid,
                cooler_type=cl["type"],
                cooler_height_mm=cl["height_mm"],
                cooler_rad_size_mm=cl["rad_size_mm"],
                case_name=cs["name"],
                case_max_cooler_height_mm=cs["max_cooler_height_mm"],
                case_max_radiator_mm=cs["max_radiator_mm"],
            )
            has_cl_conflict = any(not m.startswith("GPU Collision") for m in clr_c["conflicts"])
            has_cl_unverified = any("GPU Clearance" not in m for m in clr_c["unverified"])
            if has_cl_conflict:
                cooler_case_ok[(clid, csid)] = False
                cooler_case_reason[(clid, csid)] = "clearance"
            elif has_cl_unverified:
                cooler_case_ok[(clid, csid)] = False
                cooler_case_reason[(clid, csid)] = "missing"
            else:
                cooler_case_ok[(clid, csid)] = True
                cooler_case_reason[(clid, csid)] = "ok"

    # Search Space & Pruning Telemetry Counters (separated by actual cause)
    total_pairs = len(cpus_rec) * len(gpus_rec)
    pruned_by_budget = 0
    pruned_by_physical_clearance = 0
    pruned_by_electrical_or_platform = 0
    pruned_by_missing_specs = 0
    pruned_by_dominance_bound = 0
    feasible_evaluations = 0

    best_winner_orm: Optional[Dict[str, Any]] = None
    best_winner_metrics: Optional[Dict[str, Any]] = None
    best_compat: Optional[Dict[str, Any]] = None
    best_winner_results: Optional[Dict[str, Any]] = None
    best_rank = (-1.0, -1, float('-inf'))

    all_catalog_games = list(GAME_PROFILES.keys())
    objective_games = [active_game] if active_game else list(CORE_CALIBRATED_GAMES)
    perf_cache = {}
    composite_cache = {}

    def _eval_composite(gpu_score, cpu_score, cpu_tdp, gpu_tdp, cooler_max_tdp, case_airflow_coef, gpu_vram, ram_ch):
        ckey = (gpu_score, cpu_score, cpu_tdp, gpu_tdp, cooler_max_tdp, case_airflow_coef, gpu_vram, ram_ch)
        cached = composite_cache.get(ckey)
        if cached is not None:
            return cached

        game_fps_map = {}
        result_map = {}
        log_fps_sum = 0.0
        for g_name in objective_games:
            res = perf_cache.get((ckey, g_name))
            if res is None:
                res = calculate_heuristic_performance(
                    gpu_score=gpu_score,
                    cpu_score=cpu_score,
                    cpu_tdp=cpu_tdp,
                    gpu_tdp=gpu_tdp,
                    cooler_max_tdp=cooler_max_tdp,
                    case_airflow_coef=case_airflow_coef,
                    game_name=g_name,
                    resolution=active_resolution,
                    gpu_vram_gb=gpu_vram,
                    ambient_temp=active_ambient,
                    ram_channels=ram_ch
                )
                perf_cache[(ckey, g_name)] = res
            fps_val = res["predicted_fps"]
            game_fps_map[g_name] = fps_val
            result_map[g_name] = res
            anchor_fps = GAME_PROFILES[g_name]["gpu_anchor_fps"]
            log_fps_sum += math.log(max(1e-6, fps_val / anchor_fps))

        comp = round(math.exp(log_fps_sum / len(objective_games)) * 100.0, 2)
        out = (comp, game_fps_map, result_map)
        composite_cache[ckey] = out
        return out

    # Precompute socket-viable motherboards (with lossless Pareto dominance pruning) and coolers per CPU
    cpu_mobos_map = {}
    cpu_coolers_map = {}
    for c in cpus_rec:
        csock = c["socket"]
        ctdp = c["tdp"]
        viable_m = [
            m for m in mobos_rec
            if m["socket"] == csock and m["max_tdp"] is not None and ctdp <= m["max_tdp"]
        ]
        # Lossless motherboard dominance per (ram_type, has_m2):
        # keep incomplete entries conservatively, keep cheapest per ff_rank,
        # and prune strictly larger ff_rank if no cheaper than a smaller ff_rank.
        kept_incomplete = [m for m in viable_m if not m["compat_complete"]]
        by_group = {}
        for m in viable_m:
            if not m["compat_complete"]:
                continue
            grp_key = (m["ram_type"], m["has_m2"], m["ff_rank"])
            prev = by_group.get(grp_key)
            tie_key = (m["price"], 0 if m["has_usb_c"] else 1, -(m["pcie_gen"] or 0), m["id"])
            if prev is None or tie_key < prev[0]:
                by_group[grp_key] = (tie_key, m)

        dominant_complete = []
        bucket_pairs = {(rt, hm) for (rt, hm, _) in by_group.keys()}
        for rt, hm in bucket_pairs:
            best_smaller_price = float('inf')
            for ff_r in sorted(ff_r2 for (rt2, hm2, ff_r2) in by_group.keys() if rt2 == rt and hm2 == hm):
                cand = by_group[(rt, hm, ff_r)][1]
                if cand["price"] < best_smaller_price:
                    dominant_complete.append(cand)
                    best_smaller_price = cand["price"]

        dom_list = sorted(kept_incomplete + dominant_complete, key=lambda m: (m["price"], m["ff_rank"], m["id"]))
        cpu_mobos_map[c["id"]] = dom_list
        cpu_coolers_map[c["id"]] = [
            cl for cl in coolers_rec
            if csock in cl["sockets"] and cl["max_tdp"] is not None and ctdp <= cl["max_tdp"]
        ]

    # 5. Branch-and-Bound Execution Loop
    for cpu in cpus_rec:
        canonical_cpu_score = cpu["score"]
        viable_mobos = cpu_mobos_map[cpu["id"]]
        viable_coolers = cpu_coolers_map[cpu["id"]]
        if not viable_mobos or not viable_coolers:
            pruned_by_electrical_or_platform += len(gpus_rec)
            continue

        min_cooler_price = viable_coolers[0]["price"]
        max_cooler_tdp = max(cl["max_tdp"] for cl in viable_coolers)

        for gpu in gpus_rec:
            core_cost = cpu["price"] + gpu["price"]
            canonical_gpu_score = gpu["score"]
            gpu_vram = gpu["vram"]

            if gpu["slot_thickness"] is None or not gpu["power_type"] or gpu["min_pcie_cables"] is None:
                pruned_by_missing_specs += 1
                continue

            total_system_tdp = cpu["tdp"] + gpu["tdp"] + 50
            req_psu_wattage = total_system_tdp / 0.80

            is_16pin_gpu = gpu["is_16pin"]
            gpu_cables_req = gpu["min_pcie_cables"]
            power_psus = []
            saw_psu_missing_connector = False
            for p in psus_rec:
                if p["wattage"] < req_psu_wattage:
                    continue
                if p["has_12vhpwr"] is None or p["pcie_8pin_count"] is None:
                    saw_psu_missing_connector = True
                    continue
                if is_16pin_gpu:
                    if not (bool(p["has_12vhpwr"]) or int(p["pcie_8pin_count"]) >= int(gpu_cables_req)):
                        continue
                else:
                    if int(p["pcie_8pin_count"]) < int(gpu_cables_req):
                        continue
                power_psus.append(p)

            if not power_psus:
                if saw_psu_missing_connector:
                    pruned_by_missing_specs += 1
                else:
                    pruned_by_electrical_or_platform += 1
                continue

            if is_16pin_gpu and len(power_psus) > 1:
                power_psus.sort(key=lambda p: (p["price"], 0 if p["has_12vhpwr"] else 1, p["id"]))

            # Precompute cheapest compatible PSU per GPU-compatible case once per (cpu, gpu) pair
            gpu_case_psu_list = []
            gid = gpu["id"]
            saw_clearance_block = False
            for cs in cases_rec:
                g_cs_reason = gpu_case_reason[(gid, cs["id"])]
                if g_cs_reason != "ok":
                    if g_cs_reason == "clearance":
                        saw_clearance_block = True
                    continue
                if cs["max_psu_len"] is None or not cs["psu_ffs"]:
                    continue
                valid_psu = None
                for p in power_psus:
                    if p["form_factor"] is None or p["length_mm"] is None:
                        continue
                    if p["form_factor"] in cs["psu_ffs"] and p["length_mm"] <= cs["max_psu_len"]:
                        valid_psu = p
                        break
                    saw_clearance_block = True
                if valid_psu is not None:
                    gpu_case_psu_list.append((cs, valid_psu, cs["price"] + valid_psu["price"]))

            if not gpu_case_psu_list:
                if saw_clearance_block:
                    pruned_by_physical_clearance += 1
                else:
                    pruned_by_missing_specs += 1
                continue

            gpu_case_psu_list.sort(key=lambda row: (row[2], -row[0]["airflow_coef"], row[0]["id"]))
            max_pair_airflow = max(row[0]["airflow_coef"] for row in gpu_case_psu_list)
            min_case_psu_cost = gpu_case_psu_list[0][2]

            # Exact pair-level budget + upper-bound dominance pruning
            mobo_ram_floors = []
            max_pair_dual = 0
            saw_mobo_missing_storage = False
            for mobo in viable_mobos:
                st_rec = _select_storage_for_mobo(mobo)
                r_cands = ram_candidates_by_type.get(mobo["ram_type"]) or []
                if st_rec is None and mobo["m2_slots"] is None:
                    saw_mobo_missing_storage = True
                if st_rec and r_cands:
                    min_r_price = min(r["price"] for r in r_cands)
                    mobo_ram_floors.append(mobo["price"] + min_r_price + st_rec["price"])
                    if any(r["is_dual"] for r in r_cands):
                        max_pair_dual = 1

            if not mobo_ram_floors:
                if saw_mobo_missing_storage:
                    pruned_by_missing_specs += 1
                else:
                    pruned_by_electrical_or_platform += 1
                continue

            min_pair_cost = core_cost + min(mobo_ram_floors) + min_cooler_price + min_case_psu_cost
            if min_pair_cost > active_budget:
                pruned_by_budget += 1
                continue

            pair_max_ch = 2 if max_pair_dual else 1
            pair_upper_score, _, _ = _eval_composite(
                canonical_gpu_score, canonical_cpu_score,
                cpu["tdp"], gpu["tdp"], max_cooler_tdp, max_pair_airflow,
                gpu_vram, pair_max_ch
            )
            if (pair_upper_score, max_pair_dual) < (best_rank[0], best_rank[1]) or (
                (pair_upper_score, max_pair_dual) == (best_rank[0], best_rank[1]) and -min_pair_cost <= best_rank[2]
            ):
                pruned_by_dominance_bound += 1
                continue

            for mobo in viable_mobos:
                mobo_ff_rank = mobo["ff_rank"]
                storage_cand = _select_storage_for_mobo(mobo)
                if not storage_cand:
                    if mobo["m2_slots"] is None:
                        pruned_by_missing_specs += 1
                    else:
                        pruned_by_electrical_or_platform += 1
                    continue

                mobo_cases = [row for row in gpu_case_psu_list if mobo_ff_rank <= row[0]["ff_rank"]]
                if not mobo_cases:
                    pruned_by_physical_clearance += 1
                    continue

                min_mobo_case_psu_cost = mobo_cases[0][2]
                max_mobo_airflow = max(row[0]["airflow_coef"] for row in mobo_cases)

                ram_cands = ram_candidates_by_type.get(mobo["ram_type"]) or []
                for ram in ram_cands:
                    ram_ch = ram["ch"]
                    ram_dual = ram["is_dual"]
                    ram_height = ram["height_mm"]
                    subtotal = core_cost + mobo["price"] + ram["price"] + storage_cand["price"]
                    ram_min_total = subtotal + min_cooler_price + min_mobo_case_psu_cost

                    if ram_min_total > active_budget:
                        pruned_by_budget += 1
                        continue

                    ram_upper_score, _, _ = _eval_composite(
                        canonical_gpu_score, canonical_cpu_score,
                        cpu["tdp"], gpu["tdp"], max_cooler_tdp, max_mobo_airflow,
                        gpu_vram, ram_ch
                    )
                    if (ram_upper_score, ram_dual) < (best_rank[0], best_rank[1]) or (
                        (ram_upper_score, ram_dual) == (best_rank[0], best_rank[1]) and -ram_min_total <= best_rank[2]
                    ):
                        pruned_by_dominance_bound += 1
                        continue

                    for cooler in viable_coolers:
                        cl_ram_limit = cooler["ram_limit"]
                        if ram_height is None or cl_ram_limit is None:
                            pruned_by_missing_specs += 1
                            continue
                        if ram_height > cl_ram_limit:
                            pruned_by_physical_clearance += 1
                            continue

                        cl_subtotal = subtotal + cooler["price"]
                        if (cl_subtotal + min_mobo_case_psu_cost) > active_budget:
                            pruned_by_budget += 1
                            break

                        cl_id = cooler["id"]
                        cl_tdp = cooler["max_tdp"]
                        cl_upper_score, _, _ = _eval_composite(
                            canonical_gpu_score, canonical_cpu_score,
                            cpu["tdp"], gpu["tdp"], cl_tdp, max_mobo_airflow,
                            gpu_vram, ram_ch
                        )
                        if (cl_upper_score, ram_dual) < (best_rank[0], best_rank[1]) or (
                            (cl_upper_score, ram_dual) == (best_rank[0], best_rank[1]) and -(cl_subtotal + min_mobo_case_psu_cost) <= best_rank[2]
                        ):
                            pruned_by_dominance_bound += 1
                            continue

                        for cs, valid_psu, cs_psu_cost in mobo_cases:
                            total_cost = cl_subtotal + cs_psu_cost
                            if total_cost > active_budget:
                                pruned_by_budget += 1
                                break

                            cl_cs_reason = cooler_case_reason[(cl_id, cs["id"])]
                            if cl_cs_reason == "clearance":
                                pruned_by_physical_clearance += 1
                                continue
                            if cl_cs_reason == "missing":
                                pruned_by_missing_specs += 1
                                continue

                            feasible_evaluations += 1
                            composite_score, game_fps_map, result_map = _eval_composite(
                                canonical_gpu_score, canonical_cpu_score,
                                cpu["tdp"], gpu["tdp"], cl_tdp, cs["airflow_coef"],
                                gpu_vram, ram_ch
                            )
                            candidate_rank = (composite_score, ram_dual, -total_cost)
                            if candidate_rank <= best_rank:
                                pruned_by_dominance_bound += 1
                                continue

                            # Authoritative shared 19-check compatibility gate for strictly improving candidates
                            compat = evaluate_build_compatibility(
                                cpu=cpu["obj"], mobo=mobo["obj"], gpu=gpu["obj"], cooler=cooler["obj"], case=cs["obj"],
                                ram=ram["obj"], psu=valid_psu["obj"], storage=storage_cand["obj"],
                                canonical_gpu=gpu["canon"],
                                canonical_cpu=cpu["canon"],
                            )
                            if not compat["is_compatible"]:
                                if compat.get("has_known_incompatibility"):
                                    incompat_cats = {
                                        c.get("category") for c in compat.get("incompatible_findings", [])
                                    }
                                    if "Clearance" in incompat_cats or "Form Factor" in incompat_cats:
                                        pruned_by_physical_clearance += 1
                                    else:
                                        pruned_by_electrical_or_platform += 1
                                else:
                                    pruned_by_missing_specs += 1
                                continue

                            best_rank = candidate_rank
                            best_compat = compat
                            best_winner_results = result_map
                            best_winner_orm = {
                                "cpu": cpu["obj"],
                                "mobo": mobo["obj"],
                                "gpu": gpu["obj"],
                                "cooler": cooler["obj"],
                                "case": cs["obj"],
                                "ram": ram["obj"],
                                "psu": valid_psu["obj"],
                                "storage": storage_cand["obj"],
                            }
                            best_winner_metrics = {
                                "total_price_rm": round(total_cost, 2),
                                "composite_gaming_score": composite_score,
                                "catalog_game_fps": dict(game_fps_map),
                            }
                            if (composite_score, ram_dual) == (cl_upper_score, ram_dual):
                                break

    pruned_by_compatibility_total = (
        pruned_by_physical_clearance
        + pruned_by_electrical_or_platform
        + pruned_by_missing_specs
    )

    if not best_winner_orm or not best_winner_metrics or not best_compat or not best_winner_results:
        storage_issue = (
            cheapest_nvme_rec is None and cheapest_non_nvme_rec is None
        ) or (
            cheapest_non_nvme_rec is None and all((m["m2_slots"] or 0) <= 0 for m in mobos_rec)
        )
        infeasible_msg = (
            "No compatible storage configuration exists in the catalog for the available motherboards."
            if storage_issue
            else f"No physically and electrically compatible configuration could be synthesized under RM {active_budget:,.2f}. Try increasing the budget ceiling."
        )
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INFEASIBLE_CONFIGURATION",
                "message": infeasible_msg,
                "active_budget_ceiling_rm": active_budget,
                "resolution": active_resolution,
                "target_game": request.game_name,
                "storage_available": {
                    "nvme_m2": cheapest_nvme_rec is not None,
                    "recognized_non_nvme": cheapest_non_nvme_rec is not None,
                },
                "pruning_summary": {
                    "primary_combinations": total_pairs,
                    "pruned_by_budget_limit": pruned_by_budget,
                    "pruned_by_physical_clearance": pruned_by_physical_clearance,
                    "pruned_by_electrical_or_platform": pruned_by_electrical_or_platform,
                    "pruned_by_missing_specifications": pruned_by_missing_specs,
                    "pruned_by_compatibility_total": pruned_by_compatibility_total,
                    "pruned_by_dominance_bound": pruned_by_dominance_bound,
                    "feasible_candidates_simulated": feasible_evaluations,
                },
            },
        )

    # Populate full catalog game FPS & thermal telemetry for winner
    w_cpu = best_winner_orm["cpu"]
    w_mobo = best_winner_orm["mobo"]
    w_gpu = best_winner_orm["gpu"]
    w_cooler = best_winner_orm["cooler"]
    w_case = best_winner_orm["case"]
    w_ram = best_winner_orm["ram"]
    w_psu = best_winner_orm["psu"]
    w_storage = best_winner_orm["storage"]

    w_cpu_score = cpu_info_map[w_cpu.cpu_id]["score"]
    w_gpu_score = gpu_info_map[w_gpu.gpu_id]["score"]
    w_gpu_vram = gpu_vram_map[w_gpu.gpu_id]
    w_ram_ch = int(w_ram.channels) if getattr(w_ram, "channels", None) else 2

    if any(g not in best_winner_metrics["catalog_game_fps"] for g in all_catalog_games):
        for g_name in all_catalog_games:
            if g_name not in best_winner_metrics["catalog_game_fps"]:
                res = calculate_heuristic_performance(
                    gpu_score=w_gpu_score,
                    cpu_score=w_cpu_score,
                    cpu_tdp=w_cpu.tdp_watts,
                    gpu_tdp=w_gpu.tdp_watts,
                    cooler_max_tdp=w_cooler.max_tdp,
                    case_airflow_coef=float(w_case.airflow_coef),
                    game_name=g_name,
                    resolution=active_resolution,
                    gpu_vram_gb=w_gpu_vram,
                    ambient_temp=active_ambient,
                    ram_channels=w_ram_ch
                )
                best_winner_metrics["catalog_game_fps"][g_name] = res["predicted_fps"]
                best_winner_results[g_name] = res

    primary_game = active_game or "Cyberpunk 2077"
    primary_res = best_winner_results.get(primary_game) or next(iter(best_winner_results.values()))

    # Honest serialized component payloads and standardized pricing metadata (zero ORM mutation)
    serialized_components = {
        "cpu": schemas.CPUProductResponse(
            **_serialize_catalog_item(
                w_cpu, price_details_lookup[("cpu", w_cpu.cpu_id)], canonical_model_map=cpu_model_map
            )
        ),
        "mobo": schemas.MotherboardProductResponse(
            **_serialize_catalog_item(w_mobo, price_details_lookup[("mobo", w_mobo.mobo_id)])
        ),
        "gpu": schemas.GPUProductResponse(
            **_serialize_catalog_item(
                w_gpu, price_details_lookup[("gpu", w_gpu.gpu_id)], canonical_model_map=gpu_model_map
            )
        ),
        "cooler": schemas.CoolerProductResponse(
            **_serialize_catalog_item(w_cooler, price_details_lookup[("cooler", w_cooler.cooler_id)])
        ),
        "case": schemas.CaseProductResponse(
            **_serialize_catalog_item(w_case, price_details_lookup[("case", w_case.case_id)])
        ),
        "ram": schemas.RAMProductResponse(
            **_serialize_catalog_item(w_ram, price_details_lookup[("ram", w_ram.ram_id)])
        ),
        "psu": schemas.PSUProductResponse(
            **_serialize_catalog_item(w_psu, price_details_lookup[("psu", w_psu.psu_id)])
        ),
        "storage": schemas.StorageProductResponse(
            **_serialize_catalog_item(w_storage, price_details_lookup[("storage", w_storage.storage_id)])
        ),
    }

    component_pricing = {}
    live_count = 0
    for cat_key, comp_obj, id_attr in [
        ("cpu", w_cpu, "cpu_id"),
        ("mobo", w_mobo, "mobo_id"),
        ("gpu", w_gpu, "gpu_id"),
        ("cooler", w_cooler, "cooler_id"),
        ("case", w_case, "case_id"),
        ("ram", w_ram, "ram_id"),
        ("psu", w_psu, "psu_id"),
        ("storage", w_storage, "storage_id"),
    ]:
        p_det = price_details_lookup[(cat_key, getattr(comp_obj, id_attr))]
        if p_det["is_live_price"]:
            live_count += 1
        component_pricing[cat_key] = {
            "price_rm": round(p_det["price"], 2),
            "msrp_rm": round(p_det["msrp"], 2),
            "data_status": p_det["data_status"],
            "is_available": bool(p_det["is_available"]),
            "is_live_price": bool(p_det["is_live_price"]),
            "best_platform": p_det["best_platform"],
            "price_source": p_det["platform"],
            "sample_count": int(p_det.get("sample_count", 0) or 0),
        }

    if live_count == 8:
        opt_pricing_source = "Live Scraped Market (Shopee/Lazada)"
    elif live_count > 0:
        opt_pricing_source = f"Mixed ({live_count}/8 Live Market, {8 - live_count}/8 Catalog MSRP)"
    else:
        opt_pricing_source = "Catalog MSRP Fallback"

    checks_by_id = {c["check_id"]: c for c in best_compat["checks"]}
    disclosures: List[str] = []

    fallback_dim_fields: List[str] = []
    if w_case.max_gpu_len_mm is None:
        fallback_dim_fields.append("case.max_gpu_len_mm")
    if w_cooler.type == "Air" and w_case.max_cooler_height_mm is None:
        fallback_dim_fields.append("case.max_cooler_height_mm")
    if w_cooler.type == "AIO":
        if w_cooler.rad_size_mm is None:
            fallback_dim_fields.append("cooler.rad_size_mm")
        if w_case.max_radiator_mm is None:
            fallback_dim_fields.append("case.max_radiator_mm")

    if fallback_dim_fields:
        disclosures.append(
            f"Physical clearance verification relied on HARDWARE_DIMENSIONS reference lookup for {', '.join(fallback_dim_fields)} (database column unavailable)."
        )

    used_non_nvme_fallback = w_storage.type != "NVMe_M2"
    if used_non_nvme_fallback:
        if cheapest_nvme_rec is None:
            storage_rationale = (
                f"Selected {w_storage.name} ({w_storage.type}) because no NVMe_M2 drive was available in the catalog. "
                "Motherboard SATA port/drive-bay counts are not modeled in the database schema."
            )
            disclosures.append(
                f"Storage fallback active: no NVMe_M2 SKU available; selected {w_storage.type} drive without modeled motherboard SATA port count."
            )
        else:
            storage_rationale = (
                f"Selected {w_storage.name} ({w_storage.type}) because {w_mobo.name} has 0 M.2 slots "
                "(NVMe_M2 drives exist in the catalog but require an M.2 slot). "
                "Motherboard SATA port/drive-bay counts are not modeled in the database schema."
            )
            disclosures.append(
                f"Storage fallback active: selected {w_storage.type} drive because {w_mobo.name} has 0 M.2 slots "
                "(motherboard SATA port count is not modeled in the database schema)."
            )
    else:
        st_check = checks_by_id.get("storage_mobo_interface")
        if st_check and st_check["status"] == "WARNING":
            storage_rationale = (
                f"Selected {w_storage.name} ({w_storage.type}); notice: {st_check['message']}"
            )
            disclosures.append(st_check["message"])
        else:
            storage_rationale = (
                f"Selected {w_storage.name} ({w_storage.type}) for {w_mobo.name} ({w_mobo.m2_slots_count} M.2 slots)."
            )

    ram_channel_desc = "dual-channel" if w_ram_ch >= 2 else "single-channel (budget-constrained fallback)"
    ram_cap_check = checks_by_id.get("ram_capacity_config")
    ram_clr_text = (
        "unrestricted overhang clearance"
        if getattr(w_cooler, "max_ram_clearance_mm", None) == 999
        else f"{w_cooler.max_ram_clearance_mm}mm cooler RAM clearance"
    )
    ram_rationale = (
        f"Allocated {w_ram.name} ({w_ram.capacity_gb}GB {w_ram.ram_type}, {w_ram.height_mm}mm) with "
        f"{ram_channel_desc} configuration ({ram_clr_text})."
    )
    if w_ram_ch < 2:
        disclosures.append(
            f"Memory bandwidth trade-off: selected single-channel kit ({w_ram.name}) due to budget constraints."
        )
    if ram_cap_check and ram_cap_check["status"] == "WARNING":
        ram_rationale += f" Warning: {ram_cap_check['message']}"
        disclosures.append(ram_cap_check["message"])

    psu_conn_check = checks_by_id.get("gpu_psu_power_connectors")
    psu_rationale = (
        f"Provisioned {w_psu.wattage}W {w_psu.form_factor} unit ({w_psu.efficiency}) delivering wattage and connector headroom over estimated "
        f"{w_cpu.tdp_watts + w_gpu.tdp_watts + 50}W peak demand."
    )
    if psu_conn_check and psu_conn_check["status"] == "WARNING":
        psu_rationale += f" Notice: {psu_conn_check['message']}"
        disclosures.append(psu_conn_check["message"])

    mobo_rationale = (
        f"Paired {w_mobo.name} ({w_mobo.form_factor}) to match {w_cpu.socket} socket with VRM rated for "
        f"{w_mobo.max_recommended_cpu_tdp}W (CPU requires {w_cpu.tdp_watts}W)."
    )
    pcie_check = checks_by_id.get("pcie_bandwidth_x8")
    if pcie_check and pcie_check["status"] == "WARNING":
        mobo_rationale += f" PCIe Warning: {pcie_check['message']}"
        disclosures.append(pcie_check["message"])
    usbc_check = checks_by_id.get("case_mobo_usbc_header")
    if usbc_check and usbc_check["status"] == "WARNING":
        mobo_rationale += f" Front USB-C Warning: {usbc_check['message']}"
        disclosures.append(usbc_check["message"])

    chassis_cooler_rationale = (
        f"Matched {w_cooler.name} ({w_cooler.max_tdp}W TDP rating) and {w_gpu.name} inside {w_case.name} ({w_case.form_factor})"
    )
    if fallback_dim_fields:
        chassis_cooler_rationale += f" using HARDWARE_DIMENSIONS fallback for {', '.join(fallback_dim_fields)}."
    else:
        chassis_cooler_rationale += " using persisted database chassis/cooler dimensions."

    rationales = {
        "processor": f"Selected {w_cpu.name} ({w_cpu.socket}) to satisfy compute requirements.",
        "motherboard": mobo_rationale,
        "memory": ram_rationale,
        "power_supply": psu_rationale,
        "storage": storage_rationale,
        "chassis_cooler_fit": chassis_cooler_rationale,
    }
    if best_compat["has_warnings"]:
        rationales["compatibility_advisories"] = (
            f"Build passed all blocking compatibility gates with {best_compat['counts']['warning']} advisory warning(s): "
            + " | ".join(
                c["message"] for c in best_compat["checks"] if c["status"] == "WARNING"
            )
        )

    opt_warnings = list(best_compat["warnings"])
    if gpu_info_map[w_gpu.gpu_id]["warning"]:
        opt_warnings.append(gpu_info_map[w_gpu.gpu_id]["warning"])
    if cpu_info_map[w_cpu.cpu_id]["warning"]:
        opt_warnings.append(cpu_info_map[w_cpu.cpu_id]["warning"])

    return {
        **serialized_components,
        "total_price_rm": best_winner_metrics["total_price_rm"],
        "composite_gaming_score": best_winner_metrics["composite_gaming_score"],
        "catalog_game_fps": best_winner_metrics["catalog_game_fps"],
        "target_game": active_game,
        "resolution": active_resolution,
        "predicted_fps": best_winner_metrics["catalog_game_fps"].get(
            primary_game, primary_res["predicted_fps"]
        ),
        "cpu_temp_c": primary_res["cpu_temp_c"],
        "gpu_temp_c": primary_res["gpu_temp_c"],
        "case_internal_temp_c": primary_res["case_internal_temp_c"],
        "thermal_status": primary_res["thermal_status"],
        "pricing_source": opt_pricing_source,
        "live_priced_components": live_count,
        "component_pricing": component_pricing,
        "compatibility": _build_compatibility_summary(best_compat),
        "warnings": opt_warnings,
        "optimizer_telemetry": {
            "execution_mode": (
                "Hybrid (Prompt + Budget)"
                if (request.prompt and request.budget)
                else ("Prompt Intent" if request.prompt else "Budget-Driven Branch-and-Bound")
            ),
            "active_budget_ceiling_rm": active_budget,
            "target_game": active_game,
            "resolution": active_resolution,
            "natural_language_audit": {
                "raw_prompt": request.prompt,
                "parsing_notes": parsed["parsing_notes"],
            },
            "search_space_pruning": {
                "primary_combinations": total_pairs,
                "pruned_by_budget_limit": pruned_by_budget,
                "pruned_by_physical_clearance": pruned_by_physical_clearance,
                "pruned_by_electrical_or_platform": pruned_by_electrical_or_platform,
                "pruned_by_missing_specifications": pruned_by_missing_specs,
                "pruned_by_compatibility_total": pruned_by_compatibility_total,
                "pruned_by_dominance_bound": pruned_by_dominance_bound,
                "feasible_candidates_simulated": feasible_evaluations,
            },
            "optimization_criteria": {
                "objective": (
                    f"Maximize {active_game} FPS Index"
                    if active_game
                    else "Maximize Geometric Mean Composite FPS Index (4 Calibrated Core Benchmarks)"
                ),
                "evaluated_catalog_titles": objective_games,
                "composite_score_achieved": best_winner_metrics["composite_gaming_score"],
            },
            "selection_rationales": rationales,
            "storage_selection": {
                "nvme_storage_available": cheapest_nvme_rec is not None,
                "non_nvme_storage_available": cheapest_non_nvme_rec is not None,
                "selected_storage_type": w_storage.type,
                "used_non_nvme_fallback": used_non_nvme_fallback,
            },
            "assumptions_and_disclosures": disclosures,
        },
    }

@app.post("/compare-groundup")
def compare_groundup_vs_realworld(request: SimulationRequest, db: Session = Depends(get_db)):
    if request.game_name not in GAME_PROFILES:
        supported = sorted(list(GAME_PROFILES.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported game '{request.game_name}'. Supported games: {supported}"
        )
    if request.resolution not in SUPPORTED_RESOLUTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported resolution '{request.resolution}'. Supported resolutions: {list(SUPPORTED_RESOLUTIONS)}"
        )

    cpu = db.query(models.CPU).filter(models.CPU.cpu_id == request.cpu_id).first()
    gpu = db.query(models.GPU).filter(models.GPU.gpu_id == request.gpu_id).first()
    cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == request.cooler_id).first()
    case = db.query(models.Case).filter(models.Case.case_id == request.case_id).first()
    ram = db.query(models.RAM).filter(models.RAM.ram_id == request.ram_id).first()

    if not all([cpu, gpu, cooler, case, ram]):
        missing = []
        if not cpu: missing.append(f"CPU: '{request.cpu_id}'")
        if not gpu: missing.append(f"GPU: '{request.gpu_id}'")
        if not cooler: missing.append(f"Cooler: '{request.cooler_id}'")
        if not case: missing.append(f"Case: '{request.case_id}'")
        if not ram: missing.append(f"RAM: '{request.ram_id}'")
        raise HTTPException(
            status_code=404,
            detail=f"Ground-up comparison failed. Missing components: {', '.join(missing)}"
        )

    gpu_model_id = getattr(gpu, "model_id", None)
    cpu_model_id = getattr(cpu, "model_id", None)

    gpu_arch = {
        "amd_rx_6600":      {"cores": 1792,  "clock": 2491, "bus": 128, "speed": 14.0},
        "nv_rtx_3060_12gb": {"cores": 3584,  "clock": 1777, "bus": 192, "speed": 15.0},
        "nv_rtx_4060":      {"cores": 3072,  "clock": 2460, "bus": 128, "speed": 17.0},
        "nv_rtx_4070":      {"cores": 5888,  "clock": 2475, "bus": 192, "speed": 21.0},
        "nv_rtx_4090":      {"cores": 16384, "clock": 2520, "bus": 384, "speed": 21.0},
        # Legacy ID aliases preserved for backward compatibility
        "rx_6600":  {"cores": 1792,  "clock": 2491, "bus": 128, "speed": 14.0},
        "rtx_3060": {"cores": 3584,  "clock": 1777, "bus": 192, "speed": 15.0},
        "rtx_4060": {"cores": 3072,  "clock": 2460, "bus": 128, "speed": 17.0},
        "rtx_4070": {"cores": 5888,  "clock": 2475, "bus": 192, "speed": 21.0},
        "rtx_4090": {"cores": 16384, "clock": 2520, "bus": 384, "speed": 21.0},
    }

    cpu_arch = {
        "intel_i3_12100f":    {"ipc": 1.35, "boost": 4.3, "l3_mb": 12},
        "intel_i5_12400f":    {"ipc": 1.35, "boost": 4.4, "l3_mb": 18},
        "intel_i9_14900k":    {"ipc": 1.48, "boost": 6.0, "l3_mb": 36},
        "amd_ryzen_5_5600":   {"ipc": 1.30, "boost": 4.4, "l3_mb": 32},
        "amd_ryzen_7_7800x3d": {"ipc": 1.50, "boost": 5.0, "l3_mb": 96},
        # Legacy ID aliases preserved for backward compatibility
        "i3_12100F":     {"ipc": 1.35, "boost": 4.3, "l3_mb": 12},
        "i5_12400F":     {"ipc": 1.35, "boost": 4.4, "l3_mb": 18},
        "i9_14900K":     {"ipc": 1.48, "boost": 6.0, "l3_mb": 36},
        "ryzen_5600":    {"ipc": 1.30, "boost": 4.4, "l3_mb": 32},
        "ryzen_7800X3D": {"ipc": 1.50, "boost": 5.0, "l3_mb": 96},
    }

    g_arch = gpu_arch.get(gpu_model_id) or gpu_arch.get(gpu.gpu_id)
    c_arch = cpu_arch.get(cpu_model_id) or cpu_arch.get(cpu.cpu_id)

    if g_arch is None or c_arch is None:
        unmodeled = []
        if g_arch is None:
            unmodeled.append(f"GPU '{gpu.gpu_id}' (model_id='{gpu_model_id}')")
        if c_arch is None:
            unmodeled.append(f"CPU '{cpu.cpu_id}' (model_id='{cpu_model_id}')")
        return {
            "gpu_model_id": gpu_model_id,
            "cpu_model_id": cpu_model_id,
            "architecture_profile_matched": False,
            "ground_up_calculated_fps": None,
            "real_world_benchmark_fps": None,
            "prediction_error_percentage": None,
            "has_empirical_reference": False,
            "theoretical_tflops": None,
            "memory_bandwidth_gbs": None,
            "predicted_temp_c": None,
            "disclosure": (
                f"First-principles silicon architecture parameters (cores/clock/bus/IPC/cache) are not modeled for "
                f"{', '.join(unmodeled)}; no fallback placeholder profile substituted."
            ),
        }

    groundup = calculate_ground_up_performance(
        gpu_cores=g_arch["cores"], gpu_clock_mhz=g_arch["clock"],
        gpu_bus_bit=g_arch["bus"], gpu_speed_gbps=g_arch["speed"],
        cpu_ipc=c_arch["ipc"], cpu_boost_ghz=c_arch["boost"], cpu_l3_cache_mb=c_arch["l3_mb"], cpu_tdp=cpu.tdp_watts,
        cooler_max_tdp=cooler.max_tdp, case_airflow_coef=float(case.airflow_coef),
        ram_speed_mts=ram.speed_mhz, game_name=request.game_name, resolution=request.resolution
    )

    realworld_benchmarks = {
        ("intel_i5_12400f", "nv_rtx_4060", "Cyberpunk 2077", "1080p"): 72.0,
        ("intel_i3_12100f", "nv_rtx_3060_12gb", "Cyberpunk 2077", "1080p"): 60.0,
        ("intel_i5_12400f", "nv_rtx_4070", "Cyberpunk 2077", "1080p"): 96.0,
        ("intel_i9_14900k", "nv_rtx_4070", "Cyberpunk 2077", "1080p"): 121.0,
        ("amd_ryzen_7_7800x3d", "nv_rtx_4090", "Cyberpunk 2077", "4K"): 88.0,
        ("amd_ryzen_5_5600", "amd_rx_6600", "Cyberpunk 2077", "1080p"): 52.0,
        # Legacy ID aliases
        ("i5_12400F", "rtx_4060", "Cyberpunk 2077", "1080p"): 72.0,
        ("i3_12100F", "rtx_3060", "Cyberpunk 2077", "1080p"): 60.0,
        ("i5_12400F", "rtx_4070", "Cyberpunk 2077", "1080p"): 96.0,
        ("i9_14900K", "rtx_4070", "Cyberpunk 2077", "1080p"): 121.0,
        ("ryzen_7800X3D", "rtx_4090", "Cyberpunk 2077", "4K"): 88.0,
        ("ryzen_5600", "rx_6600", "Cyberpunk 2077", "1080p"): 52.0,
    }

    actual_benchmark_fps = (
        realworld_benchmarks.get((cpu_model_id, gpu_model_id, request.game_name, request.resolution))
        or realworld_benchmarks.get((cpu.cpu_id, gpu.gpu_id, request.game_name, request.resolution))
    )

    if actual_benchmark_fps is not None:
        error_percentage = round((abs(actual_benchmark_fps - groundup["ground_up_fps"]) / actual_benchmark_fps) * 100.0, 2)
        real_world_fps = round(actual_benchmark_fps)
        has_reference = True
        disclosure = "Matched canonical first-principles silicon profile and recorded reference benchmark."
    else:
        error_percentage = None
        real_world_fps = None
        has_reference = False
        disclosure = "Canonical silicon profile matched; no recorded real-world benchmark reference exists for this exact configuration and workload."

    return {
        "gpu_model_id": gpu_model_id,
        "cpu_model_id": cpu_model_id,
        "architecture_profile_matched": True,
        "ground_up_calculated_fps": groundup["ground_up_fps"],
        "real_world_benchmark_fps": real_world_fps,
        "prediction_error_percentage": error_percentage,
        "has_empirical_reference": has_reference,
        "theoretical_tflops": groundup["theoretical_tflops"],
        "memory_bandwidth_gbs": groundup["memory_bandwidth_gbs"],
        "predicted_temp_c": groundup["predicted_temp_c"],
        "disclosure": disclosure,
    }

# --- BILL OF MATERIALS (BOM) EXPORT ---
@app.post("/export/bom", response_model=schemas.BomExportResponse)
def export_bill_of_materials(request: SimulationRequest, db: Session = Depends(get_db)):
    if request.game_name not in GAME_PROFILES:
        supported = sorted(list(GAME_PROFILES.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported game '{request.game_name}'. Supported games: {supported}"
        )
    if request.resolution not in SUPPORTED_RESOLUTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported resolution '{request.resolution}'. Supported resolutions: {list(SUPPORTED_RESOLUTIONS)}"
        )

    # 1. Query all 8 components
    cpu = db.query(models.CPU).filter(models.CPU.cpu_id == request.cpu_id).first()
    mobo = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == request.mobo_id).first()
    gpu = db.query(models.GPU).filter(models.GPU.gpu_id == request.gpu_id).first()
    cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == request.cooler_id).first()
    case = db.query(models.Case).filter(models.Case.case_id == request.case_id).first()
    ram = db.query(models.RAM).filter(models.RAM.ram_id == request.ram_id).first()
    psu = db.query(models.PSU).filter(models.PSU.psu_id == request.psu_id).first()
    storage = db.query(models.Storage).filter(models.Storage.storage_id == request.storage_id).first()

    # 2. Pinpoint any missing component clearly
    if not all([cpu, mobo, gpu, cooler, case, ram, psu, storage]):
        missing = []
        if not cpu: missing.append(f"CPU: '{request.cpu_id}'")
        if not mobo: missing.append(f"Mobo: '{request.mobo_id}'")
        if not gpu: missing.append(f"GPU: '{request.gpu_id}'")
        if not cooler: missing.append(f"Cooler: '{request.cooler_id}'")
        if not case: missing.append(f"Case: '{request.case_id}'")
        if not ram: missing.append(f"RAM: '{request.ram_id}'")
        if not psu: missing.append(f"PSU: '{request.psu_id}'")
        if not storage: missing.append(f"Storage: '{request.storage_id}'")
        raise HTTPException(
            status_code=404,
            detail=f"BOM generation failed. Missing components: {', '.join(missing)}"
        )

    gpu_info = resolve_canonical_gpu_info(gpu, db=db)
    cpu_info = resolve_canonical_cpu_info(cpu, db=db)

    # 3. Shared Compatibility & Clearance Verification
    compat = evaluate_build_compatibility(
        cpu=cpu, mobo=mobo, gpu=gpu, cooler=cooler, case=case, ram=ram, psu=psu, storage=storage,
        canonical_gpu=gpu_info["canonical_model"], canonical_cpu=cpu_info["canonical_model"],
    )
    warnings = list(compat["warnings"])
    if gpu_info["warning"]:
        warnings.append(gpu_info["warning"])
    if cpu_info["warning"]:
        warnings.append(cpu_info["warning"])

    # 4. Calculate physics and telemetry
    gpu_vram = resolve_gpu_vram_gb(gpu, gpu_info["canonical_model"])
    if gpu_vram is None:
        warnings.append(f"Unverified GPU VRAM: VRAM capacity unavailable for {gpu.name}; VRAM deficit penalties skipped.")
    ambient_c = float(getattr(request, 'ambient_temp', 30.0) or 30.0)
    ram_ch = getattr(ram, 'channels', 2) or 2

    engine_result = calculate_heuristic_performance(
        gpu_score=gpu_info["score"],
        cpu_score=cpu_info["score"],
        cpu_tdp=cpu.tdp_watts,
        gpu_tdp=gpu.tdp_watts,
        cooler_max_tdp=cooler.max_tdp,
        case_airflow_coef=float(case.airflow_coef),
        game_name=request.game_name,
        resolution=request.resolution,
        gpu_vram_gb=gpu_vram,
        ram_channels=ram_ch,
        ambient_temp=ambient_c
    )

    if engine_result.get("bottleneck_detected"):
        warnings.append(f"CPU Bottleneck: {cpu.name} limits {gpu.name} throughput by ~{engine_result['bottleneck_severity_pct']}%.")
    if "THROTTLING" in engine_result.get("thermal_status", ""):
        warnings.append(f"Thermal Alarm: {engine_result['thermal_status']} detected inside {case.name} under {ambient_c}°C ambient.")
    if "VRAM Deficit" in engine_result.get("vram_status", ""):
        warnings.append(f"VRAM Bottleneck: {gpu.name} ({gpu_vram}GB) exceeds memory ceiling for {request.game_name} at {request.resolution}.")

    # 5. Resolve honest effective market prices and build itemized list
    price_map = get_effective_price_map(db)
    raw_components = [
        ("Processor", cpu.cpu_id, cpu.name, cpu.price, cpu),
        ("Motherboard", mobo.mobo_id, mobo.name, mobo.price, mobo),
        ("Graphics Card", gpu.gpu_id, gpu.name, gpu.price, gpu),
        ("CPU Cooler", cooler.cooler_id, cooler.name, cooler.price, cooler),
        ("Chassis", case.case_id, case.name, case.price, case),
        ("Memory (RAM)", ram.ram_id, ram.name, ram.price, ram),
        ("Power Supply", psu.psu_id, psu.name, psu.price, psu),
        ("Storage", storage.storage_id, storage.name, storage.price, storage),
    ]

    components_list = []
    purchasable_total_rm = 0.0
    reference_only_value_rm = 0.0
    purchasable_count = 0
    live_count = 0
    has_reference_only = False

    for category, component_id, name, catalog_price, comp_obj in raw_components:
        is_ref = bool(getattr(comp_obj, 'is_reference_only', False))
        msrp_val = round(float(catalog_price), 2)

        if is_ref:
            has_reference_only = True
            reference_only_value_rm += float(catalog_price)
            components_list.append({
                "category": category,
                "component_id": component_id,
                "name": name,
                "price_rm": msrp_val,
                "msrp_rm": msrp_val,
                "data_status": "REFERENCE_ONLY",
                "is_available": False,
                "is_live_price": False,
                "best_platform": None,
                "price_source": "Reference Identity (Non-Purchasable)",
                "sample_count": 0,
                "shopee_link": None,
                "lazada_link": None,
                "is_purchasable": False,
                "is_reference_only": True,
                "note": "Canonical benchmark reference identity only; excluded from purchasable total."
            })
        else:
            purchasable_count += 1
            p_details = resolve_price_details(component_id, catalog_price, price_map)
            if p_details["is_live_price"]:
                live_count += 1
            purchasable_total_rm += p_details["price"]
            encoded = urllib.parse.quote(name)

            components_list.append({
                "category": category,
                "component_id": component_id,
                "name": name,
                "price_rm": round(float(p_details["price"]), 2),
                "msrp_rm": msrp_val,
                "data_status": p_details["data_status"],
                "is_available": bool(p_details["is_available"]),
                "is_live_price": bool(p_details["is_live_price"]),
                "best_platform": p_details["best_platform"],
                "price_source": p_details["platform"],
                "sample_count": int(p_details.get("sample_count", 0) or 0),
                "shopee_link": f"https://shopee.com.my/search?keyword={encoded}",
                "lazada_link": f"https://www.lazada.com.my/catalog/?q={encoded}",
                "is_purchasable": True,
                "is_reference_only": False,
            })

    msrp_fallback_count = purchasable_count - live_count
    if purchasable_count == 0:
        bom_pricing_source = "No Purchasable Components"
    elif live_count == purchasable_count:
        bom_pricing_source = "Live Scraped Market (Shopee/Lazada)"
    elif live_count > 0:
        bom_pricing_source = f"Mixed ({live_count}/{purchasable_count} Live Market, {msrp_fallback_count}/{purchasable_count} Catalog MSRP)"
    else:
        bom_pricing_source = "Catalog MSRP Fallback"

    # 6. Assemble receipt payload validated against BomExportResponse
    return {
        "report_title": "EcoBuild System Configuration Bill of Materials",
        "workload_target": f"{request.game_name} ({request.resolution})",
        "has_reference_only_components": has_reference_only,
        "system_telemetry": {
            "predicted_fps": engine_result.get("predicted_fps"),
            "fps_1pct_low": engine_result.get("fps_1pct_low"),
            "frametime_stability_pct": engine_result.get("frametime_stability_pct"),
            "operating_temp_c": engine_result.get("cpu_temp_c"),
            "cpu_temp_c": engine_result.get("cpu_temp_c"),
            "gpu_temp_c": engine_result.get("gpu_temp_c"),
            "thermal_status": engine_result.get("thermal_status"),
            "vram_status": engine_result.get("vram_status"),
            "bottleneck_status": (
                "CPU Bottleneck"
                if engine_result.get("bottleneck_detected") is True
                else ("Balanced Synergy" if engine_result.get("bottleneck_detected") is False else None)
            ),
            "bottleneck_loss_pct": engine_result.get("bottleneck_severity_pct"),
        },
        "compatibility": _build_compatibility_summary(compat),
        "warnings": warnings,
        "financials": {
            "total_cost_rm": round(float(purchasable_total_rm), 2),
            "purchasable_total_rm": round(float(purchasable_total_rm), 2),
            "reference_only_value_rm": round(float(reference_only_value_rm), 2),
            "overall_displayed_value_rm": round(float(purchasable_total_rm + reference_only_value_rm), 2),
            "live_priced_components": live_count,
            "msrp_fallback_components": msrp_fallback_count,
            "pricing_source": bom_pricing_source,
            "currency": "MYR"
        },
        "components": components_list
    }

@app.post("/analytics/visit")
async def record_silent_visit(request: Request, db: Session = Depends(get_db)):
    """Tracks incoming visits for developer telemetry without silently hiding DB errors."""
    try:
        client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "unknown")
        ip_hash = hashlib.sha256(client_ip.encode()).hexdigest()[:16]
        path = request.headers.get("referer", "/")
        new_visit = models.VisitorStat(page_visited=path[:50], ip_hash=ip_hash)
        db.add(new_visit)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("[Analytics] Failed to persist visit telemetry.")
        raise HTTPException(status_code=503, detail="Visit telemetry could not be recorded.")
    return {"status": "ok"}

@app.get("/admin/dashboard")
def get_developer_dashboard(secret_key: str, db: Session = Depends(get_db)):
    """
    Private Developer-Only Insights Dashboard.
    Requires ECOBUILD_DEV_SECRET_KEY (or DEV_SECRET_KEY) environment configuration.
    """
    configured_secret = get_dev_secret_key()
    if configured_secret is None:
        raise HTTPException(
            status_code=503,
            detail="Developer dashboard is disabled because ECOBUILD_DEV_SECRET_KEY is not configured.",
        )
    if not hmac.compare_digest(secret_key or "", configured_secret):
        raise HTTPException(status_code=403, detail="Unauthorized developer access.")

    total_pageviews = db.query(models.VisitorStat).count()
    unique_visitors = db.query(func.count(func.distinct(models.VisitorStat.ip_hash))).scalar() or 0
    
    reports = db.query(models.FeedbackReport).order_by(models.FeedbackReport.created_at.desc()).limit(25).all()
    feedback_list = []
    for r in reports:
        feedback_list.append({
            "id": r.id,
            "category": r.category,
            "contact": r.user_contact or "Anonymous",
            "description": r.description,
            "build": r.build_snapshot,
            "has_screenshot": bool(r.image_base64),
            "image_data": r.image_base64,
            "submitted_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S")
        })

    return {
        "developer_telemetry": {
            "total_pageviews": total_pageviews,
            "unique_visitors": unique_visitors,
            "total_feedback_count": len(feedback_list)
        },
        "feedback_reports": feedback_list
    }

@app.post("/feedback")
async def submit_user_feedback(
    category: str = Form("Bug"),
    description: str = Form(...),
    contact: str = Form(""),
    build_snapshot: str = Form("{}"),
    screenshot: UploadFile = File(None),
    db: Session = Depends(get_db)
):
    """
    Receives feedback, auto-attached build snapshot, and optional screenshot.
    """
    image_b64 = None
    if screenshot:
        content = await screenshot.read()
        # Cap image upload size at 4MB to protect DB storage
        if len(content) > 4 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Image exceeds 4MB limit.")
        mime = screenshot.content_type or "image/png"
        image_b64 = f"data:{mime};base64,{base64.b64encode(content).decode('utf-8')}"

    report = models.FeedbackReport(
        category=category,
        user_contact=contact,
        description=description,
        build_snapshot=build_snapshot,
        image_base64=image_b64
    )
    db.add(report)
    db.commit()

    return {"status": "success", "message": "Report logged successfully for the developer."}

def resolve_price(model_id: str, fallback_price: float, price_map: dict) -> float:
    """Uses verified LIVE scraped price when valid; otherwise falls back cleanly to MSRP."""
    return resolve_price_details(model_id, fallback_price, price_map)["price"]

def enrich_catalog_items(items, id_attr, db: Session, canonical_model_map: Optional[dict] = None):
    """
    Safely enriches catalog items with MSRP, live market scraped pricing,
    and (when canonical_model_map is supplied) canonical benchmark metadata.
    """
    price_map = get_effective_price_map(db)
    result = []
    for item in items:
        item_id = getattr(item, id_attr)
        details = resolve_price_details(item_id, item.price, price_map)
        result.append(
            _serialize_catalog_item(item, details, canonical_model_map=canonical_model_map)
        )
    return result

@app.get("/cpus", response_model=List[schemas.CPUProductResponse])
def get_cpus(db: Session = Depends(get_db)):
    items = db.query(models.CPU).filter(models.CPU.is_reference_only == False).all()
    cpu_model_map = {m.model_id: m for m in db.query(models.CPUModel).all()}
    return enrich_catalog_items(items, "cpu_id", db, canonical_model_map=cpu_model_map)

@app.get("/gpus", response_model=List[schemas.GPUProductResponse])
def get_gpus(db: Session = Depends(get_db)):
    items = db.query(models.GPU).filter(models.GPU.is_reference_only == False).all()
    gpu_model_map = {m.model_id: m for m in db.query(models.GPUModel).all()}
    return enrich_catalog_items(items, "gpu_id", db, canonical_model_map=gpu_model_map)

@app.get("/gpu-models", response_model=List[schemas.GPUModelResponse])
def get_gpu_models(db: Session = Depends(get_db)):
    rows = db.query(models.GPUModel).all()
    return [schemas.GPUModelResponse.model_validate(m) for m in rows]

@app.get("/gpu-models/{model_id}", response_model=schemas.GPUModelResponse)
def get_gpu_model_by_id(model_id: str, db: Session = Depends(get_db)):
    model = db.query(models.GPUModel).filter(models.GPUModel.model_id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail=f"GPU model '{model_id}' not found")
    return schemas.GPUModelResponse.model_validate(model)

@app.get("/gpu-models/{model_id}/products", response_model=List[schemas.GPUProductResponse])
def get_gpu_products_by_model(model_id: str, db: Session = Depends(get_db)):
    model = db.query(models.GPUModel).filter(models.GPUModel.model_id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail=f"GPU model '{model_id}' not found")
    items = db.query(models.GPU).filter(
        models.GPU.model_id == model_id,
        models.GPU.is_reference_only == False
    ).all()
    return enrich_catalog_items(items, "gpu_id", db, canonical_model_map={model_id: model})

@app.get("/cpu-models", response_model=List[schemas.CPUModelResponse])
def get_cpu_models(db: Session = Depends(get_db)):
    rows = db.query(models.CPUModel).all()
    return [schemas.CPUModelResponse.model_validate(m) for m in rows]

@app.get("/cpu-models/{model_id}", response_model=schemas.CPUModelResponse)
def get_cpu_model_by_id(model_id: str, db: Session = Depends(get_db)):
    model = db.query(models.CPUModel).filter(models.CPUModel.model_id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail=f"CPU model '{model_id}' not found")
    return schemas.CPUModelResponse.model_validate(model)

@app.get("/cpu-models/{model_id}/products", response_model=List[schemas.CPUProductResponse])
def get_cpu_products_by_model(model_id: str, db: Session = Depends(get_db)):
    model = db.query(models.CPUModel).filter(models.CPUModel.model_id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail=f"CPU model '{model_id}' not found")
    items = db.query(models.CPU).filter(
        models.CPU.model_id == model_id,
        models.CPU.is_reference_only == False
    ).all()
    return enrich_catalog_items(items, "cpu_id", db, canonical_model_map={model_id: model})

@app.get("/motherboards", response_model=List[schemas.MotherboardProductResponse])
def get_motherboards(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.Motherboard).all(), "mobo_id", db)

@app.get("/coolers", response_model=List[schemas.CoolerProductResponse])
def get_coolers(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.Cooler).all(), "cooler_id", db)

@app.get("/cases", response_model=List[schemas.CaseProductResponse])
def get_cases(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.Case).all(), "case_id", db)

@app.get("/rams", response_model=List[schemas.RAMProductResponse])
def get_rams(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.RAM).all(), "ram_id", db)

@app.get("/storages", response_model=List[schemas.StorageProductResponse])
def get_storages(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.Storage).all(), "storage_id", db)

@app.get("/psus", response_model=List[schemas.PSUProductResponse])
def get_psus(db: Session = Depends(get_db)): 
    return enrich_catalog_items(db.query(models.PSU).all(), "psu_id", db)

@app.get("/evaluation/metrics", response_model=schemas.EvaluationMetricsResponse)
def get_evaluation_metrics(db: Session = Depends(get_db)):
    """
    Single source of truth for calibration and evaluation metrics.
    Computes live metrics directly from the current dataset and evaluator so a stale
    evaluation_results.json artifact can never be silently served as current.
    """
    live_results = compute_live_evaluation_metrics(
        db=db,
        dataset_path=DATA_DIR / "calibration_dataset.json",
        holdout_path=DATA_DIR / "validation_holdout_dataset.json",
        data_dir=DATA_DIR,
    )
    if live_results:
        return live_results

    raise HTTPException(status_code=503, detail="Evaluation dataset is unavailable. Please verify calibration fixtures or run POST /seed first.")


@app.get("/evaluation/holdout", response_model=schemas.EvaluationMetricsResponse)
def get_holdout_evaluation_metrics(db: Session = Depends(get_db)):
    """
    Read-only live evaluation against the independent out-of-sample holdout dataset
    (validation_holdout_dataset.json) without touching model calibration or DB state.
    """
    live_results = compute_live_evaluation_metrics(
        db=db,
        dataset_path=DATA_DIR / "validation_holdout_dataset.json",
        holdout_path=DATA_DIR / "validation_holdout_dataset.json",
        data_dir=DATA_DIR,
    )
    if live_results:
        return live_results

    raise HTTPException(status_code=503, detail="Holdout evaluation dataset is unavailable.")


@app.get("/provenance/registry")
def get_provenance_registry(db: Session = Depends(get_db)):
    """
    Strictly read-only endpoint exposing the validated benchmark score provenance
    registry together with live database parity telemetry for presentation and audit.
    """
    prov_path = DATA_DIR / PROVENANCE_FILENAME
    try:
        registry = load_score_provenance_file(prov_path)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Benchmark provenance registry unavailable: {exc}",
        )

    records = registry.get("records")
    if not isinstance(records, list):
        raise HTTPException(status_code=503, detail="Provenance registry malformed: records must be a list.")

    cpu_rows = db.query(models.CPUModel).all()
    gpu_rows = db.query(models.GPUModel).all()
    db_map = {
        **{("CPU", row.model_id): row for row in cpu_rows},
        **{("GPU", row.model_id): row for row in gpu_rows},
    }

    status_counts = {
        "PROVISIONAL": 0,
        "ENGINE_ANCHOR_UNDOCUMENTED": 0,
        "LEGACY_UNVERIFIED": 0,
        "VERIFIED_BASELINE": 0,
    }
    confidence_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0, "UNSET": 0}
    qualification_counts = {
        "ELIGIBLE_CANDIDATE": 0,
        "CONDITIONALLY_ELIGIBLE": 0,
        "OBSERVATION_ONLY": 0,
    }

    enriched_records: List[Dict[str, Any]] = []
    cpu_count = 0
    gpu_count = 0
    total_observations = 0
    db_synced_models = 0
    db_out_of_sync_models = 0

    for rec in records:
        cat = rec.get("hardware_category")
        cid = rec.get("canonical_model_id")
        if cat == "CPU":
            cpu_count += 1
        elif cat == "GPU":
            gpu_count += 1

        status_val = rec.get("score_status") or "LEGACY_UNVERIFIED"
        status_counts[status_val] = status_counts.get(status_val, 0) + 1

        conf_val = rec.get("evidence_confidence")
        conf_key = conf_val if conf_val in confidence_counts else "UNSET"
        confidence_counts[conf_key] += 1

        observations = rec.get("observations") or []
        total_observations += len(observations)
        for obs in observations:
            qual = (obs.get("test_configuration") or {}).get("research_qualification")
            if qual in qualification_counts:
                qualification_counts[qual] += 1

        db_row = db_map.get((cat, cid))
        db_present = db_row is not None
        db_in_sync = bool(
            db_row is not None
            and db_row.base_score == rec.get("current_base_score")
            and db_row.score_status == rec.get("score_status")
            and db_row.score_confidence == rec.get("evidence_confidence")
            and db_row.active_benchmark_source_record_id == rec.get("active_source_record_id")
        )
        if db_in_sync:
            db_synced_models += 1
        else:
            db_out_of_sync_models += 1

        enriched_records.append(
            {
                **rec,
                "db_present": db_present,
                "db_base_score": db_row.base_score if db_row is not None else None,
                "db_score_status": db_row.score_status if db_row is not None else None,
                "db_score_confidence": db_row.score_confidence if db_row is not None else None,
                "db_active_source_record_id": (
                    db_row.active_benchmark_source_record_id if db_row is not None else None
                ),
                "db_in_sync": db_in_sync,
            }
        )

    return {
        "schema_version": registry.get("schema_version"),
        "artifact_id": registry.get("artifact_id"),
        "description": registry.get("description"),
        "generated_at_utc": registry.get("generated_at_utc"),
        "engine_anchors": {
            "gpu": {"model_id": "nv_rtx_4070", "base_score": REFERENCE_GPU_SCORE},
            "cpu": {"model_id": "amd_ryzen_7_7800x3d", "base_score": REFERENCE_CPU_SCORE},
        },
        "summary": {
            "total_models": len(enriched_records),
            "cpu_count": cpu_count,
            "gpu_count": gpu_count,
            "status_counts": status_counts,
            "confidence_counts": confidence_counts,
            "total_observations": total_observations,
            "qualification_counts": qualification_counts,
            "db_total_models": len(cpu_rows) + len(gpu_rows),
            "db_synced_models": db_synced_models,
            "db_out_of_sync_models": db_out_of_sync_models,
        },
        "records": enriched_records,
    }


@app.post("/scrape")
def trigger_live_market_scraper():
    """
    Triggers the multi-listing Playwright scraper in an isolated thread.
    """
    worker_thread = threading.Thread(target=run_scraper_in_background, daemon=True)
    worker_thread.start()
    return {
        "status": "processing", 
        "message": "Scraper pipeline initiated in background thread. Monitoring console for progress."
    }
