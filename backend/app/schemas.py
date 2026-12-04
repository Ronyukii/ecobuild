"""
backend/app/schemas.py — Explicit Pydantic v2 API Response & Compatibility Contracts.

Accurately models required vs. nullable SQLAlchemy specifications, standardizes
pricing provenance metadata across endpoints, and prevents internal ORM
attribute leakage during JSON serialization.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ==============================================================================
# HEALTH & PRICING METADATA SCHEMAS
# ==============================================================================
class PingResponse(BaseModel):
    status: str = "ok"


class ComponentPricingMetadata(BaseModel):
    price_rm: float
    msrp_rm: float
    data_status: str
    is_available: bool
    is_live_price: bool
    best_platform: Optional[str] = None
    price_source: str
    sample_count: int = 0


class CatalogPricingMixin(BaseModel):
    """Shared pricing fields preserving legacy frontend keys and standardized keys."""

    price: float
    msrp: float
    market_price: float
    price_rm: float
    msrp_rm: float
    is_available: bool
    is_live_price: bool
    data_status: str
    platform: str
    price_source: str
    best_platform: Optional[str] = None
    sample_count: int = 0


# ==============================================================================
# CANONICAL MODEL RESPONSE SCHEMAS
# ==============================================================================
class CPUModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_id: str
    name: str
    brand: str
    architecture: Optional[str] = None
    socket: str
    tdp_watts: int
    base_score: int
    pcie_gen: Optional[int] = None
    cores_total: Optional[int] = None
    threads_total: Optional[int] = None
    is_reference_only: bool
    score_status: Optional[str] = None
    score_confidence: Optional[str] = None
    active_benchmark_source_record_id: Optional[str] = None


class GPUModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_id: str
    name: str
    brand: str
    architecture: Optional[str] = None
    base_score: int
    tdp_watts: int
    vram_gb: int
    bus_width_bits: Optional[int] = None
    pcie_gen: Optional[int] = None
    pcie_lanes: Optional[int] = None
    power_connector: Optional[str] = None
    min_pcie_cables: Optional[int] = None
    chipset_search_term: Optional[str] = None
    is_reference_only: bool
    score_status: Optional[str] = None
    score_confidence: Optional[str] = None
    active_benchmark_source_record_id: Optional[str] = None


# ==============================================================================
# HARDWARE PRODUCT CATALOG & COMPONENT RESPONSE SCHEMAS
# ==============================================================================
class CPUProductResponse(CatalogPricingMixin):
    cpu_id: str
    model_id: Optional[str] = None
    name: str
    brand: Optional[str] = None
    socket: str
    tdp_watts: int
    base_score: int
    pcie_gen: Optional[int] = None
    is_reference_only: bool
    canonical_base_score: int
    canonical_model_name: Optional[str] = None
    score_source: str


class GPUProductResponse(CatalogPricingMixin):
    gpu_id: str
    model_id: Optional[str] = None
    name: str
    brand: Optional[str] = None
    chipset_search_term: Optional[str] = None
    pcie_slot: str
    pcie_lanes: Optional[int] = None
    tdp_watts: int
    base_score: int
    vram_gb: Optional[int] = None
    length_mm: Optional[int] = None
    fan_count: Optional[int] = None
    slot_thickness: Optional[float] = None
    power_connector: Optional[str] = None
    min_pcie_cables: Optional[int] = None
    is_legacy: Optional[bool] = False
    is_reference_only: bool
    canonical_base_score: int
    canonical_model_name: Optional[str] = None
    score_source: str


class MotherboardProductResponse(CatalogPricingMixin):
    mobo_id: str
    name: str
    socket: str
    form_factor: str
    ram_type: str
    has_usb_c_header: Optional[bool] = None
    max_recommended_cpu_tdp: Optional[int] = None
    vrm_heatsink: Optional[bool] = None
    pcie_gen: Optional[int] = None
    m2_slots_count: Optional[int] = None


class CoolerProductResponse(CatalogPricingMixin):
    cooler_id: str
    name: str
    socket_list: str
    max_tdp: int
    height_mm: Optional[int] = None
    type: Optional[str] = None
    rad_size_mm: Optional[int] = None
    max_ram_clearance_mm: Optional[int] = None


class CaseProductResponse(CatalogPricingMixin):
    case_id: str
    name: str
    form_factor: str
    airflow_coef: float
    supported_psu_form_factors: Optional[str] = None
    max_psu_len_mm: Optional[int] = None
    max_gpu_slots: Optional[float] = None
    max_gpu_len_mm: Optional[int] = None
    max_cooler_height_mm: Optional[int] = None
    max_radiator_mm: Optional[int] = None
    has_front_usb_c: Optional[bool] = None


class RAMProductResponse(CatalogPricingMixin):
    ram_id: str
    name: str
    ram_type: str
    capacity_gb: int
    speed_mhz: int
    height_mm: Optional[int] = None
    channels: Optional[int] = None


class StorageProductResponse(CatalogPricingMixin):
    storage_id: str
    name: str
    type: str
    capacity_gb: int


class PSUProductResponse(CatalogPricingMixin):
    psu_id: str
    name: str
    wattage: int
    efficiency: str
    form_factor: Optional[str] = None
    length_mm: Optional[int] = None
    has_12vhpwr: Optional[bool] = None
    atx_version: Optional[str] = None
    pcie_8pin_count: Optional[int] = None


# ==============================================================================
# SHARED COMPATIBILITY ENVELOPE
# ==============================================================================
class CompatibilityCheckItem(BaseModel):
    check_id: str
    category: str
    status: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class CompatibilityCounts(BaseModel):
    total: int
    compatible: int
    warning: int
    unverified: int
    incompatible: int


class CompatibilitySummary(BaseModel):
    overall_status: str
    is_compatible: bool
    has_known_incompatibility: bool
    has_unverified: bool
    has_warnings: bool
    counts: CompatibilityCounts
    warnings: List[str]
    checks: List[CompatibilityCheckItem]


# ==============================================================================
# SIMULATION, OPTIMIZATION & BOM RESPONSE SCHEMAS
# ==============================================================================
class SimulationResponse(BaseModel):
    total_price_rm: float
    predicted_fps: int
    fps_1pct_low: int
    frametime_stability_pct: float
    cpu_temp_c: float
    gpu_temp_c: float
    case_internal_temp_c: float
    ambient_temp_c: float
    predicted_temp_c: float
    thermal_status: str
    vram_status: str
    bottleneck_status: str
    bottleneck_percentage: float
    warnings: List[str]
    compatibility: CompatibilitySummary
    pricing_source: str
    live_priced_components: int
    telemetry: Dict[str, Any]
    algorithmic_telemetry: Optional[Dict[str, Any]] = None
    resolution_scaling: Optional[Dict[str, Dict[str, Any]]] = None
    all_games_performance: Optional[List[Dict[str, Any]]] = None


class OptimizerNaturalLanguageAudit(BaseModel):
    raw_prompt: Optional[str] = None
    parsing_notes: List[str]


class OptimizerSearchSpacePruning(BaseModel):
    primary_combinations: int
    pruned_by_budget_limit: int
    pruned_by_physical_clearance: int
    pruned_by_electrical_or_platform: int
    pruned_by_missing_specifications: int
    pruned_by_compatibility_total: int
    pruned_by_dominance_bound: int
    feasible_candidates_simulated: int


class OptimizerCriteria(BaseModel):
    objective: str
    evaluated_catalog_titles: List[str]
    composite_score_achieved: float


class OptimizerStorageSelection(BaseModel):
    nvme_storage_available: bool
    non_nvme_storage_available: bool
    selected_storage_type: str
    used_non_nvme_fallback: bool


class OptimizerTelemetry(BaseModel):
    execution_mode: str
    active_budget_ceiling_rm: float
    target_game: Optional[str] = None
    resolution: str
    natural_language_audit: OptimizerNaturalLanguageAudit
    search_space_pruning: OptimizerSearchSpacePruning
    optimization_criteria: OptimizerCriteria
    selection_rationales: Dict[str, str]
    storage_selection: OptimizerStorageSelection
    assumptions_and_disclosures: List[str]


class OptimizeResponse(BaseModel):
    cpu: CPUProductResponse
    mobo: MotherboardProductResponse
    gpu: GPUProductResponse
    cooler: CoolerProductResponse
    case: CaseProductResponse
    ram: RAMProductResponse
    psu: PSUProductResponse
    storage: StorageProductResponse
    total_price_rm: float
    composite_gaming_score: float
    catalog_game_fps: Dict[str, int]
    target_game: Optional[str] = None
    resolution: str
    predicted_fps: int
    cpu_temp_c: float
    gpu_temp_c: float
    case_internal_temp_c: float
    thermal_status: str
    pricing_source: str
    live_priced_components: int
    component_pricing: Dict[str, ComponentPricingMetadata]
    compatibility: CompatibilitySummary
    warnings: List[str]
    optimizer_telemetry: OptimizerTelemetry


class BomSystemTelemetry(BaseModel):
    predicted_fps: Optional[int] = None
    fps_1pct_low: Optional[int] = None
    frametime_stability_pct: Optional[float] = None
    operating_temp_c: Optional[float] = None
    cpu_temp_c: Optional[float] = None
    gpu_temp_c: Optional[float] = None
    thermal_status: Optional[str] = None
    vram_status: Optional[str] = None
    bottleneck_status: Optional[str] = None
    bottleneck_loss_pct: Optional[float] = None


class BomComponentItem(BaseModel):
    category: str
    component_id: str
    name: str
    price_rm: float
    msrp_rm: float
    data_status: str
    is_available: bool
    is_live_price: bool
    best_platform: Optional[str] = None
    price_source: str
    sample_count: int = 0
    shopee_link: Optional[str] = None
    lazada_link: Optional[str] = None
    is_purchasable: bool
    is_reference_only: bool
    note: Optional[str] = None


class BomFinancials(BaseModel):
    total_cost_rm: float
    purchasable_total_rm: float
    reference_only_value_rm: float
    overall_displayed_value_rm: float
    live_priced_components: int
    msrp_fallback_components: int
    pricing_source: str
    currency: str


class BomExportResponse(BaseModel):
    report_title: str
    workload_target: str
    has_reference_only_components: bool
    system_telemetry: BomSystemTelemetry
    compatibility: CompatibilitySummary
    warnings: List[str]
    financials: BomFinancials
    components: List[BomComponentItem]


# ==============================================================================
# EVALUATION METRICS RESPONSE SCHEMAS
# ==============================================================================
class EvaluationMetadata(BaseModel):
    generated_at: str
    evaluator_schema_version: str
    source_fingerprint: Optional[str] = None
    sample_size: int
    provenanced_calibration_cases: int
    internal_calibration_anchors: int
    holdout_cases: int
    holdout_status: str
    engine_version: str
    dataset_role: str
    evaluation_mode: str


class EvaluationProvenanceSummary(BaseModel):
    total_cases: int
    provenanced_calibration_cases: int
    internal_calibration_anchors: int
    by_class: Dict[str, int]
    holdout_cases: int
    holdout_status: str


class RegressionMetricsBlock(BaseModel):
    mae: Optional[float] = None
    rmse: Optional[float] = None
    mape: Optional[float] = None
    r2: Optional[float] = None
    n: int


class ResidualDistributionSummary(BaseModel):
    negative_underpredictions: int
    positive_overpredictions: int
    balanced_status: str


class EvaluationMetricsSummary(BaseModel):
    average_fps: RegressionMetricsBlock
    fps_1pct_low: RegressionMetricsBlock
    residual_distribution: ResidualDistributionSummary


class EvaluationAvgGroupStats(BaseModel):
    mae: Optional[float] = None
    mape: Optional[float] = None
    bias: Optional[float] = None


class EvaluationLowGroupStats(BaseModel):
    mae: Optional[float] = None
    mape: Optional[float] = None


class EvaluationGameGroup(BaseModel):
    count: int
    engine_type: str
    avg_fps: EvaluationAvgGroupStats
    low_fps: EvaluationLowGroupStats


class EvaluationResolutionGroup(BaseModel):
    count: int
    avg_fps: EvaluationAvgGroupStats
    low_fps: EvaluationLowGroupStats


class EvaluationCaseItem(BaseModel):
    id: str
    dataset_role: str
    provenance_class: str
    is_internal_anchor: bool
    hardware: str
    cpu_name: str
    gpu_name: str
    cpu_id: str
    gpu_id: str
    game: str
    res: str
    actual_avg: float
    pred_avg: float
    error_avg_fps: float
    ape_avg_pct: float
    actual_1pct: Optional[float] = None
    pred_1pct: float
    error_1pct_fps: Optional[float] = None
    ape_1pct_pct: Optional[float] = None
    source_title: str
    source_url: Optional[str] = None
    publisher: Optional[str] = None
    preset: Optional[str] = None
    test_method: Optional[str] = None
    metric_type: Optional[str] = None
    driver_version: Optional[str] = None
    thermal_status: Optional[str] = None
    eligibility: Optional[str] = "unverified"
    notes: Optional[str] = None


class EvaluationDisclosures(BaseModel):
    calibration_scope: str
    holdout_status: str
    thermal_status: str


class EvaluationMetricsResponse(BaseModel):
    metadata: EvaluationMetadata
    provenance_summary: EvaluationProvenanceSummary
    metrics: EvaluationMetricsSummary
    by_game_engine: Dict[str, EvaluationGameGroup]
    by_resolution: Dict[str, EvaluationResolutionGroup]
    cases: List[EvaluationCaseItem]
    disclosures: EvaluationDisclosures
