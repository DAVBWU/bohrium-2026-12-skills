#!/usr/bin/env python3
"""Structural and export validation of result.json + nanopubs.jsonld (Python stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from common import (
    ASSERTION_PARADIGMS,
    CHECK_CODES as COMMON_CHECK_CODES,
    DISCOURSE_ROLES,
    claim_overbroad_value,
    default_output_dir,
    default_work_dir,
    emptyish,
    ensure_dir,
    load_relation_vocab,
    normalize_str,
    read_json,
    skill_root,
    write_json,
)
from trusty_uri import compute_trusty_uri, verify_jsonld_trusty_uris

_TRUSTY_URI_RE = re.compile(r"^http://purl\.org/np/RA[A-Za-z0-9_-]{43}$")

REQUIRED_NANOPUB = [
    "nanopub_id",
    "author_claim",
    "evidence_backed_claim",
    "claim_scope",
    "claim_overbroad",
    "statement_type",
    "subject",
    "object",
    "relation_type",
    "relation_direction",
    "minimal_evidence",
    "evidence_type",
    "locator",
    "source",
    "confidence",
    "confidence_rationale",
    "quality_flags",
]

CONFIDENCE = {"reported", "inferred", "unreported", "insufficient"}
STATEMENT = {"own_finding", "citation_of_others", "speculation"}
EVIDENCE_TYPE = {"direct_evidence", "inferred"}
DIRECTION = {"subject_to_object", "object_to_subject", "bidirectional", "undirected", "unknown"}
RUN_STATUS = {"success", "partial", "unknowable", "refused"}
PARSE_STATUS = {"ok", "partial", "failed"}
CASE_STATUS = {"complete", "incomplete", "blocked"}
TRUST_TIERS = {"tier1_verified_direct", "tier2_scoped_or_inferred", "tier3_flagged_review"}
CHECK_CODES = set(COMMON_CHECK_CODES)


def validate_nanopub(np: Dict[str, Any], idx: int, vocab_ids: set):
    errs: List[Dict[str, Any]] = []
    warns: List[Dict[str, Any]] = []
    for k in REQUIRED_NANOPUB:
        if k not in np:
            errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "missing_field", "field": k})
    if np.get("confidence") not in CONFIDENCE:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_confidence", "value": np.get("confidence")})
    if np.get("statement_type") not in STATEMENT:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_statement_type", "value": np.get("statement_type")})
    if np.get("evidence_type") not in EVIDENCE_TYPE:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_evidence_type", "value": np.get("evidence_type")})
    if np.get("relation_direction") not in DIRECTION:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_relation_direction", "value": np.get("relation_direction")})
    cov = claim_overbroad_value(np.get("claim_overbroad"))
    if cov not in {"yes", "no", "unknowable"}:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_claim_overbroad", "value": np.get("claim_overbroad")})
    loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
    if emptyish(loc.get("source_document_id")) or emptyish(loc.get("paragraph_id")):
        warns.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "locator_incomplete", "locator": loc})
    rel = str(np.get("relation_type") or "")
    if vocab_ids and rel and normalize_str(rel) not in {normalize_str(x) for x in vocab_ids}:
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "relation_not_in_vocab", "value": rel})
    for field in ("author_claim", "evidence_backed_claim", "minimal_evidence"):
        val = str(np.get(field) or "")
        if len(val) > 1200:
            errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "field_too_long_possible_unsplit_summary", "field": field, "length": len(val)})
    qf = np.get("quality_flags")
    if not isinstance(qf, list):
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "quality_flags_not_list"})
    else:
        for j, f in enumerate(qf):
            if not isinstance(f, dict) or "code" not in f or "hit" not in f or "reason" not in f:
                errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "bad_quality_flag_item", "flag_index": j})
            elif f.get("code") not in CHECK_CODES:
                errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "unknown_quality_code", "code": f.get("code")})
    if np.get("evidence_type") == "inferred" and np.get("confidence") == "reported":
        errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "inferred_as_reported"})
    if np.get("discourse_role") and np.get("discourse_role") not in DISCOURSE_ROLES:
        warns.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "unknown_discourse_role", "value": np.get("discourse_role")})
    if np.get("assertion_paradigm") and np.get("assertion_paradigm") not in ASSERTION_PARADIGMS:
        warns.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "unknown_assertion_paradigm", "value": np.get("assertion_paradigm")})
    if np.get("trust_tier") and np.get("trust_tier") not in TRUST_TIERS:
        warns.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "unknown_trust_tier", "value": np.get("trust_tier")})
    if np.get("trusty_uri"):
        if not _TRUSTY_URI_RE.match(str(np.get("trusty_uri"))):
            errs.append({"index": idx, "nanopub_id": np.get("nanopub_id"), "type": "malformed_trusty_uri", "value": np.get("trusty_uri")})
        else:
            exp_uri, exp_code = compute_trusty_uri(np)
            if str(np.get("trusty_uri")) != exp_uri or (
                np.get("trusty_artifact_code") is not None and str(np.get("trusty_artifact_code")) != exp_code
            ):
                errs.append(
                    {
                        "index": idx,
                        "nanopub_id": np.get("nanopub_id"),
                        "type": "result_trusty_uri_mismatch",
                        "declared": np.get("trusty_uri"),
                        "recomputed": exp_uri,
                    }
                )
    return errs, warns


def validate_jsonld_export(
    jsonld_path: Path,
    expected_n: int,
    expected_uris: List[str] | None = None,
) -> List[Dict[str, Any]]:
    errs: List[Dict[str, Any]] = []
    if not jsonld_path.exists():
        return errs
    try:
        obj = read_json(jsonld_path)
    except Exception as exc:  # noqa: BLE001
        return [{"type": "invalid_jsonld_syntax", "detail": str(exc)}]
    if not isinstance(obj, dict) or "@context" not in obj or not isinstance(obj.get("@graph"), list):
        return [{"type": "invalid_jsonld_structure", "detail": "Missing @context or @graph array."}]
    if len(obj["@graph"]) != expected_n:
        errs.append({"type": "jsonld_count_mismatch", "expected": expected_n, "actual": len(obj["@graph"])})
    for idx, g in enumerate(obj["@graph"]):
        for part in ("np:hasHead", "np:hasAssertion", "np:hasProvenance", "np:hasPublicationInfo"):
            if part not in g:
                errs.append({"type": "jsonld_missing_graph_part", "index": idx, "part": part})
    if not errs and expected_n > 0:
        ti = verify_jsonld_trusty_uris(jsonld_path)
        if not ti.get("ok"):
            errs.append(
                {
                    "type": "trusty_uri_tampered_or_mismatch",
                    "verified": ti.get("verified"),
                    "total": ti.get("total"),
                    "tampered": ti.get("tampered"),
                }
            )
        elif expected_uris and len(expected_uris) == len(obj["@graph"]):
            actual_uris = [str(g.get("@id") or "") for g in obj["@graph"]]
            if actual_uris != expected_uris:
                errs.append({"type": "jsonld_result_uri_mismatch", "detail": "result.json trusty_uri list disagrees with nanopubs.jsonld @id list."})
    return errs


def validate_result(result: Dict[str, Any], vocab_ids: set, output_dir: Path | None = None) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    cid = str(result.get("case_id") or "")
    if emptyish(cid) or cid == "UNKNOWN_CASE_ID":
        errors.append({"type": "missing_case_id"})
    rs = result.get("run_status") if isinstance(result.get("run_status"), dict) else {}
    if rs.get("status") not in RUN_STATUS:
        errors.append({"type": "bad_run_status", "value": rs.get("status")})
    if rs.get("parse_status") is not None and rs.get("parse_status") not in PARSE_STATUS:
        errors.append({"type": "bad_parse_status", "value": rs.get("parse_status")})
    if rs.get("case_status") is not None and rs.get("case_status") not in CASE_STATUS:
        errors.append({"type": "bad_case_status", "value": rs.get("case_status")})
    nanopubs = result.get("nanopubs")
    if not isinstance(nanopubs, list):
        errors.append({"type": "nanopubs_not_list"})
        nanopubs = []

    seen_ids = set()
    for i, np in enumerate(nanopubs):
        if not isinstance(np, dict):
            errors.append({"index": i, "type": "nanopub_not_object"})
            continue
        nid = str(np.get("nanopub_id") or "")
        if nid and nid in seen_ids:
            errors.append({"index": i, "nanopub_id": nid, "type": "duplicate_nanopub_id"})
        seen_ids.add(nid)
        e, w = validate_nanopub(np, i, vocab_ids)
        errors.extend(e)
        warnings.extend(w)
        if "EXAMPLE" in nid.upper() and "EXAMPLE" not in cid.upper():
            warnings.append({"type": "example_nanopub_in_non_example_case", "nanopub_id": nid, "case_id": cid})

    pv = result.get("provenance_verification")
    if isinstance(pv, dict) and pv.get("ok") is False:
        warnings.append({"type": "provenance_verification_diagnostics", "summary": pv.get("summary")})

    if output_dir and nanopubs:
        exp_uris = [str(np.get("trusty_uri") or "") for np in nanopubs if isinstance(np, dict)]
        expected_uris_arg = exp_uris if (len(exp_uris) == len(nanopubs) and all(exp_uris)) else None
        errors.extend(validate_jsonld_export(output_dir / "nanopubs.jsonld", len(nanopubs), expected_uris=expected_uris_arg))

    for key in ("sources", "uncertainty", "change_log"):
        if key not in result:
            warnings.append({"type": "missing_optional_top_level", "field": key})

    ocp = result.get("output_contract_passthrough")
    if isinstance(ocp, dict) and ocp.get("empty_or_null_keys"):
        warnings.append({"type": "unfilled_output_contract_keys", "keys": ocp["empty_or_null_keys"]})

    ver = result.get("verification")
    return {
        "ok": len(errors) == 0,
        "n_errors": len(errors),
        "n_warnings": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "verification_passed": ver.get("passed_count") if isinstance(ver, dict) else None,
        "verification_total": ver.get("total_checks") if isinstance(ver, dict) else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate nanopub result.json and JSON-LD export")
    ap.add_argument("--result", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--out-name", default="validation_report.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    result_path = args.result or (args.output_dir / "result.json")
    if not result_path.exists():
        report = {"ok": False, "n_errors": 1, "errors": [{"type": "result_missing", "path": str(result_path)}], "warnings": []}
        write_json(args.work_dir / args.out_name, report)
        print(json.dumps({"wrote": str(args.work_dir / args.out_name), **report}, ensure_ascii=False))
        return 1

    result = read_json(result_path)
    vocab = load_relation_vocab()
    report = validate_result(result if isinstance(result, dict) else {}, set(vocab.get("ids") or []), output_dir=result_path.parent)
    report["result_path"] = str(result_path)
    report["schema_path"] = str(skill_root() / "schemas" / "output_schema.json")
    out = args.work_dir / args.out_name
    write_json(out, report)
    print(
        json.dumps(
            {
                "wrote": str(out),
                "ok": report["ok"],
                "n_errors": report["n_errors"],
                "n_warnings": report["n_warnings"],
                "errors_preview": report["errors"][:15],
                "warnings_preview": report["warnings"][:10],
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
