#!/usr/bin/env python3
"""Deterministic, domain-agnostic, multi-arm comparability gates + conflict attribution + anti-pooling firewall."""
from __future__ import annotations

import argparse
import json
import re
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    canonicalize_unit_string,
    convert_value_for_compare,
    default_work_dir,
    ensure_dir,
    load_extractions,
    load_merged_workorder,
    normalize_str,
    read_json,
    skill_root,
    synthesize_protocol_key,
    try_convert_units,
    write_json,
)

DEFAULT_GATES = [
    "task",
    "metric",
    "units",
    "material",
    "pollutant",
    "budget",
    "sample_population",
    "protocol",
    "dataset_version",
]

GATE_FIELD_CANDIDATES: Dict[str, List[str]] = {
    "task": ["object.object_name", "object.task", "task", "object_name"],
    "metric": ["metric.metric_name", "metric_name", "metric"],
    "units": ["metric.unit", "unit", "units"],
    "material": ["condition.material", "material"],
    "pollutant": ["condition.pollutant", "pollutant"],
    "dye": ["condition.dye", "dye"],
    "budget": ["condition.budget", "budget"],
    "sample_population": [
        "data.sample_population_key",
        "sample_population_key",
        "data.sample_population",
        "sample_population",
        "population",
    ],
    "protocol": [
        "condition.protocol_key",
        "protocol_key",
        "condition.protocol",
        "method.method_settings",
        "protocol",
    ],
    "dataset_version": ["data.dataset_version", "dataset_version", "data.data_source"],
    "reading_endpoint": ["condition.reading_endpoint", "reading_endpoint", "metric.reading_endpoint"],
    "modality": ["condition.modality", "method.modality", "modality"],
    "dosage": ["condition.dosage", "method.dosage", "dosage"],
    "subject_endpoint": ["metric.subject_endpoint", "condition.subject_endpoint", "subject_endpoint"],
}

KEY_COMPARE_DIMENSIONS = {"protocol", "sample_population"}


def load_default_gates_from_rules() -> List[str]:
    rules = skill_root() / "gate_and_consensus_rules.yaml"
    if not rules.exists():
        return list(DEFAULT_GATES)
    gates: List[str] = []
    in_list = False
    for line in rules.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("default_gate_dimensions:"):
            in_list = True
            continue
        if in_list:
            if line.startswith(" ") or line.startswith("\t"):
                item = line.strip()
                if item.startswith("- "):
                    gates.append(item[2:].strip())
                elif item and not item.startswith("#"):
                    break
            else:
                if line.strip() == "" or line.strip().startswith("#"):
                    continue
                break
    return gates or list(DEFAULT_GATES)


def merge_gate_dimensions(workorder: Optional[Dict[str, Any]]) -> Tuple[List[str], Set[str]]:
    """Return (ordered_dimensions, explicitly_requested_by_workorder)."""
    gates = load_default_gates_from_rules()
    extras: List[str] = []
    if workorder:
        for key in ("comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"):
            val = workorder.get(key)
            if isinstance(val, list):
                extras.extend(str(x) for x in val)
        constraints = workorder.get("constraints") or workorder.get("comparison") or {}
        if isinstance(constraints, dict):
            for key in ("comparability_dimensions", "gate_dimensions", "condition_keys"):
                val = constraints.get(key)
                if isinstance(val, list):
                    extras.extend(str(x) for x in val)
    seen: Set[str] = set()
    out: List[str] = []
    for g in gates + extras:
        if g not in seen:
            seen.add(g)
            out.append(g)
    return out, set(extras)


def entity_key(doc_id: str, arm_id: Optional[str]) -> str:
    if not arm_id or arm_id == "default":
        return doc_id
    return f"{doc_id}#{arm_id}"


def split_entity_key(ek: str) -> Tuple[str, Optional[str]]:
    if "#" in ek:
        d, a = ek.split("#", 1)
        return d, a
    return ek, None


def index_extractions(
    records: List[Dict[str, Any]],
) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], List[Dict[str, Any]]]:
    """Index by entity_key (doc_id or doc_id#arm_id) -> field_path -> cell.

    Supports multi-arm / multi-metric extractions via optional `arm_id` / `record_group`.
    Emits warnings instead of silently clobbering duplicate (entity, field_path) entries.
    """
    # First discover which docs actually use non-default arms
    doc_arms: Dict[str, Set[str]] = {}
    for r in records:
        doc = r.get("source_document_id")
        if not doc:
            continue
        arm = str(r.get("arm_id") or r.get("record_group") or "default")
        doc_arms.setdefault(doc, set()).add(arm)

    # Doc-level shared cells (arm == default) inherit into named arms of the same doc if named arms exist
    idx: Dict[str, Dict[str, Dict[str, Any]]] = {}
    warnings: List[Dict[str, Any]] = []
    doc_shared: Dict[str, Dict[str, Dict[str, Any]]] = {}

    for r in records:
        doc = r.get("source_document_id")
        fp = r.get("field_path")
        if not doc or not fp:
            continue
        arm = str(r.get("arm_id") or r.get("record_group") or "default")
        has_named_arms = any(a != "default" for a in doc_arms.get(doc, set()))
        if has_named_arms and arm == "default":
            doc_shared.setdefault(doc, {})[fp] = r
            continue

        ek = entity_key(doc, None if not has_named_arms else arm)
        bucket = idx.setdefault(ek, {})
        if fp in bucket and bucket[fp].get("value") != r.get("value"):
            warnings.append(
                {
                    "type": "duplicate_field_path_in_same_arm",
                    "entity_id": ek,
                    "field_path": fp,
                    "kept_value": r.get("value"),
                    "overwritten_value": bucket[fp].get("value"),
                    "hint": "Use distinct `arm_id` on cells when a paper reports multiple metrics or experimental arms.",
                }
            )
        bucket[fp] = r
        last = fp.split(".")[-1]
        bucket.setdefault(last, r)  # Keep first-seen last-segment lookup; exact full path always wins

    # Backfill shared doc-level fields into each named arm of that doc
    for doc, shared_fields in doc_shared.items():
        arms = sorted(a for a in doc_arms.get(doc, set()) if a != "default")
        for arm in arms:
            ek = entity_key(doc, arm)
            bucket = idx.setdefault(ek, {})
            for fp, cell in shared_fields.items():
                if fp not in bucket:
                    bucket[fp] = cell
                    last = fp.split(".")[-1]
                    bucket.setdefault(last, cell)

    return idx, warnings


def lookup_cell(doc_fields: Dict[str, Dict[str, Any]], gate: str) -> Optional[Dict[str, Any]]:
    candidates = list(GATE_FIELD_CANDIDATES.get(gate, [gate]))
    for cand in candidates:
        if cand in doc_fields:
            return doc_fields[cand]
    for cand in candidates:
        for fp, cell in doc_fields.items():
            if fp == cand or fp.endswith("." + cand):
                return cell
    # Fallback for units: if metric.unit was not emitted separately, read unit attached to metric.metric_value or metric.*
    if gate == "units":
        for cand in ("metric.metric_value", "metric_value", "metric.value"):
            cell = doc_fields.get(cand)
            if isinstance(cell, dict) and cell.get("confidence") != "unreported" and cell.get("unit") not in (None, "", "unreported"):
                return cell
        for fp, cell in doc_fields.items():
            if fp.startswith("metric.") and isinstance(cell, dict) and cell.get("confidence") != "unreported" and cell.get("unit") not in (None, "", "unreported"):
                return cell
    return None


_DIM_SCOPED_ALIASES: List[Tuple[Set[str], Dict[str, str]]] = [
    (
        {"pollutant", "dye", "material", "substrate", "catalyst", "contaminant"},
        {
            "mb": "methylene blue",
            "rhb": "rhodamine b",
            "rh b": "rhodamine b",
            "mo": "methyl orange",
            "tc": "tetracycline",
        },
    ),
    (
        {"metric", "subject_endpoint", "endpoint", "outcome"},
        {
            "f1": "f1 score",
            "f1 score": "f1 score",
            "f 1": "f1 score",
            "acc": "accuracy",
            "mae": "mean absolute error",
            "rmse": "root mean square error",
            "mse": "mean squared error",
            "auroc": "area under roc curve",
            "roc auc": "area under roc curve",
            "auprc": "area under pr curve",
            "pr auc": "area under pr curve",
            "sbp": "systolic blood pressure",
            "dbp": "diastolic blood pressure",
            "os": "overall survival",
            "pfs": "progression free survival",
        },
    ),
    (
        {"modality", "protocol", "condition", "illumination", "study_design"},
        {
            "uv": "ultraviolet",
            "vis": "visible light",
            "rct": "randomized controlled trial",
        },
    ),
]
_INLINE_ACR_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9\-\s]{2,48}?)\s*\(([A-Za-z0-9\-]{2,8})\)\s*$")


def _lookup_builtin_alias(tok: str, dim: Optional[str] = None) -> Optional[str]:
    if not tok:
        return None
    d = normalize_str(dim) if dim else ""
    for dims, mapping in _DIM_SCOPED_ALIASES:
        if d and d not in dims:
            continue
        if tok in mapping:
            return mapping[tok]
    return None


def _norm_compare_token(v: Any) -> str:
    s = normalize_str(v)
    if not s:
        return ""
    return re.sub(r"[_\-\s]+", " ", s).strip()


def _extract_inline_acronyms(idx: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, str]:
    """Learn unambiguous inline 'Full Name (ACR)' definitions; drop any acronym with conflicting expansions."""
    candidates: Dict[str, Set[str]] = {}
    for fields in idx.values():
        for cell in fields.values():
            if not isinstance(cell, dict):
                continue
            for cand in (cell.get("value"), cell.get("comparable_key")):
                if isinstance(cand, str):
                    m = _INLINE_ACR_RE.match(cand)
                    if m:
                        full_t = _norm_compare_token(m.group(1))
                        acr_t = _norm_compare_token(m.group(2))
                        if full_t and acr_t and len(full_t) > len(acr_t):
                            candidates.setdefault(acr_t, set()).add(full_t)
    return {acr: next(iter(fulls)) for acr, fulls in candidates.items() if len(fulls) == 1}


def _resolve_alias_token(
    v: Any,
    alias_map: Optional[Dict[str, str]] = None,
    dim: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """Return (canonical_token, match_source). Explicit inline full names NEVER get overridden by an acronym table."""
    if isinstance(v, str):
        m = _INLINE_ACR_RE.match(v)
        if m:
            full_t = _norm_compare_token(m.group(1))
            bi_full = _lookup_builtin_alias(full_t, dim)
            return (bi_full or full_t), "inline_acronym_expansion"
    tok = _norm_compare_token(v)
    if not tok:
        return "", None
    if alias_map and tok in alias_map:
        return alias_map[tok], "corpus_acronym_equivalence"
    bi = _lookup_builtin_alias(tok, dim)
    if bi:
        return bi, "scientific_alias_equivalence"
    return tok, None


def values_equal(
    a: Any,
    b: Any,
    alias_map: Optional[Dict[str, str]] = None,
    dim: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    na = _norm_compare_token(a)
    nb = _norm_compare_token(b)
    if na == nb and na != "":
        return True, None
    ca, src_a = _resolve_alias_token(a, alias_map, dim=dim)
    cb, src_b = _resolve_alias_token(b, alias_map, dim=dim)
    if ca and cb and ca == cb:
        return True, (src_a or src_b or "corpus_acronym_equivalence")
    return False, None


_SHORT_PHRASE_PUNCT_RE = re.compile(r"[,;:.!?()\[\]\n]")
_NUM_UNIT_RE = re.compile(
    r"^\s*(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?)\s*([A-Za-z%°℃℉μµ‰][A-Za-z0-9/\- %°℃℉μµ‰·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]*)\s*$"
)


def _short_phrase_slug(val: Any) -> Optional[str]:
    """Allow short, crisp categorical labels (<=48 chars, <=6 words, no sentence punctuation) as fallback slug."""
    if not isinstance(val, str):
        return None
    s = re.sub(r"\s+", " ", val).strip()
    if not s or len(s) > 48 or len(s.split()) > 6 or _SHORT_PHRASE_PUNCT_RE.search(s):
        return None
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", s.lower()).strip("_")
    return slug or None


def _parse_quantity_and_unit(cell: Optional[Dict[str, Any]]) -> Optional[Tuple[float, str]]:
    if not isinstance(cell, dict):
        return None
    u = cell.get("unit")
    if u not in (None, "", "unreported"):
        n = _coercible_number(cell)
        if n is not None:
            return n, str(u).strip()
    val = cell.get("value")
    if isinstance(val, str):
        m = _NUM_UNIT_RE.match(val)
        if m:
            try:
                return float(m.group(1).replace(",", "")), m.group(2).strip()
            except ValueError:
                return None
    return None


def gate_compare_payload(cell: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if cell is None:
        return {"key": None, "narrative": None, "has_key": False}
    key = cell.get("comparable_key")
    val = cell.get("value")
    narrative = cell.get("narrative") or cell.get("quote_or_locator")
    if key in (None, "") and isinstance(val, dict):
        key = val.get("key") or val.get("comparable_key")
        narrative = narrative or val.get("narrative") or val.get("text")
        if key not in (None, ""):
            return {"key": key, "narrative": narrative, "has_key": True, "raw_value": val}
    if key not in (None, ""):
        return {
            "key": key,
            "narrative": narrative if narrative is not None else (val if isinstance(val, str) else None),
            "has_key": True,
            "raw_value": val,
        }
    fp = str(cell.get("field_path") or "")
    last = fp.split(".")[-1] if fp else ""
    if last.endswith("_key") and val not in (None, ""):
        return {"key": val, "narrative": narrative, "has_key": True, "raw_value": val}
    return {"key": val, "narrative": narrative, "has_key": False, "raw_value": val}


def _coercible_number(cell: Optional[Dict[str, Any]]) -> Optional[float]:
    if not cell:
        return None
    for k in ("numeric", "quantity", "metric_value"):
        v = cell.get(k)
        if v is None or v == "":
            continue
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    v = cell.get("value")
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip().replace(",", ""))
        except ValueError:
            return None
    return None


def lookup_measured_quantity(
    doc_fields: Dict[str, Dict[str, Any]],
    unit_cell: Optional[Dict[str, Any]],
    unit_label: Optional[str],
) -> Optional[float]:
    for cand in ("metric.metric_value", "metric_value", "metric.value"):
        if cand in doc_fields:
            n = _coercible_number(doc_fields[cand])
            if n is not None:
                return n
    n = _coercible_number(unit_cell)
    if n is not None:
        return n
    want = canonicalize_unit_string(unit_label)
    if want:
        for cell in doc_fields.values():
            if not isinstance(cell, dict):
                continue
            if canonicalize_unit_string(cell.get("unit")) == want:
                n = _coercible_number(cell)
                if n is not None:
                    return n
    return None


def _cell_unreported(cell: Optional[Dict[str, Any]], dim: Optional[str] = None) -> bool:
    if cell is None:
        return True
    if cell.get("confidence") == "unreported":
        return True
    if dim == "units" and cell.get("unit") not in (None, "", "unreported"):
        return False
    payload = gate_compare_payload(cell)
    return payload.get("key") in (None, "", "unreported")


def gate_pair(
    ent_a: str,
    ent_b: str,
    idx: Dict[str, Dict[str, Dict[str, Any]]],
    dimensions: List[str],
    alias_map: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    results = []
    fa = idx.get(ent_a, {})
    fb = idx.get(ent_b, {})
    doc_a, arm_a = split_entity_key(ent_a)
    doc_b, arm_b = split_entity_key(ent_b)

    for dim in dimensions:
        ca = lookup_cell(fa, dim)
        cb = lookup_cell(fb, dim)
        entry: Dict[str, Any] = {
            "dimension": dim,
            "document_ids": [ent_a, ent_b],
            "source_document_ids": [doc_a, doc_b],
            "status": "unreported",
            "failing_gates": [],
            "subset_condition": None,
            "unit_conversion": None,
            "notes": "",
            "values": {
                ent_a: None if not ca else ca.get("value"),
                ent_b: None if not cb else cb.get("value"),
            },
            "units": {
                ent_a: None if not ca else ca.get("unit"),
                ent_b: None if not cb else cb.get("unit"),
            },
            "provenance": {
                ent_a: None
                if not ca
                else {"paragraph_id": ca.get("paragraph_id"), "confidence": ca.get("confidence")},
                ent_b: None
                if not cb
                else {"paragraph_id": cb.get("paragraph_id"), "confidence": cb.get("confidence")},
            },
        }
        if arm_a or arm_b:
            entry["arm_ids"] = {ent_a: arm_a, ent_b: arm_b}

        a_unrep = _cell_unreported(ca, dim)
        b_unrep = _cell_unreported(cb, dim)

        # Protocol may still be synthesizable from structured subfields even without a condition.protocol cell
        if dim == "protocol" and (a_unrep or b_unrep):
            syn_probe_a = synthesize_protocol_key(fa)
            syn_probe_b = synthesize_protocol_key(fb)
            if syn_probe_a.get("has_key"):
                a_unrep = False
            if syn_probe_b.get("has_key"):
                b_unrep = False

        if a_unrep and b_unrep:
            # Explicit distinct status: inactive for unrelated dims, but NEVER falsely upgrades required dims to comparable!
            entry["status"] = "both_unreported"
            entry["both_unreported_inactive"] = True
            entry["failing_gates"] = []
            entry["notes"] = (
                f"Dimension '{dim}' is unreported on both sides. "
                "Inactive if irrelevant to a question; must NOT be treated as passed if listed in required_gate_dimensions."
            )
            results.append(entry)
            continue

        if a_unrep or b_unrep:
            entry["status"] = "unreported"
            entry["failing_gates"] = [dim]
            entry["notes"] = f"Dimension '{dim}' is unreported on one side only; cannot confirm comparability."
            results.append(entry)
            continue

        if dim == "units":
            ua = ca.get("unit") if ca and ca.get("unit") not in (None, "") else (ca.get("value") if ca else None)
            ub = cb.get("unit") if cb and cb.get("unit") not in (None, "") else (cb.get("value") if cb else None)
            qa = lookup_measured_quantity(fa, ca, ua)
            qb = lookup_measured_quantity(fb, cb, ub)
            entry["values"][ent_a] = qa if qa is not None else (None if not ca else ca.get("value"))
            entry["values"][ent_b] = qb if qb is not None else (None if not cb else cb.get("value"))
            entry["units"][ent_a] = ua
            entry["units"][ent_b] = ub
            cua = canonicalize_unit_string(ua)
            cub = canonicalize_unit_string(ub)
            if cua and cub and cua == cub:
                entry["status"] = "comparable"
                entry["notes"] = f"Units match canonically ({ua!r} == {ub!r})."
            else:
                conv_ab = convert_value_for_compare(qa, ua, ub) if qa is not None else None
                conv_ba = convert_value_for_compare(qb, ub, ua) if qb is not None else None
                if conv_ab or conv_ba:
                    entry["status"] = "comparable"
                    if conv_ab:
                        rec = dict(conv_ab)
                        rec["original_value"] = qa
                        if conv_ba:
                            rec["counterpart"] = {**dict(conv_ba), "original_value": qb}
                        entry["unit_conversion"] = rec
                        entry["notes"] = (
                            f"Units convertible: {qa} {ua} = {rec['converted_value']} {ub} "
                            f"(confidence={rec.get('confidence')})."
                        )
                    else:
                        rec = dict(conv_ba)
                        rec["original_value"] = qb
                        entry["unit_conversion"] = rec
                        entry["notes"] = (
                            f"Units convertible: {qb} {ub} = {rec['converted_value']} {ua} "
                            f"(confidence={rec.get('confidence')})."
                        )
                else:
                    probe = try_convert_units(1.0, ua, ub)
                    if probe:
                        entry["status"] = "comparable"
                        entry["unit_conversion"] = {
                            "original_unit": ua,
                            "converted_unit": ub,
                            "factor": probe.get("factor"),
                            "conversion_type": probe.get("conversion_type", "linear"),
                            "converted_value": None,
                            "confidence": None,
                            "note": "Units are convertible; no numeric value was available to convert.",
                        }
                        entry["notes"] = f"Units convertible ({ua!r} <-> {ub!r}); no numeric value attached."
                    else:
                        entry["status"] = "not_comparable"
                        entry["failing_gates"] = ["units"]
                        entry["notes"] = f"Units not convertible: {ua!r} vs {ub!r}."
            results.append(entry)
            continue

        pa = gate_compare_payload(ca)
        pb = gate_compare_payload(cb)

        # Support physical-unit quantity alignment ONLY when explicit comparable_key is not set on either side
        if dim != "units" and dim not in KEY_COMPARE_DIMENSIONS and not (pa["has_key"] or pb["has_key"]):
            qa_ua = _parse_quantity_and_unit(ca)
            qb_ub = _parse_quantity_and_unit(cb)
            if qa_ua and qb_ub:
                qa, ua = qa_ua
                qb, ub = qb_ub
                conv = convert_value_for_compare(qa, ua, ub)
                if conv:
                    cv = conv.get("converted_value")
                    if not conv.get("units_identical"):
                        rec = dict(conv)
                        rec["original_value"] = qa
                        entry["unit_conversion"] = rec
                    if isinstance(cv, (int, float)) and abs(float(cv) - qb) <= max(1e-6, abs(qb) * 1e-3):
                        entry["status"] = "comparable"
                        entry["match_basis"] = "unit_normalized_equivalence" if not conv.get("units_identical") else "exact_quantity"
                        entry["notes"] = f"Dimension '{dim}' matches after unit normalization ({qa} {ua} == {qb} {ub})."
                    else:
                        entry["status"] = "not_comparable"
                        entry["failing_gates"] = [dim]
                        entry["notes"] = f"Dimension '{dim}' differs after unit alignment ({qa} {ua} = {cv} {ub} vs {qb} {ub})."
                    results.append(entry)
                    continue

        if dim == "protocol":
            syn_a = synthesize_protocol_key(fa)
            syn_b = synthesize_protocol_key(fb)
            pa = {
                "key": syn_a.get("key") if syn_a.get("has_key") else None,
                "narrative": pa.get("narrative")
                if pa.get("narrative") is not None
                else (ca.get("value") if isinstance((ca or {}).get("value"), str) else None),
                "has_key": bool(syn_a.get("has_key")),
                "synthesis": syn_a,
                "raw_value": pa.get("raw_value"),
            }
            pb = {
                "key": syn_b.get("key") if syn_b.get("has_key") else None,
                "narrative": pb.get("narrative")
                if pb.get("narrative") is not None
                else (cb.get("value") if isinstance((cb or {}).get("value"), str) else None),
                "has_key": bool(syn_b.get("has_key")),
                "synthesis": syn_b,
                "raw_value": pb.get("raw_value"),
            }
            entry["key_sources"] = {ent_a: syn_a.get("source"), ent_b: syn_b.get("source")}
            entry["key_components"] = {ent_a: syn_a.get("components") or {}, ent_b: syn_b.get("components") or {}}

        def _short_key(payload: Dict[str, Any]) -> Any:
            k = payload.get("key")
            if k is None:
                return None
            s = str(k)
            return None if (len(s) > 160 or "\n" in s) else k

        entry["compare_keys"] = {ent_a: _short_key(pa), ent_b: _short_key(pb)}
        entry["narratives"] = {ent_a: pa.get("narrative"), ent_b: pb.get("narrative")}

        if dim == "protocol":
            syn_a = pa.get("synthesis") or {}
            syn_b = pb.get("synthesis") or {}
            comps_a = set((syn_a.get("components") or {}).keys())
            comps_b = set((syn_b.get("components") or {}).keys())
            unrep_a = set(syn_a.get("asymmetric_unreported") or [])
            unrep_b = set(syn_b.get("asymmetric_unreported") or [])
            asymmetric = sorted((comps_a & unrep_b) | (comps_b & unrep_a))
            if asymmetric:
                entry["status"] = "unreported"
                entry["failing_gates"] = [dim]
                entry["notes"] = f"Protocol has asymmetrically unreported structured fields {asymmetric}."
                results.append(entry)
                continue

        if dim in KEY_COMPARE_DIMENSIONS and (not pa["has_key"] or not pb["has_key"]):
            slug_a = pa.get("key") if pa["has_key"] else _short_phrase_slug(pa.get("raw_value"))
            slug_b = pb.get("key") if pb["has_key"] else _short_phrase_slug(pb.get("raw_value"))
            if slug_a and slug_b:
                pa = dict(pa, key=slug_a, has_key=True)
                pb = dict(pb, key=slug_b, has_key=True)
                entry["compare_keys"] = {ent_a: slug_a, ent_b: slug_b}
                entry["warnings"] = [
                    f"Dimension '{dim}' omitted comparable_key; fell back to short-phrase slug comparison."
                ]
            else:
                entry["status"] = "unreported"
                entry["failing_gates"] = [dim]
                entry["warnings"] = [
                    f"Dimension '{dim}' lacks comparable_key on one or both sides; provide normalized keys or structured subfields."
                ]
                entry["notes"] = f"Dimension '{dim}' missing comparable_key; gates never fall back to raw prose equality."
                results.append(entry)
                continue

        eq_ok, match_basis = values_equal(pa.get("key"), pb.get("key"), alias_map=alias_map, dim=dim)
        if eq_ok:
            entry["status"] = "comparable"
            if match_basis:
                entry["match_basis"] = match_basis
                entry["notes"] = f"Values match for '{dim}' via {match_basis} ({pa.get('key')!r} <-> {pb.get('key')!r})."
            elif dim in KEY_COMPARE_DIMENSIONS and pa.get("narrative") and pb.get("narrative") and normalize_str(pa.get("narrative")) != normalize_str(pb.get("narrative")):
                entry["notes"] = f"comparable_key match for '{dim}' despite different narrative wording."
            else:
                entry["notes"] = f"Values match for '{dim}'."
        else:
            entry["status"] = "not_comparable"
            entry["failing_gates"] = [dim]
            entry["notes"] = (
                f"Gate '{dim}' failed: {pa.get('key')!r} vs {pb.get('key')!r}. "
                "Do not pool or rank across this pair on this dimension."
            )
        results.append(entry)
    return results


def overall_pair_status(gate_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Advisory full-scan across ALL active (non-both_unreported) dimensions for a pair."""
    active_rows = [g for g in gate_rows if g.get("status") != "both_unreported"]
    statuses = [g["status"] for g in active_rows]
    failing = []
    for g in active_rows:
        failing.extend(g.get("failing_gates") or [])
    if any(s == "not_comparable" for s in statuses):
        status = "not_comparable"
    elif any(s == "unreported" for s in statuses):
        status = "unreported"
    elif any(s == "comparable_in_subset" for s in statuses):
        status = "comparable_in_subset"
    else:
        status = "comparable"
    return {
        "document_ids": gate_rows[0]["document_ids"] if gate_rows else [],
        "overall_status": status,
        "overall_status_note": "advisory_full_scan; consensus legality uses question required_gate_dimensions",
        "failing_gates": sorted(set(failing)),
        "n_dimensions": len(gate_rows),
        "n_active_dimensions": len(active_rows),
    }


def build_conflict_attribution(gate_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic conflict attribution vector for a pair (answering 'why are they incomparable?')."""
    doc_ids = gate_rows[0]["document_ids"] if gate_rows else []
    diff_dims = []
    gap_dims = []
    matched_dims = []
    both_unrep_dims = []
    for g in gate_rows:
        st = g.get("status")
        dim = g.get("dimension")
        if st == "not_comparable":
            diff_dims.append(
                {
                    "dimension": dim,
                    "values": g.get("compare_keys") or g.get("values"),
                    "provenance": g.get("provenance"),
                }
            )
        elif st == "unreported":
            gap_dims.append({"dimension": dim, "values": g.get("values"), "provenance": g.get("provenance")})
        elif st in {"comparable", "comparable_in_subset"}:
            matched_dims.append(dim)
        elif st == "both_unreported":
            both_unrep_dims.append(dim)

    overall = overall_pair_status(gate_rows)["overall_status"]
    can_pool = overall in {"comparable", "comparable_in_subset"}
    reason = ""
    if not can_pool:
        parts = []
        if diff_dims:
            parts.append("incompatible dimensions: " + ", ".join(d["dimension"] for d in diff_dims))
        if gap_dims:
            parts.append("one-sided unreported dimensions: " + ", ".join(d["dimension"] for d in gap_dims))
        reason = "; ".join(parts)

    return {
        "document_ids": doc_ids,
        "overall_status": overall,
        "pooling_allowed_full_scan": can_pool,
        "pooling_forbidden_reason": reason or None,
        "attributable_conflict_dimensions": diff_dims,
        "unreported_gap_dimensions": gap_dims,
        "matched_dimensions": matched_dims,
        "both_unreported_dimensions": both_unrep_dims,
        "comparable_subset_hint": (
            f"Only direction/subset comparison on matched dimensions ({', '.join(matched_dims)}) may be considered; do not pool raw values."
            if (not can_pool and matched_dims)
            else None
        ),
    }


def detect_illegal_pooling(
    synthesis_entries: List[Dict[str, Any]],
    gate_rows: List[Dict[str, Any]],
    pair_summaries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Question-scoped anti-pooling firewall: rejects numeric pooling/ranking over failing gates."""
    bad: List[Dict[str, Any]] = []
    # Index gate rows by (sorted_pair, dimension)
    row_index: Dict[Tuple[Tuple[str, ...], str], Dict[str, Any]] = {}
    pair_rows: Dict[Tuple[str, ...], List[Dict[str, Any]]] = {}
    for g in gate_rows:
        pk = tuple(sorted(g.get("document_ids") or []))
        dim = str(g.get("dimension") or "")
        if len(pk) >= 2 and dim:
            row_index[(pk, dim)] = g
            pair_rows.setdefault(pk, []).append(g)

    blocked_full = {
        tuple(sorted(p["document_ids"]))
        for p in pair_summaries
        if p.get("overall_status") in {"not_comparable", "unreported"}
    }

    for s in synthesis_entries or []:
        docs = s.get("document_ids") or s.get("pooled_document_ids") or []
        if len(docs) < 2:
            continue
        kind = (s.get("aggregation") or s.get("type") or "").lower()
        is_pool = kind in {"mean", "average", "pool", "pooled", "rank", "ranking", "summary", "aggregate", "weighted_mean"}
        if not is_pool:
            if isinstance(s.get("value"), (int, float)) or isinstance(s.get("pooled_value"), (int, float)):
                kind = "implicit_pool"
                is_pool = True
            else:
                continue

        req_dims = s.get("required_gate_dimensions") or s.get("dimensions") or []
        if isinstance(req_dims, str):
            req_dims = [req_dims]

        for a, b in combinations(docs, 2):
            pk = tuple(sorted((a, b)))
            if req_dims:
                failing = []
                for d in req_dims:
                    row = row_index.get((pk, str(d)))
                    if row is None or row.get("status") in {"not_comparable", "unreported", "both_unreported"}:
                        failing.append(f"{d}:{row.get('status') if row else 'missing'}")
                if failing:
                    bad.append(
                        {
                            "type": "illegal_pooling",
                            "document_ids": list(pk),
                            "aggregation": kind,
                            "failing_dimensions": failing,
                            "entry": s,
                            "detail": f"Attempted {kind} across pair {list(pk)} with failed/unreported required gates: {failing}.",
                        }
                    )
            else:
                if pk in blocked_full:
                    failing = [
                        f"{r['dimension']}:{r['status']}"
                        for r in pair_rows.get(pk, [])
                        if r.get("status") in {"not_comparable", "unreported"}
                    ]
                    bad.append(
                        {
                            "type": "illegal_pooling",
                            "document_ids": list(pk),
                            "aggregation": kind,
                            "failing_dimensions": failing,
                            "entry": s,
                            "detail": f"Attempted {kind} across pair {list(pk)} that failed comparability gates: {failing}.",
                        }
                    )
    return bad


def compact_gate_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Slim a comparability_gate row for result.json (drops narratives/key_sources/key_components/boilerplate)."""
    notes = str(row.get("notes") or "")
    notes = notes.replace(" Do not pool or rank across this pair on this dimension.", "").strip()
    if len(notes) > 180:
        notes = notes[:177] + "..."
    out: Dict[str, Any] = {
        "dimension": row.get("dimension"),
        "document_ids": row.get("document_ids"),
        "status": row.get("status"),
    }
    if row.get("failing_gates"):
        out["failing_gates"] = row["failing_gates"]
    if row.get("subset_condition"):
        out["subset_condition"] = row["subset_condition"]
    if row.get("values"):
        out["values"] = row["values"]
    units = row.get("units")
    if isinstance(units, dict) and any(v not in (None, "") for v in units.values()):
        out["units"] = units
    ck = row.get("compare_keys")
    if isinstance(ck, dict) and any(v not in (None, "") for v in ck.values()) and ck != row.get("values"):
        out["compare_keys"] = ck
    if row.get("unit_conversion"):
        out["unit_conversion"] = row["unit_conversion"]
    if row.get("match_basis"):
        out["match_basis"] = row["match_basis"]
    prov = row.get("provenance")
    if isinstance(prov, dict):
        compact_prov = {}
        for k, v in prov.items():
            if isinstance(v, dict):
                compact_prov[k] = {"paragraph_id": v.get("paragraph_id"), "confidence": v.get("confidence")}
            elif v is not None:
                compact_prov[k] = v
        if compact_prov:
            out["provenance"] = compact_prov
    if notes:
        out["notes"] = notes
    if row.get("warnings"):
        out["warnings"] = row["warnings"]
    return out


def compact_conflict_attribution(att: Dict[str, Any]) -> Dict[str, Any]:
    """Slim a conflict_attribution entry for result.json without losing diagnostic fields."""
    out: Dict[str, Any] = {
        "document_ids": att.get("document_ids"),
        "overall_status": att.get("overall_status"),
        "pooling_allowed_full_scan": att.get("pooling_allowed_full_scan"),
        "attributable_conflict_dimensions": att.get("attributable_conflict_dimensions") or [],
        "unreported_gap_dimensions": att.get("unreported_gap_dimensions") or [],
        "matched_dimensions": att.get("matched_dimensions") or [],
        "both_unreported_dimensions": att.get("both_unreported_dimensions") or [],
    }
    if att.get("pooling_forbidden_reason"):
        out["pooling_forbidden_reason"] = att["pooling_forbidden_reason"]
    if att.get("comparable_subset_hint"):
        out["comparable_subset_hint"] = att["comparable_subset_hint"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Run deterministic comparability gates on extractions")
    ap.add_argument(
        "--extractions",
        type=Path,
        required=True,
        help="JSON file OR directory of per-doc extraction JSON shards",
    )
    ap.add_argument("--workorder", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--synthesis", type=Path, default=None, help="Optional proposed synthesis/pool entries")
    ap.add_argument(
        "--strict-exit",
        action="store_true",
        help="Return exit code 1 when anti-pooling violations are detected (default returns 1 only when --synthesis triggers violation if strict-exit or legacy compat)",
    )
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    records = load_extractions(args.extractions)
    workorder = load_merged_workorder(args.workorder, args.work_dir)
    dimensions, workorder_explicit_dims = merge_gate_dimensions(workorder)

    idx, index_warnings = index_extractions(records)
    # Build corpus-grounded acronym equivalence table from alignment_radar.json + extracted cells
    alias_map: Dict[str, str] = {}
    radar_p = args.work_dir / "alignment_radar.json"
    if radar_p.exists():
        try:
            rad = read_json(radar_p)
            if isinstance(rad, dict) and isinstance(rad.get("corpus_acronyms"), dict):
                alias_map.update({str(k).lower(): str(v).lower() for k, v in rad["corpus_acronyms"].items() if k and v})
        except Exception:
            pass
    alias_map.update(_extract_inline_acronyms(idx))

    entity_ids = sorted(idx.keys())
    gate_rows: List[Dict[str, Any]] = []
    pair_summaries: List[Dict[str, Any]] = []
    conflict_attributions: List[Dict[str, Any]] = []

    for a, b in combinations(entity_ids, 2):
        # Do not compare two arms of the exact same paper as a cross-paper pair unless desired; keep cross-doc pairs only
        da, _ = split_entity_key(a)
        db, _ = split_entity_key(b)
        if da == db:
            continue
        rows = gate_pair(a, b, idx, dimensions, alias_map=alias_map)
        gate_rows.extend(rows)
        pair_summaries.append(overall_pair_status(rows))
        conflict_attributions.append(build_conflict_attribution(rows))

    synthesis_entries: List[Dict[str, Any]] = []
    if args.synthesis and args.synthesis.exists():
        syn = read_json(args.synthesis)
        if isinstance(syn, list):
            synthesis_entries = syn
        elif isinstance(syn, dict):
            synthesis_entries = syn.get("synthesis") or syn.get("pooled") or []

    illegal = detect_illegal_pooling(synthesis_entries, gate_rows, pair_summaries)

    out = {
        "gate_dimensions_used": dimensions,
        "workorder_explicit_dimensions": sorted(workorder_explicit_dims),
        "entities_compared": entity_ids,
        "index_warnings": index_warnings,
        "comparability_gates": gate_rows,
        "pair_summaries": pair_summaries,
        "conflict_attributions": conflict_attributions,
        "anti_pooling_violations": illegal,
        "rule": "Do not merge/average/rank across not_comparable or unreported pairs.",
    }
    out_path = args.work_dir / "comparability_gates.json"
    write_json(out_path, out)
    # Compact reader summary so LLM agents never have to open a multi-MB comparability_gates.json
    summary_path = args.work_dir / "gates_summary.json"
    summary_out = {
        "gate_dimensions_used": dimensions,
        "workorder_explicit_dimensions": sorted(workorder_explicit_dims),
        "entities_compared": entity_ids,
        "n_pairs": len(pair_summaries),
        "index_warnings": index_warnings,
        "anti_pooling_violations": illegal,
        "pair_summaries": pair_summaries,
        "conflict_attributions": [compact_conflict_attribution(a) for a in conflict_attributions[:80]],
        "conflict_attributions_truncated": len(conflict_attributions) > 80,
    }
    write_json(summary_path, summary_out)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "gates_summary": str(summary_path),
                "n_entities": len(entity_ids),
                "n_gate_rows": len(gate_rows),
                "n_pairs": len(pair_summaries),
                "n_index_warnings": len(index_warnings),
                "anti_pooling_violations": len(illegal),
            },
            ensure_ascii=False,
        )
    )
    return 1 if (illegal and args.strict_exit) else 0


if __name__ == "__main__":
    raise SystemExit(main())
