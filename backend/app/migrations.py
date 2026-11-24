"""
backend/app/migrations.py — Non-destructive Schema Migrations for PostgreSQL and SQLite.

Responsibilities:
1. Remove previously created fabricated server-side defaults from optional hardware spec columns.
2. Correct ScrapedPrice.is_available server-side default so omitted availability is never True.
3. Detect existing canonical orphan references (CPU.model_id / GPU.model_id) before adding FK constraints.
4. Enforce canonical ForeignKey constraints (cpu.model_id -> cpu_model.model_id,
   gpu.model_id -> gpu_model.model_id) without deleting or rewriting existing orphan records.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import (
    Column,
    ForeignKeyConstraint,
    MetaData,
    Table,
    false,
    inspect,
    text,
)
from sqlalchemy.schema import CreateTable

from . import models

logger = logging.getLogger(__name__)

# All optional hardware specification & nullable provenance columns that must not carry server defaults.
SPEC_COLUMNS_TO_DROP_DEFAULT: Tuple[Tuple[str, str], ...] = (
    ("cpu_model", "pcie_gen"),
    ("cpu_model", "score_status"),
    ("cpu_model", "score_confidence"),
    ("cpu_model", "active_benchmark_source_record_id"),
    ("cpu", "pcie_gen"),
    ("motherboard", "has_usb_c_header"),
    ("motherboard", "max_recommended_cpu_tdp"),
    ("motherboard", "vrm_heatsink"),
    ("motherboard", "pcie_gen"),
    ("motherboard", "m2_slots_count"),
    ("gpu_model", "pcie_gen"),
    ("gpu_model", "pcie_lanes"),
    ("gpu_model", "power_connector"),
    ("gpu_model", "min_pcie_cables"),
    ("gpu_model", "score_status"),
    ("gpu_model", "score_confidence"),
    ("gpu_model", "active_benchmark_source_record_id"),
    ("gpu", "pcie_lanes"),
    ("gpu", "power_connector"),
    ("gpu", "min_pcie_cables"),
    ("cooler", "max_ram_clearance_mm"),
    ("case", "supported_psu_form_factors"),
    ("case", "max_psu_len_mm"),
    ("case", "max_gpu_slots"),
    ("case", "has_front_usb_c"),
    ("ram", "height_mm"),
    ("ram", "channels"),
    ("psu", "form_factor"),
    ("psu", "length_mm"),
    ("psu", "has_12vhpwr"),
    ("psu", "atx_version"),
    ("psu", "pcie_8pin_count"),
)

# Canonical FK definitions: (child_table, fk_column, parent_table, parent_column, constraint_name, child_pk_column)
CANONICAL_FK_SPECS: Tuple[Tuple[str, str, str, str, str, str], ...] = (
    ("cpu", "model_id", "cpu_model", "model_id", "fk_cpu_model_id", "cpu_id"),
    ("gpu", "model_id", "gpu_model", "model_id", "fk_gpu_model_id", "gpu_id"),
)


class OrphanReferenceError(RuntimeError):
    """Raised when existing rows reference nonexistent canonical cpu_model / gpu_model IDs."""

    def __init__(self, orphans: Dict[str, List[Dict[str, str]]]):
        self.orphans = orphans
        parts = []
        for table_name, rows in orphans.items():
            if rows:
                formatted = ", ".join(f"{r['product_id']} -> {r['model_id']}" for r in rows)
                parts.append(f"{table_name}: [{formatted}]")
        summary = "; ".join(parts) or "unknown orphan references"
        super().__init__(f"Canonical orphan references detected (not auto-deleted): {summary}")


def _quote_ident(name: str) -> str:
    return f'"{name}"' if name == "case" else name


def _format_orphan_summary(orphans: Dict[str, List[Dict[str, str]]]) -> str:
    parts = []
    for tbl, rows in orphans.items():
        if rows:
            parts.append(f"{tbl}=[" + ", ".join(f"{r['product_id']}:{r['model_id']}" for r in rows) + "]")
    return "; ".join(parts)


def detect_canonical_orphans(conn) -> Dict[str, List[Dict[str, str]]]:
    """
    Non-destructively detects any rows in `cpu` or `gpu` whose non-NULL `model_id`
    does not exist in `cpu_model` or `gpu_model`. Never deletes or modifies rows.
    """
    inspector = inspect(conn)
    existing_tables = set(inspector.get_table_names())
    orphans: Dict[str, List[Dict[str, str]]] = {"cpu": [], "gpu": []}

    for child_tbl, fk_col, parent_tbl, parent_col, _fk_name, pk_col in CANONICAL_FK_SPECS:
        if child_tbl not in existing_tables or parent_tbl not in existing_tables:
            continue
        child_cols = {c["name"] for c in inspector.get_columns(child_tbl)}
        parent_cols = {c["name"] for c in inspector.get_columns(parent_tbl)}
        if fk_col not in child_cols or pk_col not in child_cols or parent_col not in parent_cols:
            continue

        sql = text(
            f'SELECT c."{pk_col}" AS product_id, c."{fk_col}" AS model_id '
            f'FROM "{child_tbl}" c '
            f'LEFT JOIN "{parent_tbl}" p ON c."{fk_col}" = p."{parent_col}" '
            f'WHERE c."{fk_col}" IS NOT NULL AND p."{parent_col}" IS NULL '
            f'ORDER BY c."{pk_col}" ASC'
        )
        rows = conn.execute(sql).fetchall()
        orphans[child_tbl] = [{"product_id": str(r[0]), "model_id": str(r[1])} for r in rows]

    return orphans


def plan_postgresql_migrations(
    existing_defaults: Dict[Tuple[str, str], Optional[str]],
    existing_fks: Dict[str, List[Dict[str, Any]]],
    orphans: Dict[str, List[Dict[str, str]]],
) -> Dict[str, Any]:
    """
    Pure PostgreSQL migration planner producing exact DDL statements from inspected state.
    Deterministically testable without a live PostgreSQL server.
    """
    statements: List[str] = []
    dropped_defaults: List[Tuple[str, str]] = []
    added_constraints: List[str] = []
    skipped_constraints: List[str] = []

    for table_name, col_name in SPEC_COLUMNS_TO_DROP_DEFAULT:
        col_default = existing_defaults.get((table_name, col_name))
        if col_default is not None:
            q_table = _quote_ident(table_name)
            statements.append(f"ALTER TABLE {q_table} ALTER COLUMN {col_name} DROP DEFAULT;")
            dropped_defaults.append((table_name, col_name))

    scraped_avail_default = existing_defaults.get(("scraped_price", "is_available"))
    if scraped_avail_default is None or "true" in str(scraped_avail_default).lower():
        statements.append("ALTER TABLE scraped_price ALTER COLUMN is_available SET DEFAULT FALSE;")

    for child_tbl, fk_col, parent_tbl, parent_col, fk_name, _pk_col in CANONICAL_FK_SPECS:
        table_fks = existing_fks.get(child_tbl, [])
        already_enforced = any(
            fk.get("referred_table") == parent_tbl
            and fk_col in (fk.get("constrained_columns") or [])
            and parent_col in (fk.get("referred_columns") or [])
            for fk in table_fks
        )
        if already_enforced:
            continue

        if orphans.get(child_tbl):
            skipped_constraints.append(fk_name)
            continue

        statements.append(
            f"ALTER TABLE {child_tbl} ADD CONSTRAINT {fk_name} "
            f"FOREIGN KEY ({fk_col}) REFERENCES {parent_tbl}({parent_col});"
        )
        added_constraints.append(fk_name)

    return {
        "dialect": "postgresql",
        "statements": statements,
        "dropped_defaults": dropped_defaults,
        "added_constraints": added_constraints,
        "skipped_constraints": skipped_constraints,
        "orphans": orphans,
    }


def _ensure_postgresql_additive_columns(conn) -> None:
    """Adds legacy missing columns on PostgreSQL without fabricated spec defaults."""
    additive_statements = [
        "ALTER TABLE scraped_price ADD COLUMN IF NOT EXISTS is_available BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE scraped_price ADD COLUMN IF NOT EXISTS sample_count INT DEFAULT 1;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS chipset_search_term VARCHAR(50);",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS vram_gb INT;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS length_mm INT;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS fan_count INT;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS is_legacy BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS slot_thickness NUMERIC(3,1);",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS power_connector VARCHAR(20);",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS min_pcie_cables INT;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS pcie_lanes INT;",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS model_id VARCHAR(50);",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS brand VARCHAR(50);",
        "ALTER TABLE gpu ADD COLUMN IF NOT EXISTS is_reference_only BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE cpu_model ADD COLUMN IF NOT EXISTS score_status VARCHAR(40);",
        "ALTER TABLE cpu_model ADD COLUMN IF NOT EXISTS score_confidence VARCHAR(16);",
        "ALTER TABLE cpu_model ADD COLUMN IF NOT EXISTS active_benchmark_source_record_id VARCHAR(100);",
        "ALTER TABLE gpu_model ADD COLUMN IF NOT EXISTS score_status VARCHAR(40);",
        "ALTER TABLE gpu_model ADD COLUMN IF NOT EXISTS score_confidence VARCHAR(16);",
        "ALTER TABLE gpu_model ADD COLUMN IF NOT EXISTS active_benchmark_source_record_id VARCHAR(100);",
        "ALTER TABLE cpu ADD COLUMN IF NOT EXISTS pcie_gen INT;",
        "ALTER TABLE cpu ADD COLUMN IF NOT EXISTS model_id VARCHAR(50);",
        "ALTER TABLE cpu ADD COLUMN IF NOT EXISTS brand VARCHAR(50);",
        "ALTER TABLE cpu ADD COLUMN IF NOT EXISTS is_reference_only BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE psu ADD COLUMN IF NOT EXISTS form_factor VARCHAR(20);",
        "ALTER TABLE psu ADD COLUMN IF NOT EXISTS length_mm INT;",
        "ALTER TABLE psu ADD COLUMN IF NOT EXISTS has_12vhpwr BOOLEAN;",
        "ALTER TABLE psu ADD COLUMN IF NOT EXISTS atx_version VARCHAR(20);",
        "ALTER TABLE psu ADD COLUMN IF NOT EXISTS pcie_8pin_count INT;",
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS supported_psu_form_factors VARCHAR(50);',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS max_psu_len_mm INT;',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS max_gpu_len_mm INT;',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS max_cooler_height_mm INT;',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS max_radiator_mm INT;',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS has_front_usb_c BOOLEAN;',
        'ALTER TABLE "case" ADD COLUMN IF NOT EXISTS max_gpu_slots NUMERIC(3,1);',
        "ALTER TABLE cooler ADD COLUMN IF NOT EXISTS height_mm INT;",
        "ALTER TABLE cooler ADD COLUMN IF NOT EXISTS type VARCHAR(20);",
        "ALTER TABLE cooler ADD COLUMN IF NOT EXISTS rad_size_mm INT;",
        "ALTER TABLE cooler ADD COLUMN IF NOT EXISTS max_ram_clearance_mm INT;",
        "ALTER TABLE ram ADD COLUMN IF NOT EXISTS height_mm INT;",
        "ALTER TABLE ram ADD COLUMN IF NOT EXISTS channels INT;",
        "ALTER TABLE motherboard ADD COLUMN IF NOT EXISTS has_usb_c_header BOOLEAN;",
        "ALTER TABLE motherboard ADD COLUMN IF NOT EXISTS max_recommended_cpu_tdp INT;",
        "ALTER TABLE motherboard ADD COLUMN IF NOT EXISTS vrm_heatsink BOOLEAN;",
        "ALTER TABLE motherboard ADD COLUMN IF NOT EXISTS pcie_gen INT;",
        "ALTER TABLE motherboard ADD COLUMN IF NOT EXISTS m2_slots_count INT;",
        """
        CREATE TABLE IF NOT EXISTS visitor_stat (
            id SERIAL PRIMARY KEY,
            page_visited VARCHAR(50) NOT NULL,
            ip_hash VARCHAR(64),
            visited_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS feedback_report (
            id SERIAL PRIMARY KEY,
            category VARCHAR(50) NOT NULL,
            user_contact VARCHAR(100),
            description TEXT NOT NULL,
            build_snapshot TEXT,
            image_base64 TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
    ]
    for stmt in additive_statements:
        conn.execute(text(stmt))


def migrate_postgresql_schema(conn, raise_on_orphans: bool = False) -> Dict[str, Any]:
    """
    Inspects and migrates an existing PostgreSQL schema cleanly without data loss.
    In strict mode (raise_on_orphans=True), canonical orphan detection runs BEFORE
    executing or committing any DDL so failures leave the schema completely unchanged.
    """
    orphans = detect_canonical_orphans(conn)
    if any(orphans.values()) and raise_on_orphans:
        if conn.in_transaction():
            conn.rollback()
        raise OrphanReferenceError(orphans)

    _ensure_postgresql_additive_columns(conn)

    rows = conn.execute(
        text(
            "SELECT table_name, column_name, column_default "
            "FROM information_schema.columns "
            "WHERE table_schema = current_schema()"
        )
    ).fetchall()
    existing_defaults: Dict[Tuple[str, str], Optional[str]] = {(r[0], r[1]): r[2] for r in rows}

    inspector = inspect(conn)
    existing_fks: Dict[str, List[Dict[str, Any]]] = {}
    for child_tbl, *_ in CANONICAL_FK_SPECS:
        if inspector.has_table(child_tbl):
            existing_fks[child_tbl] = inspector.get_foreign_keys(child_tbl)

    orphans = detect_canonical_orphans(conn)
    plan = plan_postgresql_migrations(existing_defaults, existing_fks, orphans)

    for stmt in plan["statements"]:
        conn.execute(text(stmt))
    conn.commit()

    has_orphans = any(orphans.values())
    if has_orphans:
        msg = f"Skipped FK constraint addition due to canonical orphan rows: {_format_orphan_summary(orphans)}"
        logger.warning("[Migration] %s", msg)

    return plan


def _sqlite_existing_tables(conn) -> set:
    rows = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    return {r[0] for r in rows}


def _sqlite_get_fk_pragma(conn) -> bool:
    """Reads PRAGMA foreign_keys via DBAPI cursor without starting a SQLAlchemy transaction."""
    dbapi_conn = conn.connection.dbapi_connection
    cur = dbapi_conn.cursor()
    try:
        cur.execute("PRAGMA foreign_keys;")
        row = cur.fetchone()
        return bool(row and row[0])
    finally:
        cur.close()


def _sqlite_set_fk_pragma(conn, enabled: bool) -> None:
    """
    Sets SQLite PRAGMA foreign_keys via DBAPI cursor outside any active transaction,
    respecting SQLite's restriction without leaving an autobegin transaction open.
    """
    if conn.in_transaction():
        conn.rollback()
    dbapi_conn = conn.connection.dbapi_connection
    cur = dbapi_conn.cursor()
    try:
        target_state = "ON" if enabled else "OFF"
        cur.execute(f"PRAGMA foreign_keys = {target_state};")
    finally:
        cur.close()


def _sqlite_column_defaults(conn, table_name: str) -> Dict[str, Optional[str]]:
    escaped = table_name.replace("'", "''")
    rows = conn.execute(text(f"PRAGMA table_info('{escaped}')")).fetchall()
    return {r[1]: r[4] for r in rows}


def _sqlite_foreign_keys(conn, table_name: str) -> List[Dict[str, Any]]:
    escaped = table_name.replace("'", "''")
    rows = conn.execute(text(f"PRAGMA foreign_key_list('{escaped}')")).fetchall()
    return [{"table": r[2], "from": r[3], "to": r[4]} for r in rows]


def _ensure_sqlite_additive_columns(conn) -> None:
    """Adds missing columns on legacy SQLite databases without fabricated spec defaults."""
    existing_tables = _sqlite_existing_tables(conn)
    additive_map = [
        ("cpu_model", [("score_status", "VARCHAR(40)"), ("score_confidence", "VARCHAR(16)"), ("active_benchmark_source_record_id", "VARCHAR(100)")]),
        ("gpu_model", [("score_status", "VARCHAR(40)"), ("score_confidence", "VARCHAR(16)"), ("active_benchmark_source_record_id", "VARCHAR(100)")]),
        ("gpu", [("model_id", "VARCHAR(50)"), ("brand", "VARCHAR(50)"), ("is_reference_only", "BOOLEAN NOT NULL DEFAULT 0"), ("chipset_search_term", "VARCHAR(50)"), ("vram_gb", "INTEGER"), ("length_mm", "INTEGER"), ("fan_count", "INTEGER"), ("slot_thickness", "NUMERIC(3,1)"), ("power_connector", "VARCHAR(20)"), ("min_pcie_cables", "INTEGER"), ("pcie_lanes", "INTEGER"), ("is_legacy", "BOOLEAN DEFAULT 0")]),
        ("cpu", [("model_id", "VARCHAR(50)"), ("brand", "VARCHAR(50)"), ("is_reference_only", "BOOLEAN NOT NULL DEFAULT 0"), ("pcie_gen", "INTEGER")]),
        ("cooler", [("height_mm", "INTEGER"), ("type", "VARCHAR(20)"), ("rad_size_mm", "INTEGER"), ("max_ram_clearance_mm", "INTEGER")]),
        ("case", [("supported_psu_form_factors", "VARCHAR(50)"), ("max_psu_len_mm", "INTEGER"), ("max_gpu_slots", "NUMERIC(3,1)"), ("max_gpu_len_mm", "INTEGER"), ("max_cooler_height_mm", "INTEGER"), ("max_radiator_mm", "INTEGER"), ("has_front_usb_c", "BOOLEAN")]),
        ("motherboard", [("has_usb_c_header", "BOOLEAN"), ("max_recommended_cpu_tdp", "INTEGER"), ("vrm_heatsink", "BOOLEAN"), ("pcie_gen", "INTEGER"), ("m2_slots_count", "INTEGER")]),
        ("ram", [("height_mm", "INTEGER"), ("channels", "INTEGER")]),
        ("psu", [("form_factor", "VARCHAR(20)"), ("length_mm", "INTEGER"), ("has_12vhpwr", "BOOLEAN"), ("atx_version", "VARCHAR(20)"), ("pcie_8pin_count", "INTEGER")]),
        ("scraped_price", [("is_available", "BOOLEAN DEFAULT 0"), ("sample_count", "INTEGER DEFAULT 1")]),
    ]
    for table_name, col_defs in additive_map:
        if table_name not in existing_tables:
            continue
        existing_cols = set(_sqlite_column_defaults(conn, table_name).keys())
        q_table = _quote_ident(table_name)
        for col_name, col_type in col_defs:
            if col_name not in existing_cols:
                conn.execute(text(f"ALTER TABLE {q_table} ADD COLUMN {col_name} {col_type};"))


def _build_sqlite_temp_table(
    orig_table: Table,
    include_fks: bool,
    existing_col_defaults: Optional[Dict[str, Optional[str]]] = None,
) -> Table:
    """
    Clones an ORM Table into temporary MetaData for safe SQLite rebuild:
    - Always strips server defaults from SPEC_COLUMNS_TO_DROP_DEFAULT (optional hardware specs).
    - Forces ScrapedPrice.is_available server default to FALSE (0).
    - Preserves explicit ORM server defaults and existing SQLite operational defaults on
      columns with Python operational defaults (is_reference_only, is_legacy, sample_count, data_status).
    """
    tmp_meta = MetaData()
    if include_fks:
        # Register lightweight stubs for referenced parent tables so CreateTable resolves FK targets
        referenced_targets = {fk.column.table.name: fk.column.name for fk in orig_table.foreign_keys}
        for parent_name, parent_col in referenced_targets.items():
            parent_orm = models.Base.metadata.tables.get(parent_name)
            col_type = parent_orm.columns[parent_col].type if parent_orm is not None else orig_table.columns["model_id"].type
            Table(parent_name, tmp_meta, Column(parent_col, col_type, primary_key=True))

    spec_set = set(SPEC_COLUMNS_TO_DROP_DEFAULT)
    cols = []
    for col in orig_table.columns:
        if (orig_table.name, col.name) in spec_set:
            col_server_default = None
        elif (orig_table.name, col.name) == ("scraped_price", "is_available"):
            col_server_default = false()
        elif col.server_default is not None:
            col_server_default = col.server_default
        elif (
            col.default is not None
            and existing_col_defaults is not None
            and existing_col_defaults.get(col.name) is not None
        ):
            col_server_default = text(str(existing_col_defaults[col.name]))
        else:
            col_server_default = None

        cols.append(
            Column(
                col.name,
                col.type,
                primary_key=col.primary_key,
                nullable=col.nullable,
                autoincrement=col.autoincrement if col.primary_key else "auto",
                server_default=col_server_default,
            )
        )

    temp_name = f"__migrate_{orig_table.name}"
    temp_table = Table(temp_name, tmp_meta, *cols)

    if include_fks and orig_table.foreign_keys:
        for fk in orig_table.foreign_keys:
            temp_table.append_constraint(
                ForeignKeyConstraint([fk.parent.name], [f"{fk.column.table.name}.{fk.column.name}"])
            )

    return temp_table


def _rebuild_sqlite_table(conn, table_name: str, include_fks: bool) -> None:
    """
    Performs a non-destructive SQLite table rebuild preserving all existing rows.
    Limitation: rebuild reconstructs ORM-declared columns, PKs, FKs, indexes, and
    existing operational defaults; arbitrary external custom indexes, triggers, or
    non-ORM constraints are outside safe rebuild scope.
    """
    orig_table = models.Base.metadata.tables[table_name]
    existing_col_defaults = _sqlite_column_defaults(conn, table_name)
    target_cols = [c.name for c in orig_table.columns if c.name in set(existing_col_defaults.keys())]

    temp_table = _build_sqlite_temp_table(
        orig_table,
        include_fks=include_fks,
        existing_col_defaults=existing_col_defaults,
    )
    temp_name = temp_table.name
    create_sql = str(CreateTable(temp_table).compile(dialect=conn.dialect))

    cols_csv = ", ".join(f'"{c}"' for c in target_cols)
    q_orig = f'"{table_name}"'
    q_temp = f'"{temp_name}"'

    conn.execute(text(f"DROP TABLE IF EXISTS {q_temp};"))
    conn.execute(text(create_sql))
    if target_cols:
        conn.execute(text(f"INSERT INTO {q_temp} ({cols_csv}) SELECT {cols_csv} FROM {q_orig};"))
    conn.execute(text(f"DROP TABLE {q_orig};"))
    conn.execute(text(f"ALTER TABLE {q_temp} RENAME TO {q_orig};"))

    for idx in orig_table.indexes:
        idx_cols = ", ".join(f'"{c.name}"' for c in idx.columns)
        unique_kw = "UNIQUE " if idx.unique else ""
        conn.execute(text(f'CREATE {unique_kw}INDEX IF NOT EXISTS "{idx.name}" ON {q_orig} ({idx_cols});'))


def migrate_sqlite_schema(conn, raise_on_orphans: bool = False) -> Dict[str, Any]:
    """
    Inspects and safely migrates an existing SQLite schema:
    - Detects canonical orphan rows BEFORE modifying tables; raises without DDL when strict.
    - Removes fabricated defaults from optional spec columns via non-destructive rebuild.
    - Preserves existing operational SQL defaults and sets ScrapedPrice.is_available default to 0.
    - Executes database-wide PRAGMA foreign_key_check inside the rebuild transaction BEFORE commit.
    - Restores original PRAGMA foreign_keys setting without leaving an open transaction.
    """
    if conn.in_transaction():
        conn.commit()

    pre_orphans = detect_canonical_orphans(conn)
    if conn.in_transaction():
        conn.commit()
    if any(pre_orphans.values()) and raise_on_orphans:
        raise OrphanReferenceError(pre_orphans)

    _ensure_sqlite_additive_columns(conn)
    if conn.in_transaction():
        conn.commit()

    orphans = detect_canonical_orphans(conn)
    if conn.in_transaction():
        conn.commit()
    if any(orphans.values()) and raise_on_orphans:
        raise OrphanReferenceError(orphans)

    existing_tables = _sqlite_existing_tables(conn)
    spec_cols_by_table: Dict[str, List[str]] = {}
    for tbl, col in SPEC_COLUMNS_TO_DROP_DEFAULT:
        spec_cols_by_table.setdefault(tbl, []).append(col)

    dropped_defaults: List[Tuple[str, str]] = []
    rebuilt_tables: List[str] = []
    added_constraints: List[str] = []
    skipped_constraints: List[str] = []

    fk_by_child = {child_tbl: (parent_tbl, fk_col, parent_col, fk_name) for child_tbl, fk_col, parent_tbl, parent_col, fk_name, _ in CANONICAL_FK_SPECS}

    tables_to_rebuild: List[Tuple[str, bool, List[str]]] = []
    for table_name, orig_table in models.Base.metadata.tables.items():
        if table_name not in existing_tables:
            continue

        col_defaults = _sqlite_column_defaults(conn, table_name)
        stale_spec_cols = [
            col for col in spec_cols_by_table.get(table_name, [])
            if col in col_defaults and col_defaults[col] is not None
        ]

        stale_scraped_avail = False
        if table_name == "scraped_price" and "is_available" in col_defaults:
            avail_dflt = col_defaults["is_available"]
            if avail_dflt is not None and str(avail_dflt).strip().lower() in {"1", "true", "'1'", "'true'"}:
                stale_scraped_avail = True

        needs_fk = False
        include_fks = False
        if table_name in fk_by_child:
            parent_tbl, fk_col, parent_col, fk_name = fk_by_child[table_name]
            current_fks = _sqlite_foreign_keys(conn, table_name)
            has_fk = any(
                fk["table"] == parent_tbl and fk["from"] == fk_col and fk["to"] == parent_col
                for fk in current_fks
            )
            if not has_fk:
                if orphans.get(table_name):
                    skipped_constraints.append(fk_name)
                else:
                    needs_fk = True
                    include_fks = True
            else:
                include_fks = True
        else:
            include_fks = True

        if stale_spec_cols or stale_scraped_avail or needs_fk:
            tables_to_rebuild.append((table_name, include_fks, stale_spec_cols))
            for col in stale_spec_cols:
                dropped_defaults.append((table_name, col))
            if needs_fk:
                added_constraints.append(fk_by_child[table_name][3])

    if conn.in_transaction():
        conn.commit()

    if tables_to_rebuild:
        was_fk_enabled = _sqlite_get_fk_pragma(conn)
        _sqlite_set_fk_pragma(conn, False)
        try:
            with conn.begin():
                # Opening a SAVEPOINT before DDL ensures pysqlite executes all CREATE/DROP/ALTER
                # statements inside the same rollbackable transaction, even on empty tables.
                conn.execute(text("SAVEPOINT __ecobuild_sqlite_migration;"))
                for table_name, include_fks, _ in tables_to_rebuild:
                    _rebuild_sqlite_table(conn, table_name, include_fks=include_fks)
                    rebuilt_tables.append(table_name)

                # Database-wide FK check BEFORE commit (rolls back entire migration on any violation)
                fk_violations = conn.execute(text("PRAGMA foreign_key_check;")).fetchall()
                if fk_violations:
                    raise RuntimeError(
                        f"SQLite foreign_key_check failed before commit (migration rolled back): {fk_violations}"
                    )
                conn.execute(text("RELEASE SAVEPOINT __ecobuild_sqlite_migration;"))
        finally:
            if conn.in_transaction():
                conn.rollback()
            _sqlite_set_fk_pragma(conn, was_fk_enabled)

    if any(orphans.values()):
        logger.warning("[Migration] Canonical orphan rows detected (preserved untouched): %s", _format_orphan_summary(orphans))

    return {
        "dialect": "sqlite",
        "rebuilt_tables": rebuilt_tables,
        "dropped_defaults": dropped_defaults,
        "added_constraints": added_constraints,
        "skipped_constraints": skipped_constraints,
        "orphans": orphans,
    }


def run_schema_migrations(target_engine, raise_on_orphans: bool = False) -> Dict[str, Any]:
    """Dispatches non-destructive schema migrations for PostgreSQL or SQLite."""
    dialect = target_engine.dialect.name
    with target_engine.connect() as conn:
        if dialect == "postgresql":
            return migrate_postgresql_schema(conn, raise_on_orphans=raise_on_orphans)
        if dialect == "sqlite":
            return migrate_sqlite_schema(conn, raise_on_orphans=raise_on_orphans)
        return {"dialect": dialect, "skipped": True, "orphans": {}}
