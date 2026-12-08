#!/usr/bin/env python3
"""Deterministic entity resolution, abbreviation mining, OpenIE predicate normalization, and temporal drift audit."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    canonical_term,
    canonicalize_relation,
    compute_content_hash,
    default_work_dir,
    emptyish,
    ensure_dir,
    extract_epistemic_profile,
    infer_citation_stance,
    load_list_any,
    load_relation_defaults_and_aliases,
    normalize_str,
    read_json,
    short_quote,
    write_json,
)

# Inline definition pattern: "solid-electrolyte interphase (SEI)", "glassy carbon (GC)"
_ABBR_DEF_RE = re.compile(
    r"\b([A-Za-z][A-Za-z0-9\-/\s]{3,75}?)\s*\(([A-Za-z][A-Za-z0-9\-]{1,14})\)",
)
_INSTANCE_KEYS = ("electrode", "electrolyte", "protocol", "dataset", "dataset_version", "sample", "sample_population", "cell")


def mine_abbreviations(para_map: Dict[str, Any]) -> Dict[str, Dict[str, List[Dict[str, str]]]]:
    """Extract inline full-form <-> abbreviation definitions per source_id directly from paragraph_map."""
    out: Dict[str, Dict[str, List[Dict[str, str]]]] = {}
    for p in para_map.get("paragraphs") or []:
        if not isinstance(p, dict):
            continue
        sid = str(p.get("source_id") or "")
        pid = str(p.get("paragraph_id") or "")
        txt = str(p.get("text") or "")
        for m in _ABBR_DEF_RE.finditer(txt):
            full = m.group(1).strip()
            abbr = m.group(2).strip()
            # Filter out non-abbreviation parentheticals like "value (p < 0.05)" or "(1)" or "(v/v)"
            if not any(ch.isupper() for ch in abbr) or abbr.isdigit() or len(full.split()) < 2:
                continue
            # Check acronym plausibility: first letter of abbr matches one of the words in full
            words = [w for w in re.split(r"[\s\-/]+", full) if w]
            initials = "".join(w[0].lower() for w in words if w)
            if abbr[0].lower() not in initials:
                continue
            # Trim leading determiners/verbs from full form
            full_clean = re.sub(r"^(?:the|a|an|this|these|our|of|for|in|with|using|as)\s+", "", full, flags=re.I).strip()
            if len(full_clean.split()) < 2:
                continue
            key = canonical_term(abbr)
            out.setdefault(sid, {}).setdefault(key, []).append(
                {
                    "abbr": abbr,
                    "full_form": full_clean,
                    "canonical_full": canonical_term(full_clean),
                    "source_id": sid,
                    "paragraph_id": pid,
                    "quote": short_quote(m.group(0), 140),
                }
            )
    return out


def _extract_node_conditions(node: Dict[str, Any]) -> Dict[str, str]:
    conds: Dict[str, str] = {}
    scope = node.get("claim_scope")
    if isinstance(scope, dict):
        for k in ("sample", "method", "metric", "electrode", "electrolyte", "protocol", "dataset", "dataset_version"):
            v = scope.get(k)
            if not emptyish(v) and not isinstance(v, dict):
                conds[k] = str(v)
        nested = scope.get("conditions")
        if isinstance(nested, dict):
            for ck, cv in nested.items():
                if not emptyish(cv):
                    conds[str(ck)] = str(cv)
    return conds


def _node_year(node: Dict[str, Any]) -> Optional[int]:
    sm = node.get("source_metadata") if isinstance(node.get("source_metadata"), dict) else {}
    y = str(sm.get("year") or "").strip()
    m = re.search(r"\b(19\d{2}|20\d{2})\b", y)
    return int(m.group(1)) if m else None


def _differing_instance_dims(a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    ca = _extract_node_conditions(a)
    cb = _extract_node_conditions(b)
    diffs: List[str] = []
    for k in _INSTANCE_KEYS:
        va, vb = ca.get(k), cb.get(k)
        if va and vb and canonical_term(va) != canonical_term(vb):
            diffs.append(k)
    return diffs


def _normalize_draft_keys(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    auth_meta_by_sid: Optional[Dict[str, Dict[str, Any]]] = None,
    para_map: Optional[Dict[str, Any]] = None,
) -> None:
    """Normalize common LLM draft field aliases and strictly hydrate missing per-source metadata, PDF pages, and default edge directions."""
    meta_map = auth_meta_by_sid or {}
    by_doc = (para_map or {}).get("by_document") if isinstance(para_map, dict) else {}
    rel_defaults, _ = load_relation_defaults_and_aliases()
    for idx, n in enumerate(nodes, start=1):
        if not isinstance(n, dict):
            continue
        if not n.get("node_id") and n.get("id"):
            n["node_id"] = str(n["id"])
        if not n.get("source_id") and (n.get("source_document_id") or n.get("doc_id")):
            n["source_id"] = str(n.get("source_document_id") or n.get("doc_id"))
        if not n.get("surface_form") and (n.get("label") or n.get("name")):
            n["surface_form"] = str(n.get("label") or n.get("name"))
        if not n.get("entity_type") and n.get("type"):
            n["entity_type"] = str(n["type"])
        if not n.get("quote") and (n.get("evidence") or n.get("snippet")):
            n["quote"] = str(n.get("evidence") or n.get("snippet"))
        if not n.get("normalized_label") and n.get("surface_form"):
            n["normalized_label"] = n["surface_form"]
        sid = str(n.get("source_id") or "")
        pid = str(n.get("paragraph_id") or "")
        p_rec = (by_doc.get(sid) or {}).get(pid) if isinstance(by_doc, dict) else None
        if emptyish(n.get("page")):
            n["page"] = str(p_rec.get("page")) if (isinstance(p_rec, dict) and not emptyish(p_rec.get("page"))) else "unreported"
        # Hydrate missing source_metadata strictly from THIS node's exact source_id in corpus-manifest (skipping all-unreported stubs)
        if sid and sid in meta_map:
            sm = n.get("source_metadata")
            if not isinstance(sm, dict) or not any(not emptyish(sm.get(k)) for k in ("identifier", "doi", "paper", "title")):
                m = meta_map[sid]
                n["source_metadata"] = {
                    "paper": m.get("title") or m.get("paper") or "unreported",
                    "authors": m.get("authors") or "unreported",
                    "year": str(m.get("year") or "unreported"),
                    "identifier": m.get("doi") or m.get("identifier") or "unreported",
                    "license": m.get("license") or "unreported",
                }
    for idx, e in enumerate(edges, start=1):
        if not isinstance(e, dict):
            continue
        if not e.get("edge_id") and e.get("id"):
            e["edge_id"] = str(e["id"])
        if not e.get("subject_id"):
            for k in ("source", "from", "head", "from_id"):
                if e.get(k):
                    e["subject_id"] = str(e[k])
                    break
        if not e.get("object_id"):
            for k in ("target", "to", "tail", "to_id"):
                if e.get(k):
                    e["object_id"] = str(e[k])
                    break
        if not e.get("relation_type"):
            for k in ("relation", "predicate", "label", "type"):
                if e.get(k):
                    e["relation_type"] = str(e[k])
                    break
        if not e.get("source_id") and (e.get("source_document_id") or e.get("doc_id")):
            e["source_id"] = str(e.get("source_document_id") or e.get("doc_id"))
        if not e.get("quote") and (e.get("evidence") or e.get("snippet")):
            e["quote"] = str(e.get("evidence") or e.get("snippet"))
        esid = str(e.get("source_id") or "")
        epid = str(e.get("paragraph_id") or "")
        ep_rec = (by_doc.get(esid) or {}).get(epid) if isinstance(by_doc, dict) else None
        if emptyish(e.get("page")):
            e["page"] = str(ep_rec.get("page")) if (isinstance(ep_rec, dict) and not emptyish(ep_rec.get("page"))) else "unreported"
        if emptyish(e.get("direction")):
            rel_norm = normalize_str(e.get("relation_type"))
            e["direction"] = rel_defaults.get(rel_norm, "subject_to_object")


def resolve(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    existing_alignment: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
    auth_meta_by_sid: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    _normalize_draft_keys(nodes, edges, auth_meta_by_sid=auth_meta_by_sid, para_map=para_map)
    abbr_index = mine_abbreviations(para_map or {})
    alignment = [dict(a) for a in (existing_alignment or []) if isinstance(a, dict)]
    logged_pairs: Set[Tuple[str, str]] = set()
    for a in alignment:
        l_id, r_id = str(a.get("left_node_id") or ""), str(a.get("right_node_id") or "")
        if l_id and r_id:
            logged_pairs.add(tuple(sorted((l_id, r_id))))

    # Enrich nodes with epistemic_profile + content_hash + canonical_key
    node_by_id: Dict[str, Dict[str, Any]] = {}
    for n in nodes:
        nid = str(n.get("node_id") or "")
        if not nid:
            continue
        node_by_id[nid] = n
        if not isinstance(n.get("epistemic_profile"), dict):
            n["epistemic_profile"] = extract_epistemic_profile(
                str(n.get("author_claim") or n.get("evidence_backed_claim") or ""),
                str(n.get("quote") or ""),
            )
        if not n.get("content_hash"):
            n["content_hash"] = compute_content_hash(
                n, ["entity_type", "surface_form", "source_id", "paragraph_id", "evidence_backed_claim"]
            )
        n.setdefault("retraction_status", "active")

    # Normalize free-form OpenIE predicates onto controlled spine + infer citation_stance & epistemic_profile
    normalized_predicates: List[Dict[str, Any]] = []
    for e in edges:
        canon_rel, raw_rel = canonicalize_relation(e.get("relation_type"))
        if raw_rel:
            e["raw_relation_label"] = raw_rel
            e["relation_type"] = canon_rel
            normalized_predicates.append({"edge_id": e.get("edge_id"), "from": raw_rel, "to": canon_rel})
        subj = node_by_id.get(str(e.get("subject_id") or ""))
        obj = node_by_id.get(str(e.get("object_id") or ""))
        e["citation_stance"] = infer_citation_stance(e, subj, obj)
        if not isinstance(e.get("epistemic_profile"), dict):
            e["epistemic_profile"] = extract_epistemic_profile(str(e.get("explanation") or ""), str(e.get("quote") or ""))

    # Detect unlogged alias / homonym / temporal concept drift pairs across nodes
    auto_records: List[Dict[str, Any]] = []
    drift_alerts: List[Dict[str, Any]] = []
    n_list = list(nodes)
    for i in range(len(n_list)):
        a = n_list[i]
        aid = str(a.get("node_id") or "")
        if not aid:
            continue
        sa = canonical_term(a.get("surface_form") or "")
        la = canonical_term(a.get("normalized_label") or "")
        sid_a = str(a.get("source_id") or "")
        et_a = normalize_str(a.get("entity_type"))

        for j in range(i + 1, len(n_list)):
            b = n_list[j]
            bid = str(b.get("node_id") or "")
            if not bid or et_a != normalize_str(b.get("entity_type")):
                continue
            pk = tuple(sorted((aid, bid)))
            if pk in logged_pairs:
                continue

            sb = canonical_term(b.get("surface_form") or "")
            lb = canonical_term(b.get("normalized_label") or "")
            sid_b = str(b.get("source_id") or "")

            # Match if identical surface/label OR text-mined abbreviation equivalence
            same_surface = bool(sa and sb and (sa == sb or (la and lb and la == lb)))
            abbr_match_locs: List[Dict[str, str]] = []
            if not same_surface and sid_a == sid_b:
                doc_abbrs = abbr_index.get(sid_a, {})
                for cand_abbr, cand_full in ((sa, sb), (sb, sa)):
                    for rec in doc_abbrs.get(cand_abbr, []):
                        if rec["canonical_full"] == cand_full or cand_full in rec["canonical_full"]:
                            abbr_match_locs.append(
                                {"source_id": rec["source_id"], "paragraph_id": rec["paragraph_id"], "quote": rec["quote"]}
                            )
            if not same_surface and not abbr_match_locs:
                continue

            diffs = _differing_instance_dims(a, b)
            ya, yb = _node_year(a), _node_year(b)
            year_gap = abs(ya - yb) if (ya and yb) else 0

            # Build dual locators
            locs = [
                {"source_id": sid_a, "paragraph_id": str(a.get("paragraph_id") or "unreported"), "quote": short_quote(str(a.get("quote") or ""), 150)},
                {"source_id": sid_b, "paragraph_id": str(b.get("paragraph_id") or "unreported"), "quote": short_quote(str(b.get("quote") or ""), 150)},
            ]

            if sid_a == sid_b and not diffs:
                rec = {
                    "alignment_id": f"auto-merge-{len(auto_records) + 1:03d}",
                    "decision": "merged",
                    "conflict_kind": "none",
                    "left_node_id": aid,
                    "right_node_id": bid,
                    "left_surface": a.get("surface_form"),
                    "right_surface": b.get("surface_form"),
                    "rationale": f"Same paper ({sid_a}) with matching surface/abbreviation expansion and compatible claim_scope.",
                    "evidence_locators": abbr_match_locs[:2] if len(abbr_match_locs) >= 2 else locs,
                    "auto_detected": True,
                }
                alignment.append(rec)
                auto_records.append(rec)
                logged_pairs.add(pk)
            elif sid_a != sid_b:
                if year_gap >= 5 and (et_a in {"concept_or_theory", "method", "task"} or diffs):
                    ckind = "temporal_concept_drift"
                    rationale = (
                        f"Same term '{a.get('surface_form')}' appears across papers {ya} vs {yb} "
                        f"(gap={year_gap}y{', differing ' + ', '.join(diffs) if diffs else ''}); "
                        "kept separate to prevent temporal concept drift."
                    )
                    drift_alerts.append(
                        {"left_node_id": aid, "right_node_id": bid, "term": a.get("surface_form"), "years": [ya, yb], "differing_dims": diffs}
                    )
                elif diffs:
                    ckind = "different_physical_instance"
                    rationale = (
                        f"Same generic term '{a.get('surface_form')}' across papers ({sid_a} vs {sid_b}), "
                        f"but {', '.join(diffs)} differ; kept distinct nodes."
                    )
                else:
                    ckind = "unverified_cross_paper_candidate"
                    rationale = (
                        f"Same term '{a.get('surface_form')}' across papers ({sid_a} vs {sid_b}) without explicit "
                        "same-instance confirmation; deferred to avoid forced merge."
                    )
                rec = {
                    "alignment_id": f"auto-notmerge-{len(auto_records) + 1:03d}",
                    "decision": "not_merged" if ckind != "unverified_cross_paper_candidate" else "deferred",
                    "conflict_kind": ckind,
                    "left_node_id": aid,
                    "right_node_id": bid,
                    "left_surface": a.get("surface_form"),
                    "right_surface": b.get("surface_form"),
                    "differing_dimensions": diffs,
                    "year_gap": year_gap,
                    "rationale": rationale,
                    "evidence_locators": locs,
                    "auto_detected": True,
                }
                alignment.append(rec)
                auto_records.append(rec)
                logged_pairs.add(pk)

    return {
        "nodes": nodes,
        "edges": edges,
        "alignment_log": alignment,
        "summary": {
            "n_abbreviations_mined": sum(len(v) for v in abbr_index.values()),
            "n_predicates_normalized": len(normalized_predicates),
            "n_auto_alignment_records": len(auto_records),
            "n_temporal_drift_alerts": len(drift_alerts),
            "total_alignment_records": len(alignment),
        },
        "abbreviations_mined": abbr_index,
        "normalized_predicates": normalized_predicates,
        "temporal_drift_alerts": drift_alerts,
    }


def _pick_input_path(explicit: Optional[Path], shard_dir: Path, draft_file: Path) -> Path:
    """Prefer non-empty shard dir ONLY when newer than draft_file (prevents empty-dir wipe AND prevents stale shards clobbering Step 5 draft edits)."""
    if explicit is not None:
        return explicit
    shards = [p for p in shard_dir.glob("*.json") if p.is_file()] if shard_dir.is_dir() else []
    if shards:
        if draft_file.is_file():
            newest_shard = max(p.stat().st_mtime for p in shards)
            if draft_file.stat().st_mtime >= newest_shard:
                return draft_file
        return shard_dir
    return draft_file


def _collapse_same_paper_merges(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Actually deduplicate same-paper merged alias nodes, absorb into canonical node.aliases, and rewire edges."""
    node_by_id = {str(n.get("node_id") or ""): n for n in nodes if isinstance(n, dict) and n.get("node_id")}
    redirect: Dict[str, str] = {}
    collapsed: List[Dict[str, Any]] = []
    for a in alignment or []:
        if not isinstance(a, dict) or normalize_str(a.get("decision")) != "merged":
            continue
        lid = str(a.get("left_node_id") or "")
        rid = str(a.get("right_node_id") or "")
        ln, rn = node_by_id.get(lid), node_by_id.get(rid)
        if not ln or not rn or lid == rid:
            continue
        if str(ln.get("source_id") or "") != str(rn.get("source_id") or ""):
            continue
        if _differing_instance_dims(ln, rn):
            continue
        # Keep the node with longer normalized/surface form as canonical
        l_score = len(str(ln.get("surface_form") or ""))
        r_score = len(str(rn.get("surface_form") or ""))
        canon_id, absorbed_id = (lid, rid) if l_score >= r_score else (rid, lid)
        while canon_id in redirect:
            canon_id = redirect[canon_id]
        if absorbed_id == canon_id or absorbed_id in redirect:
            continue
        redirect[absorbed_id] = canon_id
        canon_n = node_by_id[canon_id]
        abs_n = node_by_id[absorbed_id]
        aliases = list(canon_n.get("aliases") or [])
        for cand in (abs_n.get("surface_form"), abs_n.get("normalized_label")):
            if cand and cand != canon_n.get("surface_form") and cand not in aliases:
                aliases.append(str(cand))
        canon_n["aliases"] = aliases
        canon_n["absorbed_node_ids"] = sorted(set(canon_n.get("absorbed_node_ids") or []) | {absorbed_id})
        a["canonical_node_id"] = canon_id
        a["absorbed_node_id"] = absorbed_id
        collapsed.append({"canonical_node_id": canon_id, "absorbed_node_id": absorbed_id})

    if not redirect:
        return nodes, edges, collapsed

    kept_nodes = [n for n in nodes if str(n.get("node_id") or "") not in redirect]
    for e in edges:
        if not isinstance(e, dict):
            continue
        sid = str(e.get("subject_id") or "")
        oid = str(e.get("object_id") or "")
        if sid in redirect:
            e["subject_id"] = redirect[sid]
        if oid in redirect:
            e["object_id"] = redirect[oid]
    return kept_nodes, edges, collapsed


def main() -> int:
    ap = argparse.ArgumentParser(description="Resolve entities, mine abbreviations, normalize predicates, and detect temporal drift")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--nodes", type=Path, default=None)
    ap.add_argument("--edges", type=Path, default=None)
    ap.add_argument("--alignment", type=Path, default=None)
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--auto-append-alignment", action="store_true", help="Append auto-detected candidates into alignment_log.json")
    ap.add_argument("--collapse-merges", action="store_true", help="Collapse verified same-paper merged duplicate nodes and rewire edges")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    nodes_p = _pick_input_path(args.nodes, args.work_dir / "nodes", args.work_dir / "nodes_draft.json")
    edges_p = _pick_input_path(args.edges, args.work_dir / "edges", args.work_dir / "edges_draft.json")
    align_p = args.alignment or (args.work_dir / "alignment_log.json")
    pmap_p = args.paragraph_map or (args.work_dir / "paragraph_map.json")

    nodes, _ = load_list_any(nodes_p, "nodes")
    edges, _ = load_list_any(edges_p, "edges")
    alignment, _ = load_list_any(align_p, "alignment_log")
    para_map = read_json(pmap_p) if pmap_p.exists() else {}

    # Load authoritative per-source metadata from input_manifest.json (strictly keyed by exact source_id)
    auth_meta_by_sid: Dict[str, Dict[str, Any]] = {}
    im_p = args.work_dir / "input_manifest.json"
    if im_p.exists():
        im = read_json(im_p)
        if isinstance(im, dict):
            for d in im.get("authoritative_documents") or []:
                if isinstance(d, dict):
                    sid = str(d.get("source_id") or d.get("source_document_id") or d.get("id") or "")
                    if sid:
                        auth_meta_by_sid[sid] = d

    res = resolve(nodes, edges, alignment, para_map, auth_meta_by_sid=auth_meta_by_sid)
    out_nodes, out_edges = res["nodes"], res["edges"]
    collapsed: List[Dict[str, Any]] = []
    if args.collapse_merges and out_nodes:
        out_nodes, out_edges, collapsed = _collapse_same_paper_merges(out_nodes, out_edges, res["alignment_log"])

    # Safety guard: never overwrite a non-empty nodes_draft.json with empty list
    if out_nodes or not (args.work_dir / "nodes_draft.json").exists():
        write_json(args.work_dir / "nodes_draft.json", {"nodes": out_nodes})
    if out_edges or not (args.work_dir / "edges_draft.json").exists():
        write_json(args.work_dir / "edges_draft.json", {"edges": out_edges})

    # Always append high-confidence auto-detected candidates (same-paper merges + cross-paper distinctions/drift)
    if args.auto_append_alignment or not align_p.exists():
        write_json(args.work_dir / "alignment_log.json", {"alignment_log": res["alignment_log"]})
    else:
        cur_align = [dict(a) for a in alignment]
        auto_useful = [
            a for a in res["alignment_log"]
            if a.get("auto_detected") and (
                a.get("conflict_kind") in {"different_physical_instance", "temporal_concept_drift"}
                or normalize_str(a.get("decision")) == "merged"
            )
        ]
        if auto_useful:
            cur_align.extend(auto_useful)
            write_json(args.work_dir / "alignment_log.json", {"alignment_log": cur_align})

    redirects = {c["absorbed_node_id"]: c["canonical_node_id"] for c in collapsed if isinstance(c, dict) and c.get("absorbed_node_id") and c.get("canonical_node_id")}
    summary = {**res["summary"], "n_nodes_collapsed": len(collapsed)}
    write_json(
        args.work_dir / "entity_resolution_report.json",
        {
            "summary": summary,
            "abbreviations_mined": res["abbreviations_mined"],
            "normalized_predicates": res["normalized_predicates"],
            "temporal_drift_alerts": res["temporal_drift_alerts"],
            "collapsed_merges": collapsed,
            "node_id_redirects": redirects,
            "candidate_alignments": [a for a in res["alignment_log"] if a.get("auto_detected")],
        },
    )
    print(json.dumps({"wrote": str(args.work_dir / "entity_resolution_report.json"), **summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
