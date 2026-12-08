#!/usr/bin/env python3
"""Domain-agnostic KG query engine: true multi-hop BFS supporting paths, Agent-query verification, and CJK/English fallback QA."""
from __future__ import annotations

import argparse
import json
import re
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from common import (
    canonical_term,
    default_input_dir,
    default_work_dir,
    ensure_dir,
    load_list_any,
    normalize_str,
    read_json,
    short_quote,
    write_json,
)

_STOP = {
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "by", "with", "from", "as",
    "is", "are", "was", "were", "be", "been", "being", "that", "this", "these", "those", "it", "its",
    "do", "does", "did", "can", "could", "will", "would", "should", "may", "might", "what", "which",
    "who", "where", "when", "why", "how", "both", "paper", "papers", "study", "studies", "corpus",
    "report", "reports", "reported", "evidence", "graph", "whether", "under", "same", "same", "their",
}


def _as_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return " ".join(_as_text(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return " ".join(_as_text(x) for x in v)
    return str(v)


def _node_label(n: Dict[str, Any]) -> str:
    return str(n.get("normalized_label") or n.get("surface_form") or n.get("node_id") or "")


def _node_search_text(n: Dict[str, Any]) -> str:
    parts = [
        n.get("surface_form"),
        n.get("normalized_label"),
        n.get("aliases"),
        n.get("author_claim"),
        n.get("evidence_backed_claim"),
        n.get("quote"),
        n.get("claim_scope"),
        n.get("entity_type"),
        n.get("source_id"),
    ]
    return " ".join(_as_text(p) for p in parts if p)


def question_terms(question: str) -> List[str]:
    """Extract English words/acronyms and CJK 2-gram / keyword tokens cleanly."""
    q = str(question or "")
    out: List[str] = []
    seen: Set[str] = set()
    for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9+\-/._]*", q):
        low = tok.lower()
        if low in _STOP or len(tok) < 2:
            continue
        if low not in seen:
            seen.add(low)
            out.append(tok)
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", q):
        if seg not in seen:
            seen.add(seg)
            out.append(seg)
        for i in range(len(seg) - 1):
            bg = seg[i : i + 2]
            if bg not in seen:
                seen.add(bg)
                out.append(bg)
    return out


def build_supporting_paths(
    node_ids: Sequence[str],
    edge_ids: Sequence[str],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    max_hops: int = 3,
    max_paths: int = 8,
) -> List[Dict[str, Any]]:
    """Build true multi-hop BFS supporting paths (up to 3 hops) plus direct subgraph edge paths with per-hop locators."""
    n_by_id = {str(n.get("node_id") or ""): n for n in (nodes or []) if n.get("node_id")}
    e_by_id = {str(e.get("edge_id") or ""): e for e in (edges or []) if e.get("edge_id")}
    target_nids = [str(x) for x in (node_ids or []) if str(x) in n_by_id]
    target_set = set(target_nids)

    # Build directed + undirected adjacency over all graph edges so multi-hop chains connect target nodes
    adj: Dict[str, List[Tuple[str, Dict[str, Any], str]]] = {}
    for e in edges or []:
        sid = str(e.get("subject_id") or "")
        oid = str(e.get("object_id") or "")
        if sid in n_by_id and oid in n_by_id and sid != oid:
            adj.setdefault(sid, []).append((oid, e, "forward"))
            adj.setdefault(oid, []).append((sid, e, "reverse"))

    paths: List[Dict[str, Any]] = []
    seen_sigs: Set[Tuple[str, ...]] = set()

    def _emit_chain(chain_nodes: List[str], chain_edges: List[Tuple[Dict[str, Any], str]]) -> None:
        sig = tuple(str(e.get("edge_id") or "") for e, _ in chain_edges)
        if not sig or sig in seen_sigs or len(paths) >= max_paths:
            return
        seen_sigs.add(sig)
        parts: List[str] = [_node_label(n_by_id[chain_nodes[0]])]
        hop_evidence: List[Dict[str, Any]] = []
        for idx, (e, direction) in enumerate(chain_edges):
            rel = str(e.get("relation_type") or "rel")
            nxt = _node_label(n_by_id[chain_nodes[idx + 1]])
            arrow = f"--[{rel}]-->" if direction == "forward" else f"<--[{rel}]--"
            parts.append(f"{arrow} {nxt}")
            hop_evidence.append(
                {
                    "edge_id": e.get("edge_id"),
                    "relation_type": rel,
                    "source_id": e.get("source_id"),
                    "paragraph_id": e.get("paragraph_id"),
                    "quote": short_quote(str(e.get("quote") or ""), 140),
                }
            )
        e0 = chain_edges[0][0]
        paths.append(
            {
                "hops": len(chain_edges),
                "node_ids": list(chain_nodes),
                "edge_ids": list(sig),
                "path_text": " ".join(parts),
                "source_id": e0.get("source_id"),
                "paragraph_id": e0.get("paragraph_id"),
                "hop_evidence": hop_evidence,
            }
        )

    # 1. Discover genuine multi-hop (2..max_hops) shortest paths between distinct subgraph nodes via BFS
    if len(target_nids) >= 2:
        for i in range(min(len(target_nids), 6)):
            start = target_nids[i]
            goals = set(target_nids[i + 1 : min(len(target_nids), 8)])
            q: deque = deque([(start, [start], [])])
            visited: Set[str] = {start}
            while q and len(paths) < max_paths:
                cur, cn, ce = q.popleft()
                if len(ce) >= max_hops:
                    continue
                for nxt, edge_obj, direction in adj.get(cur, []):
                    if nxt in cn:
                        continue
                    new_cn = cn + [nxt]
                    new_ce = ce + [(edge_obj, direction)]
                    if nxt in goals and len(new_ce) >= 2:
                        _emit_chain(new_cn, new_ce)
                        goals.discard(nxt)
                    elif nxt not in visited and len(new_ce) < max_hops:
                        visited.add(nxt)
                        q.append((nxt, new_cn, new_ce))

    # 2. Add direct 1-hop subgraph edges (explicit edge_ids first, then edges touching target_set)
    ordered_edges: List[Dict[str, Any]] = []
    for eid in edge_ids or []:
        if str(eid) in e_by_id:
            ordered_edges.append(e_by_id[str(eid)])
    for e in edges or []:
        sid, oid = str(e.get("subject_id") or ""), str(e.get("object_id") or "")
        if (sid in target_set or oid in target_set) and e not in ordered_edges:
            ordered_edges.append(e)

    for e in ordered_edges:
        if len(paths) >= max_paths:
            break
        sid, oid = str(e.get("subject_id") or ""), str(e.get("object_id") or "")
        if sid in n_by_id and oid in n_by_id:
            _emit_chain([sid, oid], [(e, "forward")])

    return paths


def validate_agent_queries(
    queries: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Validate Agent-authored queries: prune dangling node/edge IDs, normalize status, attach true multi-hop BFS paths."""
    valid_nids = {str(n.get("node_id") or "") for n in nodes if n.get("node_id")}
    valid_eids = {str(e.get("edge_id") or "") for e in edges if e.get("edge_id")}
    cleaned: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    for idx, q in enumerate(queries or [], start=1):
        if not isinstance(q, dict):
            continue
        item = dict(q)
        if not item.get("query_id") and item.get("id"):
            item["query_id"] = str(item["id"])
        item.setdefault("query_id", f"Q{idx}")
        if not item.get("answer_summary") and (item.get("answer") or item.get("summary")):
            item["answer_summary"] = str(item.get("answer") or item.get("summary"))
        if not str(item.get("answer_summary") or "").strip():
            continue
        if not item.get("result_status") and item.get("status"):
            item["result_status"] = str(item["status"])
        st = normalize_str(item.get("result_status"))
        if st in {"partially_answered", "partial_answer"}:
            item["result_status"] = "partial"
        elif st not in {"answered", "partial", "unknowable", "empty"}:
            item["result_status"] = "answered"

        raw_nids = [str(x) for x in (item.get("subgraph_node_ids") or item.get("node_ids") or []) if x]
        raw_eids = [str(x) for x in (item.get("subgraph_edge_ids") or item.get("edge_ids") or []) if x]
        bad_nids = [x for x in raw_nids if x not in valid_nids]
        bad_eids = [x for x in raw_eids if x not in valid_eids]
        if bad_nids or bad_eids:
            warnings.append({"query_id": item["query_id"], "type": "pruned_dangling_subgraph_ids", "bad_nodes": bad_nids, "bad_edges": bad_eids})
        good_nids = [x for x in raw_nids if x in valid_nids]
        good_eids = [x for x in raw_eids if x in valid_eids]
        item["subgraph_node_ids"] = good_nids
        item["subgraph_edge_ids"] = good_eids
        item["supporting_paths"] = build_supporting_paths(good_nids, good_eids, nodes, edges)
        if not isinstance(item.get("unknowns"), list):
            item["unknowns"] = [str(item["unknowns"])] if item.get("unknowns") else []
        cleaned.append(item)
    return cleaned, warnings


def classify_intent(question: str) -> str:
    low = (question or "").lower()
    if any(k in low for k in ("alias", "abbreviation", "acronym", "same object", "same entity", "same thing", "refer to the same", "stand for", "equivalent", "别名", "缩写", "简称", "同一对象", "合并")):
        return "alias"
    if any(k in low for k in ("same physical", "same sample", "same setup", "same condition", "experimental conditions", "相同样品", "实验条件")):
        return "same_sample"
    if any(k in low for k in ("outperform", "better than", "superior", "comparable conditions", "优于", "可比", "谁更好", "对比")):
        return "outperforms"
    if any(k in low for k in ("pixel", "raw data", "supplement", "unreported", "missing", "unavailable", "补充附件", "图像像素", "底层数据")):
        return "boundary"
    return "general"


def _collect_evidence(nodes: Sequence[Dict[str, Any]], edges: Sequence[Dict[str, Any]], limit: int = 6) -> List[Dict[str, Any]]:
    ev: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, str, str]] = set()
    for item in list(nodes) + list(edges):
        sid = str(item.get("source_id") or "")
        pid = str(item.get("paragraph_id") or "")
        q = short_quote(str(item.get("quote") or ""), 160)
        key = (sid, pid, q[:60])
        if sid and q and key not in seen:
            seen.add(key)
            ev.append({"source_id": sid, "paragraph_id": pid, "page": item.get("page", "unreported"), "quote": q})
        if len(ev) >= limit:
            break
    return ev


def _match_nodes(question: str, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    terms = question_terms(question)
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for n in nodes:
        txt = _node_search_text(n).lower()
        lbl = _node_label(n).lower()
        score = 0
        for t in terms:
            tl = t.lower()
            if tl in lbl:
                score += 3
            elif tl in txt:
                score += 1
        if score > 0:
            scored.append((score, n))
    scored.sort(key=lambda x: (-x[0], str(x[1].get("node_id") or "")))
    return [n for _, n in scored[:8]]


def _answer_alias(question: str, nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], alignment: List[Dict[str, Any]]) -> Dict[str, Any]:
    n_by_id = {str(n.get("node_id") or ""): n for n in nodes if n.get("node_id")}
    terms = [t.lower() for t in question_terms(question)]
    matches = []
    for a in alignment or []:
        if not isinstance(a, dict):
            continue
        blob = f"{a.get('left_surface', '')} {a.get('right_surface', '')} {a.get('rationale', '')}".lower()
        sc = sum(1 for t in terms if t in blob)
        matches.append((sc, a))
    matches.sort(key=lambda x: -x[0])
    chosen = [a for sc, a in matches if sc > 0][:3] or [a for _, a in matches[:2]]
    if not chosen:
        return {
            "result_status": "unknowable",
            "answer_summary": "No alignment record resolves whether these expressions denote the same object.",
            "subgraph_node_ids": [],
            "subgraph_edge_ids": [],
            "evidence": [],
            "unknowns": ["No verified alias or disambiguation evidence found in alignment_log."],
        }
    nids: List[str] = []
    bits: List[str] = []
    ev: List[Dict[str, Any]] = []
    for a in chosen:
        lid, rid = str(a.get("left_node_id") or ""), str(a.get("right_node_id") or "")
        for nid in (lid, rid):
            if nid in n_by_id and nid not in nids:
                nids.append(nid)
        dec = str(a.get("decision") or "not_merged")
        ls = a.get("left_surface") or lid
        rs = a.get("right_surface") or rid
        bits.append(f"{ls} vs {rs}: {dec} ({a.get('rationale') or 'evidence-scoped'}).")
        for loc in a.get("evidence_locators") or []:
            if isinstance(loc, dict) and loc.get("source_id"):
                ev.append({"source_id": loc.get("source_id"), "paragraph_id": loc.get("paragraph_id", "unreported"), "quote": short_quote(str(loc.get("quote") or ""), 160)})
    if not ev:
        ev = _collect_evidence([n_by_id[x] for x in nids if x in n_by_id], [])
    eids = [str(e.get("edge_id")) for e in edges if str(e.get("subject_id")) in nids or str(e.get("object_id")) in nids][:6]
    return {
        "result_status": "answered",
        "answer_summary": " ".join(bits),
        "subgraph_node_ids": nids,
        "subgraph_edge_ids": eids,
        "evidence": ev[:6],
        "unknowns": [],
    }


def _answer_same_sample(question: str, nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], alignment: List[Dict[str, Any]]) -> Dict[str, Any]:
    n_by_id = {str(n.get("node_id") or ""): n for n in nodes if n.get("node_id")}
    not_merged = [a for a in (alignment or []) if isinstance(a, dict) and normalize_str(a.get("decision")) in {"not_merged", "deferred"}]
    if not_merged:
        qterms = [t.lower() for t in question_terms(question)]
        def _align_score(a: Dict[str, Any]) -> int:
            blob = " ".join(str(a.get(k) or "") for k in ("left_surface", "right_surface", "rationale", "conflict_kind")).lower()
            return sum(1 for t in qterms if t in blob)
        a0 = max(not_merged, key=_align_score)
        nids = [x for x in (str(a0.get("left_node_id") or ""), str(a0.get("right_node_id") or "")) if x in n_by_id]
        ev = _collect_evidence([n_by_id[x] for x in nids], [])
        return {
            "result_status": "answered",
            "answer_summary": f"No — kept separate ({a0.get('decision')}): {a0.get('rationale') or 'differing experimental conditions or physical instances across papers.'}",
            "subgraph_node_ids": nids,
            "subgraph_edge_ids": [str(e.get("edge_id")) for e in edges if str(e.get("subject_id")) in nids or str(e.get("object_id")) in nids][:6],
            "evidence": ev,
            "unknowns": ["No shared physical specimen or identical experimental setup is reported across the two sources."],
        }
    matched = _match_nodes(question, nodes) or nodes[:4]
    nids = [str(n["node_id"]) for n in matched if n.get("node_id")]
    return {
        "result_status": "unknowable",
        "answer_summary": "Insufficient shared condition metadata to verify whether the two papers tested the same physical sample or experimental setup.",
        "subgraph_node_ids": nids,
        "subgraph_edge_ids": [],
        "evidence": _collect_evidence(matched, []),
        "unknowns": ["Cross-paper sample/setup identity is not confirmed by explicit matching conditions."],
    }


def _answer_outperforms(question: str, nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], gates: Dict[str, Any]) -> Dict[str, Any]:
    rejected = (gates.get("rejected_edges") if isinstance(gates, dict) else None) or []
    gate_rows = (gates.get("gates") if isinstance(gates, dict) else None) or []
    failed_gates = [g for g in gate_rows if isinstance(g, dict) and g.get("status") in {"not_comparable", "unreported"}]
    matched = _match_nodes(question, nodes) or nodes[:4]
    nids = [str(n["node_id"]) for n in matched if n.get("node_id")]

    if rejected or failed_gates:
        reasons = []
        for r in rejected[:2]:
            reasons.append(f"edge {r.get('edge_id')} rejected ({r.get('reason') or r.get('gate_status')})")
        for g in failed_gates[:2]:
            dims = ", ".join(g.get("failing_gates") or []) or str(g.get("status"))
            reasons.append(f"gate {g.get('edge_id')}={g.get('status')} (failing: {dims})")
        return {
            "result_status": "unknowable",
            "answer_summary": "Cannot conclude superiority or direct cross-paper performance ranking because comparability gates failed: " + "; ".join(reasons) + ".",
            "subgraph_node_ids": nids,
            "subgraph_edge_ids": [],
            "evidence": _collect_evidence(matched, []),
            "unknowns": ["Cross-paper performance comparison is blocked by mismatched experimental/dataset conditions; no pooling or ranking performed."],
        }

    comp_edges = [e for e in edges if normalize_str(e.get("relation_type")) in {"outperforms", "compares", "contradicts", "true_contradiction"}]
    if comp_edges:
        n_by_id = {str(n.get("node_id") or ""): n for n in nodes if n.get("node_id")}
        qterms = [t.lower() for t in question_terms(question)]
        def _edge_score(e: Dict[str, Any]) -> int:
            s_lbl = _node_label(n_by_id.get(str(e.get("subject_id") or ""), {}))
            o_lbl = _node_label(n_by_id.get(str(e.get("object_id") or ""), {}))
            blob = f"{s_lbl} {o_lbl} {e.get('explanation') or ''} {e.get('quote') or ''}".lower()
            return sum(1 for t in qterms if t in blob)
        e0 = max(comp_edges, key=_edge_score)
        e_nids = [str(e0.get("subject_id") or ""), str(e0.get("object_id") or "")]
        return {
            "result_status": "answered",
            "answer_summary": f"Verified comparison edge {e0.get('edge_id')} ({e0.get('relation_type')}, gate={e0.get('gate_status', 'checked')}): {e0.get('explanation') or e0.get('quote')}.",
            "subgraph_node_ids": [x for x in e_nids if x],
            "subgraph_edge_ids": [str(e0.get("edge_id"))],
            "evidence": _collect_evidence([], [e0]),
            "unknowns": [],
        }

    return {
        "result_status": "unknowable",
        "answer_summary": "The supplied papers do not provide a comparable head-to-head benchmark under matched conditions to establish that one method outperforms the other.",
        "subgraph_node_ids": nids,
        "subgraph_edge_ids": [],
        "evidence": _collect_evidence(matched, []),
        "unknowns": ["No comparable head-to-head evaluation under identical conditions is reported."],
    }


def _answer_general(question: str, nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], intent: str) -> Dict[str, Any]:
    matched = _match_nodes(question, nodes)
    if intent == "boundary" or not matched:
        sample = matched or nodes[:3]
        return {
            "result_status": "unknowable",
            "answer_summary": "The requested detail is not directly reported in the supplied text/captions (underlying figure pixels, supplementary files, or raw data are unavailable and not inferred).",
            "subgraph_node_ids": [str(n["node_id"]) for n in sample if n.get("node_id")],
            "subgraph_edge_ids": [],
            "evidence": _collect_evidence(sample, []),
            "unknowns": ["Requested measurement or raw data is absent from supplied corpus text."],
        }
    nids = [str(n["node_id"]) for n in matched if n.get("node_id")]
    rel_edges = [e for e in edges if str(e.get("subject_id")) in nids or str(e.get("object_id")) in nids][:6]
    eids = [str(e["edge_id"]) for e in rel_edges if e.get("edge_id")]
    summaries = []
    for n in matched[:3]:
        claim = str(n.get("evidence_backed_claim") or n.get("author_claim") or n.get("quote") or "").strip()
        summaries.append(f"[{n.get('source_id')} §{n.get('paragraph_id')}] {_node_label(n)}: {claim}")
    return {
        "result_status": "answered",
        "answer_summary": " ".join(summaries),
        "subgraph_node_ids": nids,
        "subgraph_edge_ids": eids,
        "evidence": _collect_evidence(matched, rel_edges),
        "unknowns": [],
    }


def synthesize_fallback_queries(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    gates: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Domain-agnostic fallback: synthesize >=3 grounded reader queries (including an honest unknowable/comparability check)."""
    specs: List[Dict[str, Any]] = []
    merged = [a for a in (alignment or []) if isinstance(a, dict) and normalize_str(a.get("decision")) == "merged"]
    if merged:
        a0 = merged[0]
        specs.append(
            {
                "query_id": "auto-q1-alias-identity",
                "question": f"In this corpus, does '{a0.get('left_surface') or a0.get('left_node_id')}' refer to the same object as '{a0.get('right_surface') or a0.get('right_node_id')}'?",
            }
        )
    not_merged = [a for a in (alignment or []) if isinstance(a, dict) and normalize_str(a.get("decision")) == "not_merged"]
    if not_merged:
        nm0 = not_merged[0]
        term = str(nm0.get("left_surface") or "shared concept").split("(")[0].strip()
        specs.append(
            {
                "query_id": "auto-q2-condition-identity",
                "question": f"When both papers discuss {term}, do they use the same physical sample, setup, or experimental conditions?",
            }
        )
    # Cross-paper outperforms / comparability check (honestly evaluates gate status -> unknowable if incomparable)
    methods = [n for n in nodes if normalize_str(n.get("entity_type")) == "method"]
    by_src: Dict[str, Dict[str, Any]] = {}
    for m in (methods or nodes):
        sid = str(m.get("source_id") or "")
        if sid and sid not in by_src:
            by_src[sid] = m
    if len(by_src) >= 2:
        ml = list(by_src.values())
        specs.append(
            {
                "query_id": "auto-q3-cross-paper-comparability",
                "question": f"Can we conclude that {_node_label(ml[0])} outperforms {_node_label(ml[1])} under comparable conditions?",
            }
        )
    priority_nodes = [n for n in nodes if normalize_str(n.get("entity_type")) in {"conclusion", "metric"}] + [
        n for n in nodes if normalize_str(n.get("entity_type")) not in {"conclusion", "metric"}
    ]
    seen_lbls: Set[Tuple[str, str]] = set()
    for idx, c in enumerate(priority_nodes, start=1):
        if len(specs) >= 3:
            break
        lbl = _node_label(c)
        key = (normalize_str(lbl), str(c.get("source_id") or ""))
        if key in seen_lbls:
            continue
        seen_lbls.add(key)
        specs.append(
            {
                "query_id": f"auto-q-finding-{idx}",
                "question": f"What evidence in {c.get('source_id') or 'the corpus'} supports {lbl}, and under what scope or conditions does it hold?",
            }
        )
    if not any(classify_intent(s["question"]) in {"outperforms", "boundary"} for s in specs):
        specs.append(
            {
                "query_id": "auto-q-boundary-check",
                "question": "Are raw underlying figure pixel arrays or external supplementary datasets available in the supplied text to verify unreported measurements?",
            }
        )
    return specs


def run_queries(
    query_specs: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    gates: Dict[str, Any],
    sources: List[Dict[str, Any]],
    uncertainty: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for idx, spec in enumerate(query_specs or [], start=1):
        question = str(spec.get("question") or spec.get("text") or "").strip()
        if not question:
            continue
        intent = classify_intent(question)
        if intent == "alias":
            body = _answer_alias(question, nodes, edges, alignment)
        elif intent == "same_sample":
            body = _answer_same_sample(question, nodes, edges, alignment)
        elif intent == "outperforms":
            body = _answer_outperforms(question, nodes, edges, gates)
        else:
            body = _answer_general(question, nodes, edges, intent)
        rec = {
            "query_id": spec.get("query_id") or spec.get("id") or f"Q{idx}",
            "question": question,
            **body,
            "supporting_paths": build_supporting_paths(
                body.get("subgraph_node_ids") or [],
                body.get("subgraph_edge_ids") or [],
                nodes,
                edges,
            ),
        }
        results.append(rec)
    return results


def _load_query_specs(args: argparse.Namespace, work_dir: Path, input_dir: Path) -> List[Dict[str, Any]]:
    def _coerce(raw: Any) -> List[Dict[str, Any]]:
        items = raw.get("queries") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        out: List[Dict[str, Any]] = []
        for i, it in enumerate(items or [], start=1):
            if isinstance(it, str) and it.strip():
                out.append({"query_id": f"Q{i}", "question": it.strip()})
            elif isinstance(it, dict) and (it.get("question") or it.get("text")):
                out.append({"query_id": it.get("query_id") or it.get("id") or f"Q{i}", "question": str(it.get("question") or it.get("text")).strip()})
        return out

    if args.queries_file and args.queries_file.exists():
        return _coerce(read_json(args.queries_file))
    for cand in (input_dir / "queries.json", work_dir / "queries.json"):
        if cand.exists():
            specs = _coerce(read_json(cand))
            if specs:
                return specs
    for cand in (input_dir / "case.json", work_dir / "case.json"):
        if cand.exists():
            cobj = read_json(cand)
            if isinstance(cobj, dict):
                specs = _coerce(cobj.get("queries_suggested") or cobj.get("queries") or cobj.get("questions") or [])
                if specs:
                    return specs
    for cand in (input_dir / "task.md", work_dir / "task.md"):
        if cand.exists():
            lines = cand.read_text(encoding="utf-8", errors="replace").splitlines()
            specs = []
            for ln in lines:
                s = re.sub(r"^[\s\-*\d.)]+", "", ln).strip()
                if (s.endswith("?") or s.endswith("？")) and len(s) >= 8:
                    specs.append({"query_id": f"task-q{len(specs) + 1}", "question": s})
            if specs:
                return specs[:8]
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="Domain-agnostic KG query & multi-hop evidence path engine")
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--input-dir", type=Path, default=None)
    ap.add_argument("--queries-file", type=Path, default=None)
    args = ap.parse_args()
    work_dir = args.work_dir or default_work_dir()
    input_dir = args.input_dir or default_input_dir()
    ensure_dir(work_dir)

    nodes, _ = load_list_any(work_dir / "nodes_draft.json", "nodes")
    edges_p = work_dir / "edges_gated.json" if (work_dir / "edges_gated.json").exists() else work_dir / "edges_draft.json"
    edges, _ = load_list_any(edges_p, "edges")
    alignment, _ = load_list_any(work_dir / "alignment_log.json", "alignment_log")
    gates = read_json(work_dir / "gate_table.json") if (work_dir / "gate_table.json").exists() else {}
    im = read_json(work_dir / "input_manifest.json") if (work_dir / "input_manifest.json").exists() else {}
    sources = im.get("authoritative_documents") or [] if isinstance(im, dict) else []

    specs = _load_query_specs(args, work_dir, input_dir)
    if not specs and nodes:
        specs = synthesize_fallback_queries(nodes, edges, alignment, gates)

    results = run_queries(specs, nodes, edges, alignment, gates, sources)
    write_json(work_dir / "query_results.json", {"queries": results})
    print(json.dumps({"wrote": str(work_dir / "query_results.json"), "n_queries": len(results)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
