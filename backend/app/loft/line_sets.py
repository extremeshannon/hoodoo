"""Loft line set builder: canopy catalog, line cut sheets, general constants (ported from SkyForge)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.database import SessionLocal


def _manufacturer_ids_for_name(session, manufacturer_id: int) -> list[int]:
    """Main and reserve share one brand name but separate manufacturer rows."""
    row = session.execute(
        text("SELECT name FROM loft.canopy_manufacturers WHERE id = :id"),
        {"id": manufacturer_id},
    )
    r = row.fetchone()
    if not r:
        return [manufacturer_id]
    rows = session.execute(
        text("""
            SELECT id FROM loft.canopy_manufacturers
            WHERE LOWER(TRIM(name)) = LOWER(TRIM(:name)) AND is_active
        """),
        {"name": r[0]},
    )
    ids = [int(x[0]) for x in rows.fetchall()]
    return ids or [manufacturer_id]


def _dec(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def list_canopy_models_with_mfr(*, canopy_kind: str | None = "reserve", canopy_kinds: list[str] | None = None) -> list[dict]:
    kinds = canopy_kinds or ([canopy_kind] if canopy_kind else ["reserve", "main"])
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT DISTINCT ON (LOWER(TRIM(mf.name)), LOWER(TRIM(mo.family_name)))
                    mo.id, mo.family_name, mf.name AS manufacturer_name
                FROM loft.canopy_models mo
                JOIN loft.canopy_manufacturers mf ON mf.id = mo.manufacturer_id
                WHERE mo.canopy_kind = ANY(:kinds) AND mo.is_active AND mf.is_active
                ORDER BY LOWER(TRIM(mf.name)), LOWER(TRIM(mo.family_name)),
                    CASE mo.canopy_kind WHEN 'main' THEN 0 WHEN 'reserve' THEN 1 ELSE 2 END,
                    mo.id
            """),
            {"kinds": kinds},
        )
        return [
            {"id": r[0], "family_name": r[1], "manufacturer_name": r[2]}
            for r in rows.fetchall()
        ]


def list_canopy_manufacturers(
    *,
    canopy_kind: str | None = "reserve",
    canopy_kinds: list[str] | None = None,
    dropzone_id: int = 1,
) -> list[dict]:
    kinds = canopy_kinds or ([canopy_kind] if canopy_kind else ["reserve", "main"])
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT DISTINCT ON (LOWER(TRIM(mf.name)))
                    mf.id, mf.name
                FROM loft.canopy_manufacturers mf
                JOIN loft.canopy_models mo ON mo.manufacturer_id = mf.id
                WHERE mf.is_active AND mo.is_active AND mo.canopy_kind = ANY(:kinds)
                ORDER BY LOWER(TRIM(mf.name)),
                    CASE mf.canopy_kind WHEN 'main' THEN 0 WHEN 'reserve' THEN 1 ELSE 2 END,
                    mf.id
            """),
            {"kinds": kinds},
        )
        return [{"id": r[0], "name": r[1]} for r in rows.fetchall()]


def list_canopy_models(
    *,
    manufacturer_id: int,
    canopy_kind: str | None = "reserve",
    canopy_kinds: list[str] | None = None,
) -> list[dict]:
    kinds = canopy_kinds or ([canopy_kind] if canopy_kind else ["reserve", "main"])
    with SessionLocal() as session:
        mfr_ids = _manufacturer_ids_for_name(session, manufacturer_id)
        rows = session.execute(
            text("""
                SELECT DISTINCT ON (LOWER(TRIM(mo.family_name)))
                    mo.id, mo.family_name, mo.canopy_kind
                FROM loft.canopy_models mo
                WHERE mo.manufacturer_id = ANY(:mids)
                  AND mo.canopy_kind = ANY(:kinds)
                  AND mo.is_active
                ORDER BY LOWER(TRIM(mo.family_name)),
                    CASE mo.canopy_kind WHEN 'main' THEN 0 WHEN 'reserve' THEN 1 ELSE 2 END,
                    mo.id
            """),
            {"mids": mfr_ids, "kinds": kinds},
        )
        return [{"id": r[0], "family_name": r[1], "canopy_kind": r[2]} for r in rows.fetchall()]


def list_canopy_sizes(*, model_id: int) -> list[int]:
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT size_sqft FROM loft.canopy_sizes
                WHERE model_id = :mid AND is_active
                ORDER BY size_sqft ASC
            """),
            {"mid": model_id},
        )
        return [int(r[0]) for r in rows.fetchall() if r[0]]


def list_builder_size_options(
    *, model_id: int, line_type_id: int
) -> list[dict[str, Any]]:
    """Sizes for line set builder — trim chart labels when imported from PDF."""
    data_id = get_line_set_data_id(model_id=model_id, line_type_id=line_type_id)
    if not data_id:
        return [{"value": sz, "label": f"{sz} sq ft"} for sz in list_canopy_sizes(model_id=model_id)]

    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT DISTINCT COALESCE(NULLIF(size_label, ''), size_sqft::text) AS label,
                       size_sqft
                FROM loft.line_set_trim_rows
                WHERE data_id = :id
                ORDER BY size_sqft ASC, label ASC
            """),
            {"id": data_id},
        )
        options: list[dict[str, Any]] = []
        seen: set[str] = set()
        for r in rows.fetchall():
            label = str(r[0])
            sqft = int(r[1]) if r[1] is not None else 0
            if label in seen:
                continue
            seen.add(label)
            display = label if label.upper().startswith("NS-") else f"{label} sq ft"
            options.append({"value": sqft, "label": display, "size_label": label})
        if options:
            return options

    return [{"value": sz, "label": f"{sz} sq ft", "size_label": str(sz)} for sz in list_canopy_sizes(model_id=model_id)]


def list_line_types(*, dropzone_id: int = 1, active_only: bool = True) -> list[dict]:
    with SessionLocal() as session:
        q = """
            SELECT id, code, label, sort_order, is_active
            FROM loft.line_types
            WHERE dropzone_id = :dz
        """
        if active_only:
            q += " AND is_active"
        q += " ORDER BY sort_order ASC, code ASC"
        rows = session.execute(text(q), {"dz": dropzone_id})
        return [
            {"id": r[0], "code": r[1], "label": r[2], "sort_order": r[3], "is_active": r[4]}
            for r in rows.fetchall()
        ]


def list_allowed_line_types_for_model(*, model_id: int) -> list[dict]:
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT lt.id, lt.code, lt.label, cml.is_default
                FROM loft.canopy_model_line_types cml
                JOIN loft.line_types lt ON lt.id = cml.line_type_id
                WHERE cml.canopy_model_id = :mid AND lt.is_active
                ORDER BY lt.sort_order ASC, lt.code ASC
            """),
            {"mid": model_id},
        )
        return [
            {"id": r[0], "code": r[1], "label": r[2], "is_default": r[3]}
            for r in rows.fetchall()
        ]


def get_model_detail(*, model_id: int) -> dict | None:
    with SessionLocal() as session:
        row = session.execute(
            text("""
                SELECT mo.id, mo.family_name, mo.canopy_kind, mf.id, mf.name
                FROM loft.canopy_models mo
                JOIN loft.canopy_manufacturers mf ON mf.id = mo.manufacturer_id
                WHERE mo.id = :mid
            """),
            {"mid": model_id},
        )
        r = row.fetchone()
        if not r:
            return None
        return {
            "id": r[0],
            "family_name": r[1],
            "canopy_kind": r[2],
            "manufacturer_id": r[3],
            "manufacturer_name": r[4],
        }


def get_line_set_data_id(
    *, model_id: int, line_type_id: int, size_sqft: int | None = None
) -> int | None:
    with SessionLocal() as session:
        if size_sqft is not None:
            row = session.execute(
                text("""
                    SELECT id FROM loft.line_set_data
                    WHERE canopy_model_id = :mid AND line_type_id = :lid AND size_sqft = :sz
                """),
                {"mid": model_id, "lid": line_type_id, "sz": size_sqft},
            )
            r = row.fetchone()
            if r:
                return int(r[0])
        row = session.execute(
            text("""
                SELECT id FROM loft.line_set_data
                WHERE canopy_model_id = :mid AND line_type_id = :lid
                ORDER BY size_sqft NULLS LAST
                LIMIT 1
            """),
            {"mid": model_id, "lid": line_type_id},
        )
        r = row.fetchone()
        return int(r[0]) if r else None


def get_line_set_sheet(
    *,
    model_id: int,
    line_type_id: int,
    size_sqft: int,
    dropzone_id: int = 1,
) -> dict | None:
    model = get_model_detail(model_id=model_id)
    if not model:
        return None

    with SessionLocal() as session:
        lt_row = session.execute(
            text("SELECT code, label FROM loft.line_types WHERE id = :id"),
            {"id": line_type_id},
        )
        lt = lt_row.fetchone()
        if not lt:
            return None

        data_id = get_line_set_data_id(
            model_id=model_id, line_type_id=line_type_id, size_sqft=size_sqft
        )
        if not data_id:
            data_id = get_line_set_data_id(
                model_id=model_id, line_type_id=line_type_id, size_sqft=None
            )
        if not data_id:
            return {
                "model": model,
                "line_type": {"id": line_type_id, "code": lt[0], "label": lt[1]},
                "size_sqft": size_sqft,
                "has_data": False,
            }

        meta = session.execute(
            text("""
                SELECT trim_chart_date, source_file, size_sqft,
                       doc_version, measurement_unit, chart_title
                FROM loft.line_set_data WHERE id = :id
            """),
            {"id": data_id},
        )
        meta_r = meta.fetchone()

        const_rows = session.execute(
            text("""
                SELECT line_type_code, line_val, non_cascade_line, lst, bk_tog,
                       ust_a, ust_b, abr, cascade_tap_diff, cascade_trap, notes
                FROM loft.line_set_constants WHERE data_id = :id
                ORDER BY line_type_code
            """),
            {"id": data_id},
        )
        constants = [
            {
                "line_type_code": r[0],
                "line": _dec(r[1]),
                "non_cascade_line": _dec(r[2]),
                "lst": _dec(r[3]),
                "bk_tog": _dec(r[4]),
                "ust_a": _dec(r[5]),
                "ust_b": _dec(r[6]),
                "abr": _dec(r[7]),
                "cascade_tap_diff": _dec(r[8]),
                "cascade_trap": _dec(r[9]),
                "notes": r[10],
            }
            for r in const_rows.fetchall()
        ]
        if not constants:
            constants = get_general_constants_for_sheet(
                line_type_id=line_type_id,
                line_type_code=lt[0],
                dropzone_id=dropzone_id,
            )
        elif not any(c["line_type_code"] == lt[0] for c in constants):
            global_row = get_general_constants_for_sheet(
                line_type_id=line_type_id,
                line_type_code=lt[0],
                dropzone_id=dropzone_id,
            )
            if global_row:
                constants.extend(global_row)

        trim_rows = session.execute(
            text("""
                SELECT line_id, size_sqft, trim_value,
                       COALESCE(NULLIF(size_label, ''), size_sqft::text) AS size_label
                FROM loft.line_set_trim_rows
                WHERE data_id = :id
                ORDER BY line_id, size_sqft
            """),
            {"id": data_id},
        )
        trim_by_line: dict[str, dict[str, float]] = {}
        trim_cols: list[dict[str, Any]] = []
        col_order: list[str] = []
        for r in trim_rows.fetchall():
            lid, sz, val, slabel = r[0], int(r[1]) if r[1] is not None else 0, _dec(r[2]), str(r[3])
            col_key = slabel
            if col_key not in col_order:
                col_order.append(col_key)
                trim_cols.append({"key": col_key, "label": col_key, "sqft": sz})
            trim_by_line.setdefault(lid, {})[col_key] = val or 0.0

        trim_table: list[dict] = []
        for line_id in sorted(trim_by_line.keys(), key=_trim_sort_key):
            row: dict[str, Any] = {"line_id": line_id}
            for col in col_order:
                row[f"size_{col}"] = trim_by_line[line_id].get(col)
            trim_table.append(row)

        highlight_key = None
        for col in trim_cols:
            if col["sqft"] == size_sqft or col["key"] == str(size_sqft):
                highlight_key = col["key"]
                break
        if not highlight_key and trim_cols:
            highlight_key = trim_cols[0]["key"]

        cut_rows = session.execute(
            text("""
                SELECT section, line_name, seg_1, seg_2, seg_3, seg_4, seg_5, seg_6, qty
                FROM loft.line_set_cut_rows
                WHERE data_id = :id
                ORDER BY sort_order, id
            """),
            {"id": data_id},
        )
        cuts: dict[str, list[dict]] = {}
        for r in cut_rows.fetchall():
            sec = r[0] or "Other"
            cuts.setdefault(sec, []).append(
                {
                    "line_name": r[1],
                    "seg_1": _dec(r[2]),
                    "seg_2": _dec(r[3]),
                    "seg_3": _dec(r[4]),
                    "seg_4": _dec(r[5]),
                    "seg_5": _dec(r[6]),
                    "seg_6": _dec(r[7]),
                    "qty": r[8],
                }
            )

        trim_date = meta_r[0] if meta_r else None
        if isinstance(trim_date, date):
            trim_date_str = trim_date.isoformat()
        else:
            trim_date_str = str(trim_date) if trim_date else None

        unit = (meta_r[4] or "cm").lower() if meta_r else "cm"

        return {
            "model": model,
            "line_type": {"id": line_type_id, "code": lt[0], "label": lt[1]},
            "size_sqft": size_sqft,
            "has_data": bool(cuts or trim_table or constants),
            "trim_chart_date": trim_date_str,
            "doc_version": meta_r[3] if meta_r else None,
            "measurement_unit": unit,
            "chart_title": meta_r[5] if meta_r else None,
            "source_file": meta_r[1] if meta_r else None,
            "constants": constants,
            "trim_sizes": trim_cols,
            "trim_table": trim_table,
            "cut_sections": cuts,
            "highlight_size": highlight_key,
        }


def _trim_sort_key(line_id: str) -> tuple:
    """Sort A1, A2, … B1, C1, D1, X1 naturally."""
    prefix = line_id.rstrip("0123456789")
    num = line_id[len(prefix) :] if prefix else line_id
    try:
        n = int(num)
    except ValueError:
        n = 0
    return (prefix, n)


def get_line_type_allowlist_map(*, model_ids: list[int]) -> dict[int, dict]:
    """Return {model_id: {allowed_ids: set, default_id: int|None}}."""
    if not model_ids:
        return {}
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT canopy_model_id, line_type_id, is_default
                FROM loft.canopy_model_line_types
                WHERE canopy_model_id = ANY(:ids)
            """),
            {"ids": model_ids},
        )
        out: dict[int, dict] = {mid: {"allowed_ids": set(), "default_id": None} for mid in model_ids}
        for r in rows.fetchall():
            mid, lt_id, is_def = int(r[0]), int(r[1]), bool(r[2])
            out[mid]["allowed_ids"].add(lt_id)
            if is_def:
                out[mid]["default_id"] = lt_id
        return out


def get_line_type_by_id(*, line_type_id: int) -> dict | None:
    with SessionLocal() as session:
        row = session.execute(
            text("SELECT id, code, label FROM loft.line_types WHERE id = :id"),
            {"id": line_type_id},
        )
        r = row.fetchone()
        if not r:
            return None
        return {"id": r[0], "code": r[1], "label": r[2]}


def list_general_constants(*, dropzone_id: int = 1) -> list[dict]:
    """Global general chart — one row per line type."""
    with SessionLocal() as session:
        rows = session.execute(
            text("""
                SELECT lt.id, lt.code, lt.label, lt.sort_order,
                       g.line_val, g.non_cascade_line, g.lst, g.bk_tog,
                       g.ust_a, g.ust_b, g.abr, g.cascade_tap_diff, g.cascade_trap
                FROM loft.line_types lt
                LEFT JOIN loft.line_set_general_constants g
                    ON g.line_type_id = lt.id AND g.dropzone_id = :dz
                WHERE lt.dropzone_id = :dz AND lt.is_active
                ORDER BY lt.sort_order ASC, lt.code ASC
            """),
            {"dz": dropzone_id},
        )
        return [
            {
                "line_type_id": r[0],
                "line_type_code": r[1],
                "line_type_label": r[2],
                "line": _dec(r[4]),
                "non_cascade_line": _dec(r[5]),
                "lst": _dec(r[6]),
                "bk_tog": _dec(r[7]),
                "ust_a": _dec(r[8]),
                "ust_b": _dec(r[9]),
                "abr": _dec(r[10]),
                "cascade_tap_diff": _dec(r[11]),
                "cascade_trap": _dec(r[12]),
            }
            for r in rows.fetchall()
        ]


def save_general_constants(
    *, dropzone_id: int, rows_by_line_type: dict[int, dict[str, float | None]]
) -> None:
    with SessionLocal() as session:
        for lt_id, fields in rows_by_line_type.items():
            session.execute(
                text("""
                    INSERT INTO loft.line_set_general_constants
                        (dropzone_id, line_type_id, line_val, non_cascade_line, lst, bk_tog,
                         ust_a, ust_b, abr, cascade_tap_diff, cascade_trap, updated_at)
                    VALUES (:dz, :lt, :line_val, :non_cascade, :lst, :bk_tog,
                            :ust_a, :ust_b, :abr, :ctd, :ctrap, now())
                    ON CONFLICT (dropzone_id, line_type_id)
                    DO UPDATE SET
                        line_val = EXCLUDED.line_val,
                        non_cascade_line = EXCLUDED.non_cascade_line,
                        lst = EXCLUDED.lst,
                        bk_tog = EXCLUDED.bk_tog,
                        ust_a = EXCLUDED.ust_a,
                        ust_b = EXCLUDED.ust_b,
                        abr = EXCLUDED.abr,
                        cascade_tap_diff = EXCLUDED.cascade_tap_diff,
                        cascade_trap = EXCLUDED.cascade_trap,
                        updated_at = now()
                """),
                {
                    "dz": dropzone_id,
                    "lt": lt_id,
                    "line_val": fields.get("line_val"),
                    "non_cascade": fields.get("non_cascade_line"),
                    "lst": fields.get("lst"),
                    "bk_tog": fields.get("bk_tog"),
                    "ust_a": fields.get("ust_a"),
                    "ust_b": fields.get("ust_b"),
                    "abr": fields.get("abr"),
                    "ctd": fields.get("cascade_tap_diff"),
                    "ctrap": fields.get("cascade_trap"),
                },
            )
        session.commit()


def _constants_from_general_row(row: dict) -> dict:
    return {
        "line_type_code": row["line_type_code"],
        "line": row.get("line"),
        "non_cascade_line": row.get("non_cascade_line"),
        "lst": row.get("lst"),
        "bk_tog": row.get("bk_tog"),
        "ust_a": row.get("ust_a"),
        "ust_b": row.get("ust_b"),
        "abr": row.get("abr"),
        "cascade_tap_diff": row.get("cascade_tap_diff"),
        "cascade_trap": row.get("cascade_trap"),
        "notes": None,
    }


def get_general_constants_for_sheet(
    *, line_type_id: int, line_type_code: str, dropzone_id: int = 1
) -> list[dict]:
    rows = list_general_constants(dropzone_id=dropzone_id)
    for row in rows:
        if row["line_type_id"] == line_type_id or row["line_type_code"] == line_type_code:
            if any(
                row.get(k) is not None
                for k in (
                    "line",
                    "non_cascade_line",
                    "lst",
                    "bk_tog",
                    "ust_a",
                    "ust_b",
                    "abr",
                    "cascade_tap_diff",
                    "cascade_trap",
                )
            ):
                return [_constants_from_general_row(row)]
    return []


def list_models_with_line_type_summary(
    *, canopy_kinds: list[str] | None = None, dropzone_id: int = 1
) -> list[dict]:
    models = list_canopy_models_with_mfr(canopy_kinds=canopy_kinds or ["reserve", "main"])
    if not models:
        return []
    allowlist = get_line_type_allowlist_map(model_ids=[m["id"] for m in models])
    types = list_line_types(dropzone_id=dropzone_id, active_only=True)
    code_by_id = {t["id"]: t["code"] for t in types}
    label_by_id = {t["id"]: t["label"] for t in types}
    order_by_id = {t["id"]: t["sort_order"] for t in types}
    for mo in models:
        entry = allowlist.get(mo["id"], {"allowed_ids": set(), "default_id": None})
        allowed_ids = entry["allowed_ids"]
        mo["allowed_ids"] = allowed_ids
        mo["default_id"] = entry["default_id"]
        mo["allowed_codes"] = [
            code_by_id[i]
            for i in sorted(allowed_ids, key=lambda x: order_by_id.get(x, 999))
            if i in code_by_id
        ]
        mo["default_code"] = code_by_id.get(entry["default_id"]) if entry["default_id"] else None
        mo["default_label"] = label_by_id.get(entry["default_id"]) if entry["default_id"] else None
    return models


def set_model_line_types(*, model_id: int, line_type_ids: list[int], default_id: int | None) -> None:
    with SessionLocal() as session:
        session.execute(
            text("DELETE FROM loft.canopy_model_line_types WHERE canopy_model_id = :mid"),
            {"mid": model_id},
        )
        for lt_id in line_type_ids:
            session.execute(
                text("""
                    INSERT INTO loft.canopy_model_line_types
                        (canopy_model_id, line_type_id, is_default)
                    VALUES (:mid, :lid, :def)
                """),
                {"mid": model_id, "lid": lt_id, "def": lt_id == default_id},
            )
        session.commit()


def upsert_line_type(
    *,
    dropzone_id: int,
    code: str,
    label: str,
    sort_order: int = 0,
    line_type_id: int | None = None,
) -> int:
    with SessionLocal() as session:
        if line_type_id:
            session.execute(
                text("""
                    UPDATE loft.line_types
                    SET code = :code, label = :label, sort_order = :ord
                    WHERE id = :id
                """),
                {"code": code, "label": label, "ord": sort_order, "id": line_type_id},
            )
            session.commit()
            return line_type_id
        row = session.execute(
            text("""
                INSERT INTO loft.line_types (dropzone_id, code, label, sort_order)
                VALUES (:dz, :code, :label, :ord)
                ON CONFLICT (dropzone_id, code) DO UPDATE SET label = EXCLUDED.label
                RETURNING id
            """),
            {"dz": dropzone_id, "code": code, "label": label, "ord": sort_order},
        )
        new_id = int(row.fetchone()[0])
        session.commit()
        return new_id
