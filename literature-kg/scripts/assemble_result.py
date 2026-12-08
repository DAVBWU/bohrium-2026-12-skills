#!/usr/bin/env python3
"""Assemble idempotent /app/output/result.json (schema-safe output_contract) and export multi-view KG artifacts."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    default_input_dir,
    default_output_dir,
    default_work_dir,
    emptyish,
    ensure_dir,
    load_list_any,
    normalize_str,
    read_json,
    skill_root,
    write_json,
)
from export_graph import export_all

_MANAGED_ANOMALIES = {"missing_case_id", "graph_validation_errors", "provenance_verification_errors", "input_discover_anomaly"}


def load_template() -> Dict[str, Any]:
    p = skill_root() / "templates" / "result_template.json"
    if p.exists():
        return read_json(p)
    return {
        "case_id": "",
        "skill_name": "conditional-claim-nodes-gated-relations",
        "method": "conditional-claim-nodes-gated-relations",
        "run_status": {"status": "partial", "reason": "", "anomalies": [], "human_handoff": ""},
        "nodes": [],
        "edges": [],
        "queries": [],
        "alignment_log": [],
        "gate_table": [],
        "conflict_clusters": [],
        "retraction_alerts": [],
        "trust_tier_summary": {},
        "provenance_verification": {},
        "sources": [],
        "uncertainty": [],
        "change_log": [],
        "graph_export": {},
        "output_contract_passthrough": {},
    }


def _default_for_hint(spec: Any) -> Any:
    if not isinstance(spec, str):
        return None
    low = spec.strip().lower()
    if low == "array" or low.startswith("array "):
        return []
    if low == "object" or low.startswith("object "):
        return {}
    return None


def _parse_output_contract(contract: Any) -> List[Tuple[str, Any]]:
    if contract is None:
        return []
    items: List[Tuple[str, Any]] = []
    if isinstance(contract, list):
        return [(k, None) for k in contract if isinstance(k, str)]
    if isinstance(contract, dict):
        props = contract.get("properties")
        if isinstance(props, dict):
            for k, spec in props.items():
                dv = spec["default"] if isinstance(spec, dict) and "default" in spec else _default_for_hint(spec.get("type") if isinstance(spec, dict) else spec)
                items.append((str(k), dv))
            for rk in contract.get("required") or []:
                if isinstance(rk, str) and rk not in props:
                    items.append((rk, None))
            return items
        for k, spec in contract.items():
            if k in {"properties", "required", "type", "additionalProperties", "$schema", "definitions", "title", "description"}:
                continue
            dv = spec["default"] if isinstance(spec, dict) and "default" in spec else _default_for_hint(spec.get("type") if isinstance(spec, dict) else spec)
            items.append((str(k), dv))
    return items


def _is_empty_val(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _build_evidence_items(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for n in result.get("nodes") or []:
        if isinstance(n, dict) and n.get("source_id") and n.get("quote"):
            items.append(
                {
                    "item_id": n.get("node_id"),
                    "kind": "node",
                    "entity_type": n.get("entity_type"),
                    "label": n.get("normalized_label") or n.get("surface_form"),
                    "source_id": n.get("source_id"),
                    "paragraph_id": n.get("paragraph_id"),
                    "page": n.get("page", "unreported"),
                    "evidence_modality": n.get("evidence_modality", "text"),
                    "trust_tier": n.get("trust_tier"),
                    "quote": n.get("quote"),
                }
            )
    for e in result.get("edges") or []:
        if isinstance(e, dict) and e.get("source_id") and e.get("quote"):
            items.append(
                {
                    "item_id": e.get("edge_id"),
                    "kind": "edge",
                    "relation_type": e.get("relation_type"),
                    "subject_id": e.get("subject_id"),
                    "object_id": e.get("object_id"),
                    "source_id": e.get("source_id"),
                    "paragraph_id": e.get("paragraph_id"),
                    "page": e.get("page", "unreported"),
                    "evidence_modality": e.get("evidence_modality", "text"),
                    "trust_tier": e.get("trust_tier"),
                    "quote": e.get("quote"),
                }
            )
    return items


def _build_grounded_summary(result: Dict[str, Any]) -> str:
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    rejected = result.get("rejected_edges") or []
    align = result.get("alignment_log") or []
    queries = result.get("queries") or []
    sources = result.get("sources") or []
    if not nodes and not queries:
        return ""
    src_ids = [str(s.get("source_id") or s.get("id") or "") for s in sources if isinstance(s, dict)]
    src_ids = [s for s in src_ids if s]
    n_merged = sum(1 for a in align if isinstance(a, dict) and normalize_str(a.get("decision")) == "merged")
    n_sep = sum(1 for a in align if isinstance(a, dict) and normalize_str(a.get("decision")) in {"not_merged", "deferred"})
    parts = [
        f"Built evidence-grounded literature knowledge graph across {len(src_ids) or 'supplied'} source(s)"
        + (f" ({', '.join(src_ids[:5])})" if src_ids else "")
        + f" with {len(nodes)} conditional nodes, {len(edges)} verified edges ({len(rejected)} comparability-gate rejected), "
        f"{n_merged} merged aliases, {n_sep} preserved cross-paper distinctions, and {len(queries)} grounded reader queries."
    ]
    for q in queries[:3]:
        if isinstance(q, dict) and q.get("answer_summary"):
            parts.append(f"[{q.get('query_id', 'Q')}: {q.get('result_status', 'answered')}] {str(q['answer_summary']).strip()}")
    return " ".join(parts)


_MANAGED_CONTRACT_ALIASES = {
    "entities", "entity_list", "graph_nodes", "extracted_entities",
    "relations", "relationships", "triples", "graph_edges", "extracted_relations",
    "graph", "knowledge_graph", "kg",
    "query_results", "answers", "qa", "query_answers", "reader_queries",
    "alignments", "entity_alignment", "entity_alignments", "alias_resolution", "disambiguation", "merges", "merge_log", "entity_resolution",
    "comparability_gates", "gates",
    "conflicts", "contradictions", "conflict_analysis",
    "evidence", "provenance", "citations", "references", "evidence_bindings",
    "status", "execution_status",
    "summary", "answer", "executive_summary", "synthesis", "conclusion", "final_answer",
    "uncertainties", "limitations", "missing_information", "gaps", "unknowns",
    "anomalies", "warnings",
    "exports", "artifacts", "output_files", "graph_export",
    "verification", "quality_checks", "checks", "validation",
    "changes", "audit_log", "changelog",
    "documents", "papers", "corpus", "source_documents",
}

_ALLOW_EMPTY_COLLECTION_KEYS = {
    "uncertainty", "uncertainties", "limitations", "missing_information", "gaps", "unknowns",
    "conflicts", "contradictions", "conflict_clusters", "rejected_edges",
    "anomalies", "warnings", "retraction_alerts", "gate_table", "comparability_gates", "gates",
}


def _mirror_semantic_contract_value(key: str, default_v: Any, result: Dict[str, Any]) -> Any:
    """Mirror verified KG structures onto common official output_contract alias keys while respecting expected_type."""
    kl = normalize_str(key)
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    queries = result.get("queries") or []
    align = result.get("alignment_log") or []
    gates = result.get("gate_table") or []
    rejected = result.get("rejected_edges") or []
    conflicts = result.get("conflict_clusters") or []
    sources = result.get("sources") or []
    uncertainty = result.get("uncertainty") or []

    if kl in {"entities", "entity_list", "graph_nodes", "extracted_entities"}:
        return nodes
    if kl in {"relations", "relationships", "triples", "graph_edges", "extracted_relations"}:
        return edges
    if kl in {"graph", "knowledge_graph", "kg"}:
        if nodes or edges:
            return {
                "nodes": nodes,
                "edges": edges,
                "rejected_edges": rejected,
                "alignment_log": align,
                "gate_table": gates,
                "conflict_clusters": conflicts,
                "sources": sources,
            }
        return default_v
    if kl in {"query_results", "answers", "qa", "query_answers", "reader_queries"}:
        return queries
    if kl in {"alignments", "entity_alignment", "entity_alignments", "alias_resolution", "disambiguation", "merges", "merge_log", "entity_resolution"}:
        return align
    if kl in {"comparability_gates", "gates"}:
        return gates
    if kl in {"conflicts", "contradictions", "conflict_analysis"}:
        if isinstance(default_v, list):
            return conflicts or rejected
        if conflicts or rejected:
            return {"conflict_clusters": conflicts, "rejected_edges": rejected}
        return default_v
    if kl in {"evidence", "provenance", "citations", "references", "evidence_bindings"}:
        ev = _build_evidence_items(result)
        return ev if ev else default_v
    if kl in {"status", "execution_status"}:
        if isinstance(default_v, dict):
            return result.get("run_status") or default_v
        return (result.get("run_status") or {}).get("status") or default_v
    if kl in {"summary", "answer", "executive_summary", "synthesis", "conclusion", "final_answer"}:
        s = _build_grounded_summary(result)
        if isinstance(default_v, dict):
            return {"summary": s, "queries": queries} if (s or queries) else default_v
        return s if s else default_v
    if kl in {"uncertainties", "limitations", "missing_information", "gaps", "unknowns"}:
        return uncertainty
    if kl in {"anomalies", "warnings"}:
        return (result.get("run_status") or {}).get("anomalies") or []
    if kl in {"exports", "artifacts", "output_files", "graph_export"}:
        return result.get("graph_export") or default_v
    if kl in {"verification", "quality_checks", "checks", "validation"}:
        return result.get("verification") or default_v
    if kl in {"changes", "audit_log", "changelog"}:
        return result.get("change_log") or []
    if kl in {"documents", "papers", "corpus", "source_documents"}:
        return sources
    return default_v


def apply_output_contract(
    result: Dict[str, Any],
    case_obj: Optional[Dict[str, Any]],
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    explicit_keys: set = set()
    if isinstance(extra_fields, dict):
        for k, v in extra_fields.items():
            if k != "output_contract_passthrough":
                result[k] = v
                if not _is_empty_val(v):
                    explicit_keys.add(k)
    if not case_obj:
        return result
    cid = case_obj.get("case_id") or case_obj.get("id") or result.get("case_id")
    if cid and cid != "UNKNOWN_CASE_ID":
        result["case_id"] = cid

    parsed = _parse_output_contract(case_obj.get("output_contract"))
    if not parsed:
        return result

    req_keys: List[str] = []
    pop_keys: List[str] = []
    empty_keys: List[str] = []
    mirrored_keys: List[str] = []
    for k, dv in parsed:
        req_keys.append(k)
        kl = normalize_str(k)
        # Always refresh managed semantic aliases on re-runs unless explicitly overridden in extra_fields
        if k not in explicit_keys and (kl in _MANAGED_CONTRACT_ALIASES or k not in result or _is_empty_val(result.get(k))):
            mirrored = _mirror_semantic_contract_value(k, dv, result)
            if kl in _MANAGED_CONTRACT_ALIASES and (not _is_empty_val(mirrored) or isinstance(mirrored, list)):
                result[k] = mirrored
                mirrored_keys.append(k)
            elif not _is_empty_val(mirrored):
                result[k] = mirrored
                mirrored_keys.append(k)
            elif k not in result:
                result[k] = dv
        v = result.get(k)
        allow_empty_list = kl in _ALLOW_EMPTY_COLLECTION_KEYS and isinstance(v, list)
        if _is_empty_val(v) and not allow_empty_list:
            empty_keys.append(k)
        else:
            pop_keys.append(k)

    # Lean coverage manifest instead of duplicating multi-KB arrays inside passthrough
    result["output_contract_passthrough"] = {
        "mode": "top_level_contract_coverage_audit",
        "required_keys": req_keys,
        "populated_keys": pop_keys,
        "mirrored_alias_keys": mirrored_keys,
        "empty_or_null_keys": empty_keys,
        "all_keys_present": all(k in result for k in req_keys),
        "all_keys_populated": len(empty_keys) == 0,
    }
    return result


def build_verification_ledger(
    result: Dict[str, Any],
    gv: Optional[Dict[str, Any]],
    pv: Optional[Dict[str, Any]],
    im: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build explicit 8-point pass/fail verification ledger visible at top level of result.json and kg_report.md."""
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    queries = result.get("queries") or []
    passthrough = result.get("output_contract_passthrough") or {}
    gv_errs = (gv.get("errors") or []) if isinstance(gv, dict) else []
    pv_sum = (pv.get("summary") or {}) if isinstance(pv, dict) else {}
    has_pdf = bool((im or {}).get("has_pdf")) if isinstance(im, dict) else False

    empty_contract = passthrough.get("empty_or_null_keys") or []
    c1_pass = (len(empty_contract) == 0) if passthrough.get("required_keys") else bool(result.get("case_id") and result.get("case_id") != "UNKNOWN_CASE_ID")

    missing_prov = sum(1 for e in gv_errs if e.get("type") == "missing_provenance")
    c2_pass = bool(nodes) and missing_prov == 0

    q_checked = int(pv_sum.get("quote_checked") or pv_sum.get("checked") or 0)
    q_grounded = int(pv_sum.get("quote_grounded") or 0)
    q_rate = round(q_grounded / q_checked, 3) if q_checked else (1.0 if nodes else 0.0)
    c3_pass = bool(nodes) and (q_checked == 0 or q_rate >= 0.85)

    n_checked = int(pv_sum.get("numeric_checked") or 0)
    n_ver = int(pv_sum.get("numeric_verified") or 0)
    c4_pass = (n_checked == 0) or (n_ver == n_checked)

    meta_leaks = sum(1 for e in gv_errs if e.get("type") == "primary_metadata_on_secondary")
    distinct_sources = sorted({str(n.get("source_id") or "") for n in nodes if n.get("source_id")})
    c5_pass = meta_leaks == 0

    invented_pages = 0
    if not has_pdf:
        for item in list(nodes) + list(edges):
            pg = normalize_str(item.get("page"))
            if pg not in {"", "unreported", "n/a", "none"}:
                invented_pages += 1
    c6_pass = invented_pages == 0

    gate_align_errs = sum(
        1 for e in gv_errs
        if e.get("type") in {
            "cooccurrence_as_direct_edge",
            "gate_illegal_relation",
            "forced_merge_without_evidence",
            "forced_cross_paper_merge_with_condition_mismatch",
            "dangling_subject",
            "dangling_object",
        }
    )
    c7_pass = gate_align_errs == 0

    answered_q = [q for q in queries if isinstance(q, dict) and str(q.get("answer_summary") or "").strip()]
    has_paths = sum(1 for q in answered_q if q.get("supporting_paths"))
    has_boundary = bool(result.get("uncertainty")) or any(normalize_str(q.get("result_status")) == "unknowable" for q in answered_q)
    c8_pass = len(answered_q) >= 3 and has_boundary

    checks = [
        {
            "id": "contract_coverage",
            "status": "pass" if c1_pass else "fail",
            "detail": (
                f"Populated {len(passthrough.get('populated_keys') or [])}/{len(passthrough.get('required_keys') or [])} output_contract keys"
                + (f"; missing={empty_contract}" if empty_contract else "")
            ) if passthrough.get("required_keys") else f"case_id={result.get('case_id')}",
        },
        {
            "id": "provenance_locators",
            "status": "pass" if c2_pass else "fail",
            "detail": f"{len(nodes)} nodes, {len(edges)} edges; missing_provenance_errors={missing_prov}",
        },
        {
            "id": "quote_grounding",
            "status": "pass" if c3_pass else "warn",
            "detail": f"Verbatim/token quote grounding {q_grounded}/{q_checked} (rate={q_rate})",
        },
        {
            "id": "numeric_grounding",
            "status": "pass" if c4_pass else "warn",
            "detail": f"Reported numerics verified against cited paragraphs: {n_ver}/{n_checked}",
        },
        {
            "id": "primary_secondary_metadata_isolation",
            "status": "pass" if c5_pass else "fail",
            "detail": f"Distinct sources={len(distinct_sources)} ({', '.join(distinct_sources[:5])}); primary_metadata_on_secondary_leaks={meta_leaks}",
        },
        {
            "id": "no_invented_pdf_pages",
            "status": "pass" if c6_pass else "fail",
            "detail": f"has_pdf={has_pdf}; invented_non_pdf_page_entries={invented_pages}",
        },
        {
            "id": "comparability_gate_and_alignment_legality",
            "status": "pass" if c7_pass else "fail",
            "detail": (
                f"alignment_records={len(result.get('alignment_log') or [])}, "
                f"rejected_edges={len(result.get('rejected_edges') or [])}, legality_errors={gate_align_errs}"
            ),
        },
        {
            "id": "reader_query_coverage_and_uncertainty",
            "status": "pass" if c8_pass else "warn",
            "detail": f"answered_queries={len(answered_q)} (with_paths={has_paths}), uncertainty_items={len(result.get('uncertainty') or [])}",
        },
    ]
    passed = sum(1 for c in checks if c["status"] == "pass")
    failed = sum(1 for c in checks if c["status"] == "fail")
    return {
        "overall_pass": failed == 0 and bool(nodes),
        "passed_count": passed,
        "failed_count": failed,
        "total_checks": len(checks),
        "checks": checks,
    }


def ensure_page_unreported(items: List[Any]) -> List[Any]:
    out = []
    for item in items or []:
        if isinstance(item, dict):
            obj = dict(item)
            if obj.get("page") is None or str(obj.get("page")).strip() == "":
                obj["page"] = "unreported"
            out.append(obj)
        else:
            out.append(item)
    return out


def _collect_sources_from_nodes(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for n in nodes:
        sid = str(n.get("source_id") or "")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        sm = n.get("source_metadata") if isinstance(n.get("source_metadata"), dict) else {}
        out.append(
            {
                "source_id": sid,
                "title": sm.get("paper") or sm.get("title") or "unreported",
                "authors": sm.get("authors") or "unreported",
                "year": sm.get("year") or "unreported",
                "doi": sm.get("identifier") or sm.get("doi") or "unreported",
                "license": sm.get("license") or "unreported",
            }
        )
    return out


def _collect_uncertainty(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    rejected: List[Dict[str, Any]],
    queries: List[Dict[str, Any]],
    existing: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    items = list(existing or [])
    for q in queries or []:
        if normalize_str(q.get("result_status")) in {"unknowable", "empty"}:
            items.append({"type": "query_unknowable", "query_id": q.get("query_id"), "detail": q.get("answer_summary") or "; ".join(q.get("unknowns") or [])})
    for r in rejected or []:
        items.append({"type": "gate_rejected_edge", "edge_id": r.get("edge_id"), "detail": r.get("reason") or r.get("explanation") or "comparability gate failed"})
    for n in nodes or []:
        if normalize_str(n.get("retraction_status")) == "retracted" or n.get("downstream_retraction_warning"):
            items.append({"type": "retraction_impact", "node_id": n.get("node_id"), "detail": "Retracted or depends on retracted source"})
    distinct_sids = {str(n.get("source_id") or "").strip() for n in (nodes or []) if isinstance(n, dict) and str(n.get("source_id") or "").strip()}
    if len(distinct_sids) == 1:
        items.append(
            {
                "type": "single_source_limitation",
                "detail": f"Only one independent source document ({next(iter(distinct_sids))}) was supplied; cross-paper alignment and multi-paper corroboration are not applicable.",
            }
        )
    seen = set()
    deduped = []
    for it in items:
        key = json.dumps(it, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            deduped.append(it)
    return deduped


def maybe(path: Optional[Path]) -> Any:
    return read_json(path) if (path and path.exists()) else None


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble KG result.json and export multi-view artifacts")
    ap.add_argument("--partial", action="store_true")
    ap.add_argument("--reason", type=str, default="")
    ap.add_argument("--merge-existing", action="store_true")
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--input-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=None)
    ap.add_argument("--extra-fields", type=Path, default=None)
    ap.add_argument("--case-id", type=str, default="")
    ap.add_argument("--status", type=str, default="")
    ap.add_argument("--human-handoff", type=str, default="")
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()

    work_dir = args.work_dir or default_work_dir()
    output_dir = args.output_dir or default_output_dir()
    input_dir = args.input_dir or default_input_dir()
    ensure_dir(work_dir)
    ensure_dir(output_dir)

    out_path = output_dir / "result.json"
    result = read_json(out_path) if (args.merge_existing and out_path.exists()) else load_template()
    if not isinstance(result, dict):
        result = load_template()

    # Discover case.json from --case, work_dir, input_manifest, or input_dir
    im = maybe(work_dir / "input_manifest.json")
    case_path = args.case
    if case_path is None or not case_path.is_file():
        case_path = None
        for cand in [
            work_dir / "case.json",
            Path((im or {}).get("case_summary", {}).get("case_path", "")) if isinstance(im, dict) and (im.get("case_summary") or {}).get("case_path") else None,
            input_dir / "case.json",
        ]:
            if cand and cand.is_file():
                case_path = cand
                break
    case_obj = maybe(case_path)
    extra_path = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (work_dir / "contract_fields.json" if (work_dir / "contract_fields.json").exists() else None)
    extra_fields = maybe(extra_path)

    # Pull graph artifacts
    nodes_list, _ = load_list_any(work_dir / "nodes_draft.json", "nodes")
    if nodes_list:
        result["nodes"] = ensure_page_unreported(nodes_list)

    edges_raw = maybe(work_dir / "edges_gated.json") or maybe(work_dir / "edges_draft.json")
    if isinstance(edges_raw, dict):
        if edges_raw.get("edges") is not None:
            result["edges"] = ensure_page_unreported(edges_raw.get("edges") or [])
        if edges_raw.get("rejected_edges") is not None:
            result["rejected_edges"] = [
                {k: v for k, v in e.items() if not str(k).startswith("_")} if isinstance(e, dict) else e
                for e in (edges_raw.get("rejected_edges") or [])
            ]

    align_list, _ = load_list_any(work_dir / "alignment_log.json", "alignment_log")
    if align_list:
        result["alignment_log"] = align_list

    gates = maybe(work_dir / "gate_table.json")
    if isinstance(gates, dict):
        result["gate_table"] = gates.get("gates") or []
        if not result.get("rejected_edges") and gates.get("rejected_edges"):
            result["rejected_edges"] = gates.get("rejected_edges")

    # Provenance verification injection (trust_tier + provenance_detail + modality)
    pv = maybe(work_dir / "provenance_verification.json")
    prov_errors = 0
    if isinstance(pv, dict):
        result["provenance_verification"] = {"ok": pv.get("ok"), "summary": pv.get("summary") or {}, "n_issues": len(pv.get("issues") or [])}
        result["trust_tier_summary"] = pv.get("trust_tier_summary") or {}
        by_n = pv.get("by_node_id") or {}
        by_e = pv.get("by_edge_id") or {}
        for n in result.get("nodes") or []:
            nid = str(n.get("node_id") or "")
            if nid in by_n:
                n["trust_tier"] = by_n[nid].get("trust_tier")
                n["provenance_detail"] = by_n[nid].get("provenance_detail")
                if (by_n[nid].get("provenance_detail") or {}).get("modality"):
                    n["evidence_modality"] = by_n[nid]["provenance_detail"]["modality"]
        for e in result.get("edges") or []:
            eid = str(e.get("edge_id") or "")
            if eid in by_e:
                e["trust_tier"] = by_e[eid].get("trust_tier")
                e["provenance_detail"] = by_e[eid].get("provenance_detail")
                if (by_e[eid].get("provenance_detail") or {}).get("modality"):
                    e["evidence_modality"] = by_e[eid]["provenance_detail"]["modality"]
        prov_errors = int((pv.get("summary") or {}).get("n_errors") or 0)

    # Evolution, conflicts & entity resolution summaries
    evo = maybe(work_dir / "evolution_and_conflicts.json")
    if isinstance(evo, dict):
        result["conflict_clusters"] = evo.get("conflict_clusters") or []
        result["retraction_alerts"] = evo.get("retraction_alerts") or []
    er = maybe(work_dir / "entity_resolution_report.json")
    if isinstance(er, dict):
        result["entity_resolution_summary"] = er.get("summary") or {}
    inc = maybe(work_dir / "incremental_update_log.json")
    if isinstance(inc, dict):
        result["incremental_update_log"] = inc
    xml_cc = maybe(work_dir / "xml_crosscheck.json")
    if isinstance(xml_cc, dict):
        result["xml_crosscheck_report"] = xml_cc

    queries = maybe(work_dir / "query_results.json")
    if isinstance(queries, dict):
        result["queries"] = queries.get("queries") or []

    # Sources auto-resolution (sources.json -> corpus-manifest.json -> input_manifest -> nodes)
    sources = maybe(work_dir / "sources.json")
    if isinstance(sources, dict):
        result["sources"] = sources.get("sources") or sources.get("documents") or []
    else:
        cman = maybe(work_dir / "corpus-manifest.json") or maybe(work_dir / "corpus_manifest.json") or maybe(input_dir / "corpus-manifest.json")
        if isinstance(cman, dict) and cman.get("documents"):
            result["sources"] = cman["documents"]
        elif isinstance(im, dict) and im.get("authoritative_documents"):
            result["sources"] = im["authoritative_documents"]
        elif result.get("nodes"):
            result["sources"] = _collect_sources_from_nodes(result["nodes"])

    unc = maybe(work_dir / "uncertainty.json")
    existing_unc = (unc.get("uncertainty") or unc.get("items") or []) if isinstance(unc, dict) else (result.get("uncertainty") or [])
    result["uncertainty"] = _collect_uncertainty(
        result.get("nodes") or [],
        result.get("edges") or [],
        result.get("rejected_edges") or [],
        result.get("queries") or [],
        existing_unc,
    )

    clog = maybe(work_dir / "change_log.json")
    if isinstance(clog, dict) and not args.merge_existing:
        result["change_log"] = list(clog.get("change_log") or clog.get("entries") or [])

    # Idempotently refresh managed anomalies (prefer paragraph_map.json's live pdf_anomalies over stale discover_input heuristics)
    pm = maybe(work_dir / "paragraph_map.json")
    prev_anoms = (result.get("run_status") or {}).get("anomalies") or []
    anomalies = [a for a in prev_anoms if not (isinstance(a, dict) and (a.get("code") in _MANAGED_ANOMALIES or a.get("_managed")))]
    pm_pdf_anoms = (pm.get("pdf_anomalies") or []) if isinstance(pm, dict) else None
    if isinstance(im, dict):
        for a in im.get("anomalies") or []:
            if isinstance(a, dict):
                # Once paragraph_map.json has parsed PDFs, replace stale discover_input pdf_parse_failed with live pm_pdf_anoms
                if pm_pdf_anoms is not None and str(a.get("code") or "") in {"pdf_parse_failed", "pdf_no_text_layer"}:
                    continue
                anomalies.append({**a, "_managed": True})
    if pm_pdf_anoms:
        for a in pm_pdf_anoms:
            if isinstance(a, dict):
                anomalies.append({**a, "_managed": True})
    gv = maybe(work_dir / "graph_validation.json")
    if isinstance(gv, dict) and not gv.get("ok", True):
        anomalies.append({"code": "graph_validation_errors", "detail": gv.get("errors"), "_managed": True})
    if prov_errors > 0:
        anomalies.append({"code": "provenance_verification_errors", "count": prov_errors, "_managed": True})

    status = args.status or ("partial" if args.partial else "success")
    reason = args.reason or ("initialized_empty_stub" if args.partial and not result.get("nodes") else "assembled_from_work_artifacts")
    if isinstance(gv, dict) and not gv.get("ok", True):
        if status == "success":
            status = "partial"
            reason = "assembled_with_graph_validation_errors"
    if prov_errors > 0 and status == "success":
        status = "partial"
        reason = "assembled_with_provenance_verification_errors"
    if args.case_id and args.case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = args.case_id
    if not result.get("case_id") and isinstance(case_obj, dict):
        result["case_id"] = case_obj.get("case_id") or case_obj.get("id") or ""
    if not result.get("case_id"):
        result["case_id"] = "UNKNOWN_CASE_ID"
        anomalies.append({"code": "missing_case_id", "detail": "case_id missing from case.json", "_managed": True})
        if status == "success":
            status = "partial"

    clean_anoms = [{k: v for k, v in a.items() if k != "_managed"} if isinstance(a, dict) else a for a in anomalies]
    handoff = args.human_handoff if status == "success" else (
        args.human_handoff or "Review run_status.anomalies and uncertainty entries before finalizing missing items."
    )

    # Compute decoupled parse_status vs case_status from live anomalies
    live_codes = {str(a.get("code") or "") for a in clean_anoms if isinstance(a, dict)}
    if "input_missing" in live_codes or "empty_input" in live_codes:
        parse_status = "failed"
    elif live_codes & {"pdf_parse_failed", "pdf_no_text_layer"}:
        parse_status = "partial"
    else:
        parse_status = "ok"

    result["skill_name"] = "conditional-claim-nodes-gated-relations"
    result["method"] = "conditional-claim-nodes-gated-relations"
    result["run_status"] = {
        "status": status,
        "parse_status": parse_status,
        "case_status": "incomplete" if (args.partial or not result.get("nodes")) else "complete",
        "reason": reason,
        "anomalies": clean_anoms,
        "human_handoff": handoff,
    }
    result["change_log"] = list(result.get("change_log") or [])
    result["change_log"].append(
        {"ts": datetime.now(timezone.utc).isoformat(), "event": "assemble_result", "partial": bool(args.partial), "status": status, "reason": reason}
    )

    # Pre-populate deterministic graph_export metadata before contract coverage & verification ledger so export contract keys pass cleanly
    if not args.no_export and (result.get("nodes") or []):
        result["graph_export_path"] = str(output_dir / "graph_export.json")
        result["graph_export"] = {
            "format": "json_node_edge_table",
            "n_nodes": len(result.get("nodes") or []),
            "n_edges": len(result.get("edges") or []),
            "path": str(output_dir / "graph_export.json"),
        }

    # First-pass contract mirroring + verification ledger so both verification & exports reflect final state
    result = apply_output_contract(result, case_obj if isinstance(case_obj, dict) else None, extra_fields=extra_fields if isinstance(extra_fields, dict) else None)
    result["verification"] = build_verification_ledger(result, gv, pv, im)
    if isinstance(case_obj, dict) and case_obj.get("output_contract"):
        result = apply_output_contract(result, case_obj, extra_fields=extra_fields if isinstance(extra_fields, dict) else None)
        result["verification"] = build_verification_ledger(result, gv, pv, im)
        for vk in ("quality_checks", "checks", "validation"):
            if vk in result and isinstance(result.get(vk), dict):
                result[vk] = result["verification"]

    # Honest case_status (strictly within schema enum: complete | incomplete | blocked)
    empty_ck = (result.get("output_contract_passthrough") or {}).get("empty_or_null_keys") or []
    if parse_status == "failed":
        case_status = "blocked"
    elif args.partial or not result.get("nodes"):
        case_status = "blocked" if parse_status == "partial" else "incomplete"
    elif (isinstance(gv, dict) and not gv.get("ok", True)) or empty_ck or prov_errors > 0 or status in {"partial", "unknowable", "refused"}:
        case_status = "blocked" if status in {"unknowable", "refused"} else "incomplete"
    else:
        case_status = "complete"
    result["run_status"]["case_status"] = case_status
    if empty_ck:
        result["run_status"]["unfilled_contract_keys"] = empty_ck
    else:
        result["run_status"].pop("unfilled_contract_keys", None)

    # Export multi-view artifacts AFTER verification ledger so kg_report.md includes full 8-point audit table!
    if not args.no_export and (result.get("nodes") or []):
        exp_meta = export_all(result, output_dir, work_dir=work_dir)
        result["graph_export"] = {
            "meta": exp_meta,
            "format": "json_node_edge_table",
            "n_nodes": exp_meta["n_nodes"],
            "n_edges": exp_meta["n_edges"],
            "path": exp_meta["json_path"],
        }
        result["graph_export_path"] = exp_meta["json_path"]
        if isinstance(case_obj, dict) and case_obj.get("output_contract"):
            result = apply_output_contract(result, case_obj, extra_fields=extra_fields if isinstance(extra_fields, dict) else None)

    write_json(out_path, result)
    write_json(work_dir / "result.snapshot.json", result)

    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "case_id": result.get("case_id"),
                "status": result["run_status"]["status"],
                "parse_status": parse_status,
                "case_status": case_status,
                "n_nodes": len(result.get("nodes") or []),
                "n_edges": len(result.get("edges") or []),
                "n_queries": len(result.get("queries") or []),
                "verification": {
                    "overall_pass": result["verification"]["overall_pass"],
                    "passed": result["verification"]["passed_count"],
                    "total": result["verification"]["total_checks"],
                },
                "contract_coverage": result.get("output_contract_passthrough") or {},
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
