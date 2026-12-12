#!/usr/bin/env python3
"""Deterministic Comparable Clique Partitioning, Safe Within-Subset Quantitative Synthesis,
Four-Class Conflict Root-Cause Taxonomy, Direction/Strength Calibration Audit, and Stratified Sampling Audit.

Python 3 stdlib only. Strictly bounded outputs to keep result.json and comparison_report.md lean.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from common import (
    canonicalize_unit_string,
    convert_value_for_compare,
    default_work_dir,
    ensure_dir,
    load_extractions,
    normalize_str,
    read_json,
    write_json,
)
from comparability_gate import index_extractions, lookup_cell, split_entity_key

_MAX_SUBSETS = 15
_MAX_TAXONOMY = 40
_MAX_DIRECTION_AUDITS = 20
_MAX_SAMPLING_AUDIT = 15

# Caveat patterns in source text that forbid unhedged strong causal/positive claims
_NONSIG_RE = re.compile(
    r"\b(?:p\s*(?:>=|≥|>|=)\s*0?\.(?:0[5-9]|[1-9]\d*)|not\s+statistically\s+significant|no\s+significant\s+(?:difference|effect|improvement|change)|"
    r"did\s+not\s+(?:reach|achieve)\s+(?:statistical\s+)?significance|did\s+not\s+survive\s+(?:fdr|bonferroni|correction)|"
    r"null\s+(?:effect|result|finding))\b",
    re.I,
)
_SIG_PRIMARY_RE = re.compile(
    r"\b(?:p\s*[<≤]\s*0?\.0[0-4]\d*|(?<!not\s)statistically\s+significant)\b",
    re.I,
)
_NARROW_SCOPE_RE = re.compile(
    r"\b(?:in\s+vitro|pilot\s+study|preliminary|exploratory|single[- ]center|small\s+sample|n\s*=\s*[1-9]\b|"
    r"mouse\s+model|animal\s+model|observational\s+only|cannot\s+establish\s+causality)\b",
    re.I,
)
_STRONG_CAUSAL_RE = re.compile(
    r"\b(?:proves?|proved|definitively|universally|always|cures?|causes?\s+significant|superior\s+across\s+all|"
    r"guarantees?|dramatically\s+improves?\s+all|broad[- ]spectrum|clinically\s+effective)\b",
    re.I,
)
_POSITIVE_DIR_SET = {"positive", "increase", "improves", "higher", "effective", "supports"}
_HEDGED_TEXT_RE = re.compile(
    r"\b(?:not\s+significant|non[- ]significant|no\s+significant|p\s*[=>]\s*0?\.(?:0[6-9]|[1-9]\d*)|"
    r"in\s+vitro|pilot|preliminary|limited\s+to|single[- ]center|exploratory|trend|did\s+not\s+survive)\b",
    re.I,
)


def _bron_kerbosch(
    r: Set[str],
    p: Set[str],
    x: Set[str],
    adj: Dict[str, Set[str]],
    cliques: List[List[str]],
    limit: int = 128,
    budget: Optional[List[int]] = None,
) -> None:
    if len(cliques) >= limit:
        return
    if budget is not None:
        if budget[0] <= 0:
            return
        budget[0] -= 1
    if not p and not x:
        if len(r) >= 2:
            cliques.append(sorted(r))
        return
    pivot_pool = p | x
    pivot = max(pivot_pool, key=lambda v: len(adj.get(v, set()) & p)) if pivot_pool else None
    # Descending degree order finds large maximal cliques first (avoids 2-clique exhaustion on 10x3 graphs)
    raw_cands = p - adj.get(pivot, set()) if pivot else p
    candidates = sorted(raw_cands, key=lambda v: (-len(adj.get(v, set()) & p), v))
    for v in candidates:
        nb = adj.get(v, set())
        _bron_kerbosch(r | {v}, p & nb, x & nb, adj, cliques, limit=limit, budget=budget)
        p = p - {v}
        x = x | {v}
        if len(cliques) >= limit or (budget is not None and budget[0] <= 0):
            return


_SUP_TRANS = str.maketrans(
    {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-", "⁺": "+", "−": "-", "–": "-"}
)
_RANGE_OR_CENSORED_RE = re.compile(r"^\s*[<>≤≥]|\d\s*(?:-|–|—|\bto\b)\s*\d", re.I)


def _coercible_float(val: Any) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        raw = val.strip()
        if not raw or _RANGE_OR_CENSORED_RE.search(raw):
            return None
        s = raw.replace(",", "")
        s = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_TRANS), s)
        s = re.sub(r"^[~≈]+\s*", "", s)
        if "±" in s:
            s = s.split("±", 1)[0].strip()
        elif "+/-" in s:
            s = s.split("+/-", 1)[0].strip()
        if s.endswith("%"):
            s = s[:-1].strip()
        m_sci = re.fullmatch(r"(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))", s)
        if m_sci:
            try:
                exp = m_sci.group(2) if m_sci.group(2) is not None else m_sci.group(3)
                return float(m_sci.group(1)) * (10.0 ** int(exp))
            except (ValueError, OverflowError):
                return None
        m = re.fullmatch(r"-?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?", s)
        if m:
            try:
                return float(s)
            except ValueError:
                return None
    return None


_SAMPLE_N_RE = re.compile(r"(?:\bn\s*=\s*|sample\s+size\s*(?:of|=|:)?\s*)(\d{1,7}(?:,\d{3})*)|\b(\d{1,7}(?:,\d{3})*)\s*(?:patients|participants|subjects|students|samples|replicates?|runs?|trials?|cases)\b", re.I)
_ALLOWED_COUNT_UNITS = {"", "n", "count", "patients", "participants", "subjects", "students", "samples", "replicates", "replicate", "runs", "trials", "cases", "studies", "schools", "observations"}


def _parse_sample_size(cell: Optional[Dict[str, Any]]) -> Optional[float]:
    if not isinstance(cell, dict) or cell.get("confidence") == "unreported":
        return None
    u = normalize_str(cell.get("unit"))
    if u and u not in _ALLOWED_COUNT_UNITS:
        return None
    val = cell.get("value")
    if isinstance(val, str) and "%" in val:
        return None
    n = _coercible_float(val)
    if n is not None:
        if n >= 1.0 and abs(n - round(n)) < 1e-6:
            return float(round(n))
        return None
    if isinstance(val, str):
        m = _SAMPLE_N_RE.search(val)
        if m:
            raw = (m.group(1) or m.group(2) or "").replace(",", "")
            try:
                v = float(raw)
                if v >= 1.0 and abs(v - round(v)) < 1e-6:
                    return float(round(v))
            except ValueError:
                return None
    return None


def _entity_metric_and_direction(
    ent: str,
    idx: Dict[str, Dict[str, Dict[str, Any]]],
) -> Dict[str, Any]:
    fields = idx.get(ent, {})
    m_cell = fields.get("metric.metric_value") or fields.get("metric_value") or fields.get("metric.value")
    mn_cell = fields.get("metric.metric_name") or fields.get("metric_name")
    metric_name = normalize_str((mn_cell or {}).get("value"))
    u_cell = lookup_cell(fields, "units")
    unit = None
    if m_cell and m_cell.get("unit") not in (None, "", "unreported"):
        unit = str(m_cell["unit"]).strip()
    elif u_cell:
        u_raw = u_cell.get("unit") if u_cell.get("unit") not in (None, "") else u_cell.get("value")
        if u_raw not in (None, "", "unreported"):
            unit = str(u_raw).strip()
    val = _coercible_float(m_cell.get("value")) if m_cell and m_cell.get("confidence") != "unreported" else None
    dir_cell = fields.get("conclusion.conclusion_direction") or fields.get("conclusion_direction")
    direction = normalize_str(dir_cell.get("value")) if dir_cell and dir_cell.get("confidence") != "unreported" else ""
    n_cell = fields.get("data.sample_size") or fields.get("sample_size")
    sample_n = _parse_sample_size(n_cell)
    return {
        "entity_id": ent,
        "source_document_id": split_entity_key(ent)[0],
        "metric_name": metric_name or None,
        "metric_value": val,
        "unit": unit,
        "sample_size": sample_n,
        "paragraph_id": None if not m_cell else m_cell.get("paragraph_id"),
        "confidence": None if not m_cell else m_cell.get("confidence"),
        "direction": direction or None,
    }


def _align_subset_values(members: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Compute unit-aligned descriptive range, magnitude-contradiction check, and LOO/sample-size sensitivity inside a comparable clique."""
    numeric_members = [m for m in members if m.get("metric_value") is not None]
    if len(numeric_members) < 2:
        return None

    # Choose the most frequent reported unit as canonical target unit
    unit_counts: Dict[str, int] = {}
    unit_raw_map: Dict[str, str] = {}
    for m in numeric_members:
        u = m.get("unit") or ""
        cu = canonicalize_unit_string(u)
        unit_counts[cu] = unit_counts.get(cu, 0) + 1
        unit_raw_map.setdefault(cu, u)
    target_cu = max(unit_counts.keys(), key=lambda k: (unit_counts[k], k))
    target_u = unit_raw_map[target_cu]

    aligned_records: List[Dict[str, Any]] = []
    aligned_vals: List[float] = []
    any_converted = False

    for m in numeric_members:
        val = float(m["metric_value"])
        u = m.get("unit") or ""
        cu = canonicalize_unit_string(u)
        if cu == target_cu or (not target_cu and not cu):
            aligned_vals.append(val)
            aligned_records.append(
                {
                    "entity_id": m["entity_id"],
                    "original_value": val,
                    "original_unit": u or None,
                    "aligned_value": val,
                    "sample_size": m.get("sample_size"),
                    "confidence": m.get("confidence") or "reported",
                    "paragraph_id": m.get("paragraph_id"),
                }
            )
        else:
            conv = convert_value_for_compare(val, u, target_u)
            if not conv or not isinstance(conv.get("converted_value"), (int, float)):
                return None  # Refuse partial/unsafe pooling if any member cannot convert cleanly
            cv = round(float(conv["converted_value"]), 6)
            if not conv.get("units_identical"):
                any_converted = True
            aligned_vals.append(cv)
            aligned_records.append(
                {
                    "entity_id": m["entity_id"],
                    "original_value": val,
                    "original_unit": u,
                    "aligned_value": cv,
                    "sample_size": m.get("sample_size"),
                    "confidence": "inferred" if not conv.get("units_identical") else (m.get("confidence") or "reported"),
                    "paragraph_id": m.get("paragraph_id"),
                }
            )

    mn = min(aligned_vals)
    mx = max(aligned_vals)
    med = round(float(statistics.median(aligned_vals)), 6)
    spread = round(mx - mn, 6)

    # Identify extreme pair for magnitude discrepancy / contradiction audit
    hi_rec = max(aligned_records, key=lambda r: float(r["aligned_value"]))
    lo_rec = min(aligned_records, key=lambda r: float(r["aligned_value"]))
    if mn > 0 and mx > 0:
        ratio: Optional[float] = round(mx / mn, 3)
    elif mn < 0 and mx < 0:
        ratio = round(abs(mn) / abs(mx), 3)
    else:
        ratio = None
    is_pct_scale = target_cu.lower() in {"%", "percent", "pct"}
    is_pval_metric = any(
        any(tok in str(m.get("metric_name") or "").lower() for tok in ("p_val", "pval", "p-val"))
        for m in numeric_members
    )
    magnitude_contradiction = False
    if not is_pval_metric:
        if is_pct_scale and spread >= 25.0:
            magnitude_contradiction = True
        elif mn < 0 < mx and spread >= 0.1:
            magnitude_contradiction = True
        elif (not is_pct_scale) and mn == 0 and mx > 0 and (mx >= 1.0 or spread >= 0.25):
            magnitude_contradiction = True
        elif (not is_pct_scale) and mx == 0 and mn < 0 and (abs(mn) >= 1.0 or spread >= 0.25):
            magnitude_contradiction = True
        elif (not is_pct_scale) and ratio is not None and ratio >= 2.0 and (max(abs(mx), abs(mn)) >= 1.0 or spread >= 0.25):
            magnitude_contradiction = True

    extreme_delta = {
        "high_entity": hi_rec["entity_id"],
        "high_value": hi_rec["aligned_value"],
        "high_paragraph_id": hi_rec.get("paragraph_id"),
        "low_entity": lo_rec["entity_id"],
        "low_value": lo_rec["aligned_value"],
        "low_paragraph_id": lo_rec.get("paragraph_id"),
        "signed_delta": spread,
        "ratio": ratio,
        "unit": target_u or "dimensionless",
        "magnitude_contradiction": magnitude_contradiction,
    }

    # Leave-One-Out (LOO) Sensitivity & Sample-Size-Weighted Skew Audit for k >= 3 valid cliques
    sensitivity: Optional[Dict[str, Any]] = None
    if len(aligned_vals) >= 3:
        qs = statistics.quantiles(aligned_vals, n=4)
        iqr = round(float(qs[2] - qs[0]), 6)
        mean_v = float(statistics.mean(aligned_vals))
        cv_pct = round(100.0 * float(statistics.pstdev(aligned_vals)) / abs(mean_v), 2) if abs(mean_v) > 1e-9 else None
        loo_rows: List[Dict[str, Any]] = []
        influential: List[str] = []
        denom_med = abs(med) if abs(med) > 1e-9 else (spread if spread > 1e-9 else 0.0)
        for idx_i, rec_i in enumerate(aligned_records):
            rem = [v for j, v in enumerate(aligned_vals) if j != idx_i]
            med_wo = round(float(statistics.median(rem)), 6)
            shift_pct = round(100.0 * abs(med_wo - med) / denom_med, 2) if denom_med > 1e-9 else 0.0
            is_inf = shift_pct >= 15.0
            if is_inf:
                influential.append(str(rec_i["entity_id"]))
            loo_rows.append(
                {
                    "omitted_entity": rec_i["entity_id"],
                    "median_without_entity": med_wo,
                    "median_shift_pct": shift_pct,
                    "influential": is_inf,
                }
            )
        loo_rows.sort(key=lambda x: (-x["median_shift_pct"], x["omitted_entity"]))

        n_weighted_check: Optional[Dict[str, Any]] = None
        sized = [r for r in aligned_records if isinstance(r.get("sample_size"), (int, float)) and r["sample_size"] > 0]
        if len(sized) >= 2:
            ns = [float(r["sample_size"]) for r in sized]
            if max(ns) >= 2.0 * min(ns):
                tot_n = sum(ns)
                sized_vals = [float(r["aligned_value"]) for r in sized]
                med_sized = round(float(statistics.median(sized_vals)), 6)
                spread_sized = max(sized_vals) - min(sized_vals)
                w_mean = round(sum(float(r["aligned_value"]) * float(r["sample_size"]) for r in sized) / tot_n, 6)
                denom_s = abs(med_sized) if abs(med_sized) > 1e-9 else (spread_sized if spread_sized > 1e-9 else 0.0)
                skew_pct = round(100.0 * abs(w_mean - med_sized) / denom_s, 2) if denom_s > 1e-9 else 0.0
                n_weighted_check = {
                    "n_studies_with_sample_size": len(sized),
                    "total_sample_size": round(tot_n, 2),
                    "unweighted_median_sized": med_sized,
                    "sample_size_weighted_mean": w_mean,
                    "skew_pct": skew_pct,
                    "small_study_skew_alert": skew_pct >= 15.0,
                }

        sensitivity = {
            "iqr": iqr,
            "cv_pct": cv_pct,
            "influential_studies": influential[:4],
            "leave_one_out": loo_rows[:6],
        }
        if n_weighted_check is not None:
            sensitivity["sample_size_weighted_check"] = n_weighted_check

    out_quant: Dict[str, Any] = {
        "canonical_unit": target_u or "dimensionless",
        "n_numeric_studies": len(aligned_vals),
        "min": mn,
        "median": med,
        "max": mx,
        "range_span": spread,
        "any_unit_converted": any_converted,
        "synthesis_confidence": "inferred" if any_converted else "reported_range",
        "extreme_pair_delta": extreme_delta,
        "values": aligned_records,
    }
    if sensitivity is not None:
        out_quant["clique_sensitivity"] = sensitivity
    return out_quant


def compute_comparable_subsets(
    gates_obj: Dict[str, Any],
    extractions: List[Dict[str, Any]],
    consensus: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Enumerate Maximal Comparable Cliques via Bron-Kerbosch and run safe within-subset quantitative synthesis."""
    gate_rows = gates_obj.get("comparability_gates") or []
    entities = list(gates_obj.get("entities_compared") or [])
    if not entities and gate_rows:
        entities = sorted({str(d) for g in gate_rows for d in (g.get("document_ids") or []) if d})
    idx, _ = index_extractions(extractions)

    # Index gate rows by (sorted_pair, dim)
    row_by_pair_dim: Dict[Tuple[Tuple[str, str], str], Dict[str, Any]] = {}
    pair_active_dims: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for g in gate_rows:
        docs = g.get("document_ids") or []
        dim = str(g.get("dimension") or "")
        if len(docs) == 2 and dim:
            pk = (min(docs[0], docs[1]), max(docs[0], docs[1]))
            row_by_pair_dim[(pk, dim)] = g
            if g.get("status") != "both_unreported":
                pair_active_dims.setdefault(pk, []).append(g)

    # Build scopes to evaluate:
    # 1) "all_active_gates" (strict full-condition comparability)
    # 2) Each distinct required_gate_dimensions set from conditional_consensus (question-scoped subsets!)
    scopes: List[Tuple[str, Optional[List[str]]]] = [("full_active_gates", None)]
    seen_dim_sets: Set[Tuple[str, ...]] = set()
    for c in consensus or []:
        req = sorted({str(d) for d in (c.get("required_gate_dimensions") or []) if d})
        if req and tuple(req) not in seen_dim_sets:
            seen_dim_sets.add(tuple(req))
            qid = str(c.get("question_id") or f"scope_{len(seen_dim_sets)}")
            scopes.append((f"question_scope:{qid}", req))

    # Collect true_contradiction pairs so we NEVER pool/average contradicted pairs into a median!
    # Keep arm-level vs doc-level separate so P1#RhB contradiction NEVER contaminates agreeing P1#MB!
    arm_contra_pairs: Set[Tuple[str, str]] = set()
    doc_contra_pairs: Set[Tuple[str, str]] = set()
    for c in consensus or []:
        if isinstance(c, dict) and c.get("classification") == "true_contradiction":
            docs = [str(d) for d in (c.get("document_ids") or []) if d]
            for a, b in combinations(sorted(docs), 2):
                arm_contra_pairs.add((a, b))
                ba, bb = split_entity_key(a)[0], split_entity_key(b)[0]
                if a == ba and b == bb:
                    doc_contra_pairs.add((min(ba, bb), max(ba, bb)))

    def _is_true_contra(a: str, b: str) -> bool:
        pk = (min(a, b), max(a, b))
        if pk in arm_contra_pairs:
            return True
        ba, bb = split_entity_key(a)[0], split_entity_key(b)[0]
        return (min(ba, bb), max(ba, bb)) in doc_contra_pairs

    subsets: List[Dict[str, Any]] = []
    recorded_cliques: List[Tuple[Tuple[str, ...], Set[str]]] = []

    for scope_name, req_dims in scopes:
        adj: Dict[str, Set[str]] = {e: set() for e in entities}
        for a, b in combinations(entities, 2):
            if split_entity_key(a)[0] == split_entity_key(b)[0]:
                continue
            pk = (min(a, b), max(a, b))
            if req_dims is None:
                active = pair_active_dims.get(pk) or []
                if active and all(r.get("status") in {"comparable", "comparable_in_subset"} for r in active):
                    adj[a].add(b)
                    adj[b].add(a)
            else:
                rows = [row_by_pair_dim.get((pk, d)) for d in req_dims]
                if rows and all(r is not None and r.get("status") in {"comparable", "comparable_in_subset"} for r in rows):
                    adj[a].add(b)
                    adj[b].add(a)

        cliques: List[List[str]] = []
        _bron_kerbosch(set(), set(entities), set(), adj, cliques, limit=128, budget=[5000])
        cliques.sort(key=lambda c: (-len({split_entity_key(x)[0] for x in c}), -len(c), c))

        for clq in cliques:
            base_docs = sorted({split_entity_key(x)[0] for x in clq})
            if len(base_docs) < 2:
                continue
            dims_used = req_dims if req_dims is not None else sorted(
                {
                    r["dimension"]
                    for a, b in combinations(clq, 2)
                    for r in pair_active_dims.get((min(a, b), max(a, b)), [])
                    if r.get("status") in {"comparable", "comparable_in_subset"}
                }
            )
            dims_set = set(dims_used)
            # Deduplicate: skip if exact same member clique is already recorded with a superset of dimensions
            if any(prev_clq == tuple(clq) and dims_set <= prev_dims for prev_clq, prev_dims in recorded_cliques):
                continue
            recorded_cliques.append((tuple(clq), dims_set))

            # Check if ALL active physical/metric/unit/condition gates across every pair in this clique pass (zero not_comparable/unreported)
            all_active_gates_pass = True
            for a, b in combinations(clq, 2):
                if split_entity_key(a)[0] == split_entity_key(b)[0]:
                    continue
                pk = (min(a, b), max(a, b))
                active = pair_active_dims.get(pk) or []
                if not active or any(r.get("status") in {"not_comparable", "unreported"} for r in active):
                    all_active_gates_pass = False
                    break

            has_true_contra = any(_is_true_contra(a, b) for a, b in combinations(clq, 2))

            # Invariant condition signature across clique members
            rep = clq[0]
            sig: Dict[str, Any] = {}
            for d in dims_used:
                cell = lookup_cell(idx.get(rep, {}), d)
                if cell:
                    sig[d] = cell.get("comparable_key") or cell.get("unit") or cell.get("value")

            # Minimal-cut exclusion witness + Counterfactual Harmonization Barrier for every non-member entity
            exclusions: List[Dict[str, Any]] = []
            for other in entities:
                if other in clq or split_entity_key(other)[0] in base_docs:
                    continue
                blocking: List[str] = []
                block_statuses: Dict[str, Set[str]] = {}
                for m in clq:
                    pk = (min(other, m), max(other, m))
                    check_dims = req_dims if req_dims is not None else [r["dimension"] for r in pair_active_dims.get(pk, [])]
                    for d in check_dims:
                        row = row_by_pair_dim.get((pk, d))
                        if row is None or row.get("status") in {"not_comparable", "unreported", "both_unreported"}:
                            st = row.get("status") if row else "missing"
                            tag = f"{d}:{st}"
                            if tag not in blocking:
                                blocking.append(tag)
                            block_statuses.setdefault(d, set()).add(str(st))
                # Classify counterfactual barrier type
                all_sts = {s for ss in block_statuses.values() for s in ss}
                block_dims_sorted = sorted(block_statuses.keys())
                if not block_dims_sorted:
                    b_type = "resolvable_by_author_reporting"
                    if not blocking:
                        blocking = ["all_active_dimensions:both_unreported"]
                    impact = "Reporting missing shared dimensions would enable comparability evaluation."
                elif block_dims_sorted == ["units"] and "not_comparable" in all_sts:
                    b_type = "resolvable_by_unit_conversion"
                    impact = (
                        f"Harmonizing unit scale (if a valid physical conversion factor exists) "
                        f"would expand clique from {len(base_docs)} to {len(base_docs) + 1} studies."
                    )
                elif "not_comparable" in all_sts:
                    b_type = "irreducible_experimental_divergence"
                    impact = f"Cannot be harmonized without new matched experiments ({', '.join(block_dims_sorted[:3])})."
                else:
                    b_type = "resolvable_by_author_reporting"
                    impact = (
                        f"Resolving {len(block_dims_sorted)} reporting gap(s) ({', '.join(block_dims_sorted[:3])}) "
                        f"would expand clique from {len(base_docs)} to {len(base_docs) + 1} studies."
                    )
                exclusions.append(
                    {
                        "entity_id": other,
                        "blocking_gates": blocking[:6],
                        "barrier_type": b_type,
                        "minimum_dimensions_to_harmonize": block_dims_sorted[:6],
                        "counterfactual_impact": impact,
                    }
                )

            # Safe within-subset quantitative synthesis ONLY when ALL active gates pass AND no direction/magnitude contradiction!
            member_info = [_entity_metric_and_direction(e, idx) for e in clq]
            dirs = sorted({m["direction"] for m in member_info if m.get("direction")})
            if not dirs:
                concordance = "unreported"
            elif len(dirs) == 1:
                concordance = f"unanimous_{dirs[0]}"
            else:
                concordance = "divergent_under_matched_conditions"

            quant = None
            quant_suppression: Optional[str] = None
            mag_alert: Optional[Dict[str, Any]] = None
            cand_mag_contra = False
            if not all_active_gates_pass:
                quant_suppression = "qualitative_scope_only_active_condition_gates_failed"
            elif has_true_contra or concordance == "divergent_under_matched_conditions":
                quant_suppression = "true_contradiction_do_not_pool_or_average"
                probe_q = _align_subset_values(member_info)
                if probe_q and isinstance(probe_q.get("extreme_pair_delta"), dict):
                    mag_alert = probe_q["extreme_pair_delta"]
            else:
                cand_q = _align_subset_values(member_info)
                if cand_q and (cand_q.get("extreme_pair_delta") or {}).get("magnitude_contradiction"):
                    cand_mag_contra = True
                    quant_suppression = "matched_condition_magnitude_contradiction_do_not_average"
                    mag_alert = cand_q["extreme_pair_delta"]
                else:
                    quant = cand_q

            entry_sub: Dict[str, Any] = {
                "subset_id": f"subset_{len(subsets) + 1:02d}",
                "scope": scope_name,
                "quantitative_pooling_allowed": bool(
                    all_active_gates_pass
                    and not has_true_contra
                    and concordance != "divergent_under_matched_conditions"
                    and not cand_mag_contra
                ),
                "member_entities": clq,
                "member_documents": base_docs,
                "matched_dimensions": dims_used,
                "shared_condition_signature": sig,
                "direction_concordance": concordance,
                "candidate_true_contradiction": bool(
                    all_active_gates_pass
                    and (has_true_contra or concordance == "divergent_under_matched_conditions" or cand_mag_contra)
                ),
                "candidate_magnitude_contradiction": bool(all_active_gates_pass and cand_mag_contra),
                "within_subset_quantitative_summary": quant,
                "excluded_entities": exclusions[:8],
            }
            if mag_alert:
                entry_sub["magnitude_divergence_alert"] = mag_alert
            if quant_suppression:
                entry_sub["quantitative_pooling_suppressed_reason"] = quant_suppression
            subsets.append(entry_sub)
            if len(subsets) >= _MAX_SUBSETS:
                break
        if len(subsets) >= _MAX_SUBSETS:
            break

    # Cross-clique bridge dimensions (when >= 2 distinct cliques exist)
    bridges: List[Dict[str, Any]] = []
    for s1, s2 in combinations(subsets[:6], 2):
        if set(s1["member_documents"]) == set(s2["member_documents"]):
            continue
        diff_dims: Set[str] = set()
        for a in s1["member_entities"]:
            for b in s2["member_entities"]:
                if split_entity_key(a)[0] == split_entity_key(b)[0]:
                    continue
                pk = (min(a, b), max(a, b))
                for r in pair_active_dims.get(pk, []):
                    if r.get("status") in {"not_comparable", "unreported"}:
                        diff_dims.add(str(r.get("dimension")))
        if diff_dims:
            bridges.append(
                {
                    "between_subsets": [s1["subset_id"], s2["subset_id"]],
                    "cross_subset_pooling_allowed": False,
                    "bridge_dimensions_differing": sorted(diff_dims),
                }
            )

    mag_contra_pairs: Set[Tuple[str, str]] = set()
    for sub in subsets:
        if sub.get("candidate_magnitude_contradiction"):
            ma = sub.get("magnitude_divergence_alert") or {}
            hi_e, lo_e = str(ma.get("high_entity") or ""), str(ma.get("low_entity") or "")
            if hi_e and lo_e and hi_e != lo_e:
                mag_contra_pairs.add((min(hi_e, lo_e), max(hi_e, lo_e)))

    mermaid = build_mermaid_comparability_graph(
        entities, subsets, pair_active_dims, arm_contra_pairs, doc_contra_pairs, mag_contra_pairs=mag_contra_pairs
    )

    return {
        "n_subsets": len(subsets),
        "comparable_subsets": subsets,
        "cross_subset_bridges": bridges[:10],
        "mermaid_comparability_graph": mermaid,
        "_mag_contra_pairs": [list(p) for p in sorted(mag_contra_pairs)],
    }


def _mermaid_safe_id(s: str, prefix: str = "E_") -> str:
    raw = str(s or "")
    clean = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    if clean and clean == raw:
        return prefix + clean
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:6]
    return f"{prefix}{clean}_{h}" if clean else f"{prefix}{h}"


def _mermaid_safe_label(s: str, max_len: int = 44) -> str:
    clean = str(s or "").replace("%%", "%")
    clean = re.sub(r'["<>`|\[\]{}\\;\r\n]+', " ", clean).strip()
    clean = re.sub(r"\s+", " ", clean)
    return (clean[: max_len - 1] + "…") if len(clean) > max_len else clean


def build_mermaid_comparability_graph(
    entities: List[str],
    subsets: List[Dict[str, Any]],
    pair_active_dims: Dict[Tuple[str, str], List[Dict[str, Any]]],
    arm_contra_pairs: Set[Tuple[str, str]],
    doc_contra_pairs: Optional[Set[Tuple[str, str]]] = None,
    mag_contra_pairs: Optional[Set[Tuple[str, str]]] = None,
) -> str:
    """Build a deterministic, syntax-safe Mermaid flowchart LR visualizing comparable cliques & barrier edges."""
    if len(entities) < 2:
        return ""
    doc_c = doc_contra_pairs if doc_contra_pairs is not None else set()
    mag_c = mag_contra_pairs if mag_contra_pairs is not None else set()
    lines = ["flowchart LR"]
    # Prioritize clique members first before alphabetical overflow (cap at 12 nodes for readability)
    ordered_ents: List[str] = []
    for s in subsets[:6]:
        for e in s.get("member_entities") or []:
            if e in entities and e not in ordered_ents:
                ordered_ents.append(e)
    for e in entities:
        if e not in ordered_ents:
            ordered_ents.append(e)
    shown_ents = ordered_ents[:12]

    placed_in_subgraph: Set[str] = set()
    # Place each entity into at most one (its strictest/primary) comparable subgraph so Mermaid never empties an earlier subgraph
    for s in subsets[:6]:
        mems = [e for e in (s.get("member_entities") or []) if e in shown_ents and e not in placed_in_subgraph]
        if len(mems) < 2:
            continue
        sid = _mermaid_safe_id(str(s.get("subset_id") or "subset"), prefix="SG_")
        if s.get("quantitative_pooling_allowed"):
            badge = "poolable"
        elif s.get("candidate_true_contradiction"):
            badge = "matched/contradicted"
        else:
            badge = "qualitative"
        lines.append(f'  subgraph {sid}["{_mermaid_safe_label(str(s.get("subset_id") or "subset") + " (" + badge + ")")}"]')
        for e in mems:
            placed_in_subgraph.add(e)
            lines.append(f'    {_mermaid_safe_id(e)}["{_mermaid_safe_label(e)}"]')
        lines.append("  end")
    for e in shown_ents:
        if e not in placed_in_subgraph:
            lines.append(f'  {_mermaid_safe_id(e)}["{_mermaid_safe_label(e)}"]')

    edge_count = 0
    for a, b in combinations(shown_ents, 2):
        if split_entity_key(a)[0] == split_entity_key(b)[0]:
            continue
        if edge_count >= 18:
            break
        pk = (min(a, b), max(a, b))
        bpk = (min(split_entity_key(a)[0], split_entity_key(b)[0]), max(split_entity_key(a)[0], split_entity_key(b)[0]))
        na, nb = _mermaid_safe_id(a), _mermaid_safe_id(b)
        if pk in arm_contra_pairs or bpk in doc_c:
            lines.append(f'  {na} x--x|"TRUE CONTRADICTION"| {nb}')
            edge_count += 1
            continue
        if pk in mag_c:
            lines.append(f'  {na} x--x|"MAGNITUDE CONTRADICTION"| {nb}')
            edge_count += 1
            continue
        rows = pair_active_dims.get(pk) or []
        if not rows:
            continue
        bad = [str(r["dimension"]) for r in rows if r.get("status") == "not_comparable"]
        gaps = [str(r["dimension"]) for r in rows if r.get("status") == "unreported"]
        if not bad and not gaps:
            lines.append(f'  {na} ===|"comparable"| {nb}')
            edge_count += 1
        elif len(bad) == 1:
            lbl = f"diff: {bad[0]}" + (f"+{len(gaps)}gap" if gaps else "")
            lines.append(f'  {na} -.->|"{_mermaid_safe_label(lbl, 28)}"| {nb}')
            edge_count += 1
        elif len(bad) >= 2:
            lines.append(f'  {na} -.->|"confounded: {_mermaid_safe_label(",".join(bad[:2]), 26)}"| {nb}')
            edge_count += 1
        elif gaps:
            extra = f"+{len(gaps) - 2}" if len(gaps) > 2 else ""
            lines.append(f'  {na} -.->|"gap: {_mermaid_safe_label(",".join(gaps[:2]) + extra, 26)}"| {nb}')
            edge_count += 1
    return "\n".join(lines) if edge_count > 0 else ""


def classify_conflict_taxonomy(
    gates_obj: Dict[str, Any],
    consensus: Optional[List[Dict[str, Any]]] = None,
    mag_contra_pairs: Optional[Set[Tuple[str, ...]]] = None,
) -> List[Dict[str, Any]]:
    """Classify each pair into a 5-class actionable Conflict Root-Cause Taxonomy."""
    gate_rows = gates_obj.get("comparability_gates") or []
    attributions = gates_obj.get("conflict_attributions") or []
    mag_c = {tuple(sorted(p)) for p in (mag_contra_pairs or [])}

    # Check if pair had an active unit_conversion
    unit_conv_pairs: Set[Tuple[str, ...]] = set()
    for g in gate_rows:
        if g.get("unit_conversion") and g.get("status") == "comparable":
            unit_conv_pairs.add(tuple(sorted(g.get("document_ids") or [])))

    # Map pairs mentioned in true_contradiction consensus entries (arm-isolated!)
    arm_contra_pairs: Set[Tuple[str, ...]] = set()
    doc_contra_pairs: Set[Tuple[str, ...]] = set()
    for c in consensus or []:
        if c.get("classification") == "true_contradiction":
            docs = [str(d) for d in (c.get("document_ids") or []) if d]
            for a, b in combinations(sorted(docs), 2):
                arm_contra_pairs.add((a, b))
                ba, bb = split_entity_key(a)[0], split_entity_key(b)[0]
                if a == ba and b == bb:
                    doc_contra_pairs.add(tuple(sorted((ba, bb))))

    out: List[Dict[str, Any]] = []
    for att in attributions[:_MAX_TAXONOMY]:
        docs = list(att.get("document_ids") or [])
        pk = tuple(sorted(docs))
        base_pk = tuple(sorted(split_entity_key(d)[0] for d in docs))
        diffs = [d["dimension"] for d in (att.get("attributable_conflict_dimensions") or []) if isinstance(d, dict)]
        gaps = [d["dimension"] for d in (att.get("unreported_gap_dimensions") or []) if isinstance(d, dict)]
        overall = att.get("overall_status")

        if len(diffs) >= 2:
            root_cause = "multi_factor_confounded"
            attributable = False
            action = (
                f"{len(diffs)} design dimensions differ simultaneously ({', '.join(diffs)}); "
                "outcome disagreement is confounded and CANNOT be attributed to a single variable."
            )
        elif len(diffs) == 1:
            root_cause = "single_factor_design_divergence"
            attributable = True
            action = (
                f"Primary design divergence on '{diffs[0]}'"
                + (f" (plus reporting gap on {', '.join(gaps)})" if gaps else "")
                + "; classify as false_conflict and do not pool across this dimension."
            )
        elif pk in arm_contra_pairs or base_pk in doc_contra_pairs:
            root_cause = "matched_condition_true_contradiction"
            attributable = False
            action = (
                "Declared required conditions match, yet outcomes contradict; investigate unmeasured confounders "
                "(e.g., protocol implementation details, measurement calibration, or hidden subgroup differences)."
            )
        elif pk in mag_c:
            root_cause = "matched_condition_magnitude_contradiction"
            attributable = False
            action = (
                "Declared required conditions match and directions agree, yet numeric magnitudes diverge sharply; "
                "do not average and audit protocol implementation, calibration, or subgroup heterogeneity."
            )
        elif len(gaps) == 1:
            root_cause = "single_reporting_gap"
            attributable = False
            action = (
                f"Resolvable 1-field reporting gap on '{gaps[0]}'; verify original Methods/Supplement "
                "or contact authors before pooling."
            )
        elif len(gaps) >= 2:
            root_cause = "multi_reporting_gap"
            attributable = False
            action = f"Multiple reporting gaps ({', '.join(gaps)}) block comparability; mark unreported_or_unknowable."
        elif pk in unit_conv_pairs:
            root_cause = "unit_scale_artifact"
            attributable = True
            action = "Apparent numeric difference resolved by deterministic unit conversion; safe to compare on aligned units."
        else:
            root_cause = "comparable_aligned"
            attributable = True
            action = f"Active gates aligned ({overall}); quantitative comparison permitted within this scope."

        out.append(
            {
                "document_ids": docs,
                "root_cause_class": root_cause,
                "uniquely_attributable": attributable,
                "differing_dimensions": diffs,
                "reporting_gap_dimensions": gaps,
                "verification_action": action,
            }
        )
    return out


def audit_direction_and_strength(
    extractions: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Detect misread conclusion direction or overstated causal strength vs statistical caveats in source paragraphs."""
    by_doc = (para_map or {}).get("by_document") or {}
    findings: List[Dict[str, Any]] = []
    seen = set()

    for cell in extractions:
        fp = str(cell.get("field_path") or "")
        doc = str(cell.get("source_document_id") or "")
        pid = str(cell.get("paragraph_id") or "")
        val = str(cell.get("value") or "")
        if not doc or not pid or not val:
            continue
        para_text = str(((by_doc.get(doc) or {}).get(pid) or {}).get("text") or "")
        if not para_text:
            continue

        # 1. Direction mismatch: labeled positive/effective when cited paragraph reports non-significance / null effect
        # Skip if the same paragraph also explicitly reports a statistically significant primary endpoint (e.g., p < 0.001 + non-sig control)
        if fp.endswith("conclusion_direction") and normalize_str(val) in _POSITIVE_DIR_SET:
            m_ns = _NONSIG_RE.search(para_text)
            if m_ns and not _SIG_PRIMARY_RE.search(para_text) and (doc, pid, "direction_vs_nonsignificant") not in seen:
                seen.add((doc, pid, "direction_vs_nonsignificant"))
                findings.append(
                    {
                        "type": "direction_vs_nonsignificant_caveat",
                        "source_document_id": doc,
                        "paragraph_id": pid,
                        "field_path": fp,
                        "recorded_value": val,
                        "source_caveat": m_ns.group(0),
                        "detail": (
                            f"Recorded positive direction {val!r} on {doc} [§{pid}], but cited paragraph contains "
                            f"non-significance caveat {m_ns.group(0)!r}; verify direction is not overstated."
                        ),
                    }
                )

        # 2. Strength inflation: strong causal/universal wording in author_claim or main_conclusion while source has narrow/non-sig caveat
        if fp.endswith(("main_conclusion", "evidence_backed_claim")) and _STRONG_CAUSAL_RE.search(val):
            m_cav = _NONSIG_RE.search(para_text) or _NARROW_SCOPE_RE.search(para_text)
            if m_cav and not _HEDGED_TEXT_RE.search(val) and (doc, pid, "strength_inflation") not in seen:
                seen.add((doc, pid, "strength_inflation"))
                findings.append(
                    {
                        "type": "claim_strength_overstated",
                        "source_document_id": doc,
                        "paragraph_id": pid,
                        "field_path": fp,
                        "recorded_value": val[:160],
                        "source_caveat": m_cav.group(0),
                        "detail": (
                            f"Strong wording in {fp} drops source boundary/caveat {m_cav.group(0)!r} in {doc} [§{pid}]."
                        ),
                    }
                )
        if len(findings) >= _MAX_DIRECTION_AUDITS:
            break
    return findings


def build_sampling_audit(
    extractions: List[Dict[str, Any]],
    gates_obj: Dict[str, Any],
    consensus: Optional[List[Dict[str, Any]]] = None,
    prov_obj: Optional[Dict[str, Any]] = None,
    para_map: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Build a deterministic stratified spot-check audit pack (<=15 items) with exact char_span for rapid human verification."""
    by_doc = (para_map or {}).get("by_document") or {}
    cell_spans = (prov_obj or {}).get("cell_spans") or {}
    samples: List[Dict[str, Any]] = []
    seen = set()

    def _add(priority: str, doc: str, pid: str, ref: str, val: Any, quote: Optional[str]) -> None:
        if len(samples) >= _MAX_SAMPLING_AUDIT:
            return
        base_doc = split_entity_key(doc)[0]
        key = (base_doc, pid, ref)
        if not base_doc or not pid or key in seen:
            return
        seen.add(key)
        para_text = str(((by_doc.get(base_doc) or {}).get(pid) or {}).get("text") or "")
        span = cell_spans.get(f"{base_doc}|{pid}|{ref}")
        if span is None and quote and para_text:
            pos = para_text.lower().find(str(quote).strip().lower()[:60])
            if pos != -1:
                span = [pos, min(len(para_text), pos + len(str(quote).strip()))]
        snippet = (
            para_text[span[0] : min(len(para_text), span[1] + 20)]
            if (isinstance(span, list) and len(span) == 2 and para_text)
            else (str(quote or para_text)[:140])
        )
        samples.append(
            {
                "stratum": priority,
                "source_document_id": base_doc,
                "paragraph_id": pid,
                "ref": ref,
                "recorded_value": val if not isinstance(val, (dict, list)) else str(val)[:100],
                "char_span": span,
                "source_snippet": snippet.replace("\n", " ").strip()[:160],
            }
        )

    # Stratum 1: High-risk consensus items (true_contradiction & citation_distortion)
    for c in consensus or []:
        cls = c.get("classification")
        if cls in {"true_contradiction", "citation_distortion"}:
            qid = str(c.get("question_id") or "Q")
            for ev in (c.get("evidence") or [])[:2]:
                _add(cls, str(ev.get("source_document_id") or ""), str(ev.get("paragraph_id") or ""), qid, cls, ev.get("quote_or_locator"))

    # Stratum 2: Unit conversions & inferred numeric cells
    for g in gates_obj.get("comparability_gates") or []:
        if g.get("unit_conversion"):
            prov = g.get("provenance") or {}
            for ent, prec in prov.items():
                if isinstance(prec, dict) and prec.get("paragraph_id"):
                    _add(
                        "unit_conversion",
                        ent,
                        str(prec["paragraph_id"]),
                        f"gate:{g.get('dimension')}",
                        (g.get("unit_conversion") or {}).get("converted_value"),
                        None,
                    )
                    break

    # Stratum 3: Overbroad claims & inferred cells
    for c in extractions:
        fp = str(c.get("field_path") or "")
        if fp.endswith("claim_overbroad") and str(c.get("value") or "").lower() in {"yes", "true"}:
            _add("claim_overbroad", str(c.get("source_document_id") or ""), str(c.get("paragraph_id") or ""), fp, c.get("value"), c.get("quote_or_locator"))
        elif c.get("confidence") == "inferred":
            _add("inferred_cell", str(c.get("source_document_id") or ""), str(c.get("paragraph_id") or ""), fp, c.get("value"), c.get("quote_or_locator"))

    # Stratum 4: Stratified reported numeric cells across every document
    docs_covered: Set[str] = set()
    for c in extractions:
        if c.get("confidence") == "reported" and _coercible_float(c.get("value")) is not None:
            doc = str(c.get("source_document_id") or "")
            if doc not in docs_covered:
                docs_covered.add(doc)
                _add("stratified_reported_numeric", doc, str(c.get("paragraph_id") or ""), str(c.get("field_path") or ""), c.get("value"), c.get("quote_or_locator"))

    return samples


_EP_NULL_RE = re.compile(
    r"\b(?:no\s+(?:statistically\s+)?significant|not\s+statistically\s+significant|did\s+not\s+(?:improve|differ|reach|survive)|null\s+(?:effect|result)|p\s*(?:>=|≥|>|=)\s*0?\.(?:0[5-9]|[1-9]\d*))\b|(?:无显著差异|未达到统计学显著|不显著)",
    re.I,
)
_EP_HEDGE_RE = re.compile(
    r"\b(?:in\s+vitro|ex\s+vivo|pilot|preliminary|exploratory|small\s+sample|single[- ]center|cross[- ]sectional|retrospective|cannot\s+establish\s+causality|only\s+(?:in|for|under|tested)|restricted\s+to|limited\s+to|confined\s+to|not\s+established|unreplicated|no\s+toc)\b|"
    r"(?:仅在体外|探索性|初步|样本量较小|单中心|横断面|无法确立因果|仅适用于)",
    re.I,
)
_EP_BOOST_RE = re.compile(
    r"\b(?:universal(?:ly)?|broad[- ]spectrum|broadly\s+effective|definitively|proves?|proved|clinically\s+effective|generalizes?\s+across|"
    r"nearly\s+complete\s+mineralization|superior\s+across\s+all|all\s+organic\s+dyes|"
    r"(?:effective|works?|applies?|degrades?|removes?|active|valid)\s+(?:for|across|in|against)\s+all\s+(?:dyes|patients|datasets|conditions|populations|cases))\b|"
    r"(?:普遍有效|全面有效|确立了因果|完全矿化|普适|对所有[^\n，。；]{1,12}(?:有效|适用|降解)|所有(?:染料|患者|条件|人群|数据集)均(?:有效|适用|显著))",
    re.I,
)
_EP_NEG_PREFIX_RE = re.compile(
    r"(?:\b(?:not|no|never|cannot|can't|did\s+not|does\s+not|do\s+not|failed\s+to|unable\s+to|without|neither|nor)\b|(?:未|并非|不能|没有|不足以|并未|并不))\s*$",
    re.I,
)
_EP_LABELS = {
    0: "L0_null_or_inconclusive",
    1: "L1_bounded_exploratory",
    2: "L2_conditional_empirical",
    3: "L3_universal_or_causal_boost",
}


def _has_unnegated_boost(text: str) -> bool:
    for m in _EP_BOOST_RE.finditer(text):
        prefix = text[max(0, m.start() - 32) : m.start()]
        # Split on clause punctuation so negation in an earlier clause does not mask a later boost
        tail_clause = re.split(r"[.;!?。；！？,，]", prefix)[-1]
        if not _EP_NEG_PREFIX_RE.search(tail_clause) and not re.search(
            r"\b(?:not|no|never|cannot|can't|did\s+not|does\s+not|do\s+not|failed\s+to|unable\s+to)\b|(?:未|并非|不能|没有|不足以|并未|并不)",
            tail_clause,
            re.I,
        ):
            return True
    return False


def classify_epistemic_strength(text: str) -> Tuple[int, str]:
    """Deterministic 4-level epistemic strength classifier (L0 null -> L1 bounded -> L2 conditional -> L3 universal boost)."""
    s = str(text or "").strip()
    if not s:
        return 2, _EP_LABELS[2]
    has_boost = _has_unnegated_boost(s)
    has_hedge = bool(_EP_HEDGE_RE.search(s))
    has_null = bool(_EP_NULL_RE.search(s))
    if has_boost and not has_hedge:
        return 3, _EP_LABELS[3]
    if has_null and not has_boost:
        return 0, _EP_LABELS[0]
    if has_hedge:
        return 1, _EP_LABELS[1]
    return 2, _EP_LABELS[2]


def build_epistemic_calibration(
    extractions: List[Dict[str, Any]],
    citation_audits: Optional[List[Dict[str, Any]]] = None,
    consensus: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute intra-paper Claim-Evidence Calibration & cross-paper Telephone-Game Hedge-Decay Audit."""
    idx, _ = index_extractions(extractions)
    intra_rows: List[Dict[str, Any]] = []
    for ent, fields in sorted(idx.items()):
        ac_cell = fields.get("author_claim") or fields.get("claim.author_claim")
        ev_cell = fields.get("evidence_backed_claim") or fields.get("claim.evidence_backed_claim")
        ov_cell = fields.get("claim_overbroad") or fields.get("claim.claim_overbroad")
        ac_txt = str((ac_cell or {}).get("value") or "").strip()
        ev_txt = str((ev_cell or {}).get("value") or "").strip()
        flagged_ov = bool(ov_cell and str(ov_cell.get("value") or "").strip().lower() in {"yes", "true"})
        # Require both author_claim and evidence_backed_claim (or explicit claim_overbroad=yes) to avoid spurious delta on missing text
        if not ((ac_txt and ev_txt) or flagged_ov):
            continue
        la, la_lbl = classify_epistemic_strength(ac_txt or ev_txt)
        le, le_lbl = classify_epistemic_strength(ev_txt or ac_txt)
        delta = max(0, la - le) if (ac_txt and ev_txt) else 0
        if flagged_ov and delta == 0:
            delta = 1
        intra_rows.append(
            {
                "entity_id": ent,
                "source_document_id": split_entity_key(ent)[0],
                "paragraph_id": (ac_cell or ev_cell or ov_cell or {}).get("paragraph_id"),
                "author_claim_level": la,
                "author_claim_label": la_lbl,
                "evidence_backed_level": le,
                "evidence_backed_label": le_lbl,
                "self_inflation_delta": delta,
                "calibrated": (delta == 0 and not flagged_ov),
            }
        )

    decay_rows: List[Dict[str, Any]] = []
    seen_links: Set[Tuple[str, str, str]] = set()
    seen_doc_pairs: Set[Tuple[str, str]] = set()
    for c in citation_audits or []:
        if not isinstance(c, dict):
            continue
        d_citing = str(c.get("citing_document_id") or "")
        p_citing = str(c.get("citing_paragraph_id") or "")
        d_cited = str(c.get("cited_document_id") or "")
        k = (d_citing, p_citing, d_cited)
        if k in seen_links:
            continue
        seen_links.add(k)
        if d_citing and d_cited:
            seen_doc_pairs.add((min(d_citing, d_cited), max(d_citing, d_cited)))
        l_cited, lbl_cited = classify_epistemic_strength(str(c.get("cited_excerpt") or ""))
        l_citing, lbl_citing = classify_epistemic_strength(str(c.get("citing_sentence") or ""))
        drift = l_citing - l_cited
        sigs = list(c.get("distortion_signals") or [])
        decay_rows.append(
            {
                "citing_document_id": d_citing,
                "citing_paragraph_id": p_citing,
                "cited_document_id": d_cited,
                "cited_paragraph_id": c.get("cited_paragraph_id"),
                "original_level": l_cited,
                "original_label": lbl_cited,
                "citing_level": l_citing,
                "citing_label": lbl_citing,
                "telephone_game_delta": drift,
                "distortion_signals": sigs,
                "hedge_decay_detected": bool(drift >= 1 or sigs),
            }
        )

    # Capture manually verified citation_distortion consensus entries ONLY if doc pair wasn't already audited above
    for cs in consensus or []:
        if not isinstance(cs, dict) or cs.get("classification") != "citation_distortion":
            continue
        evs = [e for e in (cs.get("evidence") or []) if isinstance(e, dict) and e.get("source_document_id")]
        if len(evs) < 2:
            continue
        e0 = evs[0]
        d0, p0 = str(e0.get("source_document_id") or ""), str(e0.get("paragraph_id") or "")
        e1 = next((e for e in evs[1:] if str(e.get("source_document_id") or "") != d0), None)
        if e1 is None:
            continue
        d1, p1 = str(e1.get("source_document_id") or ""), str(e1.get("paragraph_id") or "")
        pair_key = (min(d0, d1), max(d0, d1))
        if pair_key in seen_doc_pairs:
            continue
        seen_doc_pairs.add(pair_key)
        q0 = str(e0.get("quote_or_locator") or "")
        q1 = str(e1.get("quote_or_locator") or "")
        l0, lbl0 = classify_epistemic_strength(q0)
        l1, lbl1 = classify_epistemic_strength(q1)
        # Orient citing vs cited honestly: if e1 references d0 or carries strictly higher epistemic strength, e1 is citing e0
        e1_mentions_d0 = bool(d0 and d0.lower() in q1.lower())
        e0_mentions_d1 = bool(d1 and d1.lower() in q0.lower())
        if (e1_mentions_d0 and not e0_mentions_d1) or (l1 > l0 and not e0_mentions_d1):
            c_doc, c_pid, c_lvl, c_lbl = d1, p1, l1, lbl1
            o_doc, o_pid, o_lvl, o_lbl = d0, p0, l0, lbl0
        else:
            c_doc, c_pid, c_lvl, c_lbl = d0, p0, l0, lbl0
            o_doc, o_pid, o_lvl, o_lbl = d1, p1, l1, lbl1
        drift = c_lvl - o_lvl
        decay_rows.append(
            {
                "citing_document_id": c_doc,
                "citing_paragraph_id": c_pid,
                "cited_document_id": o_doc,
                "cited_paragraph_id": o_pid,
                "original_level": o_lvl,
                "original_label": o_lbl,
                "citing_level": c_lvl,
                "citing_label": c_lbl,
                "telephone_game_delta": drift,
                "distortion_signals": ["consensus_verified_citation_distortion"],
                "hedge_decay_detected": True,
            }
        )

    decay_rows.sort(key=lambda r: (0 if r["hedge_decay_detected"] else 1, -r["telephone_game_delta"], str(r.get("citing_document_id") or "")))
    return {
        "scale_definition": _EP_LABELS,
        "summary": {
            "n_entities_calibrated": len(intra_rows),
            "n_self_inflated_entities": sum(1 for r in intra_rows if not r["calibrated"]),
            "n_citation_links_audited": len(decay_rows),
            "n_hedge_decay_links": sum(1 for r in decay_rows if r["hedge_decay_detected"]),
            "max_telephone_game_delta": max((r["telephone_game_delta"] for r in decay_rows), default=0),
        },
        "intra_paper_overclaim": intra_rows[:20],
        "cross_paper_hedge_decay": decay_rows[:12],
    }


def build_replication_blueprint(
    subset_res: Dict[str, Any],
    taxonomy: List[Dict[str, Any]],
    citation_audits: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Synthesize a deterministic, 4-priority Next-Experiment & Resolution Blueprint grounded strictly in gates & barriers."""
    actions: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, str]] = set()

    def _push(priority: str, action_type: str, targets: List[str], fixed_dims: List[str], target_dims: List[str], expected_gain: str, protocol: str) -> None:
        if len(actions) >= 10:
            return
        k = (action_type, "|".join(sorted(targets)) + ":" + ",".join(sorted(target_dims)))
        if k in seen_keys:
            return
        seen_keys.add(k)
        actions.append(
            {
                "priority": priority,
                "action_type": action_type,
                "target_entities": targets,
                "hold_constant_dimensions": fixed_dims[:8],
                "target_dimensions_or_gaps": target_dims[:6],
                "expected_impact": expected_gain,
                "recommended_protocol": protocol,
            }
        )

    # P1: Matched-condition contradictions ONLY on full-active-gate subsets (never qualitative subsets with failed condition gates!)
    for sub in subset_res.get("comparable_subsets") or []:
        if str(sub.get("quantitative_pooling_suppressed_reason") or "").startswith("qualitative_scope_only"):
            continue
        if sub.get("candidate_true_contradiction") or sub.get("candidate_magnitude_contradiction"):
            mems = list(sub.get("member_entities") or sub.get("member_documents") or [])
            matched = list(sub.get("matched_dimensions") or [])
            ma = sub.get("magnitude_divergence_alert") or {}
            span_txt = (
                f" ({ma.get('low_value')} vs {ma.get('high_value')} {ma.get('unit')}, Δ={ma.get('signed_delta')})"
                if ma.get("high_value") is not None
                else ""
            )
            _push(
                "P1_critical",
                "resolve_matched_condition_contradiction",
                mems,
                matched,
                ["unmeasured_confounders", "calibration_and_controls"],
                f"Adjudicate conflicting outcomes{span_txt} under matched declared conditions.",
                f"Replicate while holding {', '.join(matched[:5]) or 'declared gates'} constant and explicitly auditing measurement/instrument calibration, protocol implementation fidelity, random seeds, or unreported subgroup covariates.",
            )

    # P2: Zero-experiment author-reporting / unit-harmonization clique expansions
    for sub in subset_res.get("comparable_subsets") or []:
        mems = list(sub.get("member_entities") or sub.get("member_documents") or [])
        matched = list(sub.get("matched_dimensions") or [])
        for ex in sub.get("excluded_entities") or []:
            bt = ex.get("barrier_type")
            if bt in {"resolvable_by_author_reporting", "resolvable_by_unit_conversion"}:
                dims = list(ex.get("minimum_dimensions_to_harmonize") or [])
                _push(
                    "P2_low_cost_harmonization",
                    "author_reporting_or_unit_harmonization",
                    [str(ex.get("entity_id") or ""), *mems[:2]],
                    matched,
                    dims,
                    str(ex.get("counterfactual_impact") or f"Expand clique from {len(mems)} to {len(mems) + 1} studies without new experiments."),
                    f"Request or verify missing/unaligned {', '.join(dims[:3]) or 'shared dimensions'} from Methods/Supplement for {ex.get('entity_id')}.",
                )

    # P3: Minimal 1-factor bridge experiments separating distinct cliques or pairs
    for t in taxonomy or []:
        if t.get("root_cause_class") == "single_factor_design_divergence":
            docs = list(t.get("document_ids") or [])
            diffs = list(t.get("differing_dimensions") or [])
            if len(diffs) == 1:
                _push(
                    "P3_bridge_experiment",
                    "minimal_1_factor_bridge_experiment",
                    docs,
                    ["all_other_active_gate_dimensions"],
                    diffs,
                    f"Directly bridge {' vs '.join(docs)} by isolating the single differing factor '{diffs[0]}'.",
                    f"Run a controlled paired arm varying ONLY '{diffs[0]}' across the two settings while holding all matched protocol/metric/unit dimensions fixed.",
                )

    # P4: Citation-record verification / errata for detected in-corpus distortions
    for c in citation_audits or []:
        sigs = list(c.get("distortion_signals") or [])
        if sigs:
            _push(
                "P4_record_integrity",
                "citation_fidelity_verification",
                [str(c.get("citing_document_id") or ""), str(c.get("cited_document_id") or "")],
                [],
                sigs,
                f"Prevent downstream propagation of {', '.join(sigs)} from {c.get('citing_document_id')} §{c.get('citing_paragraph_id')}.",
                f"Cross-check {c.get('citing_document_id')} [§{c.get('citing_paragraph_id')}] against original {c.get('cited_document_id')} [§{c.get('cited_paragraph_id')}] and restore original scope/caveats.",
            )

    return actions


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute comparable cliques, LOO sensitivity, epistemic calibration, resolution blueprint & sampling audit")
    ap.add_argument("--extractions", type=Path, required=True)
    ap.add_argument("--gates", type=Path, required=True)
    ap.add_argument("--consensus", type=Path, default=None)
    ap.add_argument("--provenance", type=Path, default=None)
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    records = load_extractions(args.extractions)
    gates_obj = read_json(args.gates)
    consensus: List[Dict[str, Any]] = []
    if args.consensus and args.consensus.exists():
        raw_c = read_json(args.consensus)
        if isinstance(raw_c, dict):
            consensus = raw_c.get("conditional_consensus") or raw_c.get("consensus") or []
        elif isinstance(raw_c, list):
            consensus = raw_c

    prov_obj = read_json(args.provenance) if args.provenance and args.provenance.exists() else None
    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    para_map = read_json(pmap_path) if pmap_path.exists() else None
    radar_p = args.work_dir / "alignment_radar.json"
    radar_obj = read_json(radar_p) if radar_p.exists() else {}
    citation_audits = radar_obj.get("citation_fidelity_audit") or [] if isinstance(radar_obj, dict) else []

    subset_res = compute_comparable_subsets(gates_obj, records, consensus)
    mag_pairs = {tuple(p) for p in (subset_res.pop("_mag_contra_pairs", None) or [])}
    taxonomy = classify_conflict_taxonomy(gates_obj, consensus, mag_contra_pairs=mag_pairs)
    dir_audit = audit_direction_and_strength(records, para_map)
    sampling = build_sampling_audit(records, gates_obj, consensus, prov_obj, para_map)
    epistemic = build_epistemic_calibration(records, citation_audits=citation_audits, consensus=consensus)
    blueprint = build_replication_blueprint(subset_res, taxonomy, citation_audits=citation_audits)

    out = {
        **subset_res,
        "conflict_taxonomy": taxonomy,
        "direction_strength_audit": dir_audit,
        "sampling_audit": sampling,
        "epistemic_calibration": epistemic,
        "replication_blueprint": blueprint,
    }
    out_path = args.work_dir / "subset_synthesis.json"
    write_json(out_path, out)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "n_comparable_subsets": len(out["comparable_subsets"]),
                "n_conflict_taxonomy": len(taxonomy),
                "n_direction_strength_warnings": len(dir_audit),
                "n_sampling_audit_items": len(sampling),
                "n_hedge_decay_links": epistemic["summary"]["n_hedge_decay_links"],
                "n_blueprint_actions": len(blueprint),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
