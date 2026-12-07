#!/usr/bin/env python3
"""Low-friction authoring helper: expands compact reading notes into conditional KG nodes & edges.

Reduces authoring friction (cold-start ROI) by turning lightweight notes ({surface_form, claim, quote,
source_id, paragraph_id, scope}) and relations ({from, rel, to, quote}) into full schema-ready
nodes_draft.json and edges_draft.json, canonicalizing OpenIE predicates onto the controlled spine.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from common import (
    canonicalize_relation,
    compute_content_hash,
    default_work_dir,
    ensure_dir,
    extract_epistemic_profile,
    infer_citation_stance,
    load_entity_types,
    load_relation_defaults_and_aliases,
    normalize_str,
    read_json,
    write_json,
)


def _slug(s: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "-", (s or "item").lower()).strip("-")
    return out[:36] or "item"


def _infer_entity_type(note: Dict[str, Any], valid_types: set) -> str:
    et = normalize_str(note.get("entity_type") or note.get("type"))
    if et in valid_types:
        return et
    txt = f"{note.get('surface_form') or ''} {note.get('claim') or ''}".lower()
    if re.search(r"\b(?:dataset|corpus|benchmark|cohort|registry)\b", txt):
        return "dataset_or_corpus" if "dataset_or_corpus" in valid_types else "material"
    if re.search(r"\b(?:theory|framework|concept|paradigm|construct)\b", txt):
        return "concept_or_theory" if "concept_or_theory" in valid_types else "conclusion"
    if re.search(r"\b(?:accuracy|f1|rmse|thickness|auc|latency|score|metric|rate)\b", txt):
        return "metric"
    if re.search(r"\b(?:method|algorithm|model|microscopy|protocol|stem|eels|assay)\b", txt):
        return "method"
    if re.search(r"\b(?:electrode|electrolyte|catalyst|material|compound|sample|cell)\b", txt):
        return "material"
    return "conclusion"


def expand_notes(payload: Dict[str, Any], case_id: str) -> Dict[str, Any]:
    valid_et = load_entity_types()
    rel_defaults, _ = load_relation_defaults_and_aliases()

    sources_by_id: Dict[str, Dict[str, Any]] = {}
    for s in payload.get("sources") or []:
        if isinstance(s, dict) and s.get("source_id"):
            sources_by_id[str(s["source_id"])] = s

    nodes: List[Dict[str, Any]] = []
    alias_to_nid: Dict[str, str] = {}

    for idx, n in enumerate(payload.get("notes") or payload.get("nodes") or [], start=1):
        if not isinstance(n, dict):
            continue
        sid = str(n.get("source_id") or payload.get("default_source_id") or "paper-1")
        pid = str(n.get("paragraph_id") or "unreported")
        surf = str(n.get("surface_form") or n.get("entity") or n.get("label") or f"entity-{idx}").strip()
        et = _infer_entity_type(n, valid_et)
        nid = str(n.get("node_id") or f"{case_id}:n-{_slug(sid)}-{et}-{idx:03d}")
        claim = str(n.get("author_claim") or n.get("claim") or surf).strip()
        backed = str(n.get("evidence_backed_claim") or claim).strip()
        quote = str(n.get("quote") or n.get("evidence") or "").strip()

        raw_scope = n.get("claim_scope") or n.get("scope")
        if isinstance(raw_scope, dict):
            scope = raw_scope
        else:
            scope = {
                "sample": str(n.get("sample") or "unreported"),
                "method": str(n.get("method") or "unreported"),
                "metric": str(n.get("metric") or "unreported"),
                "conditions": n.get("conditions") if isinstance(n.get("conditions"), dict) else {},
                "boundary": str(raw_scope or "scoped to cited paragraph"),
            }

        src_meta_in = n.get("source_metadata") if isinstance(n.get("source_metadata"), dict) else sources_by_id.get(sid, {})
        src_meta = {
            "paper": str(src_meta_in.get("paper") or src_meta_in.get("title") or "unreported"),
            "authors": str(src_meta_in.get("authors") or "unreported"),
            "year": str(src_meta_in.get("year") or "unreported"),
            "version": str(src_meta_in.get("version") or "unreported"),
            "identifier": str(src_meta_in.get("identifier") or src_meta_in.get("doi") or "unreported"),
            "license": str(src_meta_in.get("license") or "unreported"),
        }

        ep = extract_epistemic_profile(claim, quote)
        st = str(n.get("statement_type") or "own_finding")
        conf = str(n.get("confidence") or ("insufficient" if not quote else ("inferred" if st == "speculation" else "reported")))

        node: Dict[str, Any] = {
            "node_id": nid,
            "entity_type": et,
            "surface_form": surf,
            "normalized_label": str(n.get("normalized_label") or surf),
            "node_paradigm": str(n.get("node_paradigm") or ("theoretical_construct" if et == "concept_or_theory" else "empirical_entity")),
            "claim_scope": scope,
            "author_claim": claim,
            "evidence_backed_claim": backed,
            "statement_type": st,
            "source_id": sid,
            "paragraph_id": pid,
            "quote": quote,
            "page": str(n.get("page") or "unreported"),
            "evidence_modality": str(n.get("evidence_modality") or "text"),
            "source_metadata": src_meta,
            "confidence": conf,
            "epistemic_profile": ep,
            "retraction_status": str(n.get("retraction_status") or "active"),
            "ontology_alignment": n.get("ontology_alignment")
            or {"status": "unmapped_novel_term", "uri": None},
        }
        if isinstance(n.get("custom_attributes"), dict):
            node["custom_attributes"] = n["custom_attributes"]
        node["content_hash"] = compute_content_hash(node, ["entity_type", "surface_form", "source_id", "paragraph_id", "evidence_backed_claim"])
        nodes.append(node)
        alias_to_nid[nid] = nid
        alias_to_nid[surf.lower()] = nid
        if n.get("key"):
            alias_to_nid[str(n["key"]).lower()] = nid

    node_by_id = {n["node_id"]: n for n in nodes}
    edges: List[Dict[str, Any]] = []
    for idx, r in enumerate(payload.get("relations") or payload.get("edges") or [], start=1):
        if not isinstance(r, dict):
            continue
        raw_s = str(r.get("subject_id") or r.get("from") or "")
        raw_o = str(r.get("object_id") or r.get("to") or "")
        subj_id = alias_to_nid.get(raw_s, alias_to_nid.get(raw_s.lower(), raw_s))
        obj_id = alias_to_nid.get(raw_o, alias_to_nid.get(raw_o.lower(), raw_o))

        canon_rel, raw_rel = canonicalize_relation(r.get("relation_type") or r.get("rel") or r.get("predicate"))
        direction = str(r.get("direction") or rel_defaults.get(canon_rel) or "subject_to_object")
        subj_node = node_by_id.get(subj_id, {})
        obj_node = node_by_id.get(obj_id, {})
        sid = str(r.get("source_id") or subj_node.get("source_id") or payload.get("default_source_id") or "paper-1")
        pid = str(r.get("paragraph_id") or subj_node.get("paragraph_id") or "unreported")
        quote = str(r.get("quote") or r.get("evidence") or "").strip()
        ev_str = str(r.get("evidence_strength") or ("direct_evidence" if quote else "insufficient"))
        conf = str(r.get("confidence") or ("reported" if ev_str == "direct_evidence" else ev_str))

        edge: Dict[str, Any] = {
            "edge_id": str(r.get("edge_id") or f"{case_id}:e-{idx:03d}"),
            "subject_id": subj_id,
            "object_id": obj_id,
            "relation_type": canon_rel,
            "direction": direction,
            "applicable_conditions": r.get("applicable_conditions") if isinstance(r.get("applicable_conditions"), dict) else {},
            "evidence_strength": ev_str,
            "source_id": sid,
            "paragraph_id": pid,
            "quote": quote,
            "page": str(r.get("page") or "unreported"),
            "evidence_modality": str(r.get("evidence_modality") or "text"),
            "confidence": conf,
            "explanation": str(r.get("explanation") or f"{subj_node.get('surface_form', subj_id)} {canon_rel} {obj_node.get('surface_form', obj_id)}."),
        }
        if raw_rel:
            edge["raw_relation_label"] = raw_rel
        edge["citation_stance"] = infer_citation_stance(edge, subj_node, obj_node)
        edge["epistemic_profile"] = extract_epistemic_profile(edge["explanation"], quote)
        edges.append(edge)

    return {"nodes": nodes, "edges": edges, "sources": list(sources_by_id.values())}


def main() -> int:
    ap = argparse.ArgumentParser(description="Expand compact reading notes into conditional KG nodes & edges")
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    raw = read_json(args.notes)
    case_id = str(raw.get("case_id") or "") if isinstance(raw, dict) else ""
    if not case_id and args.case and args.case.exists():
        cobj = read_json(args.case)
        if isinstance(cobj, dict):
            case_id = str(cobj.get("case_id") or cobj.get("id") or "")
    case_id = case_id or "kg-case"

    expanded = expand_notes(raw if isinstance(raw, dict) else {}, case_id)
    write_json(args.work_dir / "nodes_draft.json", {"nodes": expanded["nodes"], "authored_via": "scripts/assist_authoring.py"})
    write_json(args.work_dir / "edges_draft.json", {"edges": expanded["edges"], "authored_via": "scripts/assist_authoring.py"})
    if expanded["sources"] and not (args.work_dir / "sources.json").exists():
        write_json(args.work_dir / "sources.json", {"sources": expanded["sources"]})
    print(json.dumps({"n_nodes": len(expanded["nodes"]), "n_edges": len(expanded["edges"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
