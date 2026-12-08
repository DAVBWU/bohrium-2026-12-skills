#!/usr/bin/env python3
"""Reconstruct paper argumentation graph (Mermaid + orphan inference detection) and conflict clusters."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    EVIDENCE_VERB_TO_GROUP,
    POLARITY_GROUPS,
    default_work_dir,
    ensure_dir,
    infer_assertion_paradigm,
    infer_discourse_role,
    load_nanopubs_any,
    normalize_str,
    read_json,
    tokenize,
    write_json,
)

_NEG_RE = re.compile(
    r"\b(?:did\s+not|didn't|does\s+not|do\s+not|was\s+not|were\s+not|not\s+reliably|"
    r"not\s+significant|nonsignificant|non[- ]significant|no\s+significant|failed\s+to|no\s+evidence|not\s+supported)\b",
    re.I,
)

_STOP = {
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "by", "with",
    "from", "as", "is", "are", "was", "were", "that", "this", "study", "paper", "result",
    "results", "data", "effect", "significant", "reported", "under", "among", "only",
    "not", "no", "non", "between", "group", "groups", "time", "rate", "score", "mean",
    "value", "using", "compared", "versus", "showed", "found", "increased", "decreased",
}


def _distinctive_tokens(text: str) -> Set[str]:
    return {t for t in tokenize(text) if t not in _STOP and len(t) >= 3}


_FDR_CAVEAT_RE = re.compile(
    r"\bdid\s+not\s+survive\s+(?:fdr|bonferroni|multiple[- ]testing|correction)\b",
    re.I,
)


def _polarity(text: str) -> str:
    cleaned = _FDR_CAVEAT_RE.sub("", text or "")
    return "neg" if _NEG_RE.search(cleaned) else "pos"


def _verb_dir(text: str) -> Set[str]:
    out = set()
    for rx, grp in EVIDENCE_VERB_TO_GROUP:
        if grp in {"up", "down"} and rx.search(text or ""):
            out.add(grp)
    return out


def _rel_dir_group(rel: str) -> Optional[str]:
    r = normalize_str(rel)
    for grp, members in POLARITY_GROUPS.items():
        if grp in {"up", "down"} and r in members:
            return grp
    return None


def _has_flag(np: Dict[str, Any], code: str) -> bool:
    return any(isinstance(f, dict) and f.get("code") == code and f.get("hit") for f in (np.get("quality_flags") or []))


def _safe_node_id(raw: str, idx: int) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    return f"N{idx}_{s[-18:]}" if s else f"N{idx}"


def _short_label(text: str, max_len: int = 52) -> str:
    s = re.sub(r"\s+", " ", (text or "").replace('"', "'").replace("[", "(").replace("]", ")")).strip()
    return (s[: max_len - 1] + "…") if len(s) > max_len else s


def build_graph_and_conflicts(
    nanopubs: List[Dict[str, Any]],
    prov_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
    duplicate_ids: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    prov_by_id = prov_by_id or {}
    duplicate_ids = duplicate_ids or set()
    nodes: List[Dict[str, Any]] = []
    node_by_id: Dict[str, Dict[str, Any]] = {}
    token_cache: Dict[str, Set[str]] = {}
    subj_cache: Dict[str, Set[str]] = {}
    obj_cache: Dict[str, Set[str]] = {}

    for i, np in enumerate(nanopubs):
        nid = str(np.get("nanopub_id") or f"np_{i+1:03d}")
        role = infer_discourse_role(np)
        paradigm = infer_assertion_paradigm(np)
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        doc_id = str(loc.get("source_document_id") or "")
        tier = (prov_by_id.get(nid) or {}).get("trust_tier") or np.get("trust_tier") or "tier2_scoped_or_inferred"

        node = {
            "nanopub_id": nid,
            "mermaid_id": _safe_node_id(nid, i + 1),
            "discourse_role": role,
            "assertion_paradigm": paradigm,
            "statement_type": np.get("statement_type"),
            "source_document_id": doc_id,
            "paragraph_id": loc.get("paragraph_id"),
            "trust_tier": tier,
            "subject": np.get("subject"),
            "relation_type": np.get("relation_type"),
            "short_claim": _short_label(str(np.get("evidence_backed_claim") or np.get("author_claim") or ""), 75),
        }
        nodes.append(node)
        node_by_id[nid] = node
        token_cache[nid] = _distinctive_tokens(
            f"{np.get('subject') or ''} {np.get('object') or ''} {np.get('evidence_backed_claim') or ''}"
        )
        subj_cache[nid] = _distinctive_tokens(str(np.get("subject") or ""))
        obj_cache[nid] = _distinctive_tokens(str(np.get("object") or ""))

    edges: List[Dict[str, Any]] = []
    seen_edges: Set[Tuple[str, str, str]] = set()

    def _add_edge(src: str, dst: str, link_type: str, origin: str, reason: str) -> None:
        if src == dst or src not in node_by_id or dst not in node_by_id:
            return
        k = (src, dst, link_type)
        if k in seen_edges:
            return
        seen_edges.add(k)
        edges.append(
            {
                "from": src,
                "to": dst,
                "link_type": link_type,
                "link_origin": origin,
                "reason": reason,
            }
        )

    # 1) Explicit author-declared links
    for np in nanopubs:
        src = str(np.get("nanopub_id") or "")
        for lk in np.get("links") or []:
            if isinstance(lk, dict) and lk.get("target_nanopub_id"):
                _add_edge(
                    src,
                    str(lk["target_nanopub_id"]),
                    str(lk.get("link_type") or "relates_to"),
                    "explicit",
                    str(lk.get("reason") or "explicit link"),
                )

    # 2) Conservative inferred discourse skeleton links within the same document
    for i, a in enumerate(nanopubs):
        aid = str(a.get("nanopub_id") or "")
        if aid in duplicate_ids:
            continue
        na = node_by_id[aid]
        for j, b in enumerate(nanopubs):
            if i == j:
                continue
            bid = str(b.get("nanopub_id") or "")
            if bid in duplicate_ids:
                continue
            nb = node_by_id[bid]
            same_doc = bool(na["source_document_id"] and na["source_document_id"] == nb["source_document_id"])
            shared = token_cache[aid] & token_cache[bid]
            if len(shared) < 2:
                continue

            # Empirical finding -> supports -> inference (same polarity, non-conflicting, not insufficient)
            if same_doc and na["discourse_role"] == "empirical_finding" and nb["discourse_role"] == "inference":
                if not _has_flag(a, "insufficient_evidence") and not _has_flag(b, "insufficient_evidence"):
                    if _polarity(str(a.get("evidence_backed_claim") or "")) == _polarity(str(b.get("evidence_backed_claim") or "")):
                        _add_edge(aid, bid, "supports", "inferred", f"shared domain tokens: {sorted(shared)[:3]}")

            # Limitation -> limits -> clean/primary empirical_finding or inference (require >=3 shared tokens or subject/object hit)
            if same_doc and na["discourse_role"] == "limitation" and nb["discourse_role"] in {"empirical_finding", "inference"}:
                if len(shared) >= 3 or (obj_cache[aid] & obj_cache[bid]):
                    _add_edge(aid, bid, "limits", "inferred", f"limitation scopes shared concepts: {sorted(shared)[:3]}")

            # Research gap -> motivates -> hypothesis / empirical_finding
            if same_doc and na["discourse_role"] == "research_gap" and nb["discourse_role"] in {"hypothesis", "empirical_finding"}:
                _add_edge(aid, bid, "motivates", "inferred", f"gap motivates study on: {sorted(shared)[:3]}")

            # Method design -> produces -> empirical_finding
            if same_doc and na["discourse_role"] == "method_design" and nb["discourse_role"] == "empirical_finding":
                _add_edge(aid, bid, "produces", "inferred", f"method supports measurement on: {sorted(shared)[:3]}")

            # Prior claim -> contextualizes / contrasts_with -> clean/primary empirical_finding (require strong object overlap)
            if na["discourse_role"] == "prior_claim" and nb["discourse_role"] == "empirical_finding":
                if (
                    same_doc
                    and not _has_flag(b, "wrong_relation")
                    and not _has_flag(b, "subject_mixup")
                    and not _has_flag(b, "claim_evidence_conflict")
                    and (obj_cache[aid] & obj_cache[bid])
                ):
                    pa = _polarity(str(a.get("author_claim") or ""))
                    pb = _polarity(str(b.get("author_claim") or ""))
                    ra = _rel_dir_group(str(a.get("relation_type") or ""))
                    rb = _rel_dir_group(str(b.get("relation_type") or ""))
                    opposed = (pa != pb) or (ra and rb and ra != rb)
                    rel_l = "contrasts_with" if opposed else "contextualizes"
                    _add_edge(aid, bid, rel_l, "inferred", f"prior claim linked on: {sorted(shared)[:3]}")

    # Diagnostics: orphan inferences & unlinked limitations
    supported_targets = {e["to"] for e in edges if e["link_type"] in {"supports", "tests", "produces"}}
    linked_sources = {e["from"] for e in edges}
    orphan_inferences = [
        n["nanopub_id"]
        for n in nodes
        if n["discourse_role"] == "inference" and n["nanopub_id"] not in supported_targets
    ]
    unlinked_limitations = [
        n["nanopub_id"]
        for n in nodes
        if n["discourse_role"] == "limitation" and n["nanopub_id"] not in linked_sources
    ]

    role_counts: Dict[str, int] = {}
    for n in nodes:
        r = n["discourse_role"]
        role_counts[r] = role_counts.get(r, 0) + 1

    # 3) Conflict clusters (Pain Point 6: aggregate conflicting/opposing claims cleanly)
    conflict_clusters: List[Dict[str, Any]] = []
    cid_seq = 0
    seen_conflict_pairs: Set[Tuple[str, str]] = set()

    for i in range(len(nanopubs)):
        a = nanopubs[i]
        aid = str(a.get("nanopub_id") or "")
        # Internal claim-evidence conflict
        if _has_flag(a, "claim_evidence_conflict"):
            cid_seq += 1
            conflict_clusters.append(
                {
                    "cluster_id": f"conflict-{cid_seq:03d}",
                    "conflict_type": "internal_claim_evidence_conflict",
                    "members": [
                        {
                            "nanopub_id": aid,
                            "statement_type": a.get("statement_type"),
                            "author_claim": a.get("author_claim"),
                            "evidence_backed_claim": a.get("evidence_backed_claim"),
                            "claim_scope": a.get("claim_scope"),
                            "trust_tier": node_by_id[aid]["trust_tier"],
                        }
                    ],
                    "summary": "Author claim conflicts with its own cited minimal_evidence (polarity, significance, or dose).",
                }
            )

        for j in range(i + 1, len(nanopubs)):
            b = nanopubs[j]
            bid = str(b.get("nanopub_id") or "")
            if aid in duplicate_ids or bid in duplicate_ids:
                continue
            # Skip purely malformed extraction artifacts from inflating cross-claim conflicts
            if any(
                _has_flag(x, code)
                for x in (a, b)
                for code in ("compound_not_split", "missing_source", "evidence_not_minimal", "subject_mixup", "wrong_relation", "claim_evidence_conflict")
            ):
                continue

            pk = tuple(sorted((aid, bid)))
            if pk in seen_conflict_pairs:
                continue

            sa, sb = subj_cache[aid], subj_cache[bid]
            oa, ob = obj_cache[aid], obj_cache[bid]
            subj_overlap = sa & sb
            obj_overlap = oa & ob
            tok_overlap = token_cache[aid] & token_cache[bid]

            rel_a = normalize_str(a.get("relation_type"))
            rel_b = normalize_str(b.get("relation_type"))
            explicit_critique = rel_a in {"contradicts", "critiques", "contrasts_with"} or rel_b in {"contradicts", "critiques", "contrasts_with"}

            # High-SNR alignment gate: require matching subject core AND shared object/outcome (except explicit critique/contradiction)
            min_subj = max(1, min(len(sa), len(sb)))
            subj_aligned = len(subj_overlap) >= 1 and (len(subj_overlap) / min_subj) >= 0.4
            if not explicit_critique:
                if not subj_aligned or len(obj_overlap) < 1:
                    continue
            elif len(tok_overlap) < 2:
                continue

            a_txt = str(a.get("author_claim") or "")
            b_txt = str(b.get("author_claim") or "")

            pol_clash = _polarity(a_txt) != _polarity(b_txt)
            va, vb = _verb_dir(a_txt), _verb_dir(b_txt)
            verb_clash = ("up" in va and "down" in vb) or ("down" in va and "up" in vb)
            ga, gb = _rel_dir_group(rel_a), _rel_dir_group(rel_b)
            rel_clash = bool(ga and gb and {ga, gb} == {"up", "down"})

            if not (pol_clash or verb_clash or rel_clash or explicit_critique):
                continue

            seen_conflict_pairs.add(pk)
            cid_seq += 1
            if explicit_critique and (rel_a == "critiques" or rel_b == "critiques"):
                ctype = "methodological_or_theoretical_critique"
            elif {a.get("statement_type"), b.get("statement_type")} == {"own_finding", "citation_of_others"}:
                ctype = "prior_vs_current_finding"
            elif normalize_str(a.get("claim_scope")) != normalize_str(b.get("claim_scope")):
                ctype = "scope_or_condition_divergence"
            else:
                ctype = "opposite_findings_same_topic"

            conflict_clusters.append(
                {
                    "cluster_id": f"conflict-{cid_seq:03d}",
                    "conflict_type": ctype,
                    "shared_concepts": sorted(tok_overlap)[:6],
                    "members": [
                        {
                            "nanopub_id": aid,
                            "statement_type": a.get("statement_type"),
                            "relation_type": a.get("relation_type"),
                            "author_claim": a.get("author_claim"),
                            "claim_scope": a.get("claim_scope"),
                            "year": (a.get("source") or {}).get("year") if isinstance(a.get("source"), dict) else None,
                            "trust_tier": node_by_id[aid]["trust_tier"],
                        },
                        {
                            "nanopub_id": bid,
                            "statement_type": b.get("statement_type"),
                            "relation_type": b.get("relation_type"),
                            "author_claim": b.get("author_claim"),
                            "claim_scope": b.get("claim_scope"),
                            "year": (b.get("source") or {}).get("year") if isinstance(b.get("source"), dict) else None,
                            "trust_tier": node_by_id[bid]["trust_tier"],
                        },
                    ],
                    "summary": f"Contrasting claims on {', '.join(sorted(tok_overlap)[:4])} ({ctype}).",
                }
            )
            _add_edge(aid, bid, "contradicts" if (pol_clash or verb_clash or rel_clash) else "contrasts_with", "inferred", ctype)

    # 4) Build Mermaid flowchart (strictly valid syntax: quoted node labels, no HTML tags)
    mermaid_lines = ["flowchart TD"]
    role_order = [
        ("research_gap", "Research Gap"),
        ("prior_claim", "Prior Literature"),
        ("hypothesis", "Hypothesis"),
        ("method_design", "Method Design"),
        ("empirical_finding", "Empirical Findings"),
        ("inference", "Inferences & Claims"),
        ("limitation", "Limitations & Boundaries"),
    ]
    tier_tag = {
        "tier1_verified_direct": "T1",
        "tier2_scoped_or_inferred": "T2",
        "tier3_flagged_review": "T3!",
    }
    emitted_nids: Set[str] = set()
    for rkey, rlabel in role_order:
        group_nodes = [n for n in nodes if n["discourse_role"] == rkey]
        if not group_nodes:
            continue
        mermaid_lines.append(f'  subgraph {rkey}["{rlabel}"]')
        for n in group_nodes[:12]:
            emitted_nids.add(n["nanopub_id"])
            short_id = n["nanopub_id"].split(":")[-1]
            lbl = _short_label(f"{short_id} ({tier_tag.get(n['trust_tier'], 'T2')}): {n['short_claim']}", 56)
            mermaid_lines.append(f'    {n["mermaid_id"]}["{lbl}"]')
        mermaid_lines.append("  end")

    for e in edges[:40]:
        if e["from"] not in emitted_nids or e["to"] not in emitted_nids:
            continue
        na = node_by_id.get(e["from"])
        nb = node_by_id.get(e["to"])
        if na and nb:
            arrow = "-->" if e["link_origin"] == "explicit" else "-.->"
            mermaid_lines.append(f'  {na["mermaid_id"]} {arrow}|{e["link_type"]}| {nb["mermaid_id"]}')

    return {
        "argument_graph": {
            "n_nodes": len(nodes),
            "n_edges": len(edges),
            "role_counts": role_counts,
            "orphan_inferences": orphan_inferences,
            "unlinked_limitations": unlinked_limitations,
            "nodes": nodes,
            "edges": edges,
            "mermaid_flowchart": "\n".join(mermaid_lines),
        },
        "conflict_clusters": conflict_clusters,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build paper argumentation graph and conflict clusters")
    ap.add_argument("--nanopubs", type=Path, required=True)
    ap.add_argument("--provenance", type=Path, default=None, help="Optional provenance_verification.json")
    ap.add_argument("--dedup", type=Path, default=None, help="Optional dedup_groups.json")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="argument_graph.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    nanopubs, _ = load_nanopubs_any(args.nanopubs)
    prov_by_id: Dict[str, Dict[str, Any]] = {}
    p_path = args.provenance or (args.work_dir / "provenance_verification.json")
    if p_path and p_path.exists():
        pv = read_json(p_path)
        if isinstance(pv, dict) and isinstance(pv.get("by_nanopub_id"), dict):
            prov_by_id = pv["by_nanopub_id"]

    duplicate_ids: Set[str] = set()
    d_path = args.dedup or (args.work_dir / "dedup_groups.json")
    if d_path and d_path.exists():
        dobj = read_json(d_path)
        groups = dobj.get("dedup_groups") if isinstance(dobj, dict) else dobj
        if isinstance(groups, list):
            for g in groups:
                for m in (g.get("members") or []) if isinstance(g, dict) else []:
                    if isinstance(m, dict) and m.get("role") == "duplicate_merged" and m.get("nanopub_id"):
                        duplicate_ids.add(str(m["nanopub_id"]))

    payload = build_graph_and_conflicts(nanopubs, prov_by_id, duplicate_ids=duplicate_ids)
    out_path = args.work_dir / args.out_name
    write_json(out_path, payload)
    ag = payload["argument_graph"]
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "n_nodes": ag["n_nodes"],
                "n_edges": ag["n_edges"],
                "n_orphan_inferences": len(ag["orphan_inferences"]),
                "n_conflict_clusters": len(payload["conflict_clusters"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
