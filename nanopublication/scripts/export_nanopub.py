#!/usr/bin/env python3
"""Deterministic W3C Nanopublication exporter: JSON-LD (4-graph), RDF TriG, Markdown report, and CSV."""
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
    write_json,
)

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


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", (s or "unknown").strip()) or "unknown"


def _trig_escape(val: Any) -> str:
    s = str("" if val is None else val)
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", "\\n")
    return f'"{s}"'


def _md_escape(val: Any, max_len: int = 140) -> str:
    s = str("" if val is None else val).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s or "—"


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
    """Serialize nanopubs as W3C JSON-LD 1.1 with 4 named graphs (head, assertion, provenance, pubinfo)."""
    ts = datetime.now(timezone.utc).isoformat()
    case_id = str(result.get("case_id") or "UNKNOWN_CASE_ID")
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])
    graph_entries: List[Dict[str, Any]] = []

    for np in result.get("nanopubs") or []:
        nid = str(np.get("nanopub_id") or "")
        chash = np.get("content_hash") or compute_nanopub_hash(np)
        base_uri = f"urn:nanopub:{_slug(case_id)}:{_slug(nid)}:{chash}"
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        src = np.get("source") if isinstance(np.get("source"), dict) else {}
        hits = [f for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        dedup_info = dedup_map.get(nid)

        entry = {
            "@id": base_uri,
            "@type": "np:Nanopublication",
            "local:nanopubId": nid,
            "local:contentHash": chash,
            "np:hasHead": {
                "@id": f"{base_uri}#Head",
                "np:hasAssertion": {"@id": f"{base_uri}#assertion"},
                "np:hasProvenance": {"@id": f"{base_uri}#provenance"},
                "np:hasPublicationInfo": {"@id": f"{base_uri}#pubinfo"},
            },
            "np:hasAssertion": {
                "@id": f"{base_uri}#assertion",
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
                "local:statementType": np.get("statement_type"),
            },
            "np:hasProvenance": {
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
                },
                "local:minimalEvidence": np.get("minimal_evidence"),
                "local:evidenceType": np.get("evidence_type"),
                "local:confidence": np.get("confidence"),
                "local:confidenceRationale": np.get("confidence_rationale"),
            },
            "np:hasPublicationInfo": {
                "@id": f"{base_uri}#pubinfo",
                "prov:generatedAtTime": ts,
                "pav:createdWith": result.get("skill_name") or "conditional-verifiable-assertions-quality-checks",
                "local:caseId": case_id,
                "local:qualityHitCount": len(hits),
                "local:qualityHitCodes": [h.get("code") for h in hits],
                "local:dedupGroup": dedup_info,
            },
        }
        graph_entries.append(entry)

    return {
        "@context": JSONLD_CONTEXT,
        "@id": f"urn:nanopub:bundle:{_slug(case_id)}",
        "local:caseId": case_id,
        "local:runStatus": (result.get("run_status") or {}).get("status"),
        "@graph": graph_entries,
    }


def build_trig(result: Dict[str, Any]) -> str:
    """Serialize nanopubs as W3C RDF 1.1 TriG with explicit Head / assertion / provenance / pubinfo graphs."""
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
        base_uri = f"urn:nanopub:{_slug(case_id)}:{_slug(nid)}:{chash}"
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        src = np.get("source") if isinstance(np.get("source"), dict) else {}
        hits = [str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        rel_slug = _slug(str(np.get("relation_type") or "unknown"))
        dedup_info = dedup_map.get(nid)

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
                f"    dcterms:identifier {_trig_escape(src.get('identifier'))} ;",
                f"    local:sourceDocumentId {_trig_escape(loc.get('source_document_id'))} ;",
                f"    local:paragraphId {_trig_escape(loc.get('paragraph_id'))} .",
                "}",
                "",
                f"<{base_uri}#pubinfo> {{",
                f"  <{base_uri}> prov:generatedAtTime {_trig_escape(ts)}^^xsd:dateTime ;",
                f"    pav:createdWith {_trig_escape(result.get('skill_name') or 'conditional-verifiable-assertions-quality-checks')} ;",
                f"    local:contentHash {_trig_escape(chash)} ;",
                f"    local:qualityHitCount {len(hits)} ;",
                f"    local:qualityHitCodes {_trig_escape(','.join(hits))} ;",
                f"    local:dedupRole {_trig_escape(dedup_info['role'] if dedup_info else 'singleton')} .",
                "}",
                "",
            ]
        )

    return "\n".join(lines)


def build_markdown_report(result: Dict[str, Any]) -> str:
    case_id = result.get("case_id") or "UNKNOWN_CASE_ID"
    rs = result.get("run_status") or {}
    qs = result.get("quality_summary") or {}
    pv = result.get("provenance_verification") or {}
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])

    lines = [
        f"# Nanopublication Extraction & Audit Report — `{case_id}`",
        "",
        f"- **Run Status**: `{rs.get('status', 'partial')}` — {rs.get('reason') or 'n/a'}",
        f"- **Assertions Extracted**: `{qs.get('n_nanopubs', len(result.get('nanopubs') or []))}` (with quality flags: `{qs.get('n_with_quality_hits', 0)}`)",
    ]
    if isinstance(pv.get("summary"), dict):
        s = pv["summary"]
        lines.append(
            f"- **Provenance Grounding**: ID verified `{s.get('id_verified', 0)}/{s.get('locator_present', 0)}` "
            f"(`{round(100 * float(s.get('id_grounding_rate', 0)), 1)}%`), "
            f"evidence grounded `{s.get('evidence_grounded', 0)}/{s.get('evidence_checked', 0)}`, "
            f"reported numerics verified `{s.get('numeric_verified', 0)}/{s.get('numeric_checked', 0)}`"
        )
    lines.append("")

    # Quality summary table
    fc = qs.get("flag_counts") or {}
    if fc:
        lines.append("## 1. Quality Flag Summary")
        lines.append("")
        lines.append("| Quality Check | Hits |")
        lines.append("| :--- | :---: |")
        for code, cnt in fc.items():
            lines.append(f"| `{code}` | {cnt} |")
        lines.append("")

    # Dedup groups
    dgs = result.get("dedup_groups") or []
    if dgs:
        lines.append("## 2. Near-Duplicate Groups (All Members Retained)")
        lines.append("")
        lines.append("| Group | Primary | Members | Basis |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for g in dgs:
            m_str = ", ".join(f"`{m['nanopub_id']}` ({m['role']})" for m in (g.get("members") or []))
            lines.append(f"| `{g.get('group_id')}` | `{g.get('primary_nanopub_id')}` | {m_str} | {_md_escape(g.get('reason'), 90)} |")
        lines.append("")

    # Compact atomic assertions overview table
    lines.append("## 3. Atomic Nanopublications")
    lines.append("")
    lines.append("| ID | Type | Triple (`subject` → `relation` → `object`) | Confidence | Locator | Quality Hits |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for np in result.get("nanopubs") or []:
        nid = str(np.get("nanopub_id") or "")
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        loc_str = f"`{loc.get('source_document_id', '?')}` §`{loc.get('paragraph_id', '?')}`"
        triple = f"{_md_escape(np.get('subject'), 35)} → `{np.get('relation_type')}` → {_md_escape(np.get('object'), 45)}"
        hits = [str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        hit_str = ", ".join(f"`{h}`" for h in hits) if hits else "clean"
        d_tag = f" *(dup of `{dedup_map[nid]['primary']}`)*" if nid in dedup_map and dedup_map[nid]["role"] != "primary" else ""
        lines.append(f"| `{nid}`{d_tag} | `{np.get('statement_type')}` | {triple} | `{np.get('confidence')}` | {loc_str} | {hit_str} |")
    lines.append("")

    # Detailed cards for flagged or overbroad items
    flagged = [
        np
        for np in (result.get("nanopubs") or [])
        if any(isinstance(f, dict) and f.get("hit") for f in (np.get("quality_flags") or []))
    ]
    if flagged:
        lines.append("## 4. Flagged Assertions (Review Queue)")
        lines.append("")
        for np in flagged:
            loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
            lines.append(f"### `{np.get('nanopub_id')}` (`{loc.get('source_document_id')}` §`{loc.get('paragraph_id')}`)")
            lines.append(f"- **Author claim**: {_md_escape(np.get('author_claim'), 220)}")
            lines.append(f"- **Evidence-backed claim**: {_md_escape(np.get('evidence_backed_claim'), 220)}")
            lines.append(f"- **Scope**: {_md_escape(np.get('claim_scope'), 180)}")
            lines.append(f"- **Minimal evidence**: \"{_md_escape(np.get('minimal_evidence'), 240)}\"")
            for f in np.get("quality_flags") or []:
                if isinstance(f, dict) and f.get("hit"):
                    lines.append(f"- **Flag `{f.get('code')}`**: {_md_escape(f.get('reason'), 200)}")
            lines.append("")

    # Sources & anomalies
    if rs.get("anomalies") or rs.get("human_handoff"):
        lines.append("## 5. Anomalies & Human Handoff")
        lines.append("")
        for a in rs.get("anomalies") or []:
            lines.append(f"- `{_md_escape(a, 200)}`")
        if rs.get("human_handoff"):
            lines.append(f"- **Human handoff**: {rs['human_handoff']}")
        lines.append("")

    return "\n".join(lines)


def export_csv(result: Dict[str, Any], csv_path: Path) -> int:
    ensure_dir(csv_path.parent)
    dedup_map = _dedup_role_map(result.get("dedup_groups") or [])
    cols = [
        "nanopub_id",
        "content_hash",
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
            hits = [str(fl.get("code")) for fl in (np.get("quality_flags") or []) if isinstance(fl, dict) and fl.get("hit")]
            writer.writerow(
                {
                    "nanopub_id": nid,
                    "content_hash": np.get("content_hash") or compute_nanopub_hash(np),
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
                    "page": loc.get("page") or "",
                    "figure_or_table": loc.get("figure_or_table") or "",
                    "identifier": src.get("identifier") or "",
                    "quality_hits": ";".join(hits),
                    "dedup_role": dedup_map[nid]["role"] if nid in dedup_map else "singleton",
                }
            )
    return len(nanopubs)


def export_all(result: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
    ensure_dir(output_dir)
    jsonld_path = output_dir / "nanopubs.jsonld"
    trig_path = output_dir / "nanopubs.trig"
    report_path = output_dir / "nanopub_report.md"
    csv_path = output_dir / "nanopubs.csv"

    write_json(jsonld_path, build_jsonld(result))
    trig_path.write_text(build_trig(result), encoding="utf-8")
    report_path.write_text(build_markdown_report(result), encoding="utf-8")
    n_rows = export_csv(result, csv_path)
    return {
        "jsonld": str(jsonld_path),
        "trig": str(trig_path),
        "report_md": str(report_path),
        "csv": str(csv_path),
        "n_exported": n_rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Export verified nanopubs to JSON-LD, TriG, Markdown, and CSV")
    ap.add_argument("--result", type=Path, default=None, help="Defaults to output-dir/result.json")
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    args = ap.parse_args()
    res_path = args.result or (args.output_dir / "result.json")
    result = read_json(res_path)
    info = export_all(result, args.output_dir)
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
