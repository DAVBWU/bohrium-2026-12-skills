#!/usr/bin/env python3
"""Incremental KG update (ID-preserving merge), retraction propagation, and evidence-weighted conflict clustering."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    canonical_term,
    default_work_dir,
    ensure_dir,
    load_list_any,
    normalize_str,
    read_json,
    write_json,
)
from comparability_gate import collect_condition_profiles, gate_pair_conditions
from resolve_entities import resolve as resolve_entities_fn

_TIER_WEIGHT = {"tier1_verified_direct": 3.0, "tier2_scoped_or_inferred": 2.0, "tier3_flagged_review": 0.5}
_STRENGTH_WEIGHT = {"direct_evidence": 1.5, "inferred": 0.8, "unreported": 0.3, "insufficient": 0.2}
_PROPAGATING_RELS = {"supports", "extends_method", "restates_or_replicates", "uses", "outperforms"}


def _year_int(node: Dict[str, Any]) -> int:
    sm = node.get("source_metadata") if isinstance(node.get("source_metadata"), dict) else {}
    m = re.search(r"\b(19\d{2}|20\d{2})\b", str(sm.get("year") or ""))
    return int(m.group(1)) if m else 0


def propagate_retractions(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    retracted_sources: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Propagate retraction_status='retracted' downstream along dependent edges."""
    retracted_sources = {normalize_str(s) for s in (retracted_sources or set()) if s}
    node_by_id = {str(n.get("node_id")): n for n in nodes if n.get("node_id")}
    retracted_nids: Set[str] = set()

    for nid, n in node_by_id.items():
        if normalize_str(n.get("retraction_status")) == "retracted" or normalize_str(n.get("source_id")) in retracted_sources:
            n["retraction_status"] = "retracted"
            n["trust_tier"] = "tier3_flagged_review"
            retracted_nids.add(nid)

    if not retracted_nids:
        return []

    alerts: List[Dict[str, Any]] = []
    # BFS propagation along outgoing dependent edges (or incoming supports/extends from retracted basis)
    queue = list(retracted_nids)
    visited = set(retracted_nids)
    while queue:
        cur = queue.pop(0)
        for e in edges:
            rel = normalize_str(e.get("relation_type"))
            if rel not in _PROPAGATING_RELS:
                continue
            sid, oid = str(e.get("subject_id") or ""), str(e.get("object_id") or "")
            downstream = None
            if sid == cur and oid not in visited:
                downstream = oid
            elif oid == cur and rel in {"extends_method", "uses", "restates_or_replicates"} and sid not in visited:
                downstream = sid
            if downstream and downstream in node_by_id:
                visited.add(downstream)
                queue.append(downstream)
                dn = node_by_id[downstream]
                dn["downstream_retraction_warning"] = True
                dn["retracted_ancestor_ids"] = sorted(set(dn.get("retracted_ancestor_ids") or []) | {cur})
                dn["trust_tier"] = "tier3_flagged_review"
                e["retraction_impact"] = f"Depends on retracted node {cur}"
                alerts.append(
                    {
                        "retracted_origin": cur,
                        "impacted_node_id": downstream,
                        "via_edge_id": e.get("edge_id"),
                        "relation_type": e.get("relation_type"),
                    }
                )
    return alerts


def build_conflict_clusters(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    rejected_edges: List[Dict[str, Any]],
    gate_table: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Aggregate conflicting/competing edges & rejected gate candidates with evidence weights."""
    node_by_id = {str(n.get("node_id")): n for n in nodes if n.get("node_id")}
    gate_by_eid = {str(g.get("edge_id")): g for g in (gate_table or []) if isinstance(g, dict) and g.get("edge_id")}

    clusters: List[Dict[str, Any]] = []
    seq = 0
    seen_pairs: Set[Tuple[str, str, str]] = set()

    def _weight(n: Dict[str, Any], e: Dict[str, Any]) -> float:
        tw = _TIER_WEIGHT.get(str(n.get("trust_tier") or "tier2_scoped_or_inferred"), 1.5)
        sw = _STRENGTH_WEIGHT.get(normalize_str(e.get("evidence_strength")), 1.0)
        if normalize_str(n.get("retraction_status")) == "retracted" or n.get("downstream_retraction_warning"):
            tw *= 0.2
        return round(tw * sw, 2)

    conflict_rels = {"false_conflict", "true_contradiction", "contradicts", "refutes", "citation_distortion", "supersedes"}
    for e in list(edges) + list(rejected_edges or []):
        if not isinstance(e, dict):
            continue
        rel = normalize_str(e.get("relation_type"))
        is_rejected = e in (rejected_edges or [])
        if rel not in conflict_rels and not is_rejected:
            continue
        sid = str(e.get("subject_id") or "")
        oid = str(e.get("object_id") or "")
        pk = (rel, *sorted((sid, oid)))
        if pk in seen_pairs:
            continue
        seen_pairs.add(pk)

        sn = node_by_id.get(sid, {})
        on = node_by_id.get(oid, {})
        ginfo = gate_by_eid.get(str(e.get("edge_id") or ""), {})
        gstatus = e.get("gate_status") or ginfo.get("status") or "unreported"
        failing = e.get("gate_failing_dimensions") or ginfo.get("failing_gates") or []

        if is_rejected:
            ctype = "gate_rejected_comparison"
            resolution = f"Rejected {rel}: comparability gate failed ({gstatus}; failing={failing}). Retain both sides without ranking."
        elif rel == "false_conflict":
            ctype = "false_conflict_different_conditions"
            resolution = f"Apparent disagreement explained by differing conditions ({failing}); not a true contradiction."
        elif rel == "true_contradiction":
            ctype = "true_contradiction"
            resolution = "Comparable conditions with incompatible conclusions; inspect evidence weights and replication status."
        elif rel == "supersedes":
            ctype = "temporal_supersession"
            resolution = "Newer replicated finding or correction supersedes earlier claim."
        elif rel == "citation_distortion":
            ctype = "citation_distortion"
            resolution = "Later citation overstates or distorts the source claim."
        else:
            ctype = "competing_or_refuted_claim"
            resolution = str(e.get("explanation") or "Conflicting claims recorded with provenance.")

        seq += 1
        clusters.append(
            {
                "cluster_id": f"kg-conflict-{seq:03d}",
                "conflict_type": ctype,
                "edge_id": e.get("edge_id"),
                "relation_type": e.get("relation_type"),
                "gate_status": gstatus,
                "failing_dimensions": failing,
                "members": [
                    {
                        "node_id": sid,
                        "source_id": sn.get("source_id"),
                        "year": _year_int(sn) or None,
                        "label": sn.get("normalized_label") or sn.get("surface_form"),
                        "trust_tier": sn.get("trust_tier", "tier2_scoped_or_inferred"),
                        "retraction_status": sn.get("retraction_status", "active"),
                        "evidence_weight": _weight(sn, e),
                    },
                    {
                        "node_id": oid,
                        "source_id": on.get("source_id"),
                        "year": _year_int(on) or None,
                        "label": on.get("normalized_label") or on.get("surface_form"),
                        "trust_tier": on.get("trust_tier", "tier2_scoped_or_inferred"),
                        "retraction_status": on.get("retraction_status", "active"),
                        "evidence_weight": _weight(on, e),
                    },
                ],
                "resolution_summary": resolution,
            }
        )
    return clusters


def incremental_merge(
    base_nodes: List[Dict[str, Any]],
    base_edges: List[Dict[str, Any]],
    base_alignment: List[Dict[str, Any]],
    delta_nodes: List[Dict[str, Any]],
    delta_edges: List[Dict[str, Any]],
    delta_alignment: Optional[List[Dict[str, Any]]] = None,
    batch_label: str = "incremental_batch",
    retracted_sources: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Append delta paper(s) into an existing KG while strictly preserving all existing node_ids & edge_ids."""
    preserved_nids = {str(n["node_id"]) for n in base_nodes if isinstance(n, dict) and n.get("node_id")}
    preserved_eids = {str(e["edge_id"]) for e in base_edges if isinstance(e, dict) and e.get("edge_id")}

    merged_nodes = [dict(n) for n in base_nodes]
    merged_edges = [dict(e) for e in base_edges]
    merged_align = [dict(a) for a in (base_alignment or [])] + [dict(a) for a in (delta_alignment or [])]

    added_nids: List[str] = []
    skipped_dup_nids: List[str] = []
    for n in delta_nodes:
        nid = str(n.get("node_id") or "")
        if not nid or nid in preserved_nids:
            if nid:
                skipped_dup_nids.append(nid)
            continue
        item = dict(n)
        item["added_in_batch"] = batch_label
        merged_nodes.append(item)
        preserved_nids.add(nid)
        added_nids.append(nid)

    added_eids: List[str] = []
    skipped_dup_eids: List[str] = []
    for e in delta_edges:
        eid = str(e.get("edge_id") or "")
        if not eid or eid in preserved_eids:
            if eid:
                skipped_dup_eids.append(eid)
            continue
        item = dict(e)
        item["added_in_batch"] = batch_label
        merged_edges.append(item)
        preserved_eids.add(eid)
        added_eids.append(eid)

    # Re-run entity resolution across combined graph to auto-detect aliases, different instances & concept drift
    resolved = resolve_entities_fn(merged_nodes, merged_edges, merged_align, para_map={})
    retraction_alerts = propagate_retractions(resolved["nodes"], resolved["edges"], retracted_sources=retracted_sources)

    return {
        "nodes": resolved["nodes"],
        "edges": resolved["edges"],
        "alignment_log": resolved["alignment_log"],
        "update_log": {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "batch_label": batch_label,
            "preserved_existing_node_count": len(base_nodes),
            "preserved_existing_edge_count": len(base_edges),
            "added_node_ids": added_nids,
            "added_edge_ids": added_eids,
            "skipped_existing_node_ids": skipped_dup_nids,
            "skipped_existing_edge_ids": skipped_dup_eids,
            "new_alignment_records": resolved["summary"]["n_auto_alignment_records"],
            "temporal_drift_alerts": resolved["temporal_drift_alerts"],
            "retraction_propagation_alerts": retraction_alerts,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Incremental KG merge, retraction propagation, and conflict clustering")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--base-graph", type=Path, default=None, help="Existing result.json / graph_export.json to update incrementally")
    ap.add_argument("--delta-nodes", type=Path, default=None, help="New paper nodes JSON")
    ap.add_argument("--delta-edges", type=Path, default=None, help="New paper edges JSON")
    ap.add_argument("--delta-alignment", type=Path, default=None)
    ap.add_argument("--batch-label", default="incremental_batch_2")
    ap.add_argument("--retracted-source", action="append", default=[], help="Source ID(s) marked retracted")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    retracted_set = set(args.retracted_source or [])

    if args.base_graph and args.base_graph.exists() and (args.delta_nodes or args.delta_edges):
        base = read_json(args.base_graph)
        b_nodes = base.get("nodes") or []
        b_edges = base.get("edges") or []
        b_align = base.get("alignment_log") or []
        d_nodes, _ = load_list_any(args.delta_nodes, "nodes") if args.delta_nodes else ([], {})
        d_edges, _ = load_list_any(args.delta_edges, "edges") if args.delta_edges else ([], {})
        d_align, _ = load_list_any(args.delta_alignment, "alignment_log") if args.delta_alignment else ([], {})
        out = incremental_merge(b_nodes, b_edges, b_align, d_nodes, d_edges, d_align, args.batch_label, retracted_set)
        write_json(args.work_dir / "nodes_draft.json", {"nodes": out["nodes"]})
        write_json(args.work_dir / "edges_draft.json", {"edges": out["edges"]})
        write_json(args.work_dir / "alignment_log.json", {"alignment_log": out["alignment_log"]})
        write_json(args.work_dir / "incremental_update_log.json", out["update_log"])
        print(json.dumps({"mode": "incremental_merge", **out["update_log"]}, ensure_ascii=False))
        return 0

    # Analysis mode on current work_dir graph
    nodes, _ = load_list_any(args.work_dir / "nodes_draft.json", "nodes")
    edges_p = args.work_dir / "edges_gated.json" if (args.work_dir / "edges_gated.json").exists() else args.work_dir / "edges_draft.json"
    edges_raw = read_json(edges_p) if edges_p.exists() else {}
    edges = edges_raw.get("edges") if isinstance(edges_raw, dict) else (edges_raw or [])
    rejected = edges_raw.get("rejected_edges") if isinstance(edges_raw, dict) else []
    gt_raw = read_json(args.work_dir / "gate_table.json") if (args.work_dir / "gate_table.json").exists() else {}
    gates = gt_raw.get("gates") if isinstance(gt_raw, dict) else []

    # Inject trust tiers from provenance_verification.json if available
    pv_p = args.work_dir / "provenance_verification.json"
    if pv_p.exists():
        pv = read_json(pv_p)
        by_n = pv.get("by_node_id") or {}
        for n in nodes:
            nid = str(n.get("node_id") or "")
            if nid in by_n:
                n["trust_tier"] = by_n[nid].get("trust_tier")

    retraction_alerts = propagate_retractions(nodes, edges, retracted_sources=retracted_set)
    clusters = build_conflict_clusters(nodes, edges, rejected or [], gates or [])
    evolution = {
        "n_conflict_clusters": len(clusters),
        "conflict_clusters": clusters,
        "n_retraction_alerts": len(retraction_alerts),
        "retraction_alerts": retraction_alerts,
    }
    write_json(args.work_dir / "evolution_and_conflicts.json", evolution)

    # Auto-generate (or refresh on Step 5 re-runs) primary -> secondary incremental_update_log.json on multi-paper runs
    inc_p = args.work_dir / "incremental_update_log.json"
    distinct_sources = []
    for n in nodes:
        sid = str(n.get("source_id") or "")
        if sid and sid not in distinct_sources:
            distinct_sources.append(sid)
    can_write_auto = True
    if inc_p.exists():
        try:
            existing_inc = read_json(inc_p)
            if isinstance(existing_inc, dict) and existing_inc.get("mode") != "primary_to_secondary_incremental_audit":
                can_write_auto = False  # preserve explicit --base-graph incremental batch log
        except Exception:
            can_write_auto = True
    if can_write_auto and len(distinct_sources) >= 2:
        im_p = args.work_dir / "input_manifest.json"
        pm_p = args.work_dir / "primary_meta.json"
        primary_sid = ""
        if pm_p.exists():
            pm = read_json(pm_p)
            if isinstance(pm, dict) and pm.get("source_id"):
                primary_sid = str(pm["source_id"])
        if not primary_sid and im_p.exists():
            im = read_json(im_p)
            for d in (im.get("authoritative_documents") or []) if isinstance(im, dict) else []:
                if isinstance(d, dict) and normalize_str(d.get("role")) == "primary":
                    primary_sid = str(d.get("source_id") or d.get("id") or "")
                    break
        if not primary_sid or primary_sid not in distinct_sources:
            primary_sid = distinct_sources[0]
        added_sids = [s for s in distinct_sources if s != primary_sid]
        base_nids = [str(n["node_id"]) for n in nodes if str(n.get("source_id") or "") == primary_sid and n.get("node_id")]
        added_nids = [str(n["node_id"]) for n in nodes if str(n.get("source_id") or "") in added_sids and n.get("node_id")]
        base_eids = [str(e["edge_id"]) for e in edges if str(e.get("source_id") or "") == primary_sid and e.get("edge_id")]
        added_eids = [str(e["edge_id"]) for e in edges if str(e.get("source_id") or "") in added_sids and e.get("edge_id")]
        align_list, _ = load_list_any(args.work_dir / "alignment_log.json", "alignment_log")
        n_by_id = {str(n.get("node_id") or ""): n for n in nodes if n.get("node_id")}

        def _is_cross_paper_align(a: Dict[str, Any]) -> bool:
            sids: Set[str] = set()
            ls = str((n_by_id.get(str(a.get("left_node_id") or "")) or {}).get("source_id") or "").strip()
            rs = str((n_by_id.get(str(a.get("right_node_id") or "")) or {}).get("source_id") or "").strip()
            if ls:
                sids.add(ls)
            if rs:
                sids.add(rs)
            for loc in a.get("evidence_locators") or []:
                if isinstance(loc, dict):
                    es = str(loc.get("source_id") or "").strip()
                    if es:
                        sids.add(es)
            return len(sids) >= 2

        cross_aligns = [a for a in align_list if isinstance(a, dict) and _is_cross_paper_align(a)]
        within_aligns = [a for a in align_list if isinstance(a, dict) and not _is_cross_paper_align(a)]
        auto_log = {
            "mode": "primary_to_secondary_incremental_audit",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "base_source_ids": [primary_sid],
            "added_source_ids": added_sids,
            "preserved_existing_node_count": len(base_nids),
            "preserved_existing_edge_count": len(base_eids),
            "preserved_base_node_ids": base_nids,
            "added_node_count": len(added_nids),
            "added_edge_count": len(added_eids),
            "added_node_ids": added_nids,
            "added_edge_ids": added_eids,
            "within_paper_alignment_summary": {
                "merged": sum(1 for a in within_aligns if normalize_str(a.get("decision")) == "merged"),
                "not_merged": sum(1 for a in within_aligns if normalize_str(a.get("decision")) == "not_merged"),
                "deferred": sum(1 for a in within_aligns if normalize_str(a.get("decision")) == "deferred"),
            },
            "cross_paper_alignment_summary": {
                "merged": sum(1 for a in cross_aligns if normalize_str(a.get("decision")) == "merged"),
                "not_merged": sum(1 for a in cross_aligns if normalize_str(a.get("decision")) == "not_merged"),
                "deferred": sum(1 for a in cross_aligns if normalize_str(a.get("decision")) == "deferred"),
            },
            "gate_rejected_edges_count": len(rejected or []),
            "conflict_clusters_count": len(clusters),
            "retraction_propagation_alerts": retraction_alerts,
            "policy": "Existing primary-paper node_ids and edge_ids are preserved unchanged; added secondary-paper entities are linked via explicit alignment_log and comparability gates.",
        }
        write_json(inc_p, auto_log)

    print(json.dumps({"mode": "analyze", "n_conflict_clusters": len(clusters), "n_retraction_alerts": len(retraction_alerts), "incremental_log_written": inc_p.exists()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
