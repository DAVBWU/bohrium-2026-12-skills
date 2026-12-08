#!/usr/bin/env python3
"""Comparability gates for cross-paper quantitative / outperforms / contradiction candidates.

Improvements over draft:
- Node-level claim_scope takes precedence over source-level fallback profiles (prevents multi-condition clobbering).
- Normalizes chemical formula spacing ('LiClO 4' == 'LiClO4') and common SI unit equivalences (nm <-> um, ms <-> s).
- Supports sharded nodes/ and edges/ directories via load_list_any.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    canonical_term,
    default_work_dir,
    ensure_dir,
    load_list_any,
    merge_gate_dimensions,
    normalize_str,
    read_json,
    write_json,
)

_UNIT_SCALE = {
    "nm": ("len_m", 1e-9),
    "um": ("len_m", 1e-6),
    "µm": ("len_m", 1e-6),
    "μm": ("len_m", 1e-6),
    "mm": ("len_m", 1e-3),
    "cm": ("len_m", 1e-2),
    "m": ("len_m", 1.0),
    "ms": ("time_s", 1e-3),
    "s": ("time_s", 1.0),
    "min": ("time_s", 60.0),
    "h": ("time_s", 3600.0),
    "mv": ("volt_v", 1e-3),
    "v": ("volt_v", 1.0),
    "mg": ("mass_g", 1e-3),
    "g": ("mass_g", 1.0),
    "kg": ("mass_g", 1e3),
}
_QTY_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*([a-zA-Zµμ]+)\s*$")


def _as_si(v: Any) -> Optional[Tuple[str, float]]:
    m = _QTY_RE.match(str(v or ""))
    if not m:
        return None
    u = m.group(2).lower()
    if u in _UNIT_SCALE:
        fam, mul = _UNIT_SCALE[u]
        return fam, float(m.group(1)) * mul
    return None


def values_equal(a: Any, b: Any) -> bool:
    qa, qb = _as_si(a), _as_si(b)
    if qa and qb and qa[0] == qb[0]:
        tol = max(1e-12, abs(qa[1]) * 1e-3)
        return abs(qa[1] - qb[1]) <= tol
    ca, cb = canonical_term(a), canonical_term(b)
    return bool(ca and ca == cb)


def empty(v: Any) -> bool:
    return v is None or str(v).strip() == "" or normalize_str(v) in {"unreported", "unknown", "n/a", "na"}


def gate_pair_conditions(
    cond_a: Dict[str, Any],
    cond_b: Dict[str, Any],
    dimensions: List[str],
    doc_a: str,
    doc_b: str,
) -> Dict[str, Any]:
    failing: List[str] = []
    details = []
    active = 0
    for dim in dimensions:
        va = cond_a.get(dim)
        vb = cond_b.get(dim)
        if empty(va) and empty(vb):
            details.append({"dimension": dim, "status": "both_unreported_inactive"})
            continue
        active += 1
        if empty(va) or empty(vb):
            failing.append(dim)
            details.append({"dimension": dim, "status": "unreported", "a": va, "b": vb})
            continue
        if values_equal(va, vb):
            details.append({"dimension": dim, "status": "match", "value": va})
        else:
            failing.append(dim)
            details.append({"dimension": dim, "status": "mismatch", "a": va, "b": vb})
    if failing:
        statuses = {d["status"] for d in details if d["dimension"] in failing}
        status = "unreported" if statuses <= {"unreported"} else "not_comparable"
    else:
        status = "comparable" if active > 0 else "unreported"
    return {
        "document_ids": [doc_a, doc_b],
        "status": status,
        "failing_gates": failing,
        "dimension_details": details,
        "required_dimensions": dimensions,
    }


def _extract_node_profile(n: Dict[str, Any]) -> Dict[str, Any]:
    prof: Dict[str, Any] = {}
    scope = n.get("claim_scope")
    if isinstance(scope, dict):
        for k in ("material", "method", "metric", "units", "task", "budget", "sample", "sample_population", "electrode", "electrolyte", "protocol", "dataset_version", "conditions"):
            if k in scope and not empty(scope.get(k)):
                if k == "conditions" and isinstance(scope[k], dict):
                    for ck, cv in scope[k].items():
                        if not empty(cv):
                            prof[str(ck)] = cv
                else:
                    key = "sample_population" if k == "sample" else k
                    prof[key] = scope[k]
    et = normalize_str(n.get("entity_type"))
    label = n.get("normalized_label") or n.get("surface_form")
    if et == "material" and label:
        prof.setdefault("material", label)
    if et == "method" and label:
        prof.setdefault("method", label)
    if et == "task" and label:
        prof.setdefault("task", label)
    if et == "metric" and label:
        prof.setdefault("metric", label)
    if et == "dataset_or_corpus" and label:
        prof.setdefault("dataset_version", label)
    return prof


def _extract_node_scope_only(n: Dict[str, Any]) -> Dict[str, Any]:
    """Extract only explicit claim_scope conditions (without promoting unrelated entity labels into paper-level defaults)."""
    prof: Dict[str, Any] = {}
    scope = n.get("claim_scope")
    if isinstance(scope, dict):
        for k in ("material", "method", "metric", "units", "task", "budget", "sample", "sample_population", "electrode", "electrolyte", "protocol", "dataset_version", "conditions"):
            if k in scope and not empty(scope.get(k)):
                if k == "conditions" and isinstance(scope[k], dict):
                    for ck, cv in scope[k].items():
                        if not empty(cv):
                            prof[str(ck)] = cv
                else:
                    key = "sample_population" if k == "sample" else k
                    prof[key] = scope[k]
    return prof


def collect_condition_profiles(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Build per-source fallback condition profiles strictly from explicit claim_scope & applicable_conditions."""
    profiles: Dict[str, Dict[str, Any]] = {}
    for n in nodes:
        sid = n.get("source_id")
        if not sid:
            continue
        prof = profiles.setdefault(str(sid), {})
        for k, v in _extract_node_scope_only(n).items():
            if not empty(v):
                prof.setdefault(k, v)
    for e in edges:
        ac = e.get("applicable_conditions") or {}
        if isinstance(ac, dict):
            sid = e.get("source_id")
            if sid:
                prof = profiles.setdefault(str(sid), {})
                for k, v in ac.items():
                    if k not in {"left", "right"} and not empty(v):
                        prof.setdefault(k, v)
    return profiles


def evaluate_candidate_edges(
    edges: List[Dict[str, Any]],
    profiles: Dict[str, Dict[str, Any]],
    dimensions: List[str],
    node_by_id: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    gate_rows = []
    for e in edges:
        rel = normalize_str(e.get("relation_type"))
        subj = node_by_id.get(str(e.get("subject_id") or ""), {})
        obj = node_by_id.get(str(e.get("object_id") or ""), {})
        sa, sb = subj.get("source_id"), obj.get("source_id")
        cross = bool(sa and sb and sa != sb)
        needs_gate = cross and rel in {
            "outperforms",
            "true_contradiction",
            "compares",
            "contradicts",
            "refutes",
            "false_conflict",
            "unreported_or_unknowable",
        }
        if e.get("needs_gate") or needs_gate:
            # Precedence: edge left/right > node-level claim_scope > source-level fallback profile
            pa = {**(profiles.get(str(sa or ""), {})), **_extract_node_profile(subj)}
            pb = {**(profiles.get(str(sb or ""), {})), **_extract_node_profile(obj)}
            ac = e.get("applicable_conditions") or {}
            if isinstance(ac, dict) and isinstance(ac.get("left"), dict) and isinstance(ac.get("right"), dict):
                pa = {**pa, **ac["left"]}
                pb = {**pb, **ac["right"]}
            req = e.get("required_gate_dimensions") or dimensions
            if isinstance(req, str):
                req = [req]
            row = gate_pair_conditions(pa, pb, list(req), str(sa or "?"), str(sb or "?"))
            row["edge_id"] = e.get("edge_id")
            row["relation_type"] = e.get("relation_type")
            row["needs_gate"] = True
            illegal = False
            reason = ""
            if rel in {"outperforms", "true_contradiction"} and row["status"] in {"not_comparable", "unreported"}:
                illegal = True
                reason = f"{rel} illegal under gate status={row['status']} failing={row['failing_gates']}"
            row["illegal_if_kept_as_stated"] = illegal
            row["illegality_reason"] = reason
            gate_rows.append(row)
            e["gate_status"] = row["status"]
            e["gate_failing_dimensions"] = row["failing_gates"]
            if illegal:
                e["_gate_rejection"] = reason
        else:
            gate_rows.append(
                {
                    "edge_id": e.get("edge_id"),
                    "relation_type": e.get("relation_type"),
                    "needs_gate": False,
                    "status": "gate_not_required",
                    "document_ids": [sa, sb],
                    "failing_gates": [],
                    "illegal_if_kept_as_stated": False,
                }
            )
    return gate_rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate comparability gates on cross-paper KG edges")
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--nodes", type=Path, default=None)
    ap.add_argument("--edges", type=Path, default=None)
    ap.add_argument("--case", type=Path, default=None)
    args = ap.parse_args()
    work_dir = args.work_dir or default_work_dir()
    ensure_dir(work_dir)

    # Prefer resolved nodes_draft.json / edges_draft.json (produced by resolve_entities.py); only fall back to non-empty shard dirs
    def _pick(explicit: Optional[Path], draft: Path, shard_dir: Path) -> Path:
        if explicit is not None:
            return explicit
        if draft.exists():
            return draft
        if shard_dir.is_dir() and any(shard_dir.glob("*.json")):
            return shard_dir
        return draft

    nodes_path = _pick(args.nodes, work_dir / "nodes_draft.json", work_dir / "nodes")
    edges_path = _pick(args.edges, work_dir / "edges_draft.json", work_dir / "edges")
    case_path = args.case
    if case_path is None or not case_path.is_file():
        im_p = work_dir / "input_manifest.json"
        if im_p.exists():
            im = read_json(im_p)
            cp = ((im.get("case_summary") or {}).get("case_path")) if isinstance(im, dict) else None
            if cp and Path(cp).is_file():
                case_path = Path(cp)
    if case_path is None or not case_path.is_file():
        case_path = work_dir / "case.json"

    nodes, _ = load_list_any(nodes_path, "nodes")
    edges, _ = load_list_any(edges_path, "edges")
    case_obj = read_json(case_path) if case_path.exists() else {}
    dimensions = merge_gate_dimensions(case_obj if isinstance(case_obj, dict) else {})
    node_by_id = {str(n.get("node_id")): n for n in nodes if n.get("node_id")}
    profiles = collect_condition_profiles(nodes, edges)
    all_gate_rows = evaluate_candidate_edges(edges, profiles, dimensions, node_by_id)

    # Keep result.json compact: store full rows for gated edges (stripping inactive both_unreported bloat) + count of non-gated edges
    compact_gates: List[Dict[str, Any]] = []
    n_non_gated = 0
    for row in all_gate_rows:
        if not row.get("needs_gate"):
            n_non_gated += 1
            continue
        clean_row = dict(row)
        if isinstance(clean_row.get("dimension_details"), list):
            active_dims = [d for d in clean_row["dimension_details"] if d.get("status") != "both_unreported_inactive"]
            inactive_dims = [d.get("dimension") for d in clean_row["dimension_details"] if d.get("status") == "both_unreported_inactive"]
            clean_row["dimension_details"] = active_dims
            if inactive_dims:
                clean_row["inactive_dimensions"] = inactive_dims
        compact_gates.append(clean_row)

    kept, rejected = [], []
    for e in edges:
        if e.get("_gate_rejection"):
            rejected.append(e)
        else:
            kept.append(e)

    write_json(work_dir / "condition_profiles.json", {"profiles": profiles, "dimensions": dimensions})
    write_json(
        work_dir / "gate_table.json",
        {
            "dimensions": dimensions,
            "gates": compact_gates,
            "n_gated_edges": len(compact_gates),
            "n_non_gated_edges": n_non_gated,
            "n_illegal_rejected": len(rejected),
            "rejected_edges": [
                {
                    "edge_id": e.get("edge_id"),
                    "relation_type": e.get("relation_type"),
                    "subject_id": e.get("subject_id"),
                    "object_id": e.get("object_id"),
                    "reason": e.get("explanation") or e.get("note") or e.get("_gate_rejection"),
                    "explanation": e.get("explanation") or e.get("note"),
                    "gate_status": e.get("gate_status"),
                    "gate_failing_dimensions": e.get("gate_failing_dimensions"),
                }
                for e in rejected
            ],
        },
    )
    write_json(work_dir / "edges_gated.json", {"edges": kept, "rejected_edges": rejected})
    print(json.dumps({"n_gates": len(compact_gates), "n_non_gated": n_non_gated, "kept": len(kept), "rejected": len(rejected)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
