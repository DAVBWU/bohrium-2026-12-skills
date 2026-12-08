#!/usr/bin/env python3
"""Validate KG nodes/edges for provenance, duplicate IDs, illegal merges, co-occurrence edges, and gate legality."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Set

from common import (
    CITATION_STANCES,
    EVIDENCE_MODALITIES,
    NODE_PARADIGMS,
    RETRACTION_STATUSES,
    canonical_term,
    default_work_dir,
    emptyish,
    ensure_dir,
    load_entity_types,
    load_list_any,
    load_relation_types,
    normalize_str,
    read_json,
    write_json,
)

_INSTANCE_DIMS = ("electrode", "electrolyte", "protocol", "dataset", "dataset_version", "sample", "sample_population")


def _node_conds(n: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    sc = n.get("claim_scope")
    if isinstance(sc, dict):
        for k in _INSTANCE_DIMS:
            if not emptyish(sc.get(k)) and not isinstance(sc.get(k), dict):
                out[k] = str(sc[k])
        if isinstance(sc.get("conditions"), dict):
            for ck, cv in sc["conditions"].items():
                if not emptyish(cv):
                    out[str(ck)] = str(cv)
    return out


def _norm_authors(v: Any) -> str:
    if isinstance(v, list):
        return normalize_str("; ".join(str(x) for x in v if x))
    return normalize_str(v)


def validate(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment_log: List[Dict[str, Any]],
    primary_meta: Dict[str, Any],
    has_pdf: Any = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    entity_types = load_entity_types()
    rel_types = load_relation_types()
    node_ids: Set[str] = set()
    node_by_id: Dict[str, Dict[str, Any]] = {}
    edge_ids: Set[str] = set()

    primary_doi = normalize_str(primary_meta.get("doi") or primary_meta.get("identifier") or "")
    primary_title = normalize_str(primary_meta.get("title") or primary_meta.get("paper") or "")
    primary_authors = _norm_authors(primary_meta.get("authors") or "")
    primary_source = primary_meta.get("source_id") or primary_meta.get("primary_source_id")

    for i, n in enumerate(nodes):
        nid = str(n.get("node_id") or "")
        if not nid:
            errors.append({"type": "missing_node_id", "index": i})
            continue
        if nid in node_ids:
            errors.append({"type": "duplicate_node_id", "node_id": nid, "index": i})
        node_ids.add(nid)
        node_by_id[nid] = n

        et = n.get("entity_type")
        if et and et not in entity_types:
            warnings.append({"type": "unknown_entity_type", "node_id": nid, "value": et})
        if n.get("node_paradigm") and normalize_str(n.get("node_paradigm")) not in NODE_PARADIGMS:
            warnings.append({"type": "unknown_node_paradigm", "node_id": nid, "value": n.get("node_paradigm")})
        if n.get("evidence_modality") and normalize_str(n.get("evidence_modality")) not in EVIDENCE_MODALITIES:
            warnings.append({"type": "unknown_evidence_modality", "node_id": nid, "value": n.get("evidence_modality")})
        if n.get("retraction_status") and normalize_str(n.get("retraction_status")) not in RETRACTION_STATUSES:
            warnings.append({"type": "unknown_retraction_status", "node_id": nid, "value": n.get("retraction_status")})

        for field in ("source_id", "paragraph_id", "quote"):
            val = n.get(field)
            if field == "paragraph_id" and normalize_str(val) == "unreported":
                continue
            if emptyish(val):
                errors.append({"type": "missing_provenance", "node_id": nid, "field": field})

        sid = n.get("source_id")
        sm = n.get("source_metadata") or {}
        if primary_source and sid and sid != primary_source and isinstance(sm, dict):
            sm_doi = normalize_str(sm.get("identifier") or sm.get("doi") or "")
            sm_title = normalize_str(sm.get("paper") or sm.get("title") or "")
            sm_authors = _norm_authors(sm.get("authors") or "")
            if primary_doi and sm_doi and sm_doi == primary_doi:
                errors.append({"type": "primary_metadata_on_secondary", "node_id": nid, "field": "doi"})
            if primary_title and sm_title and sm_title == primary_title and len(primary_title) > 12:
                errors.append({"type": "primary_metadata_on_secondary", "node_id": nid, "field": "title"})
            if primary_authors and sm_authors and sm_authors == primary_authors and len(primary_authors) > 12:
                errors.append({"type": "primary_metadata_on_secondary", "node_id": nid, "field": "authors"})

        if normalize_str(n.get("confidence")) == "reported" and normalize_str(n.get("evidence_type")) == "inferred":
            errors.append({"type": "inferred_as_reported", "node_id": nid})
        if has_pdf is False and not emptyish(n.get("page")):
            warnings.append({"type": "invented_page_without_pdf", "node_id": nid, "page": n.get("page")})
        elif has_pdf is None and n.get("page") and str(n.get("page")).strip() in {"1", "page 1", "p.1"}:
            warnings.append({"type": "suspicious_page_without_pdf", "node_id": nid, "page": n.get("page")})

    for i, e in enumerate(edges):
        eid = str(e.get("edge_id") or f"edge_{i}")
        if e.get("edge_id"):
            if eid in edge_ids:
                errors.append({"type": "duplicate_edge_id", "edge_id": eid, "index": i})
            edge_ids.add(eid)

        for field in ("source_id", "paragraph_id", "quote"):
            val = e.get(field)
            if field == "paragraph_id" and normalize_str(val) == "unreported":
                continue
            if emptyish(val):
                errors.append({"type": "missing_provenance", "edge_id": eid, "field": field})

        page = e.get("page")
        if page is None or str(page).strip() == "":
            warnings.append({"type": "missing_page_use_unreported", "edge_id": eid})
        rt = e.get("relation_type")
        if rt and rel_types and rt not in rel_types:
            warnings.append({"type": "unknown_relation_type", "edge_id": eid, "value": rt})
        if e.get("citation_stance") and normalize_str(e.get("citation_stance")) not in CITATION_STANCES:
            warnings.append({"type": "unknown_citation_stance", "edge_id": eid, "value": e.get("citation_stance")})

        if str(e.get("subject_id") or "") not in node_ids:
            errors.append({"type": "dangling_subject", "edge_id": eid, "subject_id": e.get("subject_id")})
        if str(e.get("object_id") or "") not in node_ids:
            errors.append({"type": "dangling_object", "edge_id": eid, "object_id": e.get("object_id")})
        if e.get("subject_id") and e.get("subject_id") == e.get("object_id"):
            warnings.append({"type": "self_loop_edge", "edge_id": eid, "node_id": e.get("subject_id")})

        if e.get("derived_from_cooccurrence") and normalize_str(e.get("evidence_strength")) == "direct_evidence":
            errors.append({"type": "cooccurrence_as_direct_edge", "edge_id": eid})
        if e.get("cooccurrence_only"):
            errors.append({"type": "cooccurrence_as_direct_edge", "edge_id": eid})

        rel = normalize_str(rt)
        gst = normalize_str(e.get("gate_status"))
        if rel in {"outperforms", "true_contradiction"} and gst in {"not_comparable", "unreported"}:
            errors.append(
                {
                    "type": "gate_illegal_relation",
                    "edge_id": eid,
                    "relation_type": rt,
                    "gate_status": e.get("gate_status"),
                    "failing": e.get("gate_failing_dimensions"),
                }
            )
        if normalize_str(e.get("evidence_strength")) == "direct_evidence" and normalize_str(e.get("confidence")) == "inferred":
            warnings.append({"type": "strength_confidence_mismatch", "edge_id": eid})
        if normalize_str(e.get("confidence")) == "reported" and normalize_str(e.get("evidence_strength")) == "inferred":
            errors.append({"type": "inferred_as_reported", "edge_id": eid})

    for a in alignment_log or []:
        if not isinstance(a, dict):
            continue
        if normalize_str(a.get("decision")) == "merged":
            ev = a.get("evidence_locators") or []
            if len(ev) < 2 and emptyish(a.get("rationale")):
                errors.append({"type": "forced_merge_without_evidence", "alignment_id": a.get("alignment_id")})
            elif len(ev) < 1:
                errors.append({"type": "forced_merge_without_evidence", "alignment_id": a.get("alignment_id")})
            if not a.get("rationale"):
                warnings.append({"type": "merge_missing_rationale", "alignment_id": a.get("alignment_id")})
            # Guard against illegal cross-paper merge when instance conditions differ
            ln = node_by_id.get(str(a.get("left_node_id") or ""))
            rn = node_by_id.get(str(a.get("right_node_id") or ""))
            if ln and rn and ln.get("source_id") != rn.get("source_id"):
                lc, rc = _node_conds(ln), _node_conds(rn)
                mismatches = [k for k in _INSTANCE_DIMS if lc.get(k) and rc.get(k) and canonical_term(lc[k]) != canonical_term(rc[k])]
                if mismatches:
                    errors.append(
                        {
                            "type": "forced_cross_paper_merge_with_condition_mismatch",
                            "alignment_id": a.get("alignment_id"),
                            "differing_dimensions": mismatches,
                        }
                    )

    return {
        "ok": len(errors) == 0,
        "n_errors": len(errors),
        "n_warnings": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate KG structure, provenance, alignments, and gate legality")
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--nodes", type=Path, default=None)
    ap.add_argument("--edges", type=Path, default=None)
    ap.add_argument("--alignment", type=Path, default=None)
    ap.add_argument("--primary-meta", type=Path, default=None)
    args = ap.parse_args()
    work_dir = args.work_dir or default_work_dir()
    ensure_dir(work_dir)

    nodes_path = args.nodes or (work_dir / "nodes_draft.json")
    edges_path = args.edges or (work_dir / "edges_gated.json" if (work_dir / "edges_gated.json").exists() else work_dir / "edges_draft.json")
    align_path = args.alignment or (work_dir / "alignment_log.json")
    meta_path = args.primary_meta or (work_dir / "primary_meta.json")

    nodes, _ = load_list_any(nodes_path, "nodes")
    edges, _ = load_list_any(edges_path, "edges")
    alignment, _ = load_list_any(align_path, "alignment_log")
    primary_meta = read_json(meta_path) if meta_path.exists() else {}
    im_p = work_dir / "input_manifest.json"
    has_pdf = read_json(im_p).get("has_pdf") if im_p.exists() else None

    report = validate(nodes, edges, alignment, primary_meta if isinstance(primary_meta, dict) else {}, has_pdf=has_pdf)
    out = work_dir / "graph_validation.json"
    write_json(out, report)
    print(json.dumps({"wrote": str(out), "ok": report["ok"], "n_errors": report["n_errors"], "n_warnings": report["n_warnings"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
