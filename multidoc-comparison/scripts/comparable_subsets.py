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


def _entity_metric_and_direction(
    ent: str,
    idx: Dict[str, Dict[str, Dict[str, Any]]],
) -> Dict[str, Any]:
    fields = idx.get(ent, {})
    m_cell = fields.get("metric.metric_value") or fields.get("metric_value") or fields.get("metric.value")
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
    return {
        "entity_id": ent,
        "source_document_id": split_entity_key(ent)[0],
        "metric_value": val,
        "unit": unit,
        "paragraph_id": None if not m_cell else m_cell.get("paragraph_id"),
        "confidence": None if not m_cell else m_cell.get("confidence"),
        "direction": direction or None,
    }


def _align_subset_values(members: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Compute unit-aligned descriptive range ONLY inside a verified comparable clique."""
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
                    "confidence": "inferred" if not conv.get("units_identical") else (m.get("confidence") or "reported"),
                    "paragraph_id": m.get("paragraph_id"),
                }
            )

    mn = min(aligned_vals)
    mx = max(aligned_vals)
    med = round(float(statistics.median(aligned_vals)), 6)
    spread = round(mx - mn, 6)
    return {
        "canonical_unit": target_u or "dimensionless",
        "n_numeric_studies": len(aligned_vals),
        "min": mn,
        "median": med,
        "max": mx,
        "range_span": spread,
        "any_unit_converted": any_converted,
        "synthesis_confidence": "inferred" if any_converted else "reported_range",
        "values": aligned_records,
    }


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

            # Safe within-subset quantitative synthesis ONLY when ALL active gates pass AND not contradicted!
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
            if not all_active_gates_pass:
                quant_suppression = "qualitative_scope_only_active_condition_gates_failed"
            elif has_true_contra or concordance == "divergent_under_matched_conditions":
                quant_suppression = "true_contradiction_do_not_pool_or_average"
            else:
                quant = _align_subset_values(member_info)

            entry_sub: Dict[str, Any] = {
                "subset_id": f"subset_{len(subsets) + 1:02d}",
                "scope": scope_name,
                "quantitative_pooling_allowed": bool(all_active_gates_pass and not has_true_contra and concordance != "divergent_under_matched_conditions"),
                "member_entities": clq,
                "member_documents": base_docs,
                "matched_dimensions": dims_used,
                "shared_condition_signature": sig,
                "direction_concordance": concordance,
                "candidate_true_contradiction": bool(has_true_contra or concordance == "divergent_under_matched_conditions"),
                "within_subset_quantitative_summary": quant,
                "excluded_entities": exclusions[:8],
            }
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

    mermaid = build_mermaid_comparability_graph(entities, subsets, pair_active_dims, arm_contra_pairs, doc_contra_pairs)

    return {
        "n_subsets": len(subsets),
        "comparable_subsets": subsets,
        "cross_subset_bridges": bridges[:10],
        "mermaid_comparability_graph": mermaid,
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
) -> str:
    """Build a deterministic, syntax-safe Mermaid flowchart LR visualizing comparable cliques & barrier edges."""
    if len(entities) < 2:
        return ""
    doc_c = doc_contra_pairs if doc_contra_pairs is not None else set()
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
) -> List[Dict[str, Any]]:
    """Classify each pair into a 4-class actionable Conflict Root-Cause Taxonomy."""
    gate_rows = gates_obj.get("comparability_gates") or []
    attributions = gates_obj.get("conflict_attributions") or []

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


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute comparable cliques, conflict taxonomy, direction audit & sampling audit")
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

    subset_res = compute_comparable_subsets(gates_obj, records, consensus)
    taxonomy = classify_conflict_taxonomy(gates_obj, consensus)
    dir_audit = audit_direction_and_strength(records, para_map)
    sampling = build_sampling_audit(records, gates_obj, consensus, prov_obj, para_map)

    out = {
        **subset_res,
        "conflict_taxonomy": taxonomy,
        "direction_strength_audit": dir_audit,
        "sampling_audit": sampling,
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
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
