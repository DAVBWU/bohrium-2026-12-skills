#!/usr/bin/env python3
"""Shared helpers for multi-doc comparison skill scripts (Python stdlib only)."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def skill_root() -> Path:
    """Resolve skill root via __file__ (works for /skills/weekly-skill and local dev)."""
    return Path(__file__).resolve().parent.parent


def default_input_dir() -> Path:
    return Path(os.environ.get("MULTIDOC_INPUT_DIR", "/input"))


def default_work_dir() -> Path:
    return Path(os.environ.get("MULTIDOC_WORK_DIR", "/app/work"))


def default_output_dir() -> Path:
    return Path(os.environ.get("MULTIDOC_OUTPUT_DIR", "/app/output"))


def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any, indent: Optional[int] = 2) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        if indent is None:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def write_json_smart(path: Path, obj: Any, compact_threshold_bytes: int = 80_000) -> None:
    """Write pretty JSON below threshold, compact JSON above threshold so large multi-paper payloads never bloat Judge context."""
    ensure_dir(path.parent)
    pretty = json.dumps(obj, ensure_ascii=False, indent=2)
    if len(pretty.encode("utf-8")) > compact_threshold_bytes:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = pretty + "\n"
    path.write_bytes(text.encode("utf-8"))


def _normalize_contract_to_schema(contract: Any) -> Dict[str, Any]:
    """Normalize JSON Schema, flat dict, or list output_contract into unified {properties, required}."""
    props: Dict[str, Any] = {}
    req: List[str] = []
    meta: Dict[str, Any] = {}
    if isinstance(contract, list):
        for k in contract:
            if isinstance(k, str):
                props[k] = {}
                req.append(k)
        return {"properties": props, "required": req}
    if not isinstance(contract, dict):
        return {}
    schema_meta = {"properties", "required", "type", "additionalProperties", "$schema", "title", "description"}
    if isinstance(contract.get("properties"), dict):
        props.update(contract["properties"])
        for rk in contract.get("required") or []:
            if isinstance(rk, str):
                req.append(rk)
                props.setdefault(rk, {})
        for mk, mv in contract.items():
            if mk in schema_meta and mk not in {"properties", "required"}:
                meta[mk] = mv
            elif mk not in schema_meta:
                props[mk] = {"type": mv} if isinstance(mv, str) else (mv if isinstance(mv, dict) else {"default": mv})
                req.append(mk)
    else:
        for rk in contract.get("required") or []:
            if isinstance(rk, str):
                req.append(rk)
                props.setdefault(rk, {})
        for k, v in contract.items():
            if k in schema_meta:
                if k not in {"properties", "required"}:
                    meta[k] = v
                continue
            if isinstance(v, str):
                props[k] = {"type": v}
            elif isinstance(v, dict):
                props[k] = v
            else:
                props[k] = {"default": v}
            req.append(k)
    out = dict(meta)
    out["properties"] = props
    out["required"] = list(dict.fromkeys(req))
    return out


def merge_workorder_dicts(base: Optional[Dict[str, Any]], overlay: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge case.json (base) + comparison-workorder.json (overlay) without losing case_id, output_contract, dims, questions, or docs."""
    out: Dict[str, Any] = dict(base or {})
    ov = overlay if isinstance(overlay, dict) else {}
    for k, v in ov.items():
        if k == "output_contract" and out.get(k) is not None and v is not None:
            nb = _normalize_contract_to_schema(out[k])
            no = _normalize_contract_to_schema(v)
            merged_c = {**nb, **no}
            merged_c["properties"] = {**(nb.get("properties") or {}), **(no.get("properties") or {})}
            merged_c["required"] = list(dict.fromkeys(list(nb.get("required") or []) + list(no.get("required") or [])))
            out[k] = merged_c
        elif k in {"comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"} and isinstance(v, list):
            prev = list(out.get(k) or []) if isinstance(out.get(k), list) else []
            out[k] = list(dict.fromkeys(prev + list(v)))
        elif k in {"comparison_questions", "questions"} and isinstance(v, list):
            if v:
                out[k] = v
        elif k in {"documents", "corpus", "papers", "sources", "articles"} and isinstance(v, list):
            if v:
                out[k] = v
        elif k in {"case_id", "id"}:
            if v and str(v).strip() and str(v) != "UNKNOWN_CASE_ID":
                out[k] = v
        elif v not in (None, "", [], {}):
            out[k] = v
    return out


def load_merged_workorder(
    explicit_path: Optional[Path] = None,
    work_dir: Optional[Path] = None,
    input_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve workorder cleanly: explicit file + sibling case.json/workorder -> work_dir/merged_workorder.json -> input_manifest -> input_dir."""
    wdir = work_dir or default_work_dir()
    idir = input_dir or default_input_dir()
    merged_p = wdir / "merged_workorder.json"

    # If explicit_path exists, still merge sibling case.json when explicit is comparison-workorder.json (and vice versa)
    if explicit_path and explicit_path.is_file():
        try:
            obj = read_json(explicit_path)
            if isinstance(obj, dict):
                sib_case = explicit_path.parent / "case.json"
                sib_wo = explicit_path.parent / "comparison-workorder.json"
                if explicit_path.name.lower() == "comparison-workorder.json" and sib_case.is_file():
                    cobj = read_json(sib_case)
                    if isinstance(cobj, dict):
                        return merge_workorder_dicts(cobj, obj)
                elif explicit_path.name.lower() == "case.json" and sib_wo.is_file():
                    wobj = read_json(sib_wo)
                    if isinstance(wobj, dict):
                        return merge_workorder_dicts(obj, wobj)
                return obj
        except Exception:
            pass

    if merged_p.is_file():
        try:
            obj = read_json(merged_p)
            if isinstance(obj, dict) and obj:
                return obj
        except Exception:
            pass

    cands: List[Dict[str, Any]] = []
    for cand in (idir / "case.json", idir / "comparison-workorder.json", wdir / "case.json", wdir / "comparison-workorder.json"):
        if cand.is_file():
            try:
                o = read_json(cand)
                if isinstance(o, dict):
                    cands.append(o)
            except Exception:
                pass
    if not cands:
        im_p = wdir / "input_manifest.json"
        if im_p.is_file():
            try:
                im = read_json(im_p)
                pw = ((im.get("workorder_summary") or {}).get("primary_workorder")) if isinstance(im, dict) else None
                if pw and Path(pw).is_file():
                    o = read_json(Path(pw))
                    if isinstance(o, dict):
                        cands.append(o)
            except Exception:
                pass
    if not cands:
        return None
    acc: Dict[str, Any] = {}
    for c in cands:
        acc = merge_workorder_dicts(acc, c)
    return acc or None


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def is_probably_workorder(name: str) -> bool:
    n = name.lower()
    return (
        n == "comparison-workorder.json"
        or n.endswith("workorder.json")
        or n == "case.json"
        or n.endswith("-case.json")
    )


def is_probably_metadata_file(name: str) -> bool:
    n = name.lower()
    return (
        n in {"manifest.json", "corpus-manifest.json", "metadata.json", "readme.md", "readme.txt", "schema.json"}
        or n.endswith("-manifest.json")
        or n.endswith("_manifest.json")
    )


def normalize_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    return re.sub(r"\s+", " ", str(v).strip().lower())


_COMPACT_KEY_ALIASES = {
    "v": "value",
    "u": "unit",
    "pid": "paragraph_id",
    "q": "quote_or_locator",
    "quote": "quote_or_locator",
    "key": "comparable_key",
    "def": "definition_or_operationalization",
    "definition": "definition_or_operationalization",
    "conf": "confidence",
}


def _apply_compact_aliases(cell: Dict[str, Any], src: Dict[str, Any]) -> None:
    for k, v in src.items():
        if v is None and k not in {"v", "value"}:
            continue
        target_k = _COMPACT_KEY_ALIASES.get(k, k)
        if target_k not in cell or target_k == "value":
            cell[target_k] = v


def _expand_compact_field_entry(
    field_path: str,
    spec: Any,
    doc_id: Optional[str],
    arm_id: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Expand a compact Paper Card field entry (list shorthand or terse dict) into a canonical comparison_matrix cell."""
    cell: Dict[str, Any] = {"field_path": str(field_path)}
    if doc_id:
        cell["source_document_id"] = doc_id
    if arm_id:
        cell["arm_id"] = arm_id

    if isinstance(spec, list):
        # Shorthand: [value, pid] | [value, pid, quote] | [value, pid, quote, unit_or_conf_or_dict] | [value, pid, quote, unit, conf]
        if len(spec) < 2:
            return None
        val = spec[0]
        pid = spec[1]
        quote = spec[2] if len(spec) >= 3 else None
        cell["value"] = None if (isinstance(val, str) and val.strip().lower() == "unreported") else val
        cell["paragraph_id"] = pid
        if quote is not None:
            cell["quote_or_locator"] = quote
        for extra in spec[3:5]:
            if extra is None:
                continue
            if isinstance(extra, dict):
                _apply_compact_aliases(cell, extra)
            elif isinstance(extra, str):
                low = extra.strip().lower()
                if low in {"reported", "inferred", "unreported"}:
                    cell["confidence"] = low
                else:
                    cell["unit"] = extra
        if "confidence" not in cell:
            cell["confidence"] = "unreported" if cell["value"] is None else "reported"
        return cell

    if isinstance(spec, dict):
        val = spec.get("value") if "value" in spec else spec.get("v")
        if isinstance(val, str) and val.strip().lower() == "unreported":
            val = None
        cell["value"] = val
        pid = spec.get("paragraph_id") or spec.get("pid")
        if pid is not None:
            cell["paragraph_id"] = pid
        unit = spec.get("unit") if "unit" in spec else spec.get("u")
        if unit is not None:
            cell["unit"] = unit
        quote = spec.get("quote_or_locator") or spec.get("quote") or spec.get("q")
        if quote is not None:
            cell["quote_or_locator"] = quote
        ckey = spec.get("comparable_key") if "comparable_key" in spec else spec.get("key")
        if ckey is not None:
            cell["comparable_key"] = ckey
        defn = spec.get("definition_or_operationalization") or spec.get("definition") or spec.get("def")
        if defn is not None:
            cell["definition_or_operationalization"] = defn
        conf = spec.get("confidence") or spec.get("conf")
        cell["confidence"] = conf if conf else ("unreported" if cell["value"] is None else "reported")
        for pass_k in ("arm_id", "record_group", "reason", "notes", "claim_overbroad", "was_inferred", "page", "section", "evidence_modality"):
            if pass_k in spec and spec[pass_k] is not None:
                cell[pass_k] = spec[pass_k]
        return cell
    return None


def load_extractions(path: Path) -> List[Dict[str, Any]]:
    """Load extraction cells from either a single JSON file OR a directory of per-doc JSON shards.

    Supports:
    - list of cell dicts
    - {"comparison_matrix": [...]} / {"extractions": [...]} / {"records": [...]}
    - compact per-doc shard: {"source_document_id": "...", "arm_id": "...", "cells": [...]}
    - ultra-compact Paper Card: {"source_document_id": "...", "fields": {...}, "arms": [{"arm_id": "...", "fields": {...}}]}
    """
    files: List[Path]
    if path.is_dir():
        files = sorted(p for p in path.glob("*.json") if p.is_file())
    else:
        files = [path]

    records: List[Dict[str, Any]] = []
    for f in files:
        raw = read_json(f)
        default_doc: Optional[str] = None
        default_arm: Optional[str] = None
        items: List[Any] = []
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            default_doc = raw.get("source_document_id")
            default_arm = raw.get("arm_id") or raw.get("record_group")
            items = list(
                raw.get("comparison_matrix")
                or raw.get("extractions")
                or raw.get("records")
                or raw.get("cells")
                or []
            )
            # Ultra-compact Paper Card format: {"source_document_id": "...", "fields": {fp: ...}, "arms": [...]}
            if isinstance(raw.get("fields"), dict):
                for fp, spec in raw["fields"].items():
                    exp = _expand_compact_field_entry(fp, spec, default_doc, default_arm)
                    if exp is not None:
                        items.append(exp)
            if isinstance(raw.get("arms"), list):
                for arm_obj in raw["arms"]:
                    if not isinstance(arm_obj, dict):
                        continue
                    a_id = arm_obj.get("arm_id") or arm_obj.get("record_group") or default_arm
                    a_doc = arm_obj.get("source_document_id") or default_doc
                    if isinstance(arm_obj.get("fields"), dict):
                        for fp, spec in arm_obj["fields"].items():
                            exp = _expand_compact_field_entry(fp, spec, a_doc, a_id)
                            if exp is not None:
                                items.append(exp)
                    if isinstance(arm_obj.get("cells"), list):
                        for c_item in arm_obj["cells"]:
                            if isinstance(c_item, dict):
                                c_copy = dict(c_item)
                                if a_doc and not c_copy.get("source_document_id"):
                                    c_copy["source_document_id"] = a_doc
                                if a_id and not (c_copy.get("arm_id") or c_copy.get("record_group")):
                                    c_copy["arm_id"] = a_id
                                items.append(c_copy)
        for item in items:
            if not isinstance(item, dict):
                continue
            cell = dict(item)
            # Normalize short key aliases on legacy cell dicts too (preserving falsy values like v=0)
            for short_k, full_k in _COMPACT_KEY_ALIASES.items():
                if full_k not in cell and short_k in cell:
                    cell[full_k] = cell.pop(short_k)
            if default_doc and not cell.get("source_document_id"):
                cell["source_document_id"] = default_doc
            if default_arm and not (cell.get("arm_id") or cell.get("record_group")):
                cell["arm_id"] = default_arm
            records.append(cell)
    return records


# --- Scientific unit canonicalization & exact deterministic conversion ---

_SUPERSCRIPT_MAP = str.maketrans(
    {
        "⁰": "0",
        "¹": "1",
        "²": "2",
        "³": "3",
        "⁴": "4",
        "⁵": "5",
        "⁶": "6",
        "⁷": "7",
        "⁸": "8",
        "⁹": "9",
        "⁻": "-",
        "−": "-",
        "–": "-",
        "—": "-",
        "µ": "u",
        "μ": "u",
        "℃": "degC",
        "℉": "degF",
        "·": " ",
        "⋅": " ",
        "×": " ",
    }
)


def canonicalize_unit_string(unit: Optional[str]) -> str:
    """Canonicalize typography variants (e.g. 'mg L⁻¹', 'mg·L^-1', 'mW cm⁻²', '℃')."""
    if unit is None:
        return ""
    s = str(unit).strip()
    if not s:
        return ""
    s = s.replace("°C", "degC").replace("°c", "degC").replace("°F", "degF").replace("°f", "degF")
    s = s.translate(_SUPERSCRIPT_MAP)
    s = s.replace("^", "")
    # Collapse spaces around '/'
    s = re.sub(r"\s*/\s*", "/", s)
    # Convert negative-exponent notation: 'mg L-1' -> 'mg/L', 'mW cm-2' -> 'mW/cm2'
    m = re.fullmatch(r"([A-Za-z%]+)\s+([A-Za-z]+)-1", s)
    if m:
        s = f"{m.group(1)}/{m.group(2)}"
    else:
        m2 = re.fullmatch(r"([A-Za-z%]+)\s+([A-Za-z]+)-([23])", s)
        if m2:
            s = f"{m2.group(1)}/{m2.group(2)}{m2.group(3)}"
    s = re.sub(r"\s+", " ", s).strip()
    return s


# Exact linear SI & scientific conversion table: canonical_key -> (family, factor_to_base).
# Unknown pairs => not convertible (gate fails on units).
_UNIT_LINEAR: Dict[str, Tuple[str, float]] = {
    # Mass concentration (base: mg/L)
    "g/ml": ("mass_conc", 1.0e6),
    "kg/m3": ("mass_conc", 1000.0),
    "g/l": ("mass_conc", 1000.0),
    "mg/ml": ("mass_conc", 1000.0),
    "mg/l": ("mass_conc", 1.0),
    "ug/l": ("mass_conc", 1.0e-3),
    "ng/l": ("mass_conc", 1.0e-6),
    # Molar concentration (base: mol/L)
    "mol/l": ("molar_conc", 1.0),
    "mmol/l": ("molar_conc", 1.0e-3),
    "umol/l": ("molar_conc", 1.0e-6),
    "nmol/l": ("molar_conc", 1.0e-9),
    "pmol/l": ("molar_conc", 1.0e-12),
    # Fraction / percentage (base: fraction)
    "%": ("fraction", 0.01),
    "percent": ("fraction", 0.01),
    "pct": ("fraction", 0.01),
    "‰": ("fraction", 0.001),
    "permille": ("fraction", 0.001),
    "fraction": ("fraction", 1.0),
    "ratio": ("fraction", 1.0),
    "proportion": ("fraction", 1.0),
    # Mass ratio / adsorption capacity (base: g/g)
    "kg/kg": ("mass_ratio", 1.0),
    "g/g": ("mass_ratio", 1.0),
    "mg/g": ("mass_ratio", 1.0e-3),
    "g/kg": ("mass_ratio", 1.0e-3),
    "ug/g": ("mass_ratio", 1.0e-6),
    "mg/kg": ("mass_ratio", 1.0e-6),
    "ng/g": ("mass_ratio", 1.0e-9),
    "ug/kg": ("mass_ratio", 1.0e-9),
    # Time (base: s)
    "ms": ("time", 1.0e-3),
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "secs": ("time", 1.0),
    "second": ("time", 1.0),
    "seconds": ("time", 1.0),
    "min": ("time", 60.0),
    "mins": ("time", 60.0),
    "minute": ("time", 60.0),
    "minutes": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "hrs": ("time", 3600.0),
    "hour": ("time", 3600.0),
    "hours": ("time", 3600.0),
    "d": ("time", 86400.0),
    "day": ("time", 86400.0),
    "days": ("time", 86400.0),
    "wk": ("time", 604800.0),
    "week": ("time", 604800.0),
    "weeks": ("time", 604800.0),
    # Volume (base: mL)
    "ul": ("volume", 1.0e-3),
    "ml": ("volume", 1.0),
    "l": ("volume", 1000.0),
    "m3": ("volume", 1.0e6),
    # Mass (base: g)
    "ng": ("mass", 1.0e-9),
    "ug": ("mass", 1.0e-6),
    "mg": ("mass", 1.0e-3),
    "g": ("mass", 1.0),
    "kg": ("mass", 1000.0),
    # Length (base: m)
    "nm": ("length", 1.0e-9),
    "um": ("length", 1.0e-6),
    "mm": ("length", 1.0e-3),
    "cm": ("length", 1.0e-2),
    "m": ("length", 1.0),
    "km": ("length", 1000.0),
    # Irradiance / power density (base: mW/cm2)
    "mw/cm2": ("irradiance", 1.0),
    "w/cm2": ("irradiance", 1000.0),
    "w/m2": ("irradiance", 0.1),
    # Specific capacity / energy
    "mah/g": ("specific_capacity", 1.0),
    "ah/kg": ("specific_capacity", 1.0),
    "ah/g": ("specific_capacity", 1000.0),
    "j/mol": ("molar_energy", 1.0),
    "kj/mol": ("molar_energy", 1000.0),
    # Compute / token budget
    "gpu-min": ("compute_time", 1.0 / 60.0),
    "gpu-h": ("compute_time", 1.0),
    "gpu-hr": ("compute_time", 1.0),
    "gpu-hours": ("compute_time", 1.0),
    "gpu-days": ("compute_time", 24.0),
    "tokens": ("tokens", 1.0),
    "k tokens": ("tokens", 1.0e3),
    "m tokens": ("tokens", 1.0e6),
    "b tokens": ("tokens", 1.0e9),
}

# Case-sensitive units where lowercase collides with another SI symbol (e.g. 'M' molar vs 'm' meter).
_UNIT_CASE_SENSITIVE: Dict[str, Tuple[str, float]] = {
    "M": ("molar_conc", 1.0),
    "mM": ("molar_conc", 1.0e-3),
    "uM": ("molar_conc", 1.0e-6),
    "nM": ("molar_conc", 1.0e-9),
    "pM": ("molar_conc", 1.0e-12),
}

_TEMP_UNITS = {
    "k": "K",
    "kelvin": "K",
    "degc": "C",
    "celsius": "C",
    "degf": "F",
    "fahrenheit": "F",
}


def lookup_unit(unit: Optional[str]) -> Optional[Tuple[str, float]]:
    if unit is None:
        return None
    canon = canonicalize_unit_string(unit)
    if not canon:
        return None
    if canon in _UNIT_CASE_SENSITIVE:
        return _UNIT_CASE_SENSITIVE[canon]
    return _UNIT_LINEAR.get(canon.lower())


def _lookup_temp_unit(unit: Optional[str]) -> Optional[str]:
    if unit is None:
        return None
    canon = canonicalize_unit_string(unit)
    if canon in {"C", "°C"}:
        return "C"
    if canon in {"K"}:
        return "K"
    if canon in {"F", "°F"}:
        return "F"
    return _TEMP_UNITS.get(canon.lower())


def try_convert_units(value: Any, from_unit: Optional[str], to_unit: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return deterministic unit conversion dict or None if not convertible."""
    if from_unit is None or to_unit is None:
        return None
    fu = from_unit.strip()
    tu = to_unit.strip()
    cfu = canonicalize_unit_string(fu)
    ctu = canonicalize_unit_string(tu)
    if cfu and ctu and (cfu == ctu or (cfu.lower() == ctu.lower() and cfu not in _UNIT_CASE_SENSITIVE and ctu not in _UNIT_CASE_SENSITIVE)):
        return {
            "original_unit": fu,
            "converted_unit": tu,
            "factor": 1.0,
            "converted_value": value,
            "units_identical": True,
        }

    # Affine temperature conversion
    tf = _lookup_temp_unit(fu)
    tt = _lookup_temp_unit(tu)
    if tf and tt:
        if tf == tt:
            return {
                "original_unit": fu,
                "converted_unit": tu,
                "factor": 1.0,
                "converted_value": value,
                "canonical_base": "temperature",
                "units_identical": True,
            }
        try:
            num = float(value)
        except (TypeError, ValueError):
            return None
        # to Kelvin
        if tf == "C":
            k = num + 273.15
        elif tf == "F":
            k = (num - 32.0) * 5.0 / 9.0 + 273.15
        else:
            k = num
        # from Kelvin
        if tt == "C":
            converted = round(k - 273.15, 6)
        elif tt == "F":
            converted = round((k - 273.15) * 9.0 / 5.0 + 32.0, 6)
        else:
            converted = round(k, 6)
        return {
            "original_unit": fu,
            "converted_unit": tu,
            "factor": None,
            "conversion_type": "affine_temperature",
            "formula": f"{tf} -> {tt}",
            "converted_value": converted,
            "canonical_base": "temperature",
            "units_identical": False,
        }

    fa = lookup_unit(fu)
    ta = lookup_unit(tu)
    if not fa or not ta:
        return None
    base_f, factor_f = fa
    base_t, factor_t = ta
    if base_f != base_t:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    converted = num * factor_f / factor_t
    same_scale = abs(factor_f - factor_t) < 1e-12
    return {
        "original_unit": fu,
        "converted_unit": tu,
        "factor": 1.0 if same_scale else (factor_f / factor_t),
        "converted_value": value if same_scale else round(converted, 10),
        "canonical_base": base_f,
        "units_identical": same_scale,
    }


def convert_value_for_compare(value: Any, from_unit: Optional[str], to_unit: Optional[str]) -> Optional[Dict[str, Any]]:
    """Convert across units with mandatory confidence discipline.

    Same-unit copy: confidence=reported.
    Non-identity conversion (e.g. 0.152 g/g -> 152 mg/g): confidence=inferred.
    """
    conv = try_convert_units(value, from_unit, to_unit)
    if conv is None:
        return None
    out = dict(conv)
    out["confidence"] = "reported" if conv.get("units_identical") else "inferred"
    return out


# --- Domain-agnostic protocol key synthesis (structured fields first; narrative is evidence only) ---

_PROTOCOL_NARRATIVE_EXCLUDE = (
    "staffing",
    "vacancies",
    "vacancy",
    "operator coverage",
    "operators",
    "shift",
    "personnel",
    "headcount",
    "manpower",
)

_WORD_NUM = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
    "hundred": "100",
}


def _norm_num_token(raw: Any) -> str:
    try:
        x = float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return str(raw).strip().lower()
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return "%g" % x


def _apply_word_numbers(s: str) -> str:
    s = s.lower().replace("-", " ")
    for a, b in (
        ("one hundred", "100"),
        ("two hundred", "200"),
        ("three hundred", "300"),
        ("four hundred", "400"),
        ("five hundred", "500"),
    ):
        s = s.replace(a, b)
    for w in sorted(_WORD_NUM.keys(), key=len, reverse=True):
        s = re.sub(rf"\b{re.escape(w)}\b", _WORD_NUM[w], s)
    return s


def _normalize_protocol_component(kind: str, text: Any, from_narrative: bool = False) -> Optional[str]:
    if text is None:
        return None
    raw_str = str(text).strip()
    if not raw_str or raw_str.lower() in {"unreported", "none", "null", "n/a", "na"}:
        return None
    s = raw_str.replace("℃", " degc ").replace("°C", " degc ").replace("°c", " degc ")
    s = s.translate(_SUPERSCRIPT_MAP)
    s = _apply_word_numbers(s)
    s = (
        s.replace("degrees celsius", " degc ")
        .replace("degree celsius", " degc ")
        .replace("celsius", " degc ")
        .replace("revolutions per minute", " rpm ")
        .replace("grams per litre", " g/l ")
        .replace("grams per liter", " g/l ")
        .replace("gram per litre", " g/l ")
        .replace("gram per liter", " g/l ")
        .replace("milligrams per litre", " mg/l ")
        .replace("milligrams per liter", " mg/l ")
        .replace("millilitres", " ml ")
        .replace("milliliters", " ml ")
        .replace("millilitre", " ml ")
        .replace("milliliter", " ml ")
        .replace("litres", " l ")
        .replace("liters", " l ")
        .replace("litre", " l ")
        .replace("liter", " l ")
        .replace("minutes", " min ")
        .replace("minute", " min ")
        .replace("seconds", " s ")
        .replace("second", " s ")
        .replace("hours", " h ")
        .replace("hour", " h ")
    )
    s = re.sub(r"\s+", " ", s).strip()

    if kind == "volume":
        pat = r"(\d+(?:\.\d+)?)(?:\s*(ul|ml)|\s+(l))\b" if from_narrative else r"(\d+(?:\.\d+)?)\s*(ul|ml|l)\b"
        m = re.search(pat, s)
        if m:
            val = float(m.group(1))
            u = m.group(2) or (m.group(3) if m.lastindex and m.lastindex >= 3 else "")
            ml = val * 1000.0 if u == "l" else (val * 1e-3 if u == "ul" else val)
            return _norm_num_token(ml) + "ml"
    if kind == "stirring":
        m = re.search(r"(\d+(?:\.\d+)?)\s*rpm\b", s)
        if m:
            return _norm_num_token(m.group(1)) + "rpm"
    if kind == "temperature":
        m_deg = re.search(r"(\d+(?:\.\d+)?)\s*degc\b", s)
        if m_deg:
            return _norm_num_token(m_deg.group(1)) + "c"
        if not from_narrative:
            m_c = re.search(r"(\d+(?:\.\d+)?)\s*c\b", s)
            if m_c:
                return _norm_num_token(m_c.group(1)) + "c"
            mk = re.search(r"(\d+(?:\.\d+)?)\s*(?:k|kelvin)\b", s)
            if mk:
                c_val = float(mk.group(1)) - 273.15
                return _norm_num_token(round(c_val, 2)) + "c"
        else:
            mk_word = re.search(r"(\d+(?:\.\d+)?)\s*kelvin\b", s)
            if mk_word:
                c_val = float(mk_word.group(1)) - 273.15
                return _norm_num_token(round(c_val, 2)) + "c"
            mk_upper = re.search(r"(?<![A-Za-z0-9\-])(\d+(?:\.\d+)?)\s+K\b", raw_str)
            if mk_upper:
                k_val = float(mk_upper.group(1))
                if 150.0 <= k_val <= 2000.0:
                    return _norm_num_token(round(k_val - 273.15, 2)) + "c"
    if kind == "dosage":
        m = re.search(r"(\d+(?:\.\d+)?)\s*(mg|g|ug)\s*(?:/|per)\s*l\b", s)
        if m:
            val = float(m.group(1))
            u = m.group(2)
            gl = val if u == "g" else (val / 1000.0 if u == "mg" else val / 1e6)
            return _norm_num_token(gl) + "g/l"
        if from_narrative:
            m_exp = re.search(
                r"(\d+(?:\.\d+)?)\s*(mg/kg|ug/kg|mg/ml|ug/ml|mmol/l|umol/l|mm|um|sessions/week|sessions/wk|times/week|times/day)\b",
                s,
            )
            if m_exp:
                return f"{_norm_num_token(m_exp.group(1))}{m_exp.group(2)}"
        else:
            m_gen = re.search(r"(\d+(?:\.\d+)?)\s*([a-z]+(?:/[a-z]+)?)\b", s)
            if m_gen:
                return f"{_norm_num_token(m_gen.group(1))}{m_gen.group(2)}"
    if kind == "contact_time":
        m = re.search(r"(\d+(?:\.\d+)?)\s*min\b", s)
        if m:
            return _norm_num_token(m.group(1)) + "min"
        pat_h = r"(\d+(?:\.\d+)?)\s+h\b" if from_narrative else r"(\d+(?:\.\d+)?)\s*h\b"
        m = re.search(pat_h, s)
        if m:
            return _norm_num_token(float(m.group(1)) * 60.0) + "min"
        pat_s = r"(\d+(?:\.\d+)?)\s+s\b" if from_narrative else r"(\d+(?:\.\d+)?)\s*s\b"
        m = re.search(pat_s, s)
        if m:
            return _norm_num_token(float(m.group(1)) / 60.0) + "min"
    if kind == "wavelength":
        m = re.search(r"(\d+(?:\.\d+)?)\s*nm\b", s)
        if m:
            return _norm_num_token(m.group(1)) + "nm"
    if kind == "batch_mode":
        # Guard against ML 'batch size' / 'mini-batch' false positives!
        if re.search(r"\b(?:mini\s*batch|batch\s*size)\b", s):
            return None
        if "continuous flow" in s or "packed column" in s and "no packed column" not in s:
            return "continuous-flow"
        if "no column" in s or "no packed column" in s or "no continuous" in s:
            return "lab-batch"
        if re.search(r"\b(?:lab|laboratory|bench|reactor|flask|beaker|slurry)\b", s) and re.search(r"\bbatch\b", s):
            return "lab-batch"
        if re.search(r"\bbatch\s+(?:mode|reactor|experiment|run|operation|test|adsorption|photocatalysis)\b", s):
            return "lab-batch"
    return None


def _cell_text(cell: Optional[Dict[str, Any]]) -> str:
    if not cell:
        return ""
    for k in ("value", "comparable_key", "text", "narrative"):
        v = cell.get(k)
        if v is not None and str(v).strip() != "":
            return str(v)
    return ""


def _strip_excluded_narrative(text: str) -> str:
    if not text:
        return ""
    parts = re.split(r"(?<=[.;])\s+", text)
    kept = [p for p in parts if not any(tok in p.lower() for tok in _PROTOCOL_NARRATIVE_EXCLUDE)]
    return " ".join(kept)


_PROTOCOL_COMPONENT_FIELDS = {
    "dosage": [
        "condition.dosage",
        "dosage",
        "condition.adsorbent_loading",
        "adsorbent_loading",
        "condition.loading",
        "loading",
    ],
    "contact_time": [
        "condition.contact_time",
        "contact_time",
        "condition.contact_duration",
        "contact_duration",
    ],
    "stirring": [
        "condition.stirring",
        "stirring",
        "condition.agitation",
        "agitation",
        "condition.shaker_speed",
        "shaker_speed",
        "condition.rpm",
        "rpm",
    ],
    "temperature": [
        "condition.temperature",
        "temperature",
        "condition.temp",
        "temp",
    ],
    "volume": [
        "condition.volume",
        "volume",
        "condition.working_volume",
        "working_volume",
    ],
    "wavelength": [
        "condition.wavelength",
        "wavelength",
        "condition.light",
        "light",
        "condition.illumination",
        "illumination",
    ],
    "batch_mode": [
        "condition.reactor_mode",
        "reactor_mode",
        "condition.budget",
        "budget",
    ],
}

_PROTOCOL_COMPONENT_ORDER = [
    "volume",
    "stirring",
    "temperature",
    "dosage",
    "contact_time",
    "wavelength",
    "batch_mode",
]

# General domain-agnostic structured protocol subfields (ML, clinical, social, materials, etc.)
_GENERIC_PROTOCOL_SUBFIELDS = (
    "condition.modality",
    "method.modality",
    "condition.intervention",
    "condition.duration",
    "condition.randomization",
    "condition.blinding",
    "condition.control_type",
    "condition.prompting",
    "condition.decoding",
    "condition.evaluation_protocol",
    "data.split_protocol",
    "condition.hardware",
)


def _slug_short(val: Any) -> Optional[str]:
    if val is None or isinstance(val, (dict, list)):
        return None
    s = str(val).strip()
    if not s or len(s) > 80 or "\n" in s:
        return None
    if any(tok in s.lower() for tok in _PROTOCOL_NARRATIVE_EXCLUDE):
        return None
    return re.sub(r"\s+", "_", s.lower())


def synthesize_protocol_key(doc_fields: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Build a short protocol_key from explicit keys or structured condition fields.

    Priority:
    1. Explicit `condition.protocol_key` / `protocol_key` (reads string `value`, `comparable_key`, or dict `value.key`).
    2. Explicit `comparable_key` on `condition.protocol` / `protocol`.
    3. Structured physical/lab components (volume normalized to mL, time to min, temp to C, etc.).
    4. Domain-agnostic structured protocol subfields (modality, duration, split_protocol, other_conditions dict).
    Never uses long narrative prose as the equality key.
    """
    # 1 & 2: Explicit prefilled keys
    for cand in ("condition.protocol_key", "protocol_key", "condition.protocol", "protocol"):
        cell = doc_fields.get(cand)
        if not cell or cell.get("confidence") == "unreported":
            continue
        explicit = cell.get("comparable_key")
        val = cell.get("value")
        if explicit in (None, "") and isinstance(val, dict):
            explicit = val.get("key") or val.get("comparable_key")
        # FIX: honor string `value` when field_path is explicitly *_key!
        if explicit in (None, "") and cand.endswith("protocol_key") and isinstance(val, str) and val.strip():
            explicit = val.strip()
        if (
            explicit not in (None, "")
            and len(str(explicit).strip()) <= 160
            and "\n" not in str(explicit)
            and not any(tok in str(explicit).lower() for tok in _PROTOCOL_NARRATIVE_EXCLUDE)
        ):
            src = "prefilled_protocol_key" if cand.endswith("protocol_key") else "prefilled_comparable_key"
            return {
                "key": str(explicit).strip(),
                "source": src,
                "components": {},
                "asymmetric_unreported": [],
                "has_key": True,
            }

    components: Dict[str, str] = {}
    unreported_components: List[str] = []

    def _lookup(paths: List[str]) -> Optional[Dict[str, Any]]:
        for pth in paths:
            if pth in doc_fields:
                return doc_fields[pth]
        return None

    # 3: Structured lab/experimental components
    for kind, paths in _PROTOCOL_COMPONENT_FIELDS.items():
        cell = _lookup(paths)
        if cell is None:
            continue
        conf = cell.get("confidence")
        val = cell.get("value")
        if conf == "unreported" or val in (None, "", "unreported"):
            unreported_components.append(kind)
            continue
        raw = _cell_text(cell)
        if any(tok in raw.lower() for tok in _PROTOCOL_NARRATIVE_EXCLUDE):
            continue
        unit = cell.get("unit")
        joined = raw if not unit else f"{raw} {unit}"
        norm = _normalize_protocol_component(kind, joined)
        if norm:
            components[kind] = norm

    # Supplement from protocol narrative (structured extraction only, never raw prose equality)
    proto_cell = doc_fields.get("condition.protocol") or doc_fields.get("protocol")
    narrative = _strip_excluded_narrative(_cell_text(proto_cell))
    if narrative:
        for kind in _PROTOCOL_COMPONENT_ORDER:
            if kind in components or kind in unreported_components:
                continue
            norm = _normalize_protocol_component(kind, narrative, from_narrative=True)
            if norm:
                components[kind] = norm

    if components:
        parts = [components[k] for k in _PROTOCOL_COMPONENT_ORDER if k in components]
        return {
            "key": "|".join(parts),
            "source": "synthesized_from_structured_fields",
            "components": components,
            "asymmetric_unreported": unreported_components,
            "has_key": True,
        }

    # 4: Domain-agnostic structured fallback (for ML, clinical, social, etc.)
    generic_parts: Dict[str, str] = {}
    for fp in _GENERIC_PROTOCOL_SUBFIELDS:
        cell = doc_fields.get(fp)
        if not cell:
            continue
        kname = fp.split(".")[-1]
        if cell.get("confidence") == "unreported" or cell.get("value") in (None, "", "unreported"):
            unreported_components.append(kname)
            continue
        slug = _slug_short(cell.get("comparable_key") or cell.get("value"))
        if slug:
            generic_parts[kname] = slug

    other_cond = doc_fields.get("condition.other_conditions")
    if other_cond and isinstance(other_cond.get("value"), dict) and other_cond.get("confidence") != "unreported":
        for ok, ov in sorted(other_cond["value"].items()):
            slug = _slug_short(ov)
            if slug:
                generic_parts[str(ok).strip().lower()] = slug

    if generic_parts:
        key = "|".join(f"{k}={generic_parts[k]}" for k in sorted(generic_parts.keys()))
        return {
            "key": key,
            "source": "synthesized_from_domain_agnostic_subfields",
            "components": generic_parts,
            "asymmetric_unreported": unreported_components,
            "has_key": True,
        }

    if unreported_components:
        return {
            "key": None,
            "source": "structured_unreported",
            "components": {},
            "asymmetric_unreported": unreported_components,
            "has_key": False,
        }

    return {
        "key": None,
        "source": "insufficient_structured_fields",
        "components": {},
        "asymmetric_unreported": unreported_components,
        "has_key": False,
    }
