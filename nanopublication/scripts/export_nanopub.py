#!/usr/bin/env python3
"""Deterministic exporter: W3C 4-graph JSON-LD, RDF TriG, tiered Markdown report, Obsidian+Zotero note, and CSV."""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from common import (
    claim_overbroad_reason,
    claim_overbroad_value,
    compute_nanopub_hash,
    default_output_dir,
    ensure_dir,
    read_json,
    write_json_smart,
)
from trusty_uri import compute_trusty_uri

JSONLD_CONTEXT = {
    "np": "http://www.nanopub.org/nschema#",
    "prov": "http://www.w3.org/ns/prov#",
    "pav": "http://purl.org/pav/",
    "dcterms": "http://purl.org/dc/terms/",
    "cito": "http://purl.org/spar/cito/",
    "sio": "http://semanticscience.org/resource/",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "local": "urn:nanopub:vocab:",
}

_TIER_BADGE = {
    "tier1_verified_direct": "Tier 1 (Verified Direct)",
    "tier2_scoped_or_inferred": "Tier 2 (Scoped / Inferred)",
    "tier3_flagged_review": "Tier 3 (Flagged Review)",
}


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", (s or "unknown").strip()) or "unknown"


def _trig_escape(val: Any) -> str:
    s = str("" if val is None else val)
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", "\\n")
    return f'"{s}"'


def _md_escape(val: Any, max_len: int = 150) -> str:
    s = str("" if val is None else val).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s or "—"


def _wikilink(term: Any) -> str:
    s = re.sub(r"[\[\]|#\r\n]+", " ", str(term or "")).strip()
    if not s or len(s) > 60:
        return s or "unreported"
    return f"[[{s}]]"


def _dedup_role_map(dedup_groups: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    for g in dedup_groups or []:
        gid = str(g.get("group_id") or "")
        primary = str(g.get("primary_nanopub_id") or "")
        for m in g.get("members") or []:
            nid = m.get("nanopub_id")
            if nid:
                out[str(nid)] = {"group_id": gid, "role": str(m.get("role") or "primary"), "primary": primary}
    return out


def build_jsonld(result: Dict[str, Any]) -> Dict[str, Any]:
    ts = datetime.now(timezone.utc).isoformat()
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])
    graph_entries: List[Dict[str, Any]] = []

    for np in result.get("nanopubs") or []:
        nid = str(np.get("nanopub_id") or "")
        chash = np.get("content_hash") or compute_nanopub_hash(np)
        base_uri, artifact_code = compute_trusty_uri(np)
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        src = np.get("source") if isinstance(np.get("source"), dict) else {}
        pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
        hits = [f for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]

        assertion_graph: Dict[str, Any] = {
            "@id": f"{base_uri}#assertion",
            "local:assertionParadigm": np.get("assertion_paradigm", "empirical_triple"),
            "local:discourseRole": np.get("discourse_role", "empirical_finding"),
            "local:subject": np.get("subject"),
            "local:relationType": np.get("relation_type"),
            "local:relationDirection": np.get("relation_direction"),
            "local:object": np.get("object"),
            "local:authorClaim": np.get("author_claim"),
            "local:evidenceBackedClaim": np.get("evidence_backed_claim"),
            "local:claimScope": np.get("claim_scope"),
            "local:claimOverbroad": {
                "value": claim_overbroad_value(np.get("claim_overbroad")),
                "reason": claim_overbroad_reason(np.get("claim_overbroad")),
            },
            "local:epistemicProfile": np.get("epistemic_profile"),
            "local:statementType": np.get("statement_type"),
        }
        if isinstance(np.get("ontology_alignment"), dict):
            assertion_graph["local:ontologyAlignment"] = np["ontology_alignment"]

        prov_graph: Dict[str, Any] = {
            "@id": f"{base_uri}#provenance",
            "prov:wasDerivedFrom": {
                "dcterms:title": src.get("paper"),
                "dcterms:creator": src.get("authors"),
                "dcterms:date": src.get("year"),
                "pav:version": src.get("version"),
                "dcterms:identifier": src.get("identifier"),
                "local:sourceDocumentId": loc.get("source_document_id"),
                "local:paragraphId": loc.get("paragraph_id"),
                "local:page": loc.get("page"),
                "local:figureOrTable": loc.get("figure_or_table"),
                "local:charSpan": pdet.get("char_span"),
                "local:methodAnchors": pdet.get("method_anchors") or [],
            },
            "local:minimalEvidence": np.get("minimal_evidence"),
            "local:evidenceType": np.get("evidence_type"),
            "local:confidence": np.get("confidence"),
            "local:confidenceRationale": np.get("confidence_rationale"),
        }
        if isinstance(np.get("sufficiency_proof"), dict):
            prov_graph["local:sufficiencyProof"] = np["sufficiency_proof"]

        entry = {
            "@id": base_uri,
            "@type": "np:Nanopublication",
            "local:nanopubId": nid,
            "local:trustyArtifactCode": artifact_code,
            "local:contentHash": chash,
            "np:hasHead": {
                "@id": f"{base_uri}#Head",
                "np:hasAssertion": {"@id": f"{base_uri}#assertion"},
                "np:hasProvenance": {"@id": f"{base_uri}#provenance"},
                "np:hasPublicationInfo": {"@id": f"{base_uri}#pubinfo"},
            },
            "np:hasAssertion": assertion_graph,
            "np:hasProvenance": prov_graph,
            "np:hasPublicationInfo": {
                "@id": f"{base_uri}#pubinfo",
                "prov:generatedAtTime": ts,
                "pav:createdWith": result.get("skill_name") or "conditional-verifiable-assertions-quality-checks",
                "local:caseId": case_id,
                "local:trustTier": np.get("trust_tier", "tier2_scoped_or_inferred"),
                "local:qualityHitCount": len(hits),
                "local:qualityHitCodes": [h.get("code") for h in hits],
                "local:dedupGroup": dedup_map.get(nid),
            },
        }
        graph_entries.append(entry)

    ag = result.get("argument_graph") or {}
    return {
        "@context": JSONLD_CONTEXT,
        "@id": f"urn:nanopub:bundle:{_slug(case_id)}",
        "local:caseId": case_id,
        "local:runStatus": (result.get("run_status") or {}).get("status"),
        "local:trustTierSummary": result.get("trust_tier_summary") or {},
        "local:argumentGraphEdges": ag.get("edges") or [],
        "local:conflictClusters": result.get("conflict_clusters") or [],
        "@graph": graph_entries,
    }


def build_trig(result: Dict[str, Any]) -> str:
    ts = datetime.now(timezone.utc).isoformat()
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])

    lines = [
        "@prefix np: <http://www.nanopub.org/nschema#> .",
        "@prefix prov: <http://www.w3.org/ns/prov#> .",
        "@prefix pav: <http://purl.org/pav/> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix local: <urn:nanopub:vocab:> .",
        "",
    ]

    for np in result.get("nanopubs") or []:
        nid = str(np.get("nanopub_id") or "")
        chash = np.get("content_hash") or compute_nanopub_hash(np)
        base_uri, artifact_code = compute_trusty_uri(np)
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        src = np.get("source") if isinstance(np.get("source"), dict) else {}
        ep = np.get("epistemic_profile") if isinstance(np.get("epistemic_profile"), dict) else {}
        pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
        hits = [str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        rel_slug = _slug(str(np.get("relation_type") or "unknown"))
        dedup_info = dedup_map.get(nid)
        span_str = f"{pdet['char_span'][0]}:{pdet['char_span'][1]}" if isinstance(pdet.get("char_span"), list) and len(pdet["char_span"]) == 2 else ""

        lines.extend(
            [
                f"<{base_uri}#Head> {{",
                f"  <{base_uri}> a np:Nanopublication ;",
                f"    np:hasAssertion <{base_uri}#assertion> ;",
                f"    np:hasProvenance <{base_uri}#provenance> ;",
                f"    np:hasPublicationInfo <{base_uri}#pubinfo> .",
                "}",
                "",
                f"<{base_uri}#assertion> {{",
                f"  <{base_uri}#claim> a local:ConditionalAssertion ;",
                f"    local:assertionParadigm {_trig_escape(np.get('assertion_paradigm', 'empirical_triple'))} ;",
                f"    local:discourseRole {_trig_escape(np.get('discourse_role', 'empirical_finding'))} ;",
                f"    local:modalityStrength {_trig_escape(ep.get('modality_strength', 'strong'))} ;",
                f"    local:subject {_trig_escape(np.get('subject'))} ;",
                f"    local:relationType local:{rel_slug} ;",
                f"    local:relationDirection {_trig_escape(np.get('relation_direction'))} ;",
                f"    local:object {_trig_escape(np.get('object'))} ;",
                f"    local:authorClaim {_trig_escape(np.get('author_claim'))} ;",
                f"    local:evidenceBackedClaim {_trig_escape(np.get('evidence_backed_claim'))} ;",
                f"    local:claimScope {_trig_escape(np.get('claim_scope'))} ;",
                f"    local:claimOverbroad {_trig_escape(claim_overbroad_value(np.get('claim_overbroad')))} ;",
                f"    local:statementType {_trig_escape(np.get('statement_type'))} .",
                "}",
                "",
                f"<{base_uri}#provenance> {{",
                f"  <{base_uri}#assertion> prov:wasDerivedFrom <{base_uri}#source> ;",
                f"    local:minimalEvidence {_trig_escape(np.get('minimal_evidence'))} ;",
                f"    local:evidenceType {_trig_escape(np.get('evidence_type'))} ;",
                f"    local:confidence {_trig_escape(np.get('confidence'))} ;",
                f"    local:confidenceRationale {_trig_escape(np.get('confidence_rationale'))} .",
                f"  <{base_uri}#source> dcterms:title {_trig_escape(src.get('paper'))} ;",
                f"    dcterms:creator {_trig_escape(src.get('authors'))} ;",
                f"    dcterms:date {_trig_escape(src.get('year'))} ;",
                f"    pav:version {_trig_escape(src.get('version'))} ;",
                f"    dcterms:identifier {_trig_escape(src.get('identifier'))} ;",
                f"    local:sourceDocumentId {_trig_escape(loc.get('source_document_id'))} ;",
                f"    local:paragraphId {_trig_escape(loc.get('paragraph_id'))} ;",
                f"    local:page {_trig_escape(loc.get('page'))} ;",
                f"    local:figureOrTable {_trig_escape(loc.get('figure_or_table'))} ;",
                f"    local:charSpan {_trig_escape(span_str)} .",
                "}",
                "",
                f"<{base_uri}#pubinfo> {{",
                f"  <{base_uri}> prov:generatedAtTime {_trig_escape(ts)}^^xsd:dateTime ;",
                f"    pav:createdWith {_trig_escape(result.get('skill_name') or 'conditional-verifiable-assertions-quality-checks')} ;",
                f"    local:trustyArtifactCode {_trig_escape(artifact_code)} ;",
                f"    local:contentHash {_trig_escape(chash)} ;",
                f"    local:trustTier {_trig_escape(np.get('trust_tier', 'tier2_scoped_or_inferred'))} ;",
                f"    local:qualityHitCount {len(hits)} ;",
                f"    local:qualityHitCodes {_trig_escape(','.join(hits))} ;",
                f"    local:dedupRole {_trig_escape(dedup_info['role'] if dedup_info else 'singleton')} .",
                "}",
                "",
            ]
        )

    return "\n".join(lines)


def _build_zotero_blocks(sources: List[Dict[str, Any]]) -> tuple[str, str]:
    """Generate BibTeX and CSL-JSON blocks compatible with Zotero import."""
    bib_lines: List[str] = []
    csl_items: List[Dict[str, Any]] = []
    for idx, s in enumerate(sources or [], start=1):
        title = str(s.get("paper") or "Unreported Title")
        authors_raw = str(s.get("authors") or "Unknown")
        year = str(s.get("year") or "n.d.")
        ident = str(s.get("identifier") or "")
        first_author_toks = authors_raw.split(";")[0].split(",")[0].split()
        lead_surname = first_author_toks[-1] if first_author_toks else "Unknown"
        citekey = _slug(f"{lead_surname}_{year}_{idx}")

        author_list = [a.strip() for a in re.split(r"[;]", authors_raw) if a.strip()]
        if len(author_list) == 1 and "," in authors_raw and re.search(r"[A-Z]\.\s+[A-Za-z]+,\s*[A-Z]\.\s+[A-Za-z]+", authors_raw):
            author_list = [a.strip() for a in authors_raw.split(",") if a.strip()]
        bib_authors = " and ".join(author_list) or "Unknown"
        bib = [
            f"@article{{{citekey},",
            f"  title = {{{title}}},",
            f"  author = {{{bib_authors}}},",
            f"  year = {{{year}}},",
        ]
        if ident and ident.lower() != "unreported":
            bib.append(f"  doi = {{{ident}}},")
        bib.append("}")
        bib_lines.append("\n".join(bib))

        csl_authors = [{"literal": a} for a in author_list]
        csl_item: Dict[str, Any] = {
            "id": citekey,
            "type": "article-journal",
            "title": title,
            "author": csl_authors,
        }
        if year.isdigit():
            csl_item["issued"] = {"date-parts": [[int(year)]]}
        if ident and ident.lower() != "unreported":
            csl_item["DOI"] = ident
        csl_items.append(csl_item)

    return "\n\n".join(bib_lines), json.dumps(csl_items, ensure_ascii=False, indent=2)


def build_markdown_report(result: Dict[str, Any]) -> str:
    case_id = result.get("case_id") or "UNKNOWN_CASE_ID"
    rs = result.get("run_status") or {}
    qs = result.get("quality_summary") or {}
    pv = result.get("provenance_verification") or {}
    ag = result.get("argument_graph") or {}
    tts = result.get("trust_tier_summary") or {}
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])

    lines = [
        f"# Nanopublication Extraction & Audit Report — `{case_id}`",
        "",
        f"- **Run Status**: `{rs.get('status', 'partial')}` (parse=`{rs.get('parse_status', 'ok')}`, case=`{rs.get('case_status', 'complete')}`) — {rs.get('reason') or 'n/a'}",
        f"- **Assertions**: `{qs.get('n_nanopubs', len(result.get('nanopubs') or []))}` total | "
        f"Tier 1 Verified: `{tts.get('tier1_verified_direct', 0)}` | "
        f"Tier 2 Scoped/Inferred: `{tts.get('tier2_scoped_or_inferred', 0)}` | "
        f"Tier 3 Flagged: `{tts.get('tier3_flagged_review', 0)}`",
    ]
    if isinstance(pv.get("summary"), dict):
        s = pv["summary"]
        lines.append(
            f"- **Provenance Grounding**: ID verified `{s.get('id_verified', 0)}/{s.get('locator_present', 0)}` "
            f"(`{round(100 * float(s.get('id_grounding_rate', 0)), 1)}%`), "
            f"evidence grounded `{s.get('evidence_grounded', 0)}/{s.get('evidence_checked', 0)}`, "
            f"reported numerics verified `{s.get('numeric_verified', 0)}/{s.get('numeric_checked', 0)}`"
        )
    ti = result.get("trusty_uri_integrity")
    if isinstance(ti, dict) and ti.get("total"):
        lines.append(
            f"- **W3C Trusty-URI Integrity**: `{ti.get('verified', 0)}/{ti.get('total', 0)}` cryptographic hashes verified (`ok={ti.get('ok')}`)"
        )
    ss = result.get("sufficiency_summary")
    if isinstance(ss, dict) and ss.get("total_evaluated"):
        lines.append(
            f"- **Minimal-Sufficiency Proof `[S/O/#/~]`**: `{ss.get('fully_proved_4of4', 0)}/{ss.get('total_evaluated', 0)}` 4/4 proved "
            f"(mean `{ss.get('mean_sufficiency_score', 0)}`, auto-trimmed bloated quotes: `{ss.get('auto_trimmed_bloated_quotes', 0)}`)"
        )
    lines.append("")

    ver = result.get("verification")
    if isinstance(ver, dict) and ver.get("checks"):
        lines.append(f"## 0. Automated Verification Ledger (`{ver.get('passed_count', 0)}/{ver.get('total_checks', 0)}` passed)")
        lines.append("")
        lines.append("| Check | Status | Evidence / Count |")
        lines.append("| :--- | :---: | :--- |")
        for chk in ver["checks"]:
            lines.append(f"| `{chk.get('id')}` | `{chk.get('status')}` | {_md_escape(chk.get('detail'), 140)} |")
        lines.append("")

    sources = result.get("sources") or []
    if sources:
        lines.append("## Sources & Document Metadata")
        lines.append("")
        lines.append("| Paper | Authors | Year | Version | Identifier |")
        lines.append("| :--- | :--- | :---: | :---: | :--- |")
        for s in sources:
            if not isinstance(s, dict):
                continue
            lines.append(
                f"| {_md_escape(s.get('paper'), 70)} | {_md_escape(s.get('authors'), 45)} | "
                f"{_md_escape(s.get('year'), 12)} | {_md_escape(s.get('version'), 18)} | `{_md_escape(s.get('identifier'), 45)}` |"
            )
        lines.append("")

    # 1. Argumentation Skeleton (Pain Point 2)
    if ag.get("mermaid_flowchart"):
        lines.append("## 1. Paper Argumentation Skeleton")
        lines.append("")
        lines.append("```mermaid")
        lines.append(ag["mermaid_flowchart"])
        lines.append("```")
        lines.append("")
        if ag.get("orphan_inferences"):
            lines.append(f"- **Orphan Inferences (no supporting empirical finding linked)**: {', '.join(f'`{x}`' for x in ag['orphan_inferences'])}")
        if ag.get("unlinked_limitations"):
            lines.append(f"- **Unlinked Limitations**: {', '.join(f'`{x}`' for x in ag['unlinked_limitations'])}")
        lines.append("")

    # 2. Conflict Clusters (Pain Point 6)
    conflicts = result.get("conflict_clusters") or []
    if conflicts:
        lines.append("## 2. Conflict Clusters")
        lines.append("")
        lines.append("| Cluster | Type | Members & Scopes | Summary |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for c in conflicts:
            m_parts = []
            for m in c.get("members") or []:
                m_parts.append(f"`{m.get('nanopub_id')}` ({m.get('statement_type')}, scope: {_md_escape(m.get('claim_scope'), 45)})")
            lines.append(f"| `{c.get('cluster_id')}` | `{c.get('conflict_type')}` | {' vs '.join(m_parts)} | {_md_escape(c.get('summary'), 90)} |")
        lines.append("")

    # 3. Quality Flag Summary
    fc = qs.get("flag_counts") or {}
    if fc:
        lines.append("## 3. Quality Flag Summary")
        lines.append("")
        lines.append("| Quality Check | Hits |")
        lines.append("| :--- | :---: |")
        for code, cnt in fc.items():
            lines.append(f"| `{code}` | {cnt} |")
        lines.append("")

    # 4. Near-Duplicate Groups
    dgs = result.get("dedup_groups") or []
    if dgs:
        lines.append("## 4. Near-Duplicate Groups (All Members Retained)")
        lines.append("")
        lines.append("| Group | Primary | Members | Basis |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for g in dgs:
            m_str = ", ".join(f"`{m['nanopub_id']}` ({m['role']})" for m in (g.get("members") or []))
            lines.append(f"| `{g.get('group_id')}` | `{g.get('primary_nanopub_id')}` | {m_str} | {_md_escape(g.get('reason'), 90)} |")
        lines.append("")

    # 4b. Claim-Scope Shrinkage Diff
    shrinkage = result.get("scope_shrinkage_audit") or []
    if shrinkage:
        lines.append("## 4b. Claim-Scope Shrinkage Calibration (`author_claim` → `evidence_backed_claim`)")
        lines.append("")
        lines.append("| ID | Overbroad | Restored Boundaries | Calibrated Evidence-Backed Claim |")
        lines.append("| :--- | :---: | :--- | :--- |")
        for sh in shrinkage[:15]:
            rb = sh.get("restored_boundaries") or {}
            rb_str = "; ".join(f"`{k}`: {', '.join(v)}" for k, v in rb.items()) if rb else "explicit narrowing"
            lines.append(
                f"| `{sh.get('nanopub_id')}` | `{sh.get('claim_overbroad')}` | {_md_escape(rb_str, 85)} | {_md_escape(sh.get('evidence_backed_claim'), 110)} |"
            )
        lines.append("")

    # 4c. Abstract-vs-Results Overclaim Audit
    abs_audit = result.get("abstract_vs_results_audit") or []
    if abs_audit:
        lines.append("## 4c. Abstract-vs-Results Overclaim Audit")
        lines.append("")
        lines.append("| Document | Abstract ID | Body Constraint ID | Dropped Caveat | Detail |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for ab in abs_audit[:15]:
            lines.append(
                f"| `{ab.get('source_document_id')}` | `{ab.get('abstract_nanopub_id')}` | "
                f"`{ab.get('results_or_limitation_nanopub_id')}` | `{_md_escape(ab.get('dropped_caveat'), 40)}` | "
                f"{_md_escape(ab.get('detail'), 110)} |"
            )
        lines.append("")

    # 5. Atomic Nanopublications Table
    lines.append("## 5. Atomic Nanopublications (Tiered Overview)")
    lines.append("")
    lines.append("| ID | Tier | Role / Paradigm | Modality | Triple | Locator & Methods Anchor | Quality Hits |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
    for np in result.get("nanopubs") or []:
        nid = str(np.get("nanopub_id") or "")
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
        ep = np.get("epistemic_profile") if isinstance(np.get("epistemic_profile"), dict) else {}
        span = f" [{pdet['char_span'][0]}:{pdet['char_span'][1]}]" if isinstance(pdet.get("char_span"), list) and len(pdet["char_span"]) == 2 else ""
        anchors = [a["paragraph_id"] for a in (pdet.get("method_anchors") or []) if isinstance(a, dict) and a.get("paragraph_id")]
        anchor_str = f" (Methods: {', '.join(anchors)})" if anchors else ""
        loc_str = f"`{loc.get('source_document_id', '?')}` §`{loc.get('paragraph_id', '?')}`{span}{anchor_str}"
        triple = f"{_md_escape(np.get('subject'), 30)} → `{np.get('relation_type')}` → {_md_escape(np.get('object'), 40)}"
        hits = [str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        hit_str = ", ".join(f"`{h}`" for h in hits) if hits else "clean"
        d_tag = f" *(dup of `{dedup_map[nid]['primary']}`)*" if nid in dedup_map and dedup_map[nid]["role"] != "primary" else ""
        tier_short = _TIER_BADGE.get(str(np.get("trust_tier") or ""), str(np.get("trust_tier") or "Tier 2"))
        role_p = f"`{np.get('discourse_role', 'empirical_finding')}` / `{np.get('assertion_paradigm', 'empirical_triple')}`"
        lines.append(
            f"| `{nid}`{d_tag} | {tier_short} | {role_p} | `{ep.get('modality_strength', 'strong')}` | {triple} | {loc_str} | {hit_str} |"
        )
    lines.append("")

    # 6. Flagged Review Queue
    flagged = [
        np
        for np in (result.get("nanopubs") or [])
        if any(isinstance(f, dict) and f.get("hit") for f in (np.get("quality_flags") or []))
    ]
    flagged_ids = {str(np.get("nanopub_id") or "") for np in flagged}
    if flagged:
        lines.append("## 6. Flagged Assertions (Review Queue)")
        lines.append("")
        for np in flagged:
            loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
            pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
            lines.append(f"### `{np.get('nanopub_id')}` (`{loc.get('source_document_id')}` §`{loc.get('paragraph_id')}`)")
            lines.append(f"- **Author claim**: {_md_escape(np.get('author_claim'), 320)}")
            lines.append(f"- **Evidence-backed claim**: {_md_escape(np.get('evidence_backed_claim'), 320)}")
            lines.append(f"- **Scope**: {_md_escape(np.get('claim_scope'), 220)}")
            lines.append(f"- **Minimal evidence**: \"{_md_escape(np.get('minimal_evidence'), 360)}\"")
            if pdet.get("method_anchors"):
                m_str = "; ".join(f"`{a['paragraph_id']}`: {_md_escape(a.get('preview'), 90)}" for a in pdet["method_anchors"])
                lines.append(f"- **Methods anchors**: {m_str}")
            for f in np.get("quality_flags") or []:
                if isinstance(f, dict) and f.get("hit"):
                    lines.append(f"- **Flag `{f.get('code')}`**: {_md_escape(f.get('reason'), 240)}")
            lines.append("")

    # 7. Verifiable Assertion Cards (Tier 1 & Tier 2)
    clean_cards = [
        np for np in (result.get("nanopubs") or []) if str(np.get("nanopub_id") or "") not in flagged_ids
    ]
    if clean_cards:
        lines.append("## 7. Verified & Scoped Assertion Cards (Tier 1 & Tier 2)")
        lines.append("")
        for np in clean_cards:
            loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
            src = np.get("source") if isinstance(np.get("source"), dict) else {}
            pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
            tier_label = _TIER_BADGE.get(str(np.get("trust_tier") or ""), str(np.get("trust_tier") or "Tier 2"))
            span = (
                f" [{pdet['char_span'][0]}:{pdet['char_span'][1]}]"
                if isinstance(pdet.get("char_span"), list) and len(pdet["char_span"]) == 2
                else ""
            )
            page_part = f" p.{loc.get('page')}" if loc.get("page") and str(loc.get("page")).lower() != "unreported" else ""
            sp = np.get("sufficiency_proof") if isinstance(np.get("sufficiency_proof"), dict) else {}
            sp_badge = ""
            if sp:
                s_ch = "S" if sp.get("S_subject") else "-"
                o_ch = "O" if sp.get("O_object") else "-"
                h_ch = "~" if sp.get("H_caveat_preserved") else "-"
                sp_badge = f" · Proof `[{s_ch}/{o_ch}/{sp.get('N_numerics', '0/0')}/{h_ch}]` (`{sp.get('sufficiency_score')}`)"
            tcode = str(np.get("trusty_artifact_code") or "")
            t_tag = f" · `{tcode[:12]}…`" if tcode else ""
            lines.append(
                f"### `{np.get('nanopub_id')}` · {tier_label}{sp_badge}{t_tag} (`{loc.get('source_document_id')}` §`{loc.get('paragraph_id')}`{page_part}{span})"
            )
            lines.append(f"- **Triple**: `{_md_escape(np.get('subject'), 90)}` — `{np.get('relation_type')}` ({np.get('relation_direction')}) → `{_md_escape(np.get('object'), 110)}`")
            lines.append(f"- **Author claim**: {_md_escape(np.get('author_claim'), 320)}")
            lines.append(f"- **Evidence-backed claim**: {_md_escape(np.get('evidence_backed_claim'), 320)}")
            lines.append(f"- **Scope & Confidence**: {_md_escape(np.get('claim_scope'), 220)} | `{np.get('statement_type')}` · `{np.get('evidence_type')}` · `{np.get('confidence')}`")
            lines.append(f"- **Minimal evidence**: \"{_md_escape(np.get('minimal_evidence'), 360)}\"")
            if pdet.get("method_anchors"):
                m_str = "; ".join(f"`{a['paragraph_id']}`: {_md_escape(a.get('preview'), 90)}" for a in pdet["method_anchors"])
                lines.append(f"- **Methods anchors**: {m_str}")
            if src.get("paper") and str(src.get("paper")).lower() != "unreported":
                lines.append(f"- **Source**: {_md_escape(src.get('paper'), 100)} ({src.get('year', 'unreported')}, `{src.get('identifier', 'unreported')}`)")
            lines.append("")

    # 7b. Stratified Spot-Check Sampling Audit
    samp = result.get("sampling_audit") or []
    if samp:
        lines.append("## 7b. Stratified Spot-Check Sampling Audit")
        lines.append("")
        lines.append("| Stratum | ID | Locator & Span | Sufficiency | Trusty URI |")
        lines.append("| :--- | :--- | :--- | :---: | :--- |")
        for sm in samp[:15]:
            sp_s = f" [{sm['char_span'][0]}:{sm['char_span'][1]}]" if isinstance(sm.get("char_span"), list) and len(sm["char_span"]) == 2 else ""
            t_uri = str(sm.get("trusty_uri") or "")
            t_short = t_uri.rsplit("/", 1)[-1][:14] + "…" if t_uri else "—"
            lines.append(
                f"| `{sm.get('stratum')}` | `{sm.get('nanopub_id')}` | "
                f"`{sm.get('source_document_id')}` §`{sm.get('paragraph_id')}`{sp_s} | "
                f"`{sm.get('sufficiency_score')}` | `{t_short}` |"
            )
        lines.append("")

    uncertainties = result.get("uncertainty") or []
    if rs.get("anomalies") or rs.get("human_handoff") or uncertainties:
        lines.append("## 8. Uncertainty, Anomalies & Human Handoff")
        lines.append("")
        for u in uncertainties:
            if isinstance(u, dict):
                cat = u.get("type") or u.get("category") or "boundary"
                desc = u.get("detail") or u.get("description") or ""
                nid_tag = f" (`{u['nanopub_id']}`)" if u.get("nanopub_id") else ""
                lines.append(f"- **[{cat}]**{nid_tag}: {_md_escape(desc, 240)}")
            else:
                lines.append(f"- {_md_escape(u, 240)}")
        for a in rs.get("anomalies") or []:
            lines.append(f"- Anomaly: `{_md_escape(a, 200)}`")
        if rs.get("human_handoff"):
            lines.append(f"- **Human handoff**: {rs['human_handoff']}")
        lines.append("")

    return "\n".join(lines)


def build_obsidian_zotero_note(result: Dict[str, Any]) -> str:
    """Render an Obsidian/Logseq-ready literature note with wikilinks, tiered Callouts, Mermaid graph, and Zotero BibTeX/CSL-JSON."""
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    tts = result.get("trust_tier_summary") or {}
    ag = result.get("argument_graph") or {}
    sources = result.get("sources") or []
    bib_block, csl_block = _build_zotero_blocks(sources)

    lines = [
        "---",
        f"case_id: {case_id}",
        "tags:",
        "  - nanopublication",
        "  - literature-note",
        f"tier1_verified: {tts.get('tier1_verified_direct', 0)}",
        f"tier2_scoped: {tts.get('tier2_scoped_or_inferred', 0)}",
        f"tier3_flagged: {tts.get('tier3_flagged_review', 0)}",
        "---",
        "",
        f"# Literature Note & Nanopublications — {case_id}",
        "",
    ]

    if ag.get("mermaid_flowchart"):
        lines.append("## Argumentation Overview")
        lines.append("")
        lines.append("```mermaid")
        lines.append(ag["mermaid_flowchart"])
        lines.append("```")
        lines.append("")

    # Group cards by trust tier using Obsidian callouts
    tier_spec = [
        ("tier1_verified_direct", "success", "Tier 1 — Verified Direct Evidence"),
        ("tier2_scoped_or_inferred", "info", "Tier 2 — Scoped, Prior, or Inferred Claims"),
        ("tier3_flagged_review", "warning", "Tier 3 — Flagged Assertions Requiring Review"),
    ]
    for tkey, callout, heading in tier_spec:
        items = [np for np in (result.get("nanopubs") or []) if (np.get("trust_tier") or "tier2_scoped_or_inferred") == tkey]
        if not items:
            continue
        lines.append(f"## {heading} ({len(items)})")
        lines.append("")
        for np in items:
            nid = str(np.get("nanopub_id") or "")
            loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
            pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
            ep = np.get("epistemic_profile") if isinstance(np.get("epistemic_profile"), dict) else {}
            hits = [str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
            lines.append(f"> [!{callout}] {nid} · `{np.get('discourse_role', 'empirical_finding')}` · `{ep.get('modality_strength', 'strong')}`")
            lines.append(f"> **Concept Link**: {_wikilink(np.get('subject'))} — `{np.get('relation_type')}` → {_md_escape(np.get('object'), 100)}")
            lines.append(f"> **Evidence-Backed Claim**: {_md_escape(np.get('evidence_backed_claim'), 260)}")
            lines.append(f"> **Scope**: {_md_escape(np.get('claim_scope'), 180)}")
            lines.append(f"> **Evidence** (`{loc.get('source_document_id')}` §`{loc.get('paragraph_id')}`): \"{_md_escape(np.get('minimal_evidence'), 260)}\"")
            if pdet.get("method_anchors"):
                anchors = ", ".join(f"`{a['paragraph_id']}`" for a in pdet["method_anchors"])
                lines.append(f"> **Methods Anchors**: {anchors}")
            if hits:
                lines.append(f"> **Quality Flags**: {', '.join(f'`{h}`' for h in hits)}")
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


def export_csv(result: Dict[str, Any], csv_path: Path) -> int:
    ensure_dir(csv_path.parent)
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])
    cols = [
        "nanopub_id",
        "trusty_uri",
        "content_hash",
        "trust_tier",
        "sufficiency_score",
        "discourse_role",
        "assertion_paradigm",
        "modality_strength",
        "statement_type",
        "subject",
        "relation_type",
        "relation_direction",
        "object",
        "author_claim",
        "evidence_backed_claim",
        "claim_scope",
        "claim_overbroad",
        "minimal_evidence",
        "evidence_type",
        "confidence",
        "source_document_id",
        "paragraph_id",
        "char_span",
        "method_anchors",
        "page",
        "figure_or_table",
        "identifier",
        "quality_hits",
        "dedup_role",
    ]
    nanopubs = result.get("nanopubs") or []
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for np in nanopubs:
            nid = str(np.get("nanopub_id") or "")
            loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
            src = np.get("source") if isinstance(np.get("source"), dict) else {}
            ep = np.get("epistemic_profile") if isinstance(np.get("epistemic_profile"), dict) else {}
            pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
            span = f"{pdet['char_span'][0]}:{pdet['char_span'][1]}" if isinstance(pdet.get("char_span"), list) and len(pdet["char_span"]) == 2 else ""
            anchors = ";".join(str(a.get("paragraph_id")) for a in (pdet.get("method_anchors") or []) if isinstance(a, dict) and a.get("paragraph_id"))
            hits = [str(fl.get("code")) for fl in (np.get("quality_flags") or []) if isinstance(fl, dict) and fl.get("hit")]
            sp = np.get("sufficiency_proof") if isinstance(np.get("sufficiency_proof"), dict) else {}
            t_uri = np.get("trusty_uri") or compute_trusty_uri(np)[0]
            writer.writerow(
                {
                    "nanopub_id": nid,
                    "trusty_uri": t_uri,
                    "content_hash": np.get("content_hash") or compute_nanopub_hash(np),
                    "trust_tier": np.get("trust_tier") or "",
                    "sufficiency_score": sp.get("sufficiency_score", ""),
                    "discourse_role": np.get("discourse_role") or "",
                    "assertion_paradigm": np.get("assertion_paradigm") or "",
                    "modality_strength": ep.get("modality_strength") or "",
                    "statement_type": np.get("statement_type") or "",
                    "subject": np.get("subject") or "",
                    "relation_type": np.get("relation_type") or "",
                    "relation_direction": np.get("relation_direction") or "",
                    "object": np.get("object") or "",
                    "author_claim": np.get("author_claim") or "",
                    "evidence_backed_claim": np.get("evidence_backed_claim") or "",
                    "claim_scope": np.get("claim_scope") or "",
                    "claim_overbroad": claim_overbroad_value(np.get("claim_overbroad")),
                    "minimal_evidence": np.get("minimal_evidence") or "",
                    "evidence_type": np.get("evidence_type") or "",
                    "confidence": np.get("confidence") or "",
                    "source_document_id": loc.get("source_document_id") or "",
                    "paragraph_id": loc.get("paragraph_id") or "",
                    "char_span": span,
                    "method_anchors": anchors,
                    "page": loc.get("page") or "",
                    "figure_or_table": loc.get("figure_or_table") or "",
                    "identifier": src.get("identifier") or "",
                    "quality_hits": ";".join(hits),
                    "dedup_role": dedup_map[nid]["role"] if nid in dedup_map else "singleton",
                }
            )
    return len(nanopubs)


def write_markdown_report(result: Dict[str, Any], output_dir: Path) -> Path:
    ensure_dir(output_dir)
    report_path = output_dir / "nanopub_report.md"
    with report_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(build_markdown_report(result))
    return report_path


def export_all(result: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
    ensure_dir(output_dir)
    jsonld_path = output_dir / "nanopubs.jsonld"
    trig_path = output_dir / "nanopubs.trig"
    report_path = output_dir / "nanopub_report.md"
    obsidian_path = output_dir / "nanopub_obsidian.md"
    csv_path = output_dir / "nanopubs.csv"

    write_json_smart(jsonld_path, build_jsonld(result), compact_threshold_bytes=120_000)
    with trig_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(build_trig(result))
    with report_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(build_markdown_report(result))
    with obsidian_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(build_obsidian_zotero_note(result))
    n_rows = export_csv(result, csv_path)
    return {
        "jsonld": str(jsonld_path),
        "trig": str(trig_path),
        "report_md": str(report_path),
        "obsidian_md": str(obsidian_path),
        "csv": str(csv_path),
        "n_exported": n_rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Export verified nanopubs to JSON-LD, TriG, Markdown, Obsidian+Zotero, and CSV")
    ap.add_argument("--result", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    args = ap.parse_args()
    res_path = args.result or (args.output_dir / "result.json")
    result = read_json(res_path)
    print(json.dumps(export_all(result, args.output_dir), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
