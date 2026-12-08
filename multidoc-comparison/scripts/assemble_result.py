#!/usr/bin/env python3
"""Validate cells, assemble idempotent /app/output/result.json (schema-safe output_contract), and render reports."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    default_output_dir,
    default_work_dir,
    ensure_dir,
    load_extractions,
    read_json,
    skill_root,
    write_json,
)
from render_report import render_outputs

REQUIRED_CELL = ["field_path", "source_document_id", "paragraph_id", "confidence"]
CONFIDENCE = {"reported", "inferred", "unreported"}
RUN_STATUS = {"success", "partial", "unknowable", "refused"}
_TYPE_PLACEHOLDERS = {"string", "array", "object", "number", "integer", "boolean", "null"}

# System-managed anomaly/uncertainty types that are refreshed idempotently on every assemble run
_MANAGED_ANOMALY_TYPES = {"missing_case_id", "anti_pooling_violations", "provenance_verification_errors"}
_MANAGED_UNCERTAINTY_TYPES = {
    "matrix_validation_errors",
    "consensus_validation",
    "provenance_verification",
    "unreported_gate_gap",
    "unreported_matrix_field",
    "overbroad_claim_boundary",
    "unresolved_true_contradiction",
}


def load_template() -> Dict[str, Any]:
    p = skill_root() / "templates" / "result_template.json"
    if p.exists():
        return read_json(p)
    return {
        "case_id": "",
        "skill_name": "two-level-alignment-conditional-consensus",
        "method": "two-level-alignment-conditional-consensus",
        "run_status": {"status": "partial", "reason": "", "anomalies": [], "human_handoff": ""},
        "comparison_matrix": [],
        "comparability_gates": [],
        "conflict_attributions": [],
        "conditional_consensus": [],
        "provenance_verification": {},
        "synthesis_notes": "",
        "sources": [],
        "uncertainty": [],
        "change_log": [],
        "output_contract_passthrough": {},
        "claim_overbroad_audit": [],
    }


def validate_matrix(matrix: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    errs = []
    for i, cell in enumerate(matrix):
        for k in REQUIRED_CELL:
            if not cell.get(k):
                errs.append({"index": i, "type": "missing_field", "field": k, "cell": cell})
        conf = cell.get("confidence")
        if conf not in CONFIDENCE:
            errs.append({"index": i, "type": "bad_confidence", "value": conf, "cell": cell})
        if cell.get("was_inferred") and conf == "reported":
            errs.append({"index": i, "type": "inferred_as_reported", "cell": cell})
    return errs


def _empty_for_type_name(type_name: Any) -> Any:
    if not isinstance(type_name, str):
        return None
    t = type_name.strip().lower()
    if t == "array":
        return []
    if t == "object":
        return {}
    return None


def _parse_output_contract(contract: Any) -> List[Tuple[str, Any]]:
    """Return list of (key, default_value) safely across JSON Schema, flat type map, or key list."""
    if contract is None:
        return []
    items: List[Tuple[str, Any]] = []
    if isinstance(contract, list):
        for k in contract:
            if isinstance(k, str):
                items.append((k, None))
        return items

    if isinstance(contract, dict):
        # Case 1: Standard JSON Schema with `properties`
        props = contract.get("properties")
        if isinstance(props, dict):
            for k, spec in props.items():
                default_v: Any = None
                if isinstance(spec, dict):
                    if "default" in spec:
                        default_v = spec["default"]
                    elif isinstance(spec.get("type"), str):
                        default_v = _empty_for_type_name(spec["type"])
                elif isinstance(spec, str) and spec.strip().lower() in _TYPE_PLACEHOLDERS:
                    default_v = _empty_for_type_name(spec)
                items.append((str(k), default_v))
            # Also include any keys listed in `required` not yet in `properties`
            for rk in contract.get("required") or []:
                if isinstance(rk, str) and rk not in props:
                    items.append((rk, None))
            return items

        # Case 2: Schema with only `required` list
        if isinstance(contract.get("required"), list) and not any(
            k not in {"required", "type", "additionalProperties", "$schema", "title", "description"}
            for k in contract.keys()
        ):
            for rk in contract["required"]:
                if isinstance(rk, str):
                    items.append((rk, None))
            return items

        # Case 3: Flat mapping {field_name: "string"|"array"|{default:...}|value}
        for k, spec in contract.items():
            if k in {"properties", "required", "type", "additionalProperties", "$schema", "title", "description"}:
                continue
            default_v = None
            if isinstance(spec, dict):
                if "default" in spec:
                    default_v = spec["default"]
                elif isinstance(spec.get("type"), str):
                    default_v = _empty_for_type_name(spec["type"])
            elif isinstance(spec, str) and spec.strip().lower() in _TYPE_PLACEHOLDERS:
                default_v = _empty_for_type_name(spec)
            else:
                default_v = spec
            items.append((str(k), default_v))
    return items


def _is_empty_val(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _build_evidence_items(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for c in result.get("comparison_matrix") or []:
        if isinstance(c, dict) and c.get("source_document_id"):
            items.append(
                {
                    "scope": "matrix",
                    "field_path": c.get("field_path"),
                    "value": c.get("value"),
                    "unit": c.get("unit"),
                    "confidence": c.get("confidence"),
                    "source_document_id": c.get("source_document_id"),
                    "paragraph_id": c.get("paragraph_id"),
                    "quote_or_locator": c.get("quote_or_locator"),
                }
            )
    for cs in result.get("conditional_consensus") or []:
        if not isinstance(cs, dict):
            continue
        for ev in cs.get("evidence") or []:
            if isinstance(ev, dict) and ev.get("source_document_id"):
                items.append(
                    {
                        "scope": "consensus",
                        "question_id": cs.get("question_id"),
                        "classification": cs.get("classification"),
                        "source_document_id": ev.get("source_document_id"),
                        "paragraph_id": ev.get("paragraph_id"),
                        "quote_or_locator": ev.get("quote_or_locator"),
                    }
                )
    return items


def _build_grounded_summary(result: Dict[str, Any]) -> str:
    if str(result.get("synthesis_notes") or "").strip():
        return str(result["synthesis_notes"]).strip()
    mat = result.get("comparison_matrix") or []
    gates = result.get("comparability_gates") or []
    cons = result.get("conditional_consensus") or []
    srcs = result.get("sources") or []
    if not mat and not cons:
        return ""
    parts = [
        f"Compared {len(srcs)} document(s) across {len(mat)} aligned matrix cells, "
        f"{len(gates)} comparability gate evaluations, and {len(cons)} question-scoped conditional consensus judgments."
    ]
    for c in cons[:4]:
        if isinstance(c, dict) and c.get("question_id"):
            parts.append(f"[{c.get('question_id')}: {c.get('classification')} | gate={c.get('gate_status')}] {str(c.get('explanation') or '')[:180]}")
    return " ".join(parts)


def _mirror_semantic_contract_value(key: str, default_v: Any, result: Dict[str, Any]) -> Any:
    kl = str(key or "").strip().lower()
    if kl in {"matrix", "comparison_table", "extracted_fields", "cells", "table"}:
        return result.get("comparison_matrix") or []
    if kl in {"gates", "comparability", "comparability_checks"}:
        return result.get("comparability_gates") or []
    if kl in {"conflicts", "conflict_explanations", "disagreements"}:
        return result.get("conflict_attributions") or []
    if kl in {"consensus", "answers", "question_answers", "conclusions", "findings"}:
        return result.get("conditional_consensus") or []
    if kl in {"summary", "answer", "synthesis", "executive_summary"}:
        s = _build_grounded_summary(result)
        return s if s else default_v
    if kl in {"evidence", "provenance", "citations"}:
        ev = _build_evidence_items(result)
        return ev if ev else default_v
    if kl in {"status", "execution_status"}:
        return (result.get("run_status") or {}).get("status") or default_v
    if kl in {"uncertainties", "limitations", "missing_information", "gaps"}:
        return result.get("uncertainty") or []
    if kl in {"anomalies", "warnings"}:
        return (result.get("run_status") or {}).get("anomalies") or []
    if kl in {"verification", "quality_checks", "checks", "validation"}:
        return result.get("verification") or default_v
    if kl in {"documents", "papers", "references"}:
        return result.get("sources") or []
    if kl in {"changes", "audit_log", "changelog"}:
        return result.get("change_log") or []
    if kl in {"exports", "artifacts", "output_files"}:
        return result.get("export_paths") or default_v
    return default_v


def apply_output_contract(
    result: Dict[str, Any],
    workorder: Optional[Dict[str, Any]],
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply explicit extra_fields, mirror semantic aliases, and ensure every workorder output_contract key exists at top level.

    Does NOT duplicate multi-kilobyte arrays inside `output_contract_passthrough`; instead stores a
    compact coverage audit manifest so `result.json` stays lean and verifiable.
    """
    if isinstance(extra_fields, dict):
        for k, v in extra_fields.items():
            if k not in {"output_contract_passthrough"}:
                result[k] = v

    if not workorder:
        return result

    case_id = workorder.get("case_id") or workorder.get("id") or result.get("case_id")
    if case_id and case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = case_id
    if workorder.get("example_flag") and not result.get("example_flag"):
        result["example_flag"] = workorder.get("example_flag")

    contract = workorder.get("output_contract")
    parsed = _parse_output_contract(contract)
    if not parsed:
        return result

    required_keys: List[str] = []
    populated_keys: List[str] = []
    mirrored_keys: List[str] = []
    empty_or_null_keys: List[str] = []

    for k, default_v in parsed:
        required_keys.append(k)
        if k not in result or _is_empty_val(result.get(k)):
            mirrored = _mirror_semantic_contract_value(k, default_v, result)
            if not _is_empty_val(mirrored):
                result[k] = mirrored
                mirrored_keys.append(k)
            elif k not in result:
                result[k] = default_v
        v = result.get(k)
        if _is_empty_val(v):
            empty_or_null_keys.append(k)
        else:
            populated_keys.append(k)

    result["output_contract_passthrough"] = {
        "mode": "top_level_contract_coverage_audit",
        "required_keys": required_keys,
        "populated_keys": populated_keys,
        "mirrored_alias_keys": mirrored_keys,
        "empty_or_null_keys": empty_or_null_keys,
        "all_keys_present": all(k in result for k in required_keys),
        "all_keys_populated": len(empty_or_null_keys) == 0,
    }
    return result


def build_verification_ledger(
    result: Dict[str, Any],
    matrix_errors: List[Dict[str, Any]],
    consensus_hard_errors: int,
    anti_pooling_count: int,
) -> Dict[str, Any]:
    ocp = result.get("output_contract_passthrough") or {}
    empty_ck = ocp.get("empty_or_null_keys") or []
    matrix = result.get("comparison_matrix") or []
    gates = result.get("comparability_gates") or []
    cons = result.get("conditional_consensus") or []
    sources = result.get("sources") or []
    pv_sum = ((result.get("provenance_verification") or {}).get("summary") or {}) if isinstance(result.get("provenance_verification"), dict) else {}

    c1_pass = (len(empty_ck) == 0) if ocp.get("required_keys") else bool(result.get("case_id") and result.get("case_id") != "UNKNOWN_CASE_ID")
    c2_pass = len(sources) >= 2 and len(matrix) > 0 and len(matrix_errors) == 0

    id_ver = int(pv_sum.get("id_verified_cells") or 0)
    tot_cells = int(pv_sum.get("total_matrix_cells") or len(matrix))
    q_chk = int(pv_sum.get("quote_checked_cells") or 0)
    q_grd = int(pv_sum.get("quote_grounded_cells") or 0)
    q_rate = round(q_grd / q_chk, 3) if q_chk else (1.0 if matrix else 0.0)
    c3_pass = bool(matrix) and (q_chk == 0 or q_rate >= 0.85)

    n_chk = int(pv_sum.get("numeric_checked_cells") or 0)
    n_ver = int(pv_sum.get("numeric_verified_cells") or 0)
    c4_pass = (n_chk == 0) or (n_ver == n_chk)

    c5_pass = len(gates) > 0 and anti_pooling_count == 0
    c6_pass = len(cons) > 0 and consensus_hard_errors == 0
    c7_pass = bool(matrix) and (bool(result.get("uncertainty")) or bool(result.get("claim_overbroad_audit")) or bool(result.get("export_paths")))

    checks = [
        {
            "id": "contract_coverage",
            "status": "pass" if c1_pass else "fail",
            "detail": (
                f"Populated {len(ocp.get('populated_keys') or [])}/{len(ocp.get('required_keys') or [])} output_contract keys"
                + (f"; missing={empty_ck}" if empty_ck else "")
            ) if ocp.get("required_keys") else f"case_id={result.get('case_id')}",
        },
        {
            "id": "multi_document_matrix_schema",
            "status": "pass" if c2_pass else "fail",
            "detail": f"documents={len(sources)}, matrix_cells={len(matrix)}, matrix_errors={len(matrix_errors)}",
        },
        {
            "id": "provenance_and_quote_grounding",
            "status": "pass" if c3_pass else "warn",
            "detail": f"id_verified={id_ver}/{tot_cells}, quote_grounded={q_grd}/{q_chk} (rate={q_rate})",
        },
        {
            "id": "numeric_grounding",
            "status": "pass" if c4_pass else "warn",
            "detail": f"Reported numerics verified against cited paragraphs: {n_ver}/{n_chk}",
        },
        {
            "id": "comparability_gates_and_no_illegal_pooling",
            "status": "pass" if c5_pass else "warn",
            "detail": f"gate_rows={len(gates)}, conflict_attributions={len(result.get('conflict_attributions') or [])}, anti_pooling_violations={anti_pooling_count}",
        },
        {
            "id": "question_scoped_consensus_legality",
            "status": "pass" if c6_pass else "fail",
            "detail": f"consensus_entries={len(cons)}, consensus_hard_errors={consensus_hard_errors}",
        },
        {
            "id": "claim_audit_and_report_exports",
            "status": "pass" if c7_pass else "warn",
            "detail": f"claim_overbroad_audit={len(result.get('claim_overbroad_audit') or [])}, uncertainty={len(result.get('uncertainty') or [])}",
        },
    ]
    passed = sum(1 for c in checks if c["status"] == "pass")
    failed = sum(1 for c in checks if c["status"] == "fail")
    return {
        "overall_pass": failed == 0 and bool(matrix),
        "passed_count": passed,
        "failed_count": failed,
        "total_checks": len(checks),
        "checks": checks,
    }


def _norm_yes(val: Any) -> bool:
    if val is True:
        return True
    return isinstance(val, str) and val.strip().lower() in {"yes", "y", "true", "overbroad"}


def _cell_by_doc_para(
    matrix: List[Dict[str, Any]], doc_id: str, paragraph_id: Optional[str], field_suffix: str
) -> Optional[Dict[str, Any]]:
    for cell in matrix:
        if cell.get("source_document_id") != doc_id:
            continue
        fp = str(cell.get("field_path") or "")
        if fp == field_suffix or fp.endswith("." + field_suffix) or fp.split(".")[-1] == field_suffix:
            if paragraph_id is None or cell.get("paragraph_id") == paragraph_id:
                return cell
    for cell in matrix:
        if cell.get("source_document_id") != doc_id:
            continue
        fp = str(cell.get("field_path") or "")
        if fp == field_suffix or fp.endswith("." + field_suffix) or fp.split(".")[-1] == field_suffix:
            return cell
    return None


def collect_claim_overbroad_audit(matrix: List[Dict[str, Any]], existing: Any) -> List[Dict[str, Any]]:
    """Merge matrix claim_overbroad=yes marks into claim_overbroad_audit (dedupe by doc+para, domain-agnostic)."""
    out: List[Dict[str, Any]] = []
    seen = set()

    def _add(entry: Dict[str, Any]) -> None:
        if not isinstance(entry, dict):
            return
        doc = entry.get("source_document_id")
        para = entry.get("paragraph_id")
        alt = (doc, para)
        if alt in seen:
            return
        seen.add(alt)
        out.append(entry)

    if isinstance(existing, list):
        for e in existing:
            _add(e)

    for cell in matrix or []:
        fp = str(cell.get("field_path") or "")
        last = fp.split(".")[-1]
        flag = cell.get("claim_overbroad")
        if flag is None and last == "claim_overbroad":
            flag = cell.get("value")
        if not _norm_yes(flag):
            continue
        doc = cell.get("source_document_id")
        para = cell.get("paragraph_id")
        if not doc or (doc, para) in seen:
            continue
        author = _cell_by_doc_para(matrix, doc, para, "author_claim")
        evidence = _cell_by_doc_para(matrix, doc, None, "evidence_backed_claim")
        scope = _cell_by_doc_para(matrix, doc, para, "claim_scope")
        reason_cell = cell.get("reason") or cell.get("notes")
        if reason_cell is None and isinstance(cell.get("value"), dict):
            reason_cell = cell["value"].get("reason")
        safe_para = str(para or "unknown").replace(":", "_").replace("/", "_")
        audit_id = f"audit_overbroad_{doc}_{safe_para}"
        entry = {
            "audit_id": audit_id,
            "source_document_id": doc,
            "paragraph_id": para,
            "author_claim": None if not author else author.get("value"),
            "evidence_backed_claim": None if not evidence else evidence.get("value"),
            "evidence_paragraph_id": None if not evidence else evidence.get("paragraph_id"),
            "claim_scope": None if not scope else scope.get("value"),
            "claim_overbroad": "yes",
            "reason": reason_cell or "Author claim exceeds reported evidence scope.",
            "skill_owned_field": "claim_overbroad_audit",
        }
        if cell.get("example_flag"):
            entry["example_flag"] = cell.get("example_flag")
        _add(entry)
    return out


def _refresh_list_by_type(items: List[Dict[str, Any]], managed_types: set) -> List[Dict[str, Any]]:
    """Keep user/domain items while stripping stale system-managed diagnostic entries before re-adding fresh ones."""
    return [x for x in (items or []) if not (isinstance(x, dict) and x.get("type") in managed_types)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble and validate result.json + render Markdown/CSV reports")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--workorder", type=Path, default=None)
    ap.add_argument("--matrix", type=Path, default=None, help="Extractions JSON file or shard directory")
    ap.add_argument("--gates", type=Path, default=None, help="comparability_gates.json")
    ap.add_argument("--consensus", type=Path, default=None, help="consensus list or validation JSON")
    ap.add_argument("--provenance", type=Path, default=None, help="provenance_verification.json")
    ap.add_argument("--uncertainties", type=Path, default=None, help="Optional JSON list of extra scientific uncertainties")
    ap.add_argument("--extra-fields", type=Path, default=None, help="Optional JSON dict of custom output_contract fields")
    ap.add_argument("--case-id", default=None, help="Explicit case_id override (useful when only task.md exists)")
    ap.add_argument("--status", choices=sorted(RUN_STATUS), default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--synthesis-notes", default="")
    ap.add_argument("--partial", action="store_true", help="Force status=partial if not set")
    ap.add_argument("--merge-existing", action="store_true", help="Merge into existing result.json idempotently")
    ap.add_argument("--no-render", action="store_true", help="Skip rendering comparison_report.md and comparison_matrix.csv")
    ap.add_argument("--strict", action="store_true", help="Exit 1 when provenance_errors > 0 or case_id missing")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    out_path = args.output_dir / "result.json"
    if args.merge_existing and out_path.exists():
        result = read_json(out_path)
    else:
        result = load_template()

    workorder = read_json(args.workorder) if args.workorder and args.workorder.exists() else None
    extra_p = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (args.work_dir / "contract_fields.json" if (args.work_dir / "contract_fields.json").exists() else None)
    extra_fields = read_json(extra_p) if extra_p else None
    im_obj = read_json(args.work_dir / "input_manifest.json") if (args.work_dir / "input_manifest.json").exists() else None
    anti_pooling_count = 0
    consensus_hard_errors = 0

    # Idempotently clear managed diagnostic items before refreshing from current stage inputs
    anomalies = _refresh_list_by_type(
        (result.get("run_status") or {}).get("anomalies") or [], _MANAGED_ANOMALY_TYPES
    )
    uncertainties = _refresh_list_by_type(result.get("uncertainty") or [], _MANAGED_UNCERTAINTY_TYPES)

    if args.matrix and args.matrix.exists():
        result["comparison_matrix"] = load_extractions(args.matrix)

    matrix_errors = validate_matrix(result.get("comparison_matrix") or [])

    if args.gates and args.gates.exists():
        g = read_json(args.gates)
        result["comparability_gates"] = g.get("comparability_gates") or g.get("gates") or []
        if g.get("conflict_attributions") is not None:
            result["conflict_attributions"] = g.get("conflict_attributions")
        if g.get("anti_pooling_violations"):
            anti_pooling_count = len(g["anti_pooling_violations"])
            anomalies.append(
                {
                    "type": "anti_pooling_violations",
                    "count": anti_pooling_count,
                    "items": g["anti_pooling_violations"],
                }
            )

    if args.consensus and args.consensus.exists():
        c = read_json(args.consensus)
        if isinstance(c, dict):
            result["conditional_consensus"] = c.get("conditional_consensus") or c.get("consensus") or []
            consensus_hard_errors = int(c.get("n_hard_errors") or 0)
            if c.get("errors"):
                uncertainties.append({"type": "consensus_validation", "errors": c["errors"]})
        else:
            result["conditional_consensus"] = c

    prov_errors = 0
    if args.provenance and args.provenance.exists():
        pv = read_json(args.provenance)
        result["provenance_verification"] = {
            "ok": pv.get("ok"),
            "summary": pv.get("summary") or {},
            "n_issues": len(pv.get("issues") or []),
        }
        prov_errors = int((pv.get("summary") or {}).get("n_errors") or 0)
        if prov_errors > 0:
            anomalies.append(
                {
                    "type": "provenance_verification_errors",
                    "count": prov_errors,
                    "sample_issues": [x for x in (pv.get("issues") or []) if x.get("severity") == "error"][:10],
                }
            )
            uncertainties.append(
                {
                    "type": "provenance_verification",
                    "summary": pv.get("summary"),
                    "issues": (pv.get("issues") or [])[:20],
                }
            )

    if args.synthesis_notes:
        result["synthesis_notes"] = args.synthesis_notes

    # Rebuild sources cleanly from matrix + consensus evidence
    sources: Dict[str, set] = {}
    for cell in result.get("comparison_matrix") or []:
        sid = cell.get("source_document_id")
        if sid:
            sources.setdefault(sid, set())
            if cell.get("paragraph_id"):
                sources[sid].add(str(cell["paragraph_id"]))
    for c_item in result.get("conditional_consensus") or []:
        for e in c_item.get("evidence") or []:
            sid = e.get("source_document_id")
            if sid:
                sources.setdefault(sid, set())
                if e.get("paragraph_id"):
                    sources[sid].add(str(e["paragraph_id"]))
    result["sources"] = [
        {"source_document_id": sid, "paragraph_ids": sorted(pids)}
        for sid, pids in sorted(sources.items())
    ]

    if matrix_errors:
        uncertainties.append({"type": "matrix_validation_errors", "errors": matrix_errors})

    # Optional explicit scientific uncertainties file
    if args.uncertainties and args.uncertainties.exists():
        u_raw = read_json(args.uncertainties)
        u_items = u_raw.get("uncertainty", []) if isinstance(u_raw, dict) else (u_raw if isinstance(u_raw, list) else [])
        for ui in u_items:
            if isinstance(ui, dict) and ui not in uncertainties:
                uncertainties.append(ui)

    # Deterministically derive domain uncertainties from unreported cells, gate gaps, true contradictions & overbroad claims
    seen_unrep_fields = set()
    for cell in result.get("comparison_matrix") or []:
        if cell.get("confidence") == "unreported":
            fp = str(cell.get("field_path") or "")
            doc = str(cell.get("source_document_id") or "")
            key = (doc, fp)
            if key not in seen_unrep_fields:
                seen_unrep_fields.add(key)
                uncertainties.append(
                    {
                        "type": "unreported_matrix_field",
                        "source_document_id": doc,
                        "field_path": fp,
                        "paragraph_id": cell.get("paragraph_id"),
                        "detail": f"Field '{fp}' is unreported in {doc}.",
                    }
                )
    seen_gate_gaps = set()
    for g in result.get("comparability_gates") or []:
        if g.get("status") == "unreported":
            dim = str(g.get("dimension") or "")
            pair = tuple(g.get("document_ids") or [])
            if (pair, dim) not in seen_gate_gaps:
                seen_gate_gaps.add((pair, dim))
                uncertainties.append(
                    {
                        "type": "unreported_gate_gap",
                        "dimension": dim,
                        "document_ids": list(pair),
                        "detail": g.get("notes") or f"One-sided unreported gate dimension '{dim}'.",
                    }
                )
    for c_item in result.get("conditional_consensus") or []:
        if c_item.get("classification") == "true_contradiction":
            uncertainties.append(
                {
                    "type": "unresolved_true_contradiction",
                    "question_id": c_item.get("question_id"),
                    "document_ids": c_item.get("document_ids") or [],
                    "detail": (
                        f"Matched-condition contradiction on {c_item.get('question_id')}; "
                        "root causal factor remains unresolved from declared conditions alone."
                    ),
                }
            )

    result["claim_overbroad_audit"] = collect_claim_overbroad_audit(
        result.get("comparison_matrix") or [],
        result.get("claim_overbroad_audit"),
    )
    for aud in result.get("claim_overbroad_audit") or []:
        uncertainties.append(
            {
                "type": "overbroad_claim_boundary",
                "audit_id": aud.get("audit_id"),
                "source_document_id": aud.get("source_document_id"),
                "paragraph_id": aud.get("paragraph_id"),
                "detail": aud.get("reason"),
            }
        )

    result["uncertainty"] = uncertainties

    # Apply case_id & compute status BEFORE contract mirroring so 'status' alias gets final value!
    if args.case_id and args.case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = args.case_id
    elif isinstance(workorder, dict) and (workorder.get("case_id") or workorder.get("id")):
        result["case_id"] = workorder.get("case_id") or workorder.get("id")

    if not args.no_render and (result.get("comparison_matrix") or []):
        result["export_paths"] = {
            "report_md": str(args.output_dir / "comparison_report.md"),
            "matrix_csv": str(args.output_dir / "comparison_matrix.csv"),
        }

    status = args.status
    if status is None:
        status = (
            "partial"
            if (args.partial or matrix_errors)
            else (result.get("run_status", {}).get("status") or "partial")
        )
    reason = args.reason or result.get("run_status", {}).get("reason") or ""
    if matrix_errors and not reason:
        reason = f"matrix_validation_errors={len(matrix_errors)}; delivering honest partial result"
        status = "partial"

    if not result.get("case_id") or result.get("case_id") == "UNKNOWN_CASE_ID":
        result["case_id"] = "UNKNOWN_CASE_ID"
        anomalies.append(
            {
                "type": "missing_case_id",
                "detail": "case_id missing from workorder; set UNKNOWN_CASE_ID",
            }
        )

    im_anoms = (im_obj.get("anomalies") or []) if isinstance(im_obj, dict) else []
    anom_types = {str(a.get("type") or a.get("code") or "") for a in (list(im_anoms) + list(anomalies)) if isinstance(a, dict)}
    if "input_missing" in anom_types or "no_corpus" in anom_types:
        parse_status = "failed"
    elif "pdf_needs_runtime_parse" in anom_types or "pdf_parse_failed" in anom_types:
        parse_status = "partial"
    else:
        parse_status = "ok"

    handoff = "" if status == "success" else (result.get("run_status", {}).get("human_handoff") or "")
    result["run_status"] = {
        "status": status,
        "parse_status": parse_status,
        "case_status": "incomplete" if (args.partial or not result.get("comparison_matrix")) else "complete",
        "reason": reason,
        "anomalies": anomalies,
        "human_handoff": handoff,
    }

    # Contract mirroring + 7-point verification ledger
    result = apply_output_contract(result, workorder, extra_fields=extra_fields)
    result["verification"] = build_verification_ledger(result, matrix_errors, consensus_hard_errors, anti_pooling_count)
    if isinstance(workorder, dict) and workorder.get("output_contract"):
        result = apply_output_contract(result, workorder, extra_fields=extra_fields)
        result["verification"] = build_verification_ledger(result, matrix_errors, consensus_hard_errors, anti_pooling_count)
        for vk in ("quality_checks", "checks", "validation"):
            if vk in result and isinstance(result.get(vk), dict):
                result[vk] = result["verification"]

    empty_ck = (result.get("output_contract_passthrough") or {}).get("empty_or_null_keys") or []
    if parse_status == "failed":
        case_status = "failed"
    elif args.partial or not result.get("comparison_matrix"):
        case_status = "blocked" if parse_status == "partial" else "incomplete"
    elif matrix_errors or consensus_hard_errors > 0 or empty_ck:
        case_status = "incomplete"
    else:
        case_status = "complete"
    result["run_status"]["case_status"] = case_status
    if empty_ck:
        result["run_status"]["unfilled_contract_keys"] = empty_ck

    result.setdefault("change_log", [])
    result["change_log"].append(
        {
            "ts": datetime.now(timezone.utc).isoformat(),
            "step": "assemble_result",
            "note": reason or "Wrote/updated result.json",
            "case_status": case_status,
            "n_matrix": len(result.get("comparison_matrix") or []),
            "n_gates": len(result.get("comparability_gates") or []),
            "n_consensus": len(result.get("conditional_consensus") or []),
        }
    )

    write_json(out_path, result)
    write_json(args.work_dir / "result.snapshot.json", result)

    render_info: Dict[str, Any] = {}
    if not args.no_render:
        render_info = render_outputs(result, args.output_dir)

    report = {
        "wrote": str(out_path),
        "case_id": result.get("case_id"),
        "status": result["run_status"]["status"],
        "parse_status": parse_status,
        "case_status": case_status,
        "matrix_errors": len(matrix_errors),
        "provenance_errors": prov_errors,
        "verification": {
            "overall_pass": result["verification"]["overall_pass"],
            "passed": result["verification"]["passed_count"],
            "total": result["verification"]["total_checks"],
        },
        "contract_coverage": result.get("output_contract_passthrough") or {},
        "rendered": render_info,
        "ok_strict": len(matrix_errors) == 0 and prov_errors == 0 and result.get("case_id") not in ("", None, "UNKNOWN_CASE_ID"),
    }
    write_json(args.work_dir / "assemble_report.json", report)
    print(json.dumps(report, ensure_ascii=False))
    if matrix_errors:
        return 1
    if args.strict and not report["ok_strict"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
