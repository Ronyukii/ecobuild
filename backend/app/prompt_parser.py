"""
backend/app/prompt_parser.py — Authoritative Natural-Language Build Intent Parser.

Consolidates budget, resolution, target game, storage capacity, RAM capacity,
form-factor, brand preference, CPU model, and GPU model extraction with strict
boundary matching so overlapping variants (e.g. 5600 vs 5600X, 4070 vs 4070s,
Arc B580/B570/A750, RM 4060 vs RTX 4060, 4K budget vs 4K gaming) never collide,
while casually typed shorthands ('12400f', '12400', 'r5 5600', '4070s', '3.5k',
'bajet 4k valo') resolve accurately.
"""

import re
from typing import Any, Dict, List, Optional, Tuple


_GAME_ALIASES: List[Tuple[str, str]] = [
    ("Kingdom Come: Deliverance II", r"\b(?:kingdom\s*come(?:\s*:?\s*deliverance\s*(?:ii|2))?|kcd[\s-]*2)\b"),
    ("Call of Duty: Warzone", r"\b(?:call\s*of\s*duty(?:\s*:?\s*warzone)?|warzone|cod)\b"),
    ("Black Myth: Wukong", r"\b(?:black\s*myth(?:\s*:?\s*wukong)?|wukong)\b"),
    ("Monster Hunter Wilds", r"\b(?:monster\s*hunter(?:\s*wilds)?|mh[\s-]*wilds|mhw|wilds)\b"),
    ("Red Dead Redemption 2", r"\b(?:red\s*dead(?:\s*redemption\s*2)?|rdr[\s-]*2)\b"),
    ("Baldur's Gate 3", r"\b(?:baldur'?s\s*gate\s*3?|baldur|bg[\s-]*3)\b"),
    ("Cyberpunk 2077", r"\b(?:cyberpunk(?:\s*2077)?|cp[\s-]*2077)\b"),
    ("Forza Horizon 5", r"\b(?:forza(?:\s*horizon\s*5)?|fh[\s-]*5)\b"),
    ("Alan Wake 2", r"\b(?:alan\s*wake(?:\s*2)?|aw[\s-]*2)\b"),
    ("Apex Legends", r"\b(?:apex(?:\s*legends)?)\b"),
    ("Elden Ring", r"\b(?:elden\s*ring|elden)\b"),
    ("Valorant", r"\b(?:valorant|valo)\b"),
    ("Fortnite", r"\bfortnite\b"),
    ("Dota 2", r"\bdota(?:\s*2)?\b"),
    ("CS2", r"\b(?:cs[\s-]*2|csgo|counter[\s-]*strike(?:\s*2)?)\b"),
]

_COMPILED_GAME_ALIASES: List[Tuple[str, re.Pattern]] = [
    (game_name, re.compile(pattern)) for game_name, pattern in _GAME_ALIASES
]


def _get_attr(obj: Any, attr: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)


def _extract_gpu_chipset_token(gpu: Any, gpu_models: Optional[dict] = None) -> str:
    """Derives the canonical GPU chipset token (e.g., 'rtx 4060', 'rtx 4070 super', 'arc b580')."""
    mid = _get_attr(gpu, "model_id")
    if gpu_models and mid and mid in gpu_models:
        c_name = _get_attr(gpu_models[mid], "name", "")
    else:
        c_name = _get_attr(gpu, "name", "")

    for src in (c_name, _get_attr(gpu, "chipset_search_term", ""), _get_attr(gpu, "name", "")):
        if not src:
            continue
        m = re.search(
            r"\b((?:rtx\s*\d{4}(?:\s*ti)?(?:\s*super)?)|(?:rx\s*\d{4}(?:\s*(?:xtx|xt|gre))?)|(?:arc\s*[ab]\d{3}))\b",
            str(src).lower(),
        )
        if m:
            return re.sub(r"\s+", " ", m.group(1).strip())
    return re.sub(r"\s+", " ", str(_get_attr(gpu, "name", "")).lower().strip())


def _build_gpu_patterns(gpu: Any, gpu_models: Optional[dict] = None) -> List[Tuple[int, re.Pattern, Any]]:
    """
    Builds prioritized regex patterns for a GPU.
    Higher priority prevents shorter prefixes (e.g., 4070) from shadowing longer or
    shorthand variants (4070 super / 4070s / 4070 tis).
    """
    chipset = _extract_gpu_chipset_token(gpu, gpu_models)
    gid = str(_get_attr(gpu, "gpu_id", "")).lower()
    patterns: List[Tuple[int, str, Any]] = []

    if gid:
        pat = rf"(?<![a-z0-9]){re.escape(gid)}(?![a-z0-9])"
        patterns.append((1000 + len(gid), pat, gpu))

    tokens = chipset.split()
    if not tokens:
        return patterns

    # Prevent base models (4070, 4070 ti) from swallowing compact variants (4070s, 4070 tis, 4070 super)
    if tokens[-1] == "super":
        suffix_guard = r"(?![a-z0-9])(?![\s-]*(?:ti|super|xtx|xt|gre)(?![a-z0-9]))"
    else:
        suffix_guard = r"(?![a-z0-9])(?![\s-]*(?:ti|super|tis|s|xtx|xt|gre)(?![a-z0-9]))"

    flex_full = r"[\s-]*".join(re.escape(t) for t in tokens)
    patterns.append((500 + len(chipset), rf"(?<![a-z0-9]){flex_full}{suffix_guard}", gpu))

    if tokens[0] in ("rtx", "rx", "arc") and len(tokens) >= 2:
        rest_tokens = tokens[1:]
        flex_rest = r"[\s-]*".join(re.escape(t) for t in rest_tokens)
        if tokens[0] == "arc":
            patterns.append(
                (520 + len(chipset), rf"(?<![a-z0-9])(?:intel[\s-]+)?arc[\s-]*{flex_rest}(?![a-z0-9])", gpu)
            )
            patterns.append((320 + len(rest_tokens[0]), rf"(?<![a-z0-9]){flex_rest}(?![a-z0-9])", gpu))
        else:
            has_suffix = len(rest_tokens) > 1
            bare_num = rest_tokens[0]
            if has_suffix or bare_num not in ("7600", "7700"):
                patterns.append(
                    (250 + len(" ".join(rest_tokens)), rf"(?<![a-z0-9]){flex_rest}{suffix_guard}", gpu)
                )

        # Compact "s" shorthand for SUPER cards (e.g., "4070s", "rtx 4070s", "4070 tis")
        if rest_tokens[-1] == "super" and len(rest_tokens) >= 2:
            short_rest = rest_tokens[:-1]
            flex_short = r"[\s-]*".join(re.escape(t) for t in short_rest)
            patterns.append(
                (560 + len(chipset), rf"(?<![a-z0-9])rtx[\s-]*{flex_short}[\s-]*s(?![a-z0-9])", gpu)
            )
            patterns.append(
                (290 + len(" ".join(short_rest)), rf"(?<![a-z0-9]){flex_short}[\s-]*s(?![a-z0-9])", gpu)
            )

    return [(score, re.compile(p), g) for score, p, g in patterns]


def _extract_cpu_base_number(cpu: Any, cpu_models: Optional[dict] = None) -> Optional[str]:
    """Extracts the primary 4-5 digit model number (e.g., '12400', '5600', '7800')."""
    mid = _get_attr(cpu, "model_id")
    cname = _get_attr(cpu_models[mid], "name", "") if (cpu_models and mid in cpu_models) else _get_attr(cpu, "name", "")
    name_lower = str(cname or _get_attr(cpu, "name", "")).lower()
    m = re.search(r"\b(\d{4,5})[a-z0-9]*\b", name_lower)
    return m.group(1) if m else None


def _split_model_code(code: str) -> Tuple[str, str]:
    m = re.match(r"^(\d{4,5})([a-z0-9]*)$", code)
    if not m:
        return code, ""
    return m.group(1), m.group(2)


def _build_cpu_patterns(
    cpu: Any,
    cpu_models: Optional[dict] = None,
    base_num_counts: Optional[Dict[str, int]] = None,
) -> List[Tuple[int, re.Pattern, Any]]:
    """
    Builds prioritized regex patterns for a CPU with strict boundary matching
    so '5600X' matches Ryzen 5 5600X while casual shorthand like '12400f',
    '12400', 'r5 5600', '7800 x3d', or 'r7 7800x3d' resolves cleanly.
    """
    cid = str(_get_attr(cpu, "cpu_id", "")).lower()
    mid = _get_attr(cpu, "model_id")
    cname = _get_attr(cpu_models[mid], "name", "") if (cpu_models and mid in cpu_models) else _get_attr(cpu, "name", "")
    name_lower = re.sub(r"\s+", " ", str(cname or _get_attr(cpu, "name", "")).lower().strip())

    patterns: List[Tuple[int, re.Pattern, Any]] = []

    if cid:
        patterns.append((1000 + len(cid), re.compile(rf"(?<![a-z0-9]){re.escape(cid)}(?![a-z0-9])"), cpu))

    no_brand = re.sub(r"^(?:intel|amd)\s+", "", name_lower)
    for phrase, base_prio in [(name_lower, 700), (no_brand, 600)]:
        if phrase:
            parts = [re.escape(tok) for tok in re.split(r"[\s-]+", phrase) if tok]
            if parts:
                flex = r"[\s-]*".join(parts)
                patterns.append((base_prio + len(phrase), re.compile(rf"(?<![a-z0-9]){flex}(?![a-z0-9])"), cpu))

    # Intel Core i-series shorthand: "i5 12400f", "12400f", "12400 f", and unambiguous "i5 12400" / "12400"
    m_intel = re.search(r"\b(i[3579])[\s-]*(\d{4,5}[a-z0-9]*)\b", name_lower)
    if m_intel:
        tier, code = m_intel.group(1), m_intel.group(2)
        base_num, suffix = _split_model_code(code)
        code_flex = f"{re.escape(base_num)}[\\s-]*{re.escape(suffix)}" if suffix else re.escape(base_num)
        patterns.append(
            (500 + len(code), re.compile(rf"(?<![a-z0-9]){re.escape(tier)}[\s-]*{code_flex}(?![a-z0-9])"), cpu)
        )
        patterns.append((300 + len(code), re.compile(rf"(?<![a-z0-9]){code_flex}(?![a-z0-9])"), cpu))

        if suffix and base_num_counts and base_num_counts.get(base_num) == 1:
            patterns.append(
                (420 + len(base_num), re.compile(rf"(?<![a-z0-9]){re.escape(tier)}[\s-]*{re.escape(base_num)}(?![a-z0-9])"), cpu)
            )
            patterns.append(
                (200 + len(base_num), re.compile(rf"(?<![a-z0-9]){re.escape(base_num)}(?![a-z0-9])"), cpu)
            )

    # AMD Ryzen shorthand: "r5 5600", "r5 5600x", "r7 7800 x3d", "5600x", "7800x3d", unambiguous "r5 7500" / "7500"
    m_amd = re.search(r"\b(ryzen)\s*([3579])?\s*(\d{4}[a-z0-9]*)\b", name_lower)
    if m_amd:
        amd_tier = m_amd.group(2)
        code = m_amd.group(3)
        base_num, suffix = _split_model_code(code)
        code_flex = f"{re.escape(base_num)}[\\s-]*{re.escape(suffix)}" if suffix else re.escape(base_num)
        patterns.append((300 + len(code), re.compile(rf"(?<![a-z0-9]){code_flex}(?![a-z0-9])"), cpu))

        if amd_tier:
            patterns.append(
                (510 + len(code), re.compile(rf"(?<![a-z0-9])(?:ryzen|r)[\s-]*{re.escape(amd_tier)}[\s-]*{code_flex}(?![a-z0-9])"), cpu)
            )
        if suffix and base_num_counts and base_num_counts.get(base_num) == 1:
            if amd_tier:
                patterns.append(
                    (420 + len(base_num), re.compile(rf"(?<![a-z0-9])(?:ryzen|r)[\s-]*{re.escape(amd_tier)}[\s-]*{re.escape(base_num)}(?![a-z0-9])"), cpu)
                )
            if base_num not in ("7600", "7700", "7800", "7900"):
                patterns.append(
                    (200 + len(base_num), re.compile(rf"(?<![a-z0-9]){re.escape(base_num)}(?![a-z0-9])"), cpu)
                )

    return patterns


def parse_user_build_prompt(
    prompt: str,
    cpus: list,
    gpus: list,
    gpu_models: Optional[dict] = None,
    cpu_models: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Extracts structured build constraints from natural language:
      - budget ceiling in MYR (English & Malaysian casual shorthand)
      - target display resolution ('1080p', '1440p', '4K')
      - target game profile (all supported games + casual aliases)
      - minimum storage capacity & target RAM capacity in GB
      - ITX compact form-factor preference
      - optional CPU / GPU brand preference (when SKU not pinned)
      - pinned CPU SKU & pinned GPU SKU(s) / canonical model ID
    """
    if not prompt or not str(prompt).strip():
        return {
            "raw_prompt": prompt or "",
            "extracted_budget": None,
            "extracted_resolution": None,
            "extracted_game": None,
            "pinned_cpu": None,
            "pinned_gpu": None,
            "pinned_gpus": [],
            "pinned_gpu_model_id": None,
            "ram_capacity_gb": None,
            "storage_capacity_gb": None,
            "form_factor_pref": None,
            "brand_cpu": None,
            "brand_gpu": None,
            "parsing_notes": [],
        }

    text = str(prompt).lower()
    parsing_notes: List[str] = []
    extracted_budget: Optional[float] = None
    extracted_resolution: Optional[str] = None
    extracted_game: Optional[str] = None
    pinned_cpu = None
    pinned_gpu = None
    pinned_gpus: List[Any] = []
    pinned_gpu_model_id: Optional[str] = None
    ram_capacity_gb: Optional[int] = None
    storage_capacity_gb: Optional[int] = None
    form_factor_pref: Optional[str] = None
    brand_cpu: Optional[str] = None
    brand_gpu: Optional[str] = None

    hw_text = text

    # 1. Explicit budget extraction ("rm 3500", "bajet 4k", "under 4060", "3.5k", "4k budget", "4 ribu")
    budget_patterns = [
        re.compile(
            r"(?<![a-z0-9])(?:(?:budget|bajet|belanjawan|under|bawah|max|below|around|dalam|sekitar|kurang)\s*(?:of\s*|is\s*|dari\s*)?(?:rm\s*)?|rm\s*)(\d+(?:,\d{3})*(?:\.\d+)?)\s*(k|ribu)?(?![a-z0-9])"
        ),
        re.compile(
            r"\b(\d+(?:\.\d+)?)\s*(k|ribu)\s*(?:budget|bajet|belanjawan|max|ceiling|myr|rm)\b"
        ),
        re.compile(r"\b(\d+\.\d+)\s*(k|ribu)\b"),
        re.compile(r"\b(\d+(?:,\d{3})*)\s*(ribu|myr|ringgit)\b"),
    ]
    for bpat in budget_patterns:
        bm = bpat.search(hw_text)
        if bm:
            val_str = bm.group(1).replace(",", "")
            unit = bm.group(2) if bm.lastindex and bm.lastindex >= 2 else None
            val = float(val_str)
            if unit in ("k", "ribu"):
                val *= 1000.0
            extracted_budget = val
            parsing_notes.append(f"Identified budget target: RM {extracted_budget:,.2f}")
            hw_text = hw_text[: bm.start()] + " " + hw_text[bm.end() :]
            break

    # 2. Target resolution extraction (after explicit budget phrases like '4k budget' are stripped)
    res_patterns = [
        ("4K", re.compile(r"\b(?:4k|2160p|uhd)\b")),
        ("1440p", re.compile(r"\b(?:1440p|2k|qhd)\b")),
        ("1080p", re.compile(r"\b(?:1080p|fhd|full\s*hd)\b")),
    ]
    for res_label, rpat in res_patterns:
        rm = rpat.search(hw_text)
        if rm:
            extracted_resolution = res_label
            parsing_notes.append(f"Target display resolution: {res_label}")
            hw_text = hw_text[: rm.start()] + " " + hw_text[rm.end() :]
            break

    # 3. Target game extraction (strip numbers like '2077' or '2' from game names)
    for g_name, gpat in _COMPILED_GAME_ALIASES:
        gm = gpat.search(hw_text)
        if gm:
            extracted_game = g_name
            parsing_notes.append(f"Target game optimization: {g_name}")
            hw_text = hw_text[: gm.start()] + " " + hw_text[gm.end() :]
            break

    # 4. Form factor & storage capacity preference
    if re.search(r"\b(?:mini[\s-]*itx|itx|compact|sff|mini[\s-]*pc)\b", hw_text):
        form_factor_pref = "ITX"
        parsing_notes.append("Chassis constraint: Mini-ITX Compact Form Factor")

    tb_match = re.search(r"\b(1|2|4)\s*tb(?:\s*(?:ssd|nvme|storage))?\b", hw_text)
    gb_ssd_match = re.search(r"\b(500|1000|2000|4000)\s*(?:gb|g)\s*(?:ssd|nvme|storage)\b", hw_text)
    if tb_match:
        storage_capacity_gb = int(tb_match.group(1)) * 1000
        parsing_notes.append(f"Preferred storage capacity: >= {tb_match.group(1)}TB")
        hw_text = hw_text[: tb_match.start()] + " " + hw_text[tb_match.end() :]
    elif gb_ssd_match:
        storage_capacity_gb = int(gb_ssd_match.group(1))
        parsing_notes.append(f"Preferred storage capacity: >= {storage_capacity_gb}GB SSD")
        hw_text = hw_text[: gb_ssd_match.start()] + " " + hw_text[gb_ssd_match.end() :]

    # 5. GPU Matching (longest / most-specific pattern first across all candidate GPUs)
    all_gpu_patterns: List[Tuple[int, re.Pattern, Any]] = []
    for gpu in gpus:
        all_gpu_patterns.extend(_build_gpu_patterns(gpu, gpu_models=gpu_models))
    all_gpu_patterns.sort(key=lambda t: t[0], reverse=True)

    matched_gpu_span = None
    matched_gpu = None
    for _, regex, gpu in all_gpu_patterns:
        m = regex.search(hw_text)
        if m:
            matched_gpu = gpu
            matched_gpu_span = m.span()
            break

    if matched_gpu is not None:
        target_mid = _get_attr(matched_gpu, "model_id")
        target_chipset = _extract_gpu_chipset_token(matched_gpu, gpu_models=gpu_models)
        pinned_gpu_model_id = target_mid

        matching_group = [
            g
            for g in gpus
            if (_get_attr(g, "model_id") == target_mid if target_mid else _extract_gpu_chipset_token(g, gpu_models) == target_chipset)
        ] or [matched_gpu]

        aib_filtered = []
        for g in matching_group:
            gname = str(_get_attr(g, "name", "")).lower()
            gbrand = str(_get_attr(g, "brand", "")).lower()
            variant_words = [
                w
                for w in re.findall(r"[a-z]{4,}", gname)
                if w not in ("gaming", "triple", "dual", "compact", "edition", "limited", "geforce", "radeon", "intel", "nvidia", "super")
            ]
            if (gbrand and re.search(rf"\b{re.escape(gbrand)}\b", hw_text)) or any(
                re.search(rf"\b{re.escape(vw)}\b", hw_text) for vw in variant_words
            ):
                aib_filtered.append(g)

        pinned_gpus = aib_filtered if aib_filtered else matching_group
        pinned_gpu = min(pinned_gpus, key=lambda g: float(_get_attr(g, "effective_price", _get_attr(g, "price", 0)) or 0))
        if len(pinned_gpus) > 1 and gpu_models and target_mid in gpu_models:
            c_name = _get_attr(gpu_models[target_mid], "name", pinned_gpu.name)
            parsing_notes.append(f"Pinned Graphics Model: {c_name} ({len(pinned_gpus)} AIB variants)")
        else:
            parsing_notes.append(f"Pinned Graphics Card: {_get_attr(pinned_gpu, 'name')}")

        after_end = matched_gpu_span[1]
        vram_tail = re.match(r"\s*(?:4|6|8|10|11|12|16|20|24)\s*gb?\b(?!\s*(?:ram|memory|ddr[45])\b)", hw_text[after_end:])
        if vram_tail:
            after_end += vram_tail.end()
        hw_text = hw_text[: matched_gpu_span[0]] + " " + hw_text[after_end:]
    elif gpu_models:
        canon_patterns: List[Tuple[int, re.Pattern, Any]] = []
        for mid, cmodel in gpu_models.items():
            proxy = {"gpu_id": mid, "model_id": mid, "name": _get_attr(cmodel, "name", mid)}
            canon_patterns.extend(_build_gpu_patterns(proxy, gpu_models=gpu_models))
        canon_patterns.sort(key=lambda t: t[0], reverse=True)
        for _, regex, cproxy in canon_patterns:
            cm_gpu = regex.search(hw_text)
            if cm_gpu:
                c_name = _get_attr(cproxy, "name", "Requested GPU")
                parsing_notes.append(
                    f"Requested GPU '{c_name}' has no purchasable retail SKU in catalog (reference-only); optimizing across available GPUs."
                )
                after_end = cm_gpu.end()
                vram_tail = re.match(r"\s*(?:4|6|8|10|11|12|16|20|24)\s*gb?\b(?!\s*(?:ram|memory|ddr[45])\b)", hw_text[after_end:])
                if vram_tail:
                    after_end += vram_tail.end()
                hw_text = hw_text[: cm_gpu.start()] + " " + hw_text[after_end:]
                break

    # 6. CPU Matching (longest / most-specific token first so 5600x precedes 5600)
    base_num_counts: Dict[str, int] = {}
    for cpu in cpus:
        bnum = _extract_cpu_base_number(cpu, cpu_models=cpu_models)
        if bnum:
            base_num_counts[bnum] = base_num_counts.get(bnum, 0) + 1

    all_cpu_patterns: List[Tuple[int, re.Pattern, Any]] = []
    for cpu in cpus:
        all_cpu_patterns.extend(
            _build_cpu_patterns(cpu, cpu_models=cpu_models, base_num_counts=base_num_counts)
        )
    all_cpu_patterns.sort(key=lambda t: t[0], reverse=True)

    for _, regex, cpu in all_cpu_patterns:
        cm = regex.search(hw_text)
        if cm:
            pinned_cpu = cpu
            parsing_notes.append(f"Pinned Processor: {_get_attr(cpu, 'name')}")
            hw_text = hw_text[: cm.start()] + " " + hw_text[cm.end() :]
            break

    # 7. RAM Capacity extraction (prioritize explicit RAM/memory/DDR phrasing)
    ram_explicit = re.search(r"\b(8|16|32|64)\s*(?:gb|g)\s*(?:ram|memory|ddr[45])\b", hw_text)
    ram_fallback = re.search(r"\b(8|16|32|64)\s*(?:gb|g)\b", hw_text)
    ram_match = ram_explicit or ram_fallback
    if ram_match:
        cap = int(ram_match.group(1))
        if cap in (8, 16, 32, 64):
            ram_capacity_gb = cap
            parsing_notes.append(f"Targeting {cap}GB RAM capacity")
            hw_text = hw_text[: ram_match.start()] + " " + hw_text[ram_match.end() :]

    # 8. Brand preference hints (applied only when exact CPU/GPU SKU wasn't pinned)
    if re.search(r"\b(?:all[\s-]*amd|full[\s-]*amd)\b", hw_text):
        if pinned_cpu is None:
            brand_cpu = "amd"
        if not pinned_gpus:
            brand_gpu = "amd"
        parsing_notes.append("Brand preference: All-AMD platform")
    else:
        if not pinned_gpus:
            if re.search(r"\b(?:nvidia|geforce|rtx)\b", hw_text):
                brand_gpu = "nvidia"
                parsing_notes.append("GPU brand preference: NVIDIA")
            elif re.search(r"\b(?:radeon|amd\s*gpu)\b", hw_text):
                brand_gpu = "amd"
                parsing_notes.append("GPU brand preference: AMD Radeon")
            elif re.search(r"\b(?:intel\s*arc|arc\s*gpu)\b", hw_text):
                brand_gpu = "intel"
                parsing_notes.append("GPU brand preference: Intel Arc")

        if pinned_cpu is None:
            if re.search(r"\b(?:intel(?:\s*cpu)?|core\s*i[3579])\b", hw_text) and not re.search(r"\bintel\s*arc\b", hw_text):
                brand_cpu = "intel"
                parsing_notes.append("CPU brand preference: Intel Core")
            elif re.search(r"\b(?:ryzen|amd\s*cpu)\b", hw_text):
                brand_cpu = "amd"
                parsing_notes.append("CPU brand preference: AMD Ryzen")

    # 9. Bare 4-5 digit budget fallback after all hardware, game, and resolution tokens are stripped
    if extracted_budget is None:
        bare_budget_m = re.search(r"\b([2-9]\d{3}|[12]\d{4})\b", hw_text)
        if bare_budget_m:
            extracted_budget = float(bare_budget_m.group(1))
            parsing_notes.append(f"Identified budget target: RM {extracted_budget:,.2f}")

    return {
        "raw_prompt": prompt,
        "extracted_budget": extracted_budget,
        "extracted_resolution": extracted_resolution,
        "extracted_game": extracted_game,
        "pinned_cpu": pinned_cpu,
        "pinned_gpu": pinned_gpu,
        "pinned_gpus": pinned_gpus,
        "pinned_gpu_model_id": pinned_gpu_model_id,
        "ram_capacity_gb": ram_capacity_gb,
        "storage_capacity_gb": storage_capacity_gb,
        "form_factor_pref": form_factor_pref,
        "brand_cpu": brand_cpu,
        "brand_gpu": brand_gpu,
        "parsing_notes": parsing_notes,
    }
