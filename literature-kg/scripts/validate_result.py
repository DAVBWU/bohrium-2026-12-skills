#!/usr/bin/env python3
"""Validate assembled result.json and multi-view graph exports (JSON-LD & GraphML)."""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List

from common import default_output_dir, default_work_dir, emptyish, ensure_dir, normalize_str, read_json, write_json

REQUIRED_TOP = ["case_id", "run_status", "nodes", "edges", "queries", "sources", "uncertainty", "change_log"]
RUN_STATUS = {"success", "partial", "unknowable", "refused"}


def validate_exports(output_dir: Path, expected_nodes: int) -> List[Dict[str, Any]]:
    errs: List[Dict[str, Any]] = []
    jld = output_dir / "graph_export.jsonld"
    if jld.exists():
        try:
            obj = read_json(jld)
            if not isinstance(obj, dict) or "@context" not in obj or not isinstance(obj.get("@graph"), list):
                errs.append({"type": "invalid_jsonld_structure"})
        except Exception as exc:  # noqa: BLE001
            errs.append({"type": "invalid_jsonld_syntax", "detail": str(exc)})
    gml = output_dir / "graph_export.graphml"
    if gml.exists():
        try:
            root = ET.parse(gml).getroot()
            gml_nodes = [el for el in root.iter() if el.tag.endswith("node")]
            if expected_nodes and len(gml_nodes) != expected_nodes:
                errs.append({"type": "graphml_node_count_mismatch", "expected": expected_nodes, "actual": len(gml_nodes)})
        except Exception as exc:  # noqa: BLE001
            errs.append({"type": "invalid_graphml_syntax", "detail": str(exc)})
    return errs


def validate_result(obj: Dict[str, Any], output_dir: Path | None = None) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    for k in REQUIRED_TOP:
        if k not in obj:
            errors.append({"type": "missing_top_level", "field": k})
    if emptyish(obj.get("case_id")) or str(obj.get("case_id")) == "UNKNOWN_CASE_ID":
        errors.append({"type": "missing_case_id"})
    rs = obj.get("run_status") or {}
    if normalize_str(rs.get("status")) not in RUN_STATUS:
        errors.append({"type": "bad_run_status", "value": rs.get("status")})
    if emptyish(rs.get("reason")):
        warnings.append({"type": "empty_run_reason"})

    nodes = obj.get("nodes") or []
    edges = obj.get("edges") or []
    queries = obj.get("queries") or []
    if not isinstance(nodes, list):
        errors.append({"type": "nodes_not_list"})
        nodes = []
    if not isinstance(edges, list):
        errors.append({"type": "edges_not_list"})
        edges = []
    if not isinstance(queries, list):
        errors.append({"type": "queries_not_list"})
        queries = []

    seen_nids = set()
    for n in nodes:
        nid = str(n.get("node_id") or "")
        if nid and nid in seen_nids:
            errors.append({"type": "duplicate_node_id", "node_id": nid})
        seen_nids.add(nid)
        for f in ("node_id", "source_id", "paragraph_id", "quote"):
            val = n.get(f)
            # Align with validate_graph.py: allow paragraph_id='unreported' on metadata/scanned PDF nodes
            if f == "paragraph_id" and normalize_str(val) == "unreported":
                continue
            if emptyish(val):
                errors.append({"type": "node_missing_field", "node_id": nid, "field": f})
        if "author_claim" in n or "evidence_backed_claim" in n:
            if emptyish(n.get("author_claim")) and emptyish(n.get("evidence_backed_claim")):
                warnings.append({"type": "empty_claim_pair", "node_id": nid})

    seen_eids = set()
    for e in edges:
        eid = str(e.get("edge_id") or "")
        if eid and eid in seen_eids:
            errors.append({"type": "duplicate_edge_id", "edge_id": eid})
        seen_eids.add(eid)
        for f in ("edge_id", "source_id", "paragraph_id", "quote", "relation_type"):
            val = e.get(f)
            if f == "paragraph_id" and normalize_str(val) == "unreported":
                continue
            if emptyish(val):
                errors.append({"type": "edge_missing_field", "edge_id": eid, "field": f})
        rel = normalize_str(e.get("relation_type"))
        gst = normalize_str(e.get("gate_status"))
        if rel in {"outperforms", "true_contradiction"} and gst in {"not_comparable", "unreported"}:
            errors.append({"type": "illegal_gated_edge_in_result", "edge_id": eid})

    pv = obj.get("provenance_verification")
    if isinstance(pv, dict) and pv.get("ok") is False:
        warnings.append({"type": "provenance_verification_diagnostics", "summary": pv.get("summary")})

    if output_dir and nodes:
        errors.extend(validate_exports(output_dir, len(nodes)))

    if len(queries) < 3:
        warnings.append({"type": "fewer_than_3_queries", "n": len(queries)})
    if not [q for q in queries if normalize_str(q.get("result_status")) == "unknowable"]:
        warnings.append({"type": "no_unknowable_query"})

    ocp = obj.get("output_contract_passthrough")
    if isinstance(ocp, dict) and ocp.get("empty_or_null_keys"):
        warnings.append({"type": "unfilled_output_contract_keys", "keys": ocp["empty_or_null_keys"]})

    ver = obj.get("verification")
    return {
        "ok": len(errors) == 0,
        "n_errors": len(errors),
        "n_warnings": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "n_nodes": len(nodes),
        "n_edges": len(edges),
        "n_queries": len(queries),
        "verification_passed": ver.get("passed_count") if isinstance(ver, dict) else None,
        "verification_total": ver.get("total_checks") if isinstance(ver, dict) else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate KG result.json and exported JSON-LD/GraphML")
    ap.add_argument("--output-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--result", type=Path, default=None)
    args = ap.parse_args()
    output_dir = args.output_dir or default_output_dir()
    work_dir = args.work_dir or default_work_dir()
    ensure_dir(work_dir)
    path = args.result or (output_dir / "result.json")
    if not path.exists():
        path = work_dir / "result.json"
    obj = read_json(path) if path.exists() else {}
    report = validate_result(obj if isinstance(obj, dict) else {}, output_dir=path.parent)
    out = work_dir / "result_validation.json"
    write_json(out, report)
    print(json.dumps({"wrote": str(out), "ok": report["ok"], "n_errors": report["n_errors"], "n_warnings": report["n_warnings"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
