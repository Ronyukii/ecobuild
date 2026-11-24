from sqlalchemy import Column, Integer, String, Numeric, Boolean, ForeignKey, DateTime, Text, false
from .database import Base
from datetime import datetime

class CPUModel(Base):
    __tablename__ = "cpu_model"
    model_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    brand = Column(String(20), nullable=False)
    architecture = Column(String(50), nullable=True)
    socket = Column(String(20), nullable=False)
    tdp_watts = Column(Integer, nullable=False)
    base_score = Column(Integer, nullable=False)
    pcie_gen = Column(Integer, nullable=True)
    cores_total = Column(Integer, nullable=True)
    threads_total = Column(Integer, nullable=True)
    is_reference_only = Column(Boolean, nullable=False, default=False)
    score_status = Column(String(40), nullable=True)
    score_confidence = Column(String(16), nullable=True)
    active_benchmark_source_record_id = Column(String(100), nullable=True)

class CPU(Base):
    __tablename__ = "cpu"
    cpu_id = Column(String(50), primary_key=True, index=True)
    model_id = Column(String(50), ForeignKey("cpu_model.model_id"), nullable=True)
    name = Column(String(100), nullable=False)
    brand = Column(String(50), nullable=True)
    socket = Column(String(20), nullable=False)
    tdp_watts = Column(Integer, nullable=False)
    base_score = Column(Integer, nullable=False)
    pcie_gen = Column(Integer, nullable=True)
    is_reference_only = Column(Boolean, nullable=False, default=False)
    price = Column(Numeric(7, 2), nullable=False)

class Motherboard(Base):
    __tablename__ = "motherboard"
    mobo_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    socket = Column(String(20), nullable=False)
    form_factor = Column(String(20), nullable=False)
    ram_type = Column(String(10), nullable=False)
    has_usb_c_header = Column(Boolean, nullable=True)
    max_recommended_cpu_tdp = Column(Integer, nullable=True)
    vrm_heatsink = Column(Boolean, nullable=True)
    pcie_gen = Column(Integer, nullable=True)
    m2_slots_count = Column(Integer, nullable=True)
    price = Column(Numeric(7, 2), nullable=False)

class GPUModel(Base):
    __tablename__ = "gpu_model"
    model_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    brand = Column(String(20), nullable=False)
    architecture = Column(String(50), nullable=True)
    base_score = Column(Integer, nullable=False)
    tdp_watts = Column(Integer, nullable=False)
    vram_gb = Column(Integer, nullable=False)
    bus_width_bits = Column(Integer, nullable=True)
    pcie_gen = Column(Integer, nullable=True)
    pcie_lanes = Column(Integer, nullable=True)
    power_connector = Column(String(50), nullable=True)
    min_pcie_cables = Column(Integer, nullable=True)
    chipset_search_term = Column(String(50), nullable=True)
    is_reference_only = Column(Boolean, nullable=False, default=False)
    score_status = Column(String(40), nullable=True)
    score_confidence = Column(String(16), nullable=True)
    active_benchmark_source_record_id = Column(String(100), nullable=True)

class GPU(Base):
    __tablename__ = "gpu"
    gpu_id = Column(String(50), primary_key=True, index=True)
    model_id = Column(String(50), ForeignKey("gpu_model.model_id"), nullable=True)
    name = Column(String(100), nullable=False)
    brand = Column(String(50), nullable=True)
    chipset_search_term = Column(String(50), nullable=True)
    pcie_slot = Column(String(20), nullable=False)
    pcie_lanes = Column(Integer, nullable=True)
    tdp_watts = Column(Integer, nullable=False)
    base_score = Column(Integer, nullable=False)
    vram_gb = Column(Integer, nullable=True)
    length_mm = Column(Integer, nullable=True)
    fan_count = Column(Integer, nullable=True)
    slot_thickness = Column(Numeric(3, 1), nullable=True)
    power_connector = Column(String(20), nullable=True)
    min_pcie_cables = Column(Integer, nullable=True)
    is_legacy = Column(Boolean, nullable=True, default=False)
    is_reference_only = Column(Boolean, nullable=False, default=False)
    price = Column(Numeric(7, 2), nullable=False)

class Cooler(Base):
    __tablename__ = "cooler"
    cooler_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    socket_list = Column(String, nullable=False)
    max_tdp = Column(Integer, nullable=False)
    height_mm = Column(Integer, nullable=True)
    type = Column(String(20), nullable=True)
    rad_size_mm = Column(Integer, nullable=True)
    max_ram_clearance_mm = Column(Integer, nullable=True)
    price = Column(Numeric(7, 2), nullable=False)

class Case(Base):
    __tablename__ = "case"
    case_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    form_factor = Column(String(20), nullable=False)
    airflow_coef = Column(Numeric(3, 2), nullable=False)
    supported_psu_form_factors = Column(String(50), nullable=True)
    max_psu_len_mm = Column(Integer, nullable=True)
    max_gpu_slots = Column(Numeric(3, 1), nullable=True)
    max_gpu_len_mm = Column(Integer, nullable=True)
    max_cooler_height_mm = Column(Integer, nullable=True)
    max_radiator_mm = Column(Integer, nullable=True)
    has_front_usb_c = Column(Boolean, nullable=True)
    price = Column(Numeric(7, 2), nullable=False)

class RAM(Base):
    __tablename__ = "ram"
    ram_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    ram_type = Column(String(10), nullable=False)
    capacity_gb = Column(Integer, nullable=False)
    speed_mhz = Column(Integer, nullable=False)
    height_mm = Column(Integer, nullable=True)
    channels = Column(Integer, nullable=True)
    price = Column(Numeric(7, 2), nullable=False)

class Storage(Base):
    __tablename__ = "storage"
    storage_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    type = Column(String(20), nullable=False)
    capacity_gb = Column(Integer, nullable=False)
    price = Column(Numeric(7, 2), nullable=False)

class PSU(Base):
    __tablename__ = "psu"
    psu_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    wattage = Column(Integer, nullable=False)
    efficiency = Column(String(20), nullable=False)
    form_factor = Column(String(20), nullable=True)
    length_mm = Column(Integer, nullable=True)
    has_12vhpwr = Column(Boolean, nullable=True)
    atx_version = Column(String(20), nullable=True)
    pcie_8pin_count = Column(Integer, nullable=True)
    price = Column(Numeric(7, 2), nullable=False)

class ScrapedPrice(Base):
    __tablename__ = "scraped_price"
    price_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    model_key = Column(String(50), nullable=False)
    platform = Column(String(20), nullable=False)
    price_rm = Column(Numeric(7, 2), nullable=False)
    shipping_rm = Column(Numeric(5, 2), nullable=False)
    is_available = Column(Boolean, default=False, server_default=false())
    sample_count = Column(Integer, default=1)
    data_status = Column(String(20), nullable=False, default="UNAVAILABLE")  # LIVE | ESTIMATED | UNAVAILABLE
    last_verified_at = Column(DateTime, default=datetime.utcnow)

class VisitorStat(Base):
    __tablename__ = "visitor_stat"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    page_visited = Column(String(50), nullable=False)
    ip_hash = Column(String(64), nullable=True)
    visited_at = Column(DateTime, default=datetime.utcnow)

class FeedbackReport(Base):
    __tablename__ = "feedback_report"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    category = Column(String(50), nullable=False)  # Bug, Price Issue, Hardware Conflict, Suggestion
    user_contact = Column(String(100), nullable=True)
    description = Column(String, nullable=False)
    build_snapshot = Column(String, nullable=True)
    image_base64 = Column(String, nullable=True)    # 100% free zero-cloud storage (Base64 data URI)
    created_at = Column(DateTime, default=datetime.utcnow)