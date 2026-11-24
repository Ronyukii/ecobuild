"""
backend/app/score_provenance.py — Pure Offline Score Provenance Loader & Validator.

Validates the versioned canonical CPU/GPU benchmark score provenance registry
(`benchmark_score_provenance.v1.json`) against canonical catalog fixtures before
any database upsert occurs, enforcing strict separation between:
- score value (`base_score` / `current_base_score`)
- governance status (`score_status`)
- evidence confidence (`evidence_confidence` -> DB `score_confidence`)
- traceable source observations (`observations[]`, `active_source_record_id`)
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlsplit

PROVENANCE_FILENAME = "benchmark_score_provenance.v1.json"
SUPPORTED_SCHEMA_VERSION = "1.0.0"
MAX_SOURCE_RECORD_ID_LENGTH = 100

VALID_HARDWARE_CATEGORIES = frozenset({"CPU", "GPU"})
VALID_SCORE_STATUSES = frozenset(
    {
        "VERIFIED_BASELINE",
        "PROVISIONAL",
        "LEGACY_UNVERIFIED",
        "ENGINE_ANCHOR_UNDOCUMENTED",
    }
)
VALID_EVIDENCE_CONFIDENCES = frozenset({"HIGH", "MEDIUM", "LOW"})
VERIFIED_ELIGIBLE_CONFIDENCES = frozenset({"HIGH", "MEDIUM"})
VALID_EVIDENCE_TYPES = frozenset(
    {
        "official_benchmark_result",
        "reviewer_direct_measurement",
        "review_aggregate_direct",
        "community_unverified_submission",
        "rescaled_or_model_derived",
    }
)
VERIFIED_ELIGIBLE_EVIDENCE_TYPES = frozenset(
    {
        "official_benchmark_result",
        "reviewer_direct_measurement",
        "review_aggregate_direct",
    }
)
VALID_CONFLICT_STATUSES = frozenset(
    {
        "NONE_NO_EVIDENCE",
        "CONSISTENT",
        "SINGLE_SOURCE",
        "AMBIGUOUS",
        "CONTRADICTORY",
    }
)
VERIFIED_ALLOWED_CONFLICT_STATUSES = frozenset({"CONSISTENT", "SINGLE_SOURCE"})

# Hardcoded engine reference anchors in real_engine.py
KNOWN_ENGINE_ANCHORS: Dict[Tuple[str, str], Tuple[str, int]] = {
    ("GPU", "nv_rtx_4070"): ("real_engine.REFERENCE_GPU_SCORE", 18000),
    ("CPU", "amd_ryzen_7_7800x3d"): ("real_engine.REFERENCE_CPU_SCORE", 42000),
}

_ISO8601_DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$"
)


class ScoreProvenanceValidationError(ValueError):
    """Raised when the score provenance registry violates schema or governance rules."""

    def __init__(self, errors: Sequence[str]):
        self.errors = list(errors)
        preview = "; ".join(self.errors[:10])
        suffix = f" (+{len(self.errors) - 10} more)" if len(self.errors) > 10 else ""
        super().__init__(f"Score provenance validation failed: {preview}{suffix}")


def _get_field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _is_in_str_enum(val: Any, allowed: frozenset) -> bool:
    return isinstance(val, str) and val in allowed


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_positive_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0


def _is_valid_http_url(val: Any) -> bool:
    if not _is_non_empty_str(val):
        return False
    cleaned = val.strip()
    if any(ch.isspace() for ch in cleaned):
        return False
    try:
        parts = urlsplit(cleaned)
    except ValueError:
        return False
    return parts.scheme.lower() in {"http", "https"} and bool(parts.netloc)


def _is_valid_iso8601_date(val: Any) -> bool:
    if not _is_non_empty_str(val):
        return False
    cleaned = val.strip()
    if not _ISO8601_DATE_RE.match(cleaned):
        return False
    try:
        if len(cleaned) == 10:
            date.fromisoformat(cleaned)
        else:
            normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
            datetime.fromisoformat(normalized)
    except ValueError:
        return False
    return True


def _format_model_label(idx: int, category: Any, model_id: Any) -> str:
    cat_str = category if isinstance(category, str) and category.strip() else repr(category)
    mid_str = model_id if isinstance(model_id, str) and model_id.strip() else repr(model_id)
    return f"records[{idx}] ({cat_str} {mid_str})"


def _index_canonical_catalog(
    cpu_models: Sequence[Any],
    gpu_models: Sequence[Any],
) -> Tuple[Dict[Tuple[str, str], Dict[str, Any]], Dict[str, List[str]], List[str]]:
    catalog: Dict[Tuple[str, str], Dict[str, Any]] = {}
    id_to_categories: Dict[str, List[str]] = {}
    errors: List[str] = []
    for category, items in (("CPU", cpu_models), ("GPU", gpu_models)):
        for idx, item in enumerate(items):
            mid = _get_field(item, "model_id")
            if not _is_non_empty_str(mid):
                errors.append(
                    f"Canonical {category} fixture[{idx}].model_id must be a non-empty string"
                )
                continue
            key = (category, mid)
            if key in catalog:
                errors.append(
                    f"Duplicate canonical {category} model_id '{mid}' detected in canonical fixtures"
                )
                continue
            catalog[key] = {
                "model_id": mid,
                "name": _get_field(item, "name"),
                "base_score": _get_field(item, "base_score"),
            }
            id_to_categories.setdefault(mid, []).append(category)
    return catalog, id_to_categories, errors


def _validate_observation(
    obs: Any,
    model_label: str,
    obs_idx: int,
    seen_obs_owners: Dict[str, Tuple[str, str]],
    owner_key: Tuple[str, str],
) -> Tuple[Optional[str], List[str]]:
    errors: List[str] = []
    if not isinstance(obs, dict):
        return None, [f"{model_label} observations[{obs_idx}]: observation entry must be an object"]

    src_id = obs.get("source_record_id")
    src_key: Optional[str] = None
    if not _is_non_empty_str(src_id):
        errors.append(
            f"{model_label} observations[{obs_idx}].source_record_id must be a non-empty string"
        )
    else:
        candidate = src_id.strip()
        if len(candidate) > MAX_SOURCE_RECORD_ID_LENGTH:
            errors.append(
                f"{model_label} observations[{obs_idx}].source_record_id exceeds maximum length "
                f"of {MAX_SOURCE_RECORD_ID_LENGTH} characters (got {len(candidate)})"
            )
        src_key = candidate
        if src_key in seen_obs_owners:
            prev_cat, prev_mid = seen_obs_owners[src_key]
            errors.append(
                f"{model_label} observations[{obs_idx}].source_record_id '{src_key}' "
                f"is duplicated (already used by {prev_cat} '{prev_mid}')"
            )
        else:
            seen_obs_owners[src_key] = owner_key

    if not _is_positive_number(obs.get("observed_value")):
        errors.append(f"{model_label} observations[{obs_idx}].observed_value must be a positive number")

    for req_str_field in ("score_metric", "score_unit", "benchmark_tool", "source_title", "source_publisher"):
        if not _is_non_empty_str(obs.get(req_str_field)):
            errors.append(
                f"{model_label} observations[{obs_idx}].{req_str_field} must be a non-empty string"
            )

    ev_type = obs.get("evidence_type")
    if not _is_in_str_enum(ev_type, VALID_EVIDENCE_TYPES):
        errors.append(
            f"{model_label} observations[{obs_idx}].evidence_type invalid: {ev_type!r}"
        )

    obs_conf = obs.get("confidence")
    if not _is_in_str_enum(obs_conf, VALID_EVIDENCE_CONFIDENCES):
        errors.append(
            f"{model_label} observations[{obs_idx}].confidence invalid: {obs_conf!r}"
        )

    test_cfg = obs.get("test_configuration")
    if test_cfg is not None and not isinstance(test_cfg, dict):
        errors.append(
            f"{model_label} observations[{obs_idx}].test_configuration must be an object or null"
        )

    for opt_str_field in ("benchmark_version", "notes", "limitations"):
        val = obs.get(opt_str_field)
        if val is not None and not isinstance(val, str):
            errors.append(
                f"{model_label} observations[{obs_idx}].{opt_str_field} must be a string or null"
            )

    source_url = obs.get("source_url")
    if source_url is not None and not _is_valid_http_url(source_url):
        errors.append(
            f"{model_label} observations[{obs_idx}].source_url must be a valid HTTP/HTTPS URL or null (got {source_url!r})"
        )

    for date_field in ("observation_date", "retrieval_date"):
        date_val = obs.get(date_field)
        if date_val is not None and not _is_valid_iso8601_date(date_val):
            errors.append(
                f"{model_label} observations[{obs_idx}].{date_field} must be a valid ISO-8601 date/datetime or null (got {date_val!r})"
            )

    return src_key, errors


def _validate_status_rules(
    rec: Dict[str, Any],
    owner_key: Tuple[str, str],
    model_label: str,
    model_obs_by_id: Dict[str, Dict[str, Any]],
    seen_obs_owners: Dict[str, Tuple[str, str]],
) -> List[str]:
    errors: List[str] = []
    status = rec.get("score_status")
    confidence = rec.get("evidence_confidence")
    conflict_status = rec.get("evidence_conflict_status")
    is_anchor = rec.get("is_engine_anchor")
    anchor_ref = rec.get("engine_anchor_ref")
    active_id = rec.get("active_source_record_id")
    observations = rec.get("observations") if isinstance(rec.get("observations"), list) else []

    active_id_clean: Optional[str] = None
    if active_id is not None:
        if not _is_non_empty_str(active_id):
            errors.append(
                f"{model_label}.active_source_record_id must be a non-empty string or null (got {active_id!r})"
            )
        else:
            candidate = active_id.strip()
            if len(candidate) > MAX_SOURCE_RECORD_ID_LENGTH:
                errors.append(
                    f"{model_label}.active_source_record_id exceeds maximum length of "
                    f"{MAX_SOURCE_RECORD_ID_LENGTH} characters (got {len(candidate)})"
                )
            active_id_clean = candidate

    active_obs: Optional[Dict[str, Any]] = None
    if active_id_clean is not None:
        if active_id_clean in model_obs_by_id:
            active_obs = model_obs_by_id[active_id_clean]
        elif active_id_clean in seen_obs_owners:
            other_cat, other_mid = seen_obs_owners[active_id_clean]
            errors.append(
                f"{model_label}.active_source_record_id '{active_id_clean}' belongs to "
                f"{other_cat} '{other_mid}' (cross-model reference not allowed)"
            )
        else:
            errors.append(
                f"{model_label}.active_source_record_id '{active_id_clean}' does not match "
                f"any observation belonging to this model"
            )

    if len(observations) == 0:
        if confidence is not None:
            errors.append(
                f"{model_label}.evidence_confidence must be null when observations is empty (got {confidence!r})"
            )
        if active_id_clean is not None:
            errors.append(
                f"{model_label}.active_source_record_id must be null when observations is empty"
            )
        if conflict_status != "NONE_NO_EVIDENCE":
            errors.append(
                f"{model_label}.evidence_conflict_status must be 'NONE_NO_EVIDENCE' "
                f"when observations is empty (got {conflict_status!r})"
            )
    else:
        if not _is_in_str_enum(confidence, VALID_EVIDENCE_CONFIDENCES):
            errors.append(
                f"{model_label}.evidence_confidence must be HIGH, MEDIUM, or LOW when observations exist"
            )
        if conflict_status == "NONE_NO_EVIDENCE":
            errors.append(
                f"{model_label}.evidence_conflict_status cannot be 'NONE_NO_EVIDENCE' when observations exist"
            )
        elif conflict_status == "SINGLE_SOURCE" and len(observations) != 1:
            errors.append(
                f"{model_label}.evidence_conflict_status 'SINGLE_SOURCE' is permitted only when "
                f"exactly 1 observation exists (got {len(observations)})"
            )
        elif conflict_status == "CONSISTENT" and len(observations) < 2:
            errors.append(
                f"{model_label}.evidence_conflict_status 'CONSISTENT' requires at least 2 observations "
                f"(got {len(observations)})"
            )

    is_known_anchor = owner_key in KNOWN_ENGINE_ANCHORS
    if is_known_anchor:
        expected_anchor_ref, expected_anchor_score = KNOWN_ENGINE_ANCHORS[owner_key]
        if is_anchor is not True:
            errors.append(
                f"{model_label}.is_engine_anchor must be True for recognized engine anchor"
            )
        if not isinstance(anchor_ref, str) or anchor_ref != expected_anchor_ref:
            errors.append(
                f"{model_label}.engine_anchor_ref must be {expected_anchor_ref!r} (got {anchor_ref!r})"
            )
        cur_score = rec.get("current_base_score")
        if _is_strict_int(cur_score) and cur_score != expected_anchor_score:
            errors.append(
                f"{model_label}.current_base_score ({cur_score}) must match engine anchor constant ({expected_anchor_score})"
            )
    else:
        if is_anchor is True:
            errors.append(
                f"{model_label}.is_engine_anchor=True is restricted to recognized engine anchors {sorted(KNOWN_ENGINE_ANCHORS.keys())}"
            )
        if anchor_ref is not None:
            errors.append(
                f"{model_label}.engine_anchor_ref must be null for non-anchor models (got {anchor_ref!r})"
            )

    if status == "ENGINE_ANCHOR_UNDOCUMENTED":
        if not is_known_anchor:
            errors.append(
                f"{model_label}.score_status='ENGINE_ANCHOR_UNDOCUMENTED' is restricted to recognized engine anchors"
            )
        if observations:
            errors.append(
                f"{model_label} status 'ENGINE_ANCHOR_UNDOCUMENTED' must not carry observations"
            )
    elif status == "LEGACY_UNVERIFIED":
        if is_anchor is True or is_known_anchor:
            errors.append(
                f"{model_label} engine anchor cannot be classified as 'LEGACY_UNVERIFIED'"
            )
        if observations:
            errors.append(
                f"{model_label} status 'LEGACY_UNVERIFIED' must not contain fabricated observations"
            )
    elif status == "VERIFIED_BASELINE":
        if not observations:
            errors.append(f"{model_label} status 'VERIFIED_BASELINE' requires at least one observation")
        if active_id_clean is None:
            errors.append(
                f"{model_label} status 'VERIFIED_BASELINE' requires a valid active_source_record_id"
            )
        if not _is_in_str_enum(confidence, VERIFIED_ELIGIBLE_CONFIDENCES):
            errors.append(
                f"{model_label} status 'VERIFIED_BASELINE' requires evidence_confidence in {sorted(VERIFIED_ELIGIBLE_CONFIDENCES)} (got {confidence!r})"
            )
        if not _is_in_str_enum(conflict_status, VERIFIED_ALLOWED_CONFLICT_STATUSES):
            errors.append(
                f"{model_label} status 'VERIFIED_BASELINE' cannot have evidence_conflict_status={conflict_status!r}"
            )
        if not _is_non_empty_str(rec.get("score_metric")):
            errors.append(f"{model_label}.score_metric must be non-empty for 'VERIFIED_BASELINE'")
        if not _is_non_empty_str(rec.get("score_unit")):
            errors.append(f"{model_label}.score_unit must be non-empty for 'VERIFIED_BASELINE'")
        if len(observations) > 1 and not _is_non_empty_str(rec.get("reconciliation_rule")):
            errors.append(
                f"{model_label}.reconciliation_rule is required when multiple observations exist for 'VERIFIED_BASELINE'"
            )
        if active_obs is not None:
            if not _is_valid_http_url(active_obs.get("source_url")):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}' requires a valid HTTP/HTTPS source_url for 'VERIFIED_BASELINE'"
                )
            if not _is_valid_iso8601_date(active_obs.get("retrieval_date")):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}' requires a valid ISO-8601 retrieval_date for 'VERIFIED_BASELINE'"
                )
            if not _is_in_str_enum(active_obs.get("evidence_type"), VERIFIED_ELIGIBLE_EVIDENCE_TYPES):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}' evidence_type {active_obs.get('evidence_type')!r} is not eligible for 'VERIFIED_BASELINE'"
                )
            if not _is_in_str_enum(active_obs.get("confidence"), VERIFIED_ELIGIBLE_CONFIDENCES):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}' confidence {active_obs.get('confidence')!r} cannot support 'VERIFIED_BASELINE'"
                )
            if (
                _is_non_empty_str(rec.get("score_metric"))
                and _is_non_empty_str(active_obs.get("score_metric"))
                and active_obs["score_metric"].strip() != rec["score_metric"].strip()
            ):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}'.score_metric ({active_obs['score_metric']!r}) "
                    f"must match parent score_metric ({rec['score_metric']!r})"
                )
            if (
                _is_non_empty_str(rec.get("score_unit"))
                and _is_non_empty_str(active_obs.get("score_unit"))
                and active_obs["score_unit"].strip() != rec["score_unit"].strip()
            ):
                errors.append(
                    f"{model_label} active observation '{active_id_clean}'.score_unit ({active_obs['score_unit']!r}) "
                    f"must match parent score_unit ({rec['score_unit']!r})"
                )
            if (
                active_obs.get("observed_value") != rec.get("current_base_score")
                and not _is_non_empty_str(rec.get("reconciliation_rule"))
            ):
                errors.append(
                    f"{model_label}.reconciliation_rule is required when observed_value differs from current_base_score"
                )
    elif status == "PROVISIONAL":
        if not observations:
            errors.append(f"{model_label} status 'PROVISIONAL' requires documented observations")
        if not _is_in_str_enum(confidence, VALID_EVIDENCE_CONFIDENCES):
            errors.append(f"{model_label} status 'PROVISIONAL' requires explicit evidence_confidence")
        if not _is_non_empty_str(rec.get("limitations")):
            errors.append(f"{model_label} status 'PROVISIONAL' requires non-empty limitations")
        if len(observations) > 1 and not _is_non_empty_str(rec.get("reconciliation_rule")):
            errors.append(
                f"{model_label}.reconciliation_rule is required when multiple observations exist"
            )
        if active_obs is not None and (
            active_obs.get("observed_value") != rec.get("current_base_score")
            and not _is_non_empty_str(rec.get("reconciliation_rule"))
        ):
            errors.append(
                f"{model_label}.reconciliation_rule is required when active observation differs from current_base_score"
            )

    return errors


def load_score_provenance_file(filepath: Path) -> Dict[str, Any]:
    """Reads and parses the JSON score provenance registry without mutating files."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except json.JSONDecodeError as exc:
        raise ScoreProvenanceValidationError([f"{filepath.name}: invalid JSON ({exc})"]) from exc
    if not isinstance(payload, dict):
        raise ScoreProvenanceValidationError([f"{filepath.name}: top-level payload must be a JSON object"])
    return payload


def validate_score_provenance(
    registry: Dict[str, Any],
    cpu_models: Sequence[Any],
    gpu_models: Sequence[Any],
) -> Dict[Tuple[str, str], Dict[str, Optional[str]]]:
    """
    Validates a parsed provenance registry against canonical CPU and GPU models.
    Returns {(hardware_category, canonical_model_id): metadata_dict} ready for DB seeding.
    """
    errors: List[str] = []
    if not isinstance(registry, dict):
        raise ScoreProvenanceValidationError(["registry payload must be an object"])

    if registry.get("schema_version") != SUPPORTED_SCHEMA_VERSION:
        errors.append(
            f"schema_version must be {SUPPORTED_SCHEMA_VERSION!r} (got {registry.get('schema_version')!r})"
        )
    if not _is_non_empty_str(registry.get("artifact_id")):
        errors.append("artifact_id must be a non-empty string")

    records = registry.get("records")
    if not isinstance(records, list):
        errors.append("records must be a JSON array")
        raise ScoreProvenanceValidationError(errors)

    catalog, id_to_categories, catalog_errors = _index_canonical_catalog(cpu_models, gpu_models)
    errors.extend(catalog_errors)

    seen_prov_ids: set = set()
    seen_record_keys: set = set()
    seen_model_ids: set = set()
    seen_obs_owners: Dict[str, Tuple[str, str]] = {}
    parsed_records: List[Tuple[Tuple[str, str], str, Dict[str, Any], Dict[str, Dict[str, Any]]]] = []

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            errors.append(f"records[{idx}]: entry must be a JSON object")
            continue

        prov_id = rec.get("provenance_record_id")
        if not _is_non_empty_str(prov_id):
            errors.append(f"records[{idx}].provenance_record_id must be a non-empty string")
        else:
            prov_key = prov_id.strip()
            if prov_key in seen_prov_ids:
                errors.append(f"records[{idx}].provenance_record_id '{prov_key}' is duplicated")
            else:
                seen_prov_ids.add(prov_key)

        category = rec.get("hardware_category")
        model_id = rec.get("canonical_model_id")
        model_label = _format_model_label(idx, category, model_id)

        if not _is_in_str_enum(category, VALID_HARDWARE_CATEGORIES):
            errors.append(f"{model_label}.hardware_category invalid: {category!r}")
        if not _is_non_empty_str(model_id):
            errors.append(f"{model_label}.canonical_model_id must be a non-empty string")
            continue

        model_id_clean = model_id
        if model_id_clean in seen_model_ids:
            errors.append(f"{model_label}.canonical_model_id '{model_id_clean}' is duplicated in registry")
        seen_model_ids.add(model_id_clean)

        if not _is_in_str_enum(category, VALID_HARDWARE_CATEGORIES):
            continue

        owner_key = (category, model_id_clean)
        if owner_key in seen_record_keys:
            errors.append(f"{model_label}: duplicate parent provenance record")
        seen_record_keys.add(owner_key)

        if owner_key not in catalog:
            if model_id_clean in id_to_categories:
                errors.append(
                    f"{model_label}.hardware_category mismatch: model exists under {id_to_categories[model_id_clean]}, not {category!r}"
                )
            else:
                errors.append(
                    f"{model_label}.canonical_model_id '{model_id_clean}' is an orphan (not found in {category} canonical catalog)"
                )
            continue

        canonical = catalog[owner_key]
        rec_name = rec.get("canonical_model_name")
        expected_name = canonical.get("name")
        if not _is_non_empty_str(rec_name):
            errors.append(f"{model_label}.canonical_model_name must be a non-empty string")
        elif _is_non_empty_str(expected_name) and rec_name != expected_name:
            errors.append(
                f"{model_label}.canonical_model_name ({rec_name!r}) does not match canonical fixture name ({expected_name!r})"
            )

        cur_score = rec.get("current_base_score")
        expected_score = canonical.get("base_score")
        if not _is_strict_int(cur_score):
            errors.append(f"{model_label}.current_base_score must be an integer (got {cur_score!r})")
        elif not _is_strict_int(expected_score):
            errors.append(f"{model_label}: canonical fixture base_score invalid ({expected_score!r})")
        elif cur_score != expected_score:
            errors.append(
                f"{model_label}.current_base_score ({cur_score}) does not match canonical fixture base_score ({expected_score})"
            )

        if not _is_in_str_enum(rec.get("score_status"), VALID_SCORE_STATUSES):
            errors.append(f"{model_label}.score_status invalid: {rec.get('score_status')!r}")

        conf = rec.get("evidence_confidence")
        if conf is not None and not _is_in_str_enum(conf, VALID_EVIDENCE_CONFIDENCES):
            errors.append(f"{model_label}.evidence_confidence invalid: {conf!r}")

        if not _is_in_str_enum(rec.get("evidence_conflict_status"), VALID_CONFLICT_STATUSES):
            errors.append(
                f"{model_label}.evidence_conflict_status invalid: {rec.get('evidence_conflict_status')!r}"
            )

        if not isinstance(rec.get("is_engine_anchor"), bool):
            errors.append(f"{model_label}.is_engine_anchor must be a boolean")

        for opt_str_field in ("score_metric", "score_unit", "reconciliation_rule", "conflict_notes", "notes", "limitations"):
            val = rec.get(opt_str_field)
            if val is not None and not isinstance(val, str):
                errors.append(f"{model_label}.{opt_str_field} must be a string or null (got {val!r})")

        observations = rec.get("observations")
        model_obs_by_id: Dict[str, Dict[str, Any]] = {}
        if not isinstance(observations, list):
            errors.append(f"{model_label}.observations must be a JSON array")
        else:
            for obs_idx, obs in enumerate(observations):
                src_key, obs_errors = _validate_observation(
                    obs,
                    model_label=model_label,
                    obs_idx=obs_idx,
                    seen_obs_owners=seen_obs_owners,
                    owner_key=owner_key,
                )
                errors.extend(obs_errors)
                if src_key and isinstance(obs, dict):
                    model_obs_by_id[src_key] = obs

        parsed_records.append((owner_key, model_label, rec, model_obs_by_id))

    for expected_key in sorted(catalog.keys()):
        if expected_key not in seen_record_keys:
            errors.append(
                f"Missing provenance record for canonical {expected_key[0]} model '{expected_key[1]}'"
            )

    # Pass 2: validate active_source_record_id across global seen_obs_owners and enforce status rules
    metadata_map: Dict[Tuple[str, str], Dict[str, Optional[str]]] = {}
    for owner_key, model_label, rec, model_obs_by_id in parsed_records:
        errors.extend(
            _validate_status_rules(
                rec=rec,
                owner_key=owner_key,
                model_label=model_label,
                model_obs_by_id=model_obs_by_id,
                seen_obs_owners=seen_obs_owners,
            )
        )
        active_id = rec.get("active_source_record_id")
        metadata_map[owner_key] = {
            "score_status": rec.get("score_status") if isinstance(rec.get("score_status"), str) else None,
            "score_confidence": rec.get("evidence_confidence") if isinstance(rec.get("evidence_confidence"), str) else None,
            "active_benchmark_source_record_id": active_id.strip() if isinstance(active_id, str) else None,
        }

    if errors:
        raise ScoreProvenanceValidationError(errors)

    return metadata_map


def load_and_validate_score_provenance(
    data_dir: Path,
    cpu_models: Sequence[Any],
    gpu_models: Sequence[Any],
    filename: str = PROVENANCE_FILENAME,
) -> Optional[Dict[Tuple[str, str], Dict[str, Optional[str]]]]:
    """
    Loads and validates the provenance registry in `data_dir` when present.
    Returns None if the provenance registry file does not exist.
    """
    filepath = data_dir / filename
    if not filepath.exists():
        return None
    registry = load_score_provenance_file(filepath)
    return validate_score_provenance(registry, cpu_models=cpu_models, gpu_models=gpu_models)
