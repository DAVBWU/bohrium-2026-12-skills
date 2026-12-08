#!/usr/bin/env python3
"""Multi-view KG exporter: JSON, attribute-rich GraphML 1.0, W3C JSON-LD, Anti-Hairball Markdown Report, and Obsidian+Zotero note."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from common import default_output_dir, default_work_dir, ensure_dir, normalize_str, read_json, write_json

JSONLD_CONTEXT = {
    "kg": "urn:literature-kg:vocab:",
    "prov": "http://www.w3.org/ns/prov#",
    "dcterms": "http://purl.org/dc/terms/",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}

_TIER_BADGE = {
    "tier1_verified_direct": "Tier 1 (Verified Direct)",
    "tier2_scoped_or_inferred": "Tier 2 (Scoped / Inferred)",
    "tier3_flagged_review": "Tier 3 (Flagged Review)",
}


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", (s or "unknown").strip()) or "unknown"


def _safe_mermaid_id(raw: str, idx: int) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    return f"N{idx}_{s[-16:]}" if s else f"N{idx}"


def _short_label(val: Any, max_len: int = 50) -> str:
    s = re.sub(r"\s+", " ", str("" if val is None else val).replace('"', "'").replace("[", "(").replace("]", ")")).strip()
    return (s[: max_len - 1] + "…") if len(s) > max_len else (s or "—")


def _md_esc(val: Any, max_len: int = 160) -> str:
    s = re.sub(r"\s+", " ", str("" if val is None else val).replace("|", "\\|")).strip()
    return (s[: max_len - 1] + "…") if len(s) > max_len else (s or "—")


def _wikilink(term: Any) -> str:
    s = re.sub(r"[\[\]|#\r\n]+", " ", str(term or "")).strip()
    if not s or len(s) > 64:
        return s or "unreported"
    return f"[[{s}]]"


def to_graphml(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> str:
    """Emit valid GraphML 1.0 with full node/edge attribute keys for Gephi, Cytoscape, and yEd."""
    ns = "http://graphml.graphdrawing.org/xmlns"
    g = ET.Element("graphml", xmlns=ns)
    key_defs = [
        ("n_label", "node", "label", "string"),
        ("n_type", "node", "entity_type", "string"),
        ("n_source", "node", "source_id", "string"),
        ("n_para", "node", "paragraph_id", "string"),
        ("n_tier", "node", "trust_tier", "string"),
        ("n_modality", "node", "evidence_modality", "string"),
        ("n_retraction", "node", "retraction_status", "string"),
        ("n_quote", "node", "quote", "string"),
        ("e_rel", "edge", "relation_type", "string"),
        ("e_stance", "edge", "citation_stance", "string"),
        ("e_gate", "edge", "gate_status", "string"),
        ("e_strength", "edge", "evidence_strength", "string"),
        ("e_source", "edge", "source_id", "string"),
        ("e_para", "edge", "paragraph_id", "string"),
        ("e_quote", "edge", "quote", "string"),
    ]
    for kid, kfor, kname, ktype in key_defs:
        ET.SubElement(g, "key", id=kid, attrib={"for": kfor, "attr.name": kname, "attr.type": ktype})

    graph = ET.SubElement(g, "graph", id="literature_kg", edgedefault="directed")
    for n in nodes:
        nel = ET.SubElement(graph, "node", id=str(n.get("node_id") or ""))
        attrs = {
            "n_label": str(n.get("normalized_label") or n.get("surface_form") or ""),
            "n_type": str(n.get("entity_type") or ""),
            "n_source": str(n.get("source_id") or ""),
            "n_para": str(n.get("paragraph_id") or ""),
            "n_tier": str(n.get("trust_tier") or "tier2_scoped_or_inferred"),
            "n_modality": str(n.get("evidence_modality") or "text"),
            "n_retraction": str(n.get("retraction_status") or "active"),
            "n_quote": str(n.get("quote") or ""),
        }
        for k, v in attrs.items():
            d = ET.SubElement(nel, "data", key=k)
            d.text = v

    for e in edges:
        eel = ET.SubElement(
            graph,
            "edge",
            id=str(e.get("edge_id") or ""),
            source=str(e.get("subject_id") or ""),
            target=str(e.get("object_id") or ""),
        )
        attrs = {
            "e_rel": str(e.get("relation_type") or ""),
            "e_stance": str(e.get("citation_stance") or "own_primary_relation"),
            "e_gate": str(e.get("gate_status") or "gate_not_required"),
            "e_strength": str(e.get("evidence_strength") or ""),
            "e_source": str(e.get("source_id") or ""),
            "e_para": str(e.get("paragraph_id") or ""),
            "e_quote": str(e.get("quote") or ""),
        }
        for k, v in attrs.items():
            d = ET.SubElement(eel, "data", key=k)
            d.text = v

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(g, encoding="unicode") + "\n"


def build_jsonld(result: Dict[str, Any]) -> Dict[str, Any]:
    ts = datetime.now(timezone.utc).isoformat()
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    base = f"urn:literature-kg:{_slug(case_id)}"
    graph: List[Dict[str, Any]] = []

    for n in result.get("nodes") or []:
        nid = str(n.get("node_id") or "")
        pdet = n.get("provenance_detail") if isinstance(n.get("provenance_detail"), dict) else {}
        sm = n.get("source_metadata") if isinstance(n.get("source_metadata"), dict) else {}
        graph.append(
            {
                "@id": f"{base}:node:{_slug(nid)}",
                "@type": f"kg:{_slug(str(n.get('entity_type') or 'Entity'))}",
                "kg:nodeId": nid,
                "rdfs:label": n.get("normalized_label") or n.get("surface_form"),
                "kg:surfaceForm": n.get("surface_form"),
                "kg:entityType": n.get("entity_type"),
                "kg:nodeParadigm": n.get("node_paradigm", "empirical_entity"),
                "kg:authorClaim": n.get("author_claim"),
                "kg:evidenceBackedClaim": n.get("evidence_backed_claim"),
                "kg:claimScope": n.get("claim_scope"),
                "kg:epistemicProfile": n.get("epistemic_profile"),
                "kg:trustTier": n.get("trust_tier", "tier2_scoped_or_inferred"),
                "kg:retractionStatus": n.get("retraction_status", "active"),
                "prov:wasDerivedFrom": {
                    "kg:sourceId": n.get("source_id"),
                    "kg:paragraphId": n.get("paragraph_id"),
                    "kg:page": n.get("page", "unreported"),
                    "kg:evidenceModality": pdet.get("modality") or n.get("evidence_modality") or "text",
                    "kg:charSpan": pdet.get("char_span"),
                    "kg:quote": n.get("quote"),
                    "dcterms:identifier": sm.get("identifier") or sm.get("doi"),
                },
            }
        )

    for e in result.get("edges") or []:
        eid = str(e.get("edge_id") or "")
        pdet = e.get("provenance_detail") if isinstance(e.get("provenance_detail"), dict) else {}
        graph.append(
            {
                "@id": f"{base}:edge:{_slug(eid)}",
                "@type": "kg:QualifiedRelation",
                "kg:edgeId": eid,
                "kg:subject": {"@id": f"{base}:node:{_slug(str(e.get('subject_id') or ''))}"},
                "kg:predicate": f"kg:{_slug(str(e.get('relation_type') or 'unknown'))}",
                "kg:rawRelationLabel": e.get("raw_relation_label"),
                "kg:object": {"@id": f"{base}:node:{_slug(str(e.get('object_id') or ''))}"},
                "kg:direction": e.get("direction"),
                "kg:citationStance": e.get("citation_stance", "own_primary_relation"),
                "kg:applicableConditions": e.get("applicable_conditions"),
                "kg:gateStatus": e.get("gate_status", "gate_not_required"),
                "kg:gateFailingDimensions": e.get("gate_failing_dimensions") or [],
                "kg:evidenceStrength": e.get("evidence_strength"),
                "kg:trustTier": e.get("trust_tier", "tier2_scoped_or_inferred"),
                "prov:wasDerivedFrom": {
                    "kg:sourceId": e.get("source_id"),
                    "kg:paragraphId": e.get("paragraph_id"),
                    "kg:charSpan": pdet.get("char_span"),
                    "kg:quote": e.get("quote"),
                },
            }
        )

    return {
        "@context": JSONLD_CONTEXT,
        "@id": base,
        "prov:generatedAtTime": ts,
        "kg:caseId": case_id,
        "kg:alignmentLog": result.get("alignment_log") or [],
        "kg:conflictClusters": result.get("conflict_clusters") or [],
        "@graph": graph,
    }


def _build_scoped_mermaid(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], alignment_log: List[Dict[str, Any]]) -> str:
    """Anti-hairball Mermaid view: group nodes by source paper, cap density, and draw typed + alignment edges."""
    lines = ["flowchart TD"]
    mid_by_nid: Dict[str, str] = {}
    by_source: Dict[str, List[Dict[str, Any]]] = {}
    for idx, n in enumerate(nodes, start=1):
        nid = str(n.get("node_id") or f"n{idx}")
        mid_by_nid[nid] = _safe_mermaid_id(nid, idx)
        by_source.setdefault(str(n.get("source_id") or "corpus"), []).append(n)

    tier_short = {"tier1_verified_direct": "T1", "tier2_scoped_or_inferred": "T2", "tier3_flagged_review": "T3!"}
    shown_nids = set()
    for s_idx, (sid, snodes) in enumerate(by_source.items(), start=1):
        lines.append(f'  subgraph S{s_idx}["{_short_label(sid, 42)}"]')
        # Prioritize non-researcher core scientific nodes up to 10 per paper to prevent hairballs
        ordered = sorted(snodes, key=lambda x: (1 if normalize_str(x.get("entity_type")) == "researcher" else 0, str(x.get("node_id") or "")))
        for n in ordered[:10]:
            nid = str(n.get("node_id") or "")
            shown_nids.add(nid)
            t = tier_short.get(str(n.get("trust_tier") or ""), "T2")
            lbl = _short_label(f"[{n.get('entity_type')}|{t}] {n.get('normalized_label') or n.get('surface_form')}", 54)
            lines.append(f'    {mid_by_nid[nid]}["{lbl}"]')
        lines.append("  end")

    for e in edges[:30]:
        sid, oid = str(e.get("subject_id") or ""), str(e.get("object_id") or "")
        if sid in shown_nids and oid in shown_nids:
            rel = re.sub(r'[|"\r\n]+', " ", str(e.get("relation_type") or "rel")).strip()
            arrow = "-.->" if normalize_str(e.get("evidence_strength")) == "inferred" else "-->"
            lines.append(f"  {mid_by_nid[sid]} {arrow}|{rel}| {mid_by_nid[oid]}")

    for a in (alignment_log or [])[:10]:
        lid, rid = str(a.get("left_node_id") or ""), str(a.get("right_node_id") or "")
        if lid in shown_nids and rid in shown_nids and lid != rid:
            dec = re.sub(r'[|"\r\n]+', " ", str(a.get("decision") or "not_merged")).strip()
            lines.append(f"  {mid_by_nid[lid]} -.-|{dec}| {mid_by_nid[rid]}")

    return "\n".join(lines)


def _format_authors(val: Any) -> str:
    if isinstance(val, list):
        return "; ".join(str(x).strip() for x in val if str(x).strip()) or "unreported"
    return str(val or "unreported")


def _build_zotero_blocks(sources: List[Dict[str, Any]]) -> tuple[str, str]:
    bib_lines: List[str] = []
    csl_items: List[Dict[str, Any]] = []
    for idx, s in enumerate(sources or [], start=1):
        title = str(s.get("title") or s.get("paper") or "Unreported Title")
        authors_raw = _format_authors(s.get("authors") or "Unknown")
        year = str(s.get("year") or "n.d.")
        ident = str(s.get("doi") or s.get("identifier") or "")
        first_toks = authors_raw.split(";")[0].split(",")[0].split()
        lead_surname = first_toks[-1] if first_toks else "Unknown"
        citekey = _slug(f"{lead_surname}_{year}_{idx}")
        bib_authors = " and ".join(a.strip() for a in re.split(r"[;]", authors_raw) if a.strip()) or "Unknown"
        bib = [f"@article{{{citekey},", f"  title = {{{title}}},", f"  author = {{{bib_authors}}},", f"  year = {{{year}}},"]
        if ident and ident.lower() != "unreported":
            bib.append(f"  doi = {{{ident}}},")
        bib.append("}")
        bib_lines.append("\n".join(bib))

        csl_item: Dict[str, Any] = {
            "id": citekey,
            "type": "article-journal",
            "title": title,
            "author": [{"literal": a.strip()} for a in re.split(r"[;]", authors_raw) if a.strip()],
        }
        if year.isdigit():
            csl_item["issued"] = {"date-parts": [[int(year)]]}
        if ident and ident.lower() != "unreported":
            csl_item["DOI"] = ident
        csl_items.append(csl_item)
    return "\n\n".join(bib_lines), json.dumps(csl_items, ensure_ascii=False, indent=2)


def build_kg_report(result: Dict[str, Any]) -> str:
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    rs = result.get("run_status") or {}
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    alignment = result.get("alignment_log") or []
    gates = result.get("gate_table") or []
    rejected = result.get("rejected_edges") or []
    queries = result.get("queries") or []
    conflicts = result.get("conflict_clusters") or []
    tts = result.get("trust_tier_summary") or {}
    pv = result.get("provenance_verification") or {}

    lines = [
        f"# Literature Knowledge Graph Audit Report — `{case_id}`",
        "",
        f"- **Run Status**: `{rs.get('status', 'partial')}` (parse=`{rs.get('parse_status', 'ok')}`, case=`{rs.get('case_status', 'complete')}`) — {rs.get('reason') or 'n/a'}",
        f"- **Graph Size**: `{len(nodes)}` nodes · `{len(edges)}` kept edges · `{len(rejected)}` gate-rejected edges · `{len(alignment)}` alignment records · `{len(queries)}` queries",
        f"- **Trust Tiers**: Tier 1 Verified `{tts.get('tier1_verified_direct', 0)}` | Tier 2 Scoped/Inferred `{tts.get('tier2_scoped_or_inferred', 0)}` | Tier 3 Flagged `{tts.get('tier3_flagged_review', 0)}`",
    ]
    if isinstance(pv.get("summary"), dict):
        s = pv["summary"]
        lines.append(
            f"- **Provenance Grounding**: ID verified `{s.get('id_verified', 0)}/{s.get('checked', 0)}` "
            f"(`{round(100 * float(s.get('id_grounding_rate', 0)), 1)}%`), quotes grounded `{s.get('quote_grounded', 0)}`, "
            f"reported numerics verified `{s.get('numeric_verified', 0)}/{s.get('numeric_checked', 0)}`"
        )
    lines.append("")

    ver = result.get("verification")
    if isinstance(ver, dict) and ver.get("checks"):
        lines.append(f"## 0. Automated Verification Ledger (`{ver.get('passed_count', 0)}/{ver.get('total_checks', 0)}` passed)")
        lines.append("")
        lines.append("| Check | Status | Evidence / Count |")
        lines.append("| :--- | :---: | :--- |")
        for chk in ver["checks"]:
            lines.append(f"| `{chk.get('id')}` | `{chk.get('status')}` | {_md_esc(chk.get('detail'), 140)} |")
        lines.append("")

    # 1. Corpus Sources & Metadata Isolation (+ XML Cross-Check)
    sources = result.get("sources") or []
    if sources:
        lines.append("## 1. Corpus Sources & Metadata Isolation")
        lines.append("")
        lines.append("| Source ID | Title | Authors | Year | DOI / Identifier | License |")
        lines.append("| :--- | :--- | :--- | :---: | :--- | :--- |")
        for s in sources:
            if isinstance(s, dict):
                lines.append(
                    f"| `{s.get('source_id') or s.get('id') or '?'}` | {_md_esc(s.get('title') or s.get('paper'), 65)} | "
                    f"{_md_esc(_format_authors(s.get('authors')), 45)} | {s.get('year') or 'unreported'} | "
                    f"`{s.get('doi') or s.get('identifier') or 'unreported'}` | {_md_esc(s.get('license'), 24)} |"
                )
        lines.append("")
    xml_cc = result.get("xml_crosscheck_report")
    if isinstance(xml_cc, dict) and xml_cc.get("files"):
        lines.append("### JATS XML Formula / Subscript & Multimodal Cross-Check")
        lines.append("")
        for xf in xml_cc["files"]:
            lines.append(
                f"- **`{xf.get('source_id')}`**: `{len(xf.get('formula_or_script_items') or [])}` formula/sub/sup markup items, "
                f"`{len(xf.get('tables_and_figures') or [])}` table/figure captions verified against original XML."
            )
        lines.append("")

    # 2. Anti-Hairball Scoped Subgraph
    lines.append("## 2. Paper-Scoped Knowledge Graph View")
    lines.append("")
    lines.append("```mermaid")
    lines.append(_build_scoped_mermaid(nodes, edges, alignment))
    lines.append("```")
    lines.append("")

    # 3. Reader Queries & Multi-Hop Evidence Paths
    if queries:
        lines.append("## 3. Reader Queries & Multi-Hop Evidence Paths")
        lines.append("")
        for q in queries:
            lines.append(f"### `{q.get('query_id')}` — {q.get('question')}")
            lines.append(f"- **Status**: `{q.get('result_status')}`")
            lines.append(f"- **Answer**: {q.get('answer_summary')}")
            if q.get("supporting_paths"):
                lines.append("- **Supporting Graph Paths**:")
                for sp in q["supporting_paths"][:5]:
                    hops = sp.get("hops", 1)
                    hop_evs = sp.get("hop_evidence") or []
                    locs = list(
                        dict.fromkeys(
                            f"`{h.get('source_id')}` §`{h.get('paragraph_id')}`"
                            for h in hop_evs
                            if isinstance(h, dict) and h.get("source_id")
                        )
                    ) or [f"`{sp.get('source_id')}` §`{sp.get('paragraph_id')}`"]
                    lines.append(f"  - ({hops}-hop) `{sp.get('path_text')}` ({'; '.join(locs)})")
            if q.get("unknowns"):
                lines.append(f"- **Unknowns / Gaps**: {'; '.join(str(u) for u in q['unknowns'])}")
            lines.append("")

    # 4. Conditional Claim Nodes & Own-vs-Cited Attribution Table
    if nodes:
        lines.append("## 4. Conditional Claim Nodes & Attribution Table")
        lines.append("")
        lines.append("| Node ID | Type | Source §Para | Attribution | Tier | Evidence-Backed Claim | Verbatim Quote |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for n in nodes[:40]:
            loc = f"`{n.get('source_id')}` §`{n.get('paragraph_id')}`"
            st = str(n.get("statement_type") or "own_finding")
            tier = _TIER_BADGE.get(str(n.get("trust_tier") or ""), "Tier 2")
            claim = _md_esc(n.get("evidence_backed_claim") or n.get("author_claim") or n.get("normalized_label"), 95)
            quote = _md_esc(n.get("quote"), 85)
            lines.append(f"| `{n.get('node_id')}` | `{n.get('entity_type')}` | {loc} | `{st}` | {tier} | {claim} | \"{quote}\" |")
        if len(nodes) > 40:
            lines.append(f"\n*(Showing 40 of {len(nodes)} nodes; full set in `result.json` and `graph_export.json`.)*")
        lines.append("")

    # 5. Verified Relations, Citation Stance & Comparability Gates
    if edges:
        lines.append("## 5. Verified Relations & Citation Stance")
        lines.append("")
        lines.append("| Edge ID | Subject → Predicate → Object | Stance | Strength | Gate | Source §Para | Quote |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for e in edges[:40]:
            triple = f"`{e.get('subject_id')}` → **`{e.get('relation_type')}`** → `{e.get('object_id')}`"
            lines.append(
                f"| `{e.get('edge_id')}` | {triple} | `{e.get('citation_stance', 'own_primary_relation')}` | "
                f"`{e.get('evidence_strength', 'direct_evidence')}` | `{e.get('gate_status', 'gate_not_required')}` | "
                f"`{e.get('source_id')}` §`{e.get('paragraph_id')}` | \"{_md_esc(e.get('quote'), 75)}\" |"
            )
        if len(edges) > 40:
            lines.append(f"\n*(Showing 40 of {len(edges)} edges; full set in `result.json` and `graph_export.json`.)*")
        lines.append("")

    # 6. Entity Alignment & Concept Drift Audit
    if alignment:
        lines.append("## 6. Entity Resolution, Deduplication & Concept Drift Log")
        lines.append("")
        lines.append("| Alignment ID | Decision | Kind | Left ↔ Right | Rationale |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for a in alignment:
            pair = f"{_md_esc(a.get('left_surface') or a.get('left_node_id'), 36)} ↔ {_md_esc(a.get('right_surface') or a.get('right_node_id'), 36)}"
            lines.append(f"| `{a.get('alignment_id')}` | `{a.get('decision')}` | `{a.get('conflict_kind') or 'explicit'}` | {pair} | {_md_esc(a.get('rationale'), 110)} |")
        lines.append("")

    # 7. Comparability Gates, Rejected Edges & Conflict Clusters
    gated = [g for g in gates if isinstance(g, dict) and g.get("needs_gate")]
    if gated or rejected or conflicts:
        lines.append("## 7. Comparability Gates, Rejected Edges & Conflict Clusters")
        lines.append("")
        if gated:
            lines.append("| Edge ID | Relation | Gate Status | Failing Dimensions | Rejected? |")
            lines.append("| :--- | :--- | :--- | :--- | :---: |")
            for g in gated:
                fail = ", ".join(g.get("failing_gates") or []) or "none"
                lines.append(f"| `{g.get('edge_id')}` | `{g.get('relation_type')}` | `{g.get('status')}` | {fail} | `{g.get('illegal_if_kept_as_stated')}` |")
            lines.append("")
        if conflicts:
            lines.append("### Conflict Clusters")
            lines.append("")
            for c in conflicts:
                m_txt = " vs ".join(f"`{m.get('node_id')}` (w={m.get('evidence_weight')}, {m.get('trust_tier')})" for m in (c.get("members") or []))
                lines.append(f"- **`{c.get('cluster_id')}`** (`{c.get('conflict_type')}`): {m_txt} — {c.get('resolution_summary')}")
            lines.append("")

    # 8. Incremental Update & ID Preservation Log
    inc = result.get("incremental_update_log")
    if isinstance(inc, dict) and inc:
        lines.append("## 8. Incremental Update & ID Preservation Log")
        lines.append("")
        lines.append(
            f"- **Base sources**: `{', '.join(inc.get('base_source_ids') or ['base'])}` "
            f"(preserved `{inc.get('preserved_existing_node_count', 0)}` nodes / `{inc.get('preserved_existing_edge_count', 0)}` edges unchanged)"
        )
        lines.append(
            f"- **Added sources**: `{', '.join(inc.get('added_source_ids') or [inc.get('batch_label', 'delta')])}` "
            f"(added `{len(inc.get('added_node_ids') or [])}` nodes / `{len(inc.get('added_edge_ids') or [])}` edges)"
        )
        was = inc.get("within_paper_alignment_summary")
        if isinstance(was, dict):
            lines.append(f"- **Within-paper alignments**: merged `{was.get('merged', 0)}`, not_merged `{was.get('not_merged', 0)}`, deferred `{was.get('deferred', 0)}`")
        cas = inc.get("cross_paper_alignment_summary")
        if isinstance(cas, dict):
            lines.append(f"- **Cross-paper alignments**: merged `{cas.get('merged', 0)}`, not_merged `{cas.get('not_merged', 0)}`, deferred `{cas.get('deferred', 0)}`")
        lines.append("")

    # 9. Uncertainties, Missing Data & Retraction Alerts
    unc = result.get("uncertainty") or []
    retrs = result.get("retraction_alerts") or []
    if unc or retrs:
        lines.append("## 9. Uncertainties, Data Boundaries & Alerts")
        lines.append("")
        for u in unc[:25]:
            if isinstance(u, dict):
                lines.append(f"- **`{u.get('type', 'uncertainty')}`**: {_md_esc(u.get('detail') or u, 180)}")
            else:
                lines.append(f"- {_md_esc(u, 180)}")
        for r in retrs:
            lines.append(f"- **Retraction Alert**: `{r.get('retracted_origin')}` impacts `{r.get('impacted_node_id')}` via `{r.get('via_edge_id')}` (`{r.get('relation_type')}`)")
        lines.append("")

    return "\n".join(lines)


def build_obsidian_note(result: Dict[str, Any]) -> str:
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    alignment = result.get("alignment_log") or []
    sources = result.get("sources") or []
    tts = result.get("trust_tier_summary") or {}
    bib_block, csl_block = _build_zotero_blocks(sources)

    lines = [
        "---",
        f"case_id: {case_id}",
        "tags:",
        "  - literature-kg",
        "  - knowledge-graph",
        f"n_nodes: {len(nodes)}",
        f"n_edges: {len(edges)}",
        f"tier1_verified_items: {tts.get('tier1_verified_direct', 0)}",
        f"tier2_scoped_items: {tts.get('tier2_scoped_or_inferred', 0)}",
        f"tier3_flagged_items: {tts.get('tier3_flagged_review', 0)}",
        "---",
        "",
        f"# Literature Knowledge Graph Note — {case_id}",
        "",
        "## Scoped Graph Overview",
        "",
        "```mermaid",
        _build_scoped_mermaid(nodes, edges, alignment),
        "```",
        "",
    ]

    tier_spec = [
        ("tier1_verified_direct", "success", "Tier 1 — Verified Direct Evidence Nodes"),
        ("tier2_scoped_or_inferred", "info", "Tier 2 — Scoped, Prior, or Inferred Nodes"),
        ("tier3_flagged_review", "warning", "Tier 3 — Flagged or Retraction-Impacted Nodes"),
    ]
    for tkey, callout, heading in tier_spec:
        items = [n for n in nodes if (n.get("trust_tier") or "tier2_scoped_or_inferred") == tkey]
        if not items:
            continue
        lines.append(f"## {heading} ({len(items)})")
        lines.append("")
        for n in items:
            pdet = n.get("provenance_detail") if isinstance(n.get("provenance_detail"), dict) else {}
            span = f" [{pdet['char_span'][0]}:{pdet['char_span'][1]}]" if isinstance(pdet.get("char_span"), list) and len(pdet["char_span"]) == 2 else ""
            lines.append(f"> [!{callout}] {n.get('node_id')} · `{n.get('entity_type')}` · `{pdet.get('modality') or n.get('evidence_modality') or 'text'}`")
            lines.append(f"> **Entity**: {_wikilink(n.get('normalized_label') or n.get('surface_form'))}")
            lines.append(f"> **Evidence-Backed Claim**: {_md_esc(n.get('evidence_backed_claim') or n.get('author_claim'), 260)}")
            lines.append(f"> **Provenance** (`{n.get('source_id')}` §`{n.get('paragraph_id')}`{span}): \"{_md_esc(n.get('quote'), 240)}\"")
            lines.append("")

    if sources:
        lines.append("## Zotero Import Metadata")
        lines.append("")
        lines.append("### BibTeX")
        lines.append("")
        lines.append("```bibtex")
        lines.append(bib_block)
        lines.append("```")
        lines.append("")
        lines.append("### CSL-JSON")
        lines.append("")
        lines.append("```json")
        lines.append(csl_block)
        lines.append("```")
        lines.append("")

    return "\n".join(lines)


def export_all(result: Dict[str, Any], output_dir: Path, work_dir: Path | None = None) -> Dict[str, Any]:
    ensure_dir(output_dir)
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []

    json_export = {
        "format": "json_node_edge_table",
        "case_id": result.get("case_id"),
        "n_nodes": len(nodes),
        "n_edges": len(edges),
        "nodes": nodes,
        "edges": edges,
        "alignment_log": result.get("alignment_log") or [],
        "gate_table": result.get("gate_table") or [],
        "conflict_clusters": result.get("conflict_clusters") or [],
    }
    p_json = output_dir / "graph_export.json"
    p_gml = output_dir / "graph_export.graphml"
    p_jld = output_dir / "graph_export.jsonld"
    p_rep = output_dir / "kg_report.md"
    p_obs = output_dir / "kg_obsidian.md"

    write_json(p_json, json_export)
    p_gml.write_text(to_graphml(nodes, edges), encoding="utf-8")
    write_json(p_jld, build_jsonld(result))
    p_rep.write_text(build_kg_report(result), encoding="utf-8")
    p_obs.write_text(build_obsidian_note(result), encoding="utf-8")

    if work_dir and work_dir.resolve() != output_dir.resolve():
        ensure_dir(work_dir)
        write_json(work_dir / "graph_export.json", json_export)
        (work_dir / "graph_export.graphml").write_text(p_gml.read_text(encoding="utf-8"), encoding="utf-8")

    return {
        "json_path": str(p_json),
        "graphml_path": str(p_gml),
        "jsonld_path": str(p_jld),
        "report_md_path": str(p_rep),
        "obsidian_md_path": str(p_obs),
        "n_nodes": len(nodes),
        "n_edges": len(edges),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Export KG to JSON, attribute-rich GraphML, JSON-LD, Markdown report, and Obsidian+Zotero")
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=None)
    ap.add_argument("--result", type=Path, default=None)
    ap.add_argument("--also-graphml", action="store_true", help="Kept for CLI backward compatibility (GraphML is always exported)")
    args = ap.parse_args()
    work_dir = args.work_dir or default_work_dir()
    output_dir = args.output_dir or default_output_dir()
    res_p = args.result or (output_dir / "result.json")
    if res_p.exists():
        result = read_json(res_p)
    else:
        nodes_obj = read_json(work_dir / "nodes_draft.json") if (work_dir / "nodes_draft.json").exists() else {"nodes": []}
        ep = work_dir / "edges_gated.json" if (work_dir / "edges_gated.json").exists() else work_dir / "edges_draft.json"
        edges_obj = read_json(ep) if ep.exists() else {"edges": []}
        result = {
            "case_id": "graph_export",
            "nodes": nodes_obj.get("nodes") if isinstance(nodes_obj, dict) else nodes_obj,
            "edges": edges_obj.get("edges") if isinstance(edges_obj, dict) else edges_obj,
        }
    meta = export_all(result, output_dir, work_dir=work_dir)
    write_json(work_dir / "graph_export_meta.json", meta)
    print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
