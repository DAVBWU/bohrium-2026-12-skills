#!/usr/bin/env python3
"""Zero-token deterministic renderer: converts result.json into auditable comparison_report.md + comparison_matrix.csv."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import default_output_dir, ensure_dir, read_json

_STATUS_BADGE = {
    "comparable": "✅ comparable",
    "comparable_in_subset": "🟡 comparable_in_subset",
    "not_comparable": "❌ not_comparable",
    "unreported": "⚠️ unreported",
    "both_unreported": "⚪ both_unreported",
}

_CLASS_LABEL = {
    "true_agreement": "🟢 TRUE AGREEMENT",
    "false_conflict": "🟠 FALSE CONFLICT (Incomparable Conditions)",
    "true_contradiction": "🔴 TRUE CONTRADICTION (Matched Conditions)",
    "citation_distortion": "🟣 CITATION DISTORTION",
    "unreported_or_unknowable": "⚪ UNREPORTED / UNKNOWABLE",
}


def _md_escape(val: Any, max_len: int = 120) -> str:
    if val is None:
        return "—"
    if isinstance(val, (list, dict)):
        s = json.dumps(val, ensure_ascii=False)
    else:
        s = str(val)
    s = s.replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s or "—"


_MAX_REPORT_GATE_ROWS = 80
_MAX_REPORT_ATTRIBUTIONS = 60
_REPORT_GATE_PRIORITY = {
    "not_comparable": 0,
    "unreported": 1,
    "comparable_in_subset": 2,
    "comparable": 3,
}


def _format_bullet_item(item: Any, fallback_label: str) -> str:
    if not isinstance(item, dict):
        return f"- **{fallback_label}**: {_md_escape(item, 220)}"
    tag = item.get("type") or item.get("code") or fallback_label
    ctx_parts: List[str] = []
    if item.get("source_document_id"):
        ctx_parts.append(f"`{item['source_document_id']}`")
    if item.get("document_ids"):
        ctx_parts.append(" vs ".join(f"`{d}`" for d in item["document_ids"]))
    if item.get("question_id"):
        ctx_parts.append(f"`{item['question_id']}`")
    if item.get("field_path"):
        ctx_parts.append(f"`{item['field_path']}`")
    if item.get("dimension"):
        ctx_parts.append(f"dim=`{item['dimension']}`")
    if item.get("paragraph_id"):
        ctx_parts.append(f"`§{item['paragraph_id']}`")
    ctx = f" ({', '.join(ctx_parts)})" if ctx_parts else ""
    detail = item.get("detail") or item.get("reason") or item.get("message") or item.get("action")
    if not detail:
        if item.get("count") is not None:
            detail = f"count={item['count']}"
        elif item.get("errors"):
            detail = f"{len(item['errors'])} validation item(s)"
        else:
            detail = _md_escape(item, 180)
    else:
        detail = _md_escape(detail, 220)
    return f"- **`{tag}`**{ctx}: {detail}"


def render_markdown_report(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    case_id = result.get("case_id") or "UNKNOWN_CASE_ID"
    rs = result.get("run_status") or {}
    status = rs.get("status", "partial")
    reason = rs.get("reason", "")

    lines.append(f"# Multi-Document Comparison & Conditional Consensus Report — `{case_id}`")
    lines.append("")
    lines.append(f"- **Method**: `{result.get('method', 'two-level-alignment-conditional-consensus')}`")
    lines.append(f"- **Run Status**: `{status}` (parse=`{rs.get('parse_status', 'ok')}`, case=`{rs.get('case_status', 'complete')}`) — {reason or 'n/a'}")
    if result.get("example_flag"):
        lines.append(f"- **Example Tag**: `{result['example_flag']}`")

    pv = result.get("provenance_verification")
    if isinstance(pv, dict) and isinstance(pv.get("summary"), dict):
        s = pv["summary"]
        lines.append(
            f"- **Deterministic Provenance Verification**: "
            f"ID verified `{s.get('id_verified_cells', 0)}/{s.get('total_matrix_cells', 0)}` cells "
            f"(`{round(100 * float(s.get('id_grounding_rate', 0)), 1)}%`), "
            f"Quote grounded `{s.get('quote_grounded_cells', 0)}/{s.get('quote_checked_cells', 0)}`, "
            f"Reported numerics grounded `{s.get('numeric_verified_cells', 0)}/{s.get('numeric_checked_cells', 0)}`"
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

    if result.get("synthesis_notes"):
        lines.append("## 1. Synthesis Summary (Derived Strictly From Tables & Gates)")
        lines.append("")
        lines.append(str(result["synthesis_notes"]))
        lines.append("")

    # Section 2: Side-by-side comparison matrix
    matrix = result.get("comparison_matrix") or []
    lines.append("## 2. Level-1 Common-Field Comparison Matrix")
    lines.append("")
    if matrix:
        # Discover which docs have named arms so shared arm_id='default' cells backfill into arm columns cleanly
        doc_named_arms: Dict[str, List[str]] = {}
        for cell in matrix:
            doc = cell.get("source_document_id") or "?"
            arm = cell.get("arm_id") or cell.get("record_group")
            if arm and arm != "default":
                arms = doc_named_arms.setdefault(doc, [])
                if arm not in arms:
                    arms.append(arm)

        entities: List[str] = []
        fields: List[str] = []
        grid: Dict[tuple, Dict[str, Any]] = {}
        shared_by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for cell in matrix:
            doc = cell.get("source_document_id") or "?"
            arm = cell.get("arm_id") or cell.get("record_group")
            fp = cell.get("field_path") or "?"
            if fp not in fields:
                fields.append(fp)
            if doc in doc_named_arms and (not arm or arm == "default"):
                shared_by_doc.setdefault(doc, {})[fp] = cell
                for named_arm in doc_named_arms[doc]:
                    ent_arm = f"{doc}#{named_arm}"
                    if ent_arm not in entities:
                        entities.append(ent_arm)
                continue
            ent = f"{doc}#{arm}" if arm and arm != "default" else doc
            if ent not in entities:
                entities.append(ent)
            grid[(fp, ent)] = cell

        for doc, fp_map in shared_by_doc.items():
            for named_arm in doc_named_arms.get(doc, []):
                ent_arm = f"{doc}#{named_arm}"
                for fp, cell in fp_map.items():
                    grid.setdefault((fp, ent_arm), cell)

        header = "| Field | " + " | ".join(f"`{e}`" for e in entities) + " |"
        sep = "| :--- | " + " | ".join(":---" for _ in entities) + " |"
        lines.append(header)
        lines.append(sep)
        for fp in fields:
            row_cells = [f"`{fp}`"]
            for ent in entities:
                c = grid.get((fp, ent))
                if not c:
                    row_cells.append("—")
                    continue
                val = _md_escape(c.get("value"), 80)
                raw_unit = str(c["unit"]).strip() if c.get("unit") else ""
                unit = f" {raw_unit}" if (raw_unit and raw_unit != str(c.get("value") or "").strip()) else ""
                conf = c.get("confidence", "")
                pid = c.get("paragraph_id", "")
                conf_tag = f" *(inferred)*" if conf == "inferred" else (" *(unreported)*" if conf == "unreported" else "")
                row_cells.append(f"{val}{unit}{conf_tag} `[§{pid}]`")
            lines.append("| " + " | ".join(row_cells) + " |")
        lines.append("")
    else:
        lines.append("_No matrix cells recorded._")
        lines.append("")

    # Section 3: Level-2 Comparability Gates & Conflict Attribution
    gates = result.get("comparability_gates") or []
    lines.append("## 3. Level-2 Comparability Gates & Conflict Attribution")
    lines.append("")
    attributions = result.get("conflict_attributions") or []
    if attributions:
        att_sorted = sorted(
            attributions,
            key=lambda a: (
                _REPORT_GATE_PRIORITY.get(str(a.get("overall_status") or ""), 4),
                -len(a.get("attributable_conflict_dimensions") or []),
            ),
        )
        shown_att = att_sorted[:_MAX_REPORT_ATTRIBUTIONS]
        lines.append("### Pairwise Conflict Attribution Summary")
        lines.append("")
        lines.append("| Document Pair | Full-Scan Status | Incompatible Dimensions | One-Sided Unreported | Pooling Forbidden Reason |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for a in shown_att:
            pair = " vs ".join(f"`{d}`" for d in (a.get("document_ids") or []))
            st = _STATUS_BADGE.get(a.get("overall_status", ""), str(a.get("overall_status", "")))
            diffs = ", ".join(f"`{d['dimension']}`" for d in (a.get("attributable_conflict_dimensions") or [])) or "—"
            gaps = ", ".join(f"`{d['dimension']}`" for d in (a.get("unreported_gap_dimensions") or [])) or "—"
            pfr = _md_escape(a.get("pooling_forbidden_reason") or "Comparable on active dims", 100)
            lines.append(f"| {pair} | {st} | {diffs} | {gaps} | {pfr} |")
        if len(att_sorted) > _MAX_REPORT_ATTRIBUTIONS:
            lines.append("")
            lines.append(
                f"_Showing top {_MAX_REPORT_ATTRIBUTIONS} of {len(att_sorted)} pairwise conflict attributions "
                "(prioritizing incompatible and unreported pairs)._"
            )
        lines.append("")

    active_gates = [g for g in gates if g.get("status") != "both_unreported"]
    if active_gates:
        active_gates_sorted = sorted(
            active_gates,
            key=lambda g: (
                _REPORT_GATE_PRIORITY.get(str(g.get("status") or ""), 4),
                0 if g.get("unit_conversion") else 1,
                str(g.get("dimension") or ""),
            ),
        )
        shown = active_gates_sorted[:_MAX_REPORT_GATE_ROWS]
        lines.append("### Dimension-Level Gate Details (Active Dimensions)")
        lines.append("")
        lines.append("| Pair | Dimension | Status | Compare Keys / Values | Unit Conversion / Notes |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for g in shown:
            pair = " vs ".join(g.get("document_ids") or [])
            st = _STATUS_BADGE.get(g.get("status", ""), str(g.get("status", "")))
            vals = g.get("compare_keys") or g.get("values") or {}
            v_str = " vs ".join(f"{k}: `{_md_escape(v, 40)}`" for k, v in vals.items())
            note = _md_escape(g.get("notes") or "", 110)
            lines.append(f"| `{pair}` | `{g.get('dimension')}` | {st} | {v_str} | {note} |")
        if len(active_gates_sorted) > _MAX_REPORT_GATE_ROWS:
            lines.append("")
            lines.append(
                f"_Showing top {_MAX_REPORT_GATE_ROWS} of {len(active_gates_sorted)} active gate rows "
                "(prioritizing incompatible, unreported, and unit-converted dimensions)._"
            )
        lines.append("")

    # Sub-section 3b: Comparable Subsets (Maximal Cliques), Mermaid Topology & Counterfactual Harmonization Barriers
    subsets = result.get("comparable_subsets") or []
    mermaid = str(result.get("mermaid_comparability_graph") or "").strip()
    if subsets or mermaid:
        lines.append("### Comparable Subsets (Maximal Cliques), Topology & Counterfactual Harmonization Barriers")
        lines.append("")
        if mermaid:
            lines.append("```mermaid")
            lines.append(mermaid)
            lines.append("```")
            lines.append("")
        if subsets:
            lines.append("| Subset | Members | Matched Dimensions | Direction Concordance | Within-Subset Numeric Summary | Excluded & Counterfactual Barrier |")
            lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
            for s in subsets[:12]:
                sid = s.get("subset_id") or "subset"
                mems = ", ".join(f"`{m}`" for m in (s.get("member_entities") or []))
                dims = ", ".join(f"`{d}`" for d in (s.get("matched_dimensions") or [])) or "—"
                conc = str(s.get("direction_concordance") or "unreported")
                if s.get("candidate_true_contradiction"):
                    conc = f"🔴 `{conc}`"
                q = s.get("within_subset_quantitative_summary")
                if isinstance(q, dict):
                    q_str = (
                        f"{q.get('min')}–{q.get('max')} {q.get('canonical_unit')} "
                        f"(median={q.get('median')}, n={q.get('n_numeric_studies')}, {q.get('synthesis_confidence')})"
                    )
                elif s.get("quantitative_pooling_suppressed_reason"):
                    q_str = f"suppressed ({s['quantitative_pooling_suppressed_reason']})"
                else:
                    q_str = "n/a (qualitative / <2 aligned numerics)"
                excl_list = s.get("excluded_entities") or []
                excl_parts = []
                for e in excl_list[:3]:
                    bt = e.get("barrier_type")
                    bt_s = f"[{bt}] " if bt else ""
                    excl_parts.append(f"`{e['entity_id']}` ({bt_s}{', '.join(e.get('blocking_gates') or [])})")
                excl_str = "; ".join(excl_parts) or "—"
                lines.append(f"| `{sid}` | {mems} | {dims} | {conc} | {_md_escape(q_str, 95)} | {_md_escape(excl_str, 120)} |")
            lines.append("")

    # Sub-section 3c: Conflict Root-Cause Taxonomy
    taxonomy = result.get("conflict_taxonomy") or []
    if taxonomy:
        lines.append("### Conflict Root-Cause Taxonomy")
        lines.append("")
        lines.append("| Pair | Root-Cause Class | Uniquely Attributable | Recommended Verification Action |")
        lines.append("| :--- | :--- | :---: | :--- |")
        for t in taxonomy[:20]:
            pair = " vs ".join(f"`{d}`" for d in (t.get("document_ids") or []))
            rc = f"`{t.get('root_cause_class')}`"
            ua = "yes" if t.get("uniquely_attributable") else "no"
            lines.append(f"| {pair} | {rc} | {ua} | {_md_escape(t.get('verification_action'), 120)} |")
        lines.append("")

    # Section 4: Conditional Consensus & Evidence Cards
    consensus = result.get("conditional_consensus") or []
    lines.append("## 4. Conditional Consensus & Cross-Document Evidence Cards")
    lines.append("")
    if consensus:
        for item in consensus:
            qid = item.get("question_id") or "Q"
            cls = item.get("classification") or "unreported_or_unknowable"
            badge = _CLASS_LABEL.get(cls, cls)
            lines.append(f"### `{qid}` — {badge}")
            lines.append("")
            lines.append(f"- **Documents**: {', '.join(f'`{d}`' for d in (item.get('document_ids') or []))}")
            lines.append(f"- **Question-Scoped Gate Status**: `{item.get('gate_status', 'n/a')}` (required: `{', '.join(item.get('required_gate_dimensions') or [])}`)")
            if item.get("author_claim_layer"):
                lines.append(f"- **Author Claim Layer**: {item['author_claim_layer']}")
            if item.get("evidence_backed_layer"):
                lines.append(f"- **Evidence-Backed Layer**: {item['evidence_backed_layer']}")
            if item.get("subset_condition"):
                lines.append(f"- **Subset Condition**: {item['subset_condition']}")
            lines.append(f"- **Explanation**: {item.get('explanation', '')}")
            ev = item.get("evidence") or []
            if ev:
                lines.append("- **Traceable Evidence**:")
                for e in ev:
                    lines.append(
                        f"  - `{e.get('source_document_id')}` `[§{e.get('paragraph_id')}]`: "
                        f"\"{_md_escape(e.get('quote_or_locator'), 180)}\""
                    )
            lines.append("")
    else:
        lines.append("_No conditional consensus entries recorded._")
        lines.append("")

    # Section 5+: Cross-Paper Citation-Fidelity Audit, Claim Overbroad Audit, Direction/Strength & Hygiene Alerts, Sampling Audit, Uncertainties
    cit_audits = result.get("citation_fidelity_audit") or []
    audits = result.get("claim_overbroad_audit") or []
    dir_audits = result.get("direction_strength_audit") or []
    hyg = result.get("corpus_hygiene") or {}
    hyg_alerts = (hyg.get("duplicate_version_pairs") or []) + (hyg.get("off_topic_candidates") or [])
    sampling = result.get("sampling_audit") or []
    next_sec = 5
    if cit_audits:
        lines.append(f"## {next_sec}. Automated Cross-Paper Citation-Fidelity Audit")
        lines.append("")
        lines.append("| Citing Location | Cited Original | Status / Signals | Detail |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for ca in cit_audits[:12]:
            sigs = ", ".join(f"`{x}`" for x in (ca.get("distortion_signals") or [])) or "`verified_link`"
            lines.append(
                f"| `{ca.get('citing_document_id')}` `§{ca.get('citing_paragraph_id')}` | "
                f"`{ca.get('cited_document_id')}` `§{ca.get('cited_paragraph_id')}` | "
                f"{sigs} | {_md_escape(ca.get('detail'), 120)} |"
            )
        lines.append("")
        next_sec += 1
    if audits or dir_audits or hyg_alerts:
        lines.append(f"## {next_sec}. Claim Over-Broadness, Direction Calibration & Corpus Hygiene Audits")
        lines.append("")
        for a in audits:
            lines.append(f"- **`{a.get('audit_id', 'audit')}`** (`{a.get('source_document_id')}` `[§{a.get('paragraph_id')}]`):")
            if a.get("author_claim"):
                lines.append(f"  - *Author claim*: {_md_escape(a['author_claim'], 200)}")
            if a.get("evidence_backed_claim"):
                lines.append(f"  - *Evidence-backed claim*: {_md_escape(a['evidence_backed_claim'], 200)}")
            lines.append(f"  - *Reason*: {_md_escape(a.get('reason'), 200)}")
        for da in dir_audits:
            lines.append(_format_bullet_item(da, "Direction/Strength"))
        for ha in hyg_alerts:
            lines.append(_format_bullet_item(ha, "Corpus Hygiene"))
        lines.append("")
        next_sec += 1

    if sampling:
        lines.append(f"## {next_sec}. Stratified Spot-Check Sampling Audit (`{len(sampling)}` High-Risk & Stratified Cells)")
        lines.append("")
        lines.append("| Stratum | Document | Paragraph | Ref | Recorded Value | Char Span | Source Snippet |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for sp in sampling[:15]:
            span_s = f"`{sp['char_span']}`" if sp.get("char_span") else "—"
            lines.append(
                f"| `{sp.get('stratum')}` | `{sp.get('source_document_id')}` | `§{sp.get('paragraph_id')}` | "
                f"`{sp.get('ref')}` | {_md_escape(sp.get('recorded_value'), 35)} | {span_s} | {_md_escape(sp.get('source_snippet'), 90)} |"
            )
        lines.append("")
        next_sec += 1

    unc = result.get("uncertainty") or []
    anoms = rs.get("anomalies") or []
    lines.append(f"## {next_sec}. Uncertainties, Anomalies & Human Handoff")
    lines.append("")
    if unc:
        for u in unc:
            lines.append(_format_bullet_item(u, "Uncertainty"))
    else:
        lines.append("- No unresolved uncertainties logged.")
    if anoms:
        for an in anoms:
            lines.append(_format_bullet_item(an, "Anomaly"))
    if rs.get("human_handoff"):
        lines.append(f"- **Human Handoff**: {rs['human_handoff']}")
    inc_diff = result.get("incremental_diff")
    if isinstance(inc_diff, dict) and inc_diff:
        lines.append(
            f"- **Incremental Update Diff**: added docs `{inc_diff.get('added_documents') or []}`, "
            f"+{inc_diff.get('n_added_cells', 0)} cells, {inc_diff.get('n_changed_or_new_pairs', 0)} new/changed pairs"
        )
    lines.append("")

    return "\n".join(lines)


def export_matrix_csv(result: Dict[str, Any], csv_path: Path) -> int:
    ensure_dir(csv_path.parent)
    matrix = result.get("comparison_matrix") or []
    cols = [
        "source_document_id",
        "arm_id",
        "field_path",
        "value",
        "unit",
        "confidence",
        "paragraph_id",
        "quote_or_locator",
        "definition_or_operationalization",
        "comparable_key",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for cell in matrix:
            row = {}
            for c in cols:
                v = cell.get(c)
                if c == "arm_id" and not v:
                    v = cell.get("record_group") or "default"
                if isinstance(v, (list, dict)):
                    v = json.dumps(v, ensure_ascii=False)
                row[c] = "" if v is None else str(v)
            writer.writerow(row)
    return len(matrix)


def render_outputs(result: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
    ensure_dir(output_dir)
    md_path = output_dir / "comparison_report.md"
    csv_path = output_dir / "comparison_matrix.csv"
    md_text = render_markdown_report(result)
    with md_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(md_text)
    n_rows = export_matrix_csv(result, csv_path)
    return {"report_md": str(md_path), "matrix_csv": str(csv_path), "n_csv_rows": n_rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="Render comparison_report.md and comparison_matrix.csv from result.json")
    ap.add_argument("--result", type=Path, default=None, help="Defaults to output-dir/result.json")
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    args = ap.parse_args()
    res_path = args.result or (args.output_dir / "result.json")
    result = read_json(res_path)
    info = render_outputs(result, args.output_dir)
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
