#!/usr/bin/env python3
"""Assemble idempotent /app/output/result.json (schema-safe output_contract) and export W3C JSON-LD/TriG/MD/CSV."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    CHECK_CODES,
    claim_overbroad_value,
    compute_nanopub_hash,
    default_output_dir,
    default_work_dir,
    emptyish,
    ensure_dir,
    extract_epistemic_profile,
    infer_assertion_paradigm,
    infer_discourse_role,
    load_nanopubs_any,
    normalize_str,
    read_json,
    skill_root,
    write_json,
    write_json_smart,
)
from evidence_prover import build_sampling_audit
from export_nanopub import export_all, write_markdown_report
from trusty_uri import compute_trusty_uri, verify_jsonld_trusty_uris

RUN_STATUS = {"success", "partial", "unknowable", "refused"}
_MANAGED_ANOMALY_TYPES = {"missing_case_id", "provenance_verification_errors", "trusty_uri_integrity_failed"}


def load_template() -> Dict[str, Any]:
    p = skill_root() / "templates" / "result_template.json"
    if p.exists():
        return read_json(p)
    return {
        "case_id": "",
        "skill_name": "conditional-verifiable-assertions-quality-checks",
        "method": "conditional-verifiable-assertions-quality-checks",
        "run_status": {"status": "partial", "reason": "", "anomalies": [], "human_handoff": ""},
        "nanopubs": [],
        "quality_summary": {"n_nanopubs": 0, "n_with_quality_hits": 0, "flag_counts": {}},
        "provenance_verification": {},
        "dedup_groups": [],
        "sources": [],
        "uncertainty": [],
        "change_log": [],
        "output_contract_passthrough": {},
    }


def short_path(p: Optional[Path]) -> str:
    return p.name if p else ""


def _default_for_type_hint(spec: Any) -> Any:
    """Interpret type-hint strings like 'array', 'array of atomic assertions', 'object', 'string' safely."""
    if not isinstance(spec, str):
        return None
    low = spec.strip().lower()
    if low == "array" or low.startswith("array "):
        return []
    if low == "object" or low.startswith("object "):
        return {}
    return None


def _parse_output_contract(contract: Any) -> List[Tuple[str, Any]]:
    if contract is None:
        return []
    items: List[Tuple[str, Any]] = []
    if isinstance(contract, list):
        return [(k, None) for k in contract if isinstance(k, str)]
    if isinstance(contract, dict):
        # Unwrap common wrapper keys (schema / fields / required_fields) cleanly
        if isinstance(contract.get("schema"), dict) and isinstance(contract["schema"].get("properties"), dict):
            return _parse_output_contract(contract["schema"])
        if isinstance(contract.get("fields"), dict) and "properties" not in contract:
            return _parse_output_contract(contract["fields"])
        if isinstance(contract.get("required_fields"), list) and "properties" not in contract:
            return [(rk, None) for rk in contract["required_fields"] if isinstance(rk, str)]
        props = contract.get("properties")
        if isinstance(props, dict):
            for k, spec in props.items():
                default_v: Any = None
                if isinstance(spec, dict):
                    default_v = spec["default"] if "default" in spec else _default_for_type_hint(spec.get("type"))
                else:
                    default_v = _default_for_type_hint(spec)
                items.append((str(k), default_v))
            for rk in contract.get("required") or []:
                if isinstance(rk, str) and rk not in props:
                    items.append((rk, None))
            return items

        if isinstance(contract.get("required"), list) and not any(
            k not in {"required", "type", "additionalProperties", "$schema", "definitions", "title", "description"}
            for k in contract.keys()
        ):
            return [(rk, None) for rk in contract["required"] if isinstance(rk, str)]

        for k, spec in contract.items():
            if k in {"properties", "required", "type", "additionalProperties", "$schema", "definitions", "title", "description"}:
                continue
            if isinstance(spec, dict):
                default_v = spec["default"] if "default" in spec else _default_for_type_hint(spec.get("type"))
            else:
                default_v = _default_for_type_hint(spec)
            items.append((str(k), default_v))
    return items


def _is_empty_val(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _build_evidence_items(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for np in result.get("nanopubs") or []:
        if not isinstance(np, dict):
            continue
        pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
        out.append(
            {
                "nanopub_id": np.get("nanopub_id"),
                "evidence_backed_claim": np.get("evidence_backed_claim"),
                "minimal_evidence": np.get("minimal_evidence"),
                "evidence_type": np.get("evidence_type"),
                "confidence": np.get("confidence"),
                "locator": np.get("locator"),
                "source": np.get("source"),
                "trust_tier": np.get("trust_tier"),
                "char_span": pdet.get("char_span"),
            }
        )
    return out


def _build_grounded_summary(result: Dict[str, Any]) -> str:
    """Synthesize substantive evidence-backed findings (not a bare count string) for optional summary alias."""
    nanopubs = result.get("nanopubs") or []
    if not nanopubs:
        return ""
    # Prefer clean Tier-1/Tier-2 primary findings for summary text
    clean = [
        np for np in nanopubs
        if isinstance(np, dict) and str(np.get("trust_tier") or "") in {"tier1_verified_direct", "tier2_scoped_or_inferred"}
    ] or [np for np in nanopubs if isinstance(np, dict)]
    snippets = []
    for np in clean[:5]:
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        claim = str(np.get("evidence_backed_claim") or np.get("author_claim") or "").strip()
        if claim:
            snippets.append(f"[{loc.get('source_document_id', '?')} §{loc.get('paragraph_id', '?')}] {claim}")
    return " ".join(snippets)


def _mirror_semantic_contract_value(key: str, default_v: Any, result: Dict[str, Any]) -> Any:
    kl = normalize_str(key)
    nanopubs = result.get("nanopubs") or []
    if kl in {"nanopublications", "assertions", "claims", "knowledge_units", "extracted_assertions", "items"}:
        return nanopubs
    if kl in {"evidence", "evidence_bindings", "provenance", "citations"}:
        ev = _build_evidence_items(result)
        return ev if ev else default_v
    if kl in {"quality_checks", "quality_report", "flags"}:
        return result.get("quality_summary") or default_v
    if kl in {"dedup", "deduplication", "duplicate_groups"}:
        return result.get("dedup_groups") or []
    if kl in {"graph", "discourse_graph"}:
        return result.get("argument_graph") or default_v
    if kl in {"conflicts", "contradictions"}:
        return result.get("conflict_clusters") or []
    if kl in {"status", "execution_status"}:
        return (result.get("run_status") or {}).get("status") or default_v
    # Grounded claim-based fallback for summary/answer/conclusion/synthesis when not explicitly authored in contract_fields.json
    if kl in {"summary", "executive_summary", "answer", "conclusion", "synthesis"}:
        s = _build_grounded_summary(result)
        return s if s else default_v
    if kl in {"uncertainties", "limitations", "missing_information", "gaps"}:
        return result.get("uncertainty") or []
    if kl in {"anomalies", "warnings"}:
        return (result.get("run_status") or {}).get("anomalies") or []
    if kl in {"verification", "checks", "validation"}:
        return result.get("verification") or default_v
    if kl in {"exports", "artifacts", "output_files"}:
        return result.get("export_paths") or default_v
    if kl in {"documents", "papers", "references"}:
        return result.get("sources") or []
    if kl in {"changes", "audit_log", "changelog"}:
        return result.get("change_log") or []
    return default_v


_MANAGED_CONTRACT_ALIASES = {
    "nanopublications", "assertions", "claims", "knowledge_units", "extracted_assertions", "items",
    "evidence", "evidence_bindings", "provenance", "citations",
    "quality_checks", "quality_report", "flags",
    "dedup", "deduplication", "duplicate_groups",
    "graph", "discourse_graph",
    "conflicts", "contradictions",
    "status", "execution_status",
    "summary", "executive_summary", "answer", "conclusion", "synthesis",
    "uncertainties", "limitations", "missing_information", "gaps",
    "anomalies", "warnings",
    "verification", "checks", "validation",
    "exports", "artifacts", "output_files",
    "documents", "papers", "references",
    "changes", "audit_log", "changelog",
}

_ALLOW_EMPTY_COLLECTION_KEYS = {
    "uncertainty", "uncertainties", "limitations", "missing_information", "gaps",
    "conflicts", "contradictions", "conflict_clusters",
    "dedup", "dedup_groups", "deduplication", "duplicate_groups",
    "anomalies", "warnings",
}


def apply_output_contract(
    result: Dict[str, Any],
    case_obj: Optional[Dict[str, Any]],
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    explicit_keys: set = set()
    if isinstance(extra_fields, dict):
        for k, v in extra_fields.items():
            if k != "output_contract_passthrough":
                if k == "uncertainty" and isinstance(v, list) and isinstance(result.get("uncertainty"), list):
                    # Merge explicit uncertainty entries with auto-collected ones instead of clobbering
                    existing_keys = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in result["uncertainty"]}
                    for it in v:
                        ik = json.dumps(it, sort_keys=True, ensure_ascii=False)
                        if ik not in existing_keys:
                            result["uncertainty"].append(it)
                            existing_keys.add(ik)
                else:
                    result[k] = v
                if not _is_empty_val(v):
                    explicit_keys.add(k)

    if not case_obj:
        return result
    case_id = case_obj.get("case_id") or case_obj.get("id") or result.get("case_id")
    if case_id and case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = case_id

    parsed = _parse_output_contract(case_obj.get("output_contract"))
    if not parsed:
        return result

    required_keys: List[str] = []
    populated_keys: List[str] = []
    mirrored_keys: List[str] = []
    empty_or_null_keys: List[str] = []
    for k, default_v in parsed:
        required_keys.append(k)
        kl = normalize_str(k)
        # Always refresh managed semantic aliases under --merge-existing unless explicitly supplied in extra_fields
        if k not in explicit_keys and (kl in _MANAGED_CONTRACT_ALIASES or k not in result or _is_empty_val(result.get(k))):
            mirrored = _mirror_semantic_contract_value(k, default_v, result)
            if kl in _MANAGED_CONTRACT_ALIASES and (not _is_empty_val(mirrored) or isinstance(mirrored, list)):
                result[k] = mirrored
                mirrored_keys.append(k)
            elif not _is_empty_val(mirrored):
                result[k] = mirrored
                mirrored_keys.append(k)
            elif k not in result:
                result[k] = default_v
        v = result.get(k)
        allow_empty_list = kl in _ALLOW_EMPTY_COLLECTION_KEYS and isinstance(v, list)
        if _is_empty_val(v) and not allow_empty_list:
            empty_or_null_keys.append(k)
        else:
            populated_keys.append(k)

    # Lean coverage manifest rather than duplicating multi-KB arrays inside passthrough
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
    pv: Optional[Dict[str, Any]],
    im: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    nanopubs = result.get("nanopubs") or []
    ocp = result.get("output_contract_passthrough") or {}
    pv_sum = (pv.get("summary") or {}) if isinstance(pv, dict) else {}
    qs = result.get("quality_summary") or {}
    fc = qs.get("flag_counts") or {}

    empty_ck = ocp.get("empty_or_null_keys") or []
    c1_pass = (len(empty_ck) == 0) if ocp.get("required_keys") else bool(result.get("case_id") and result.get("case_id") != "UNKNOWN_CASE_ID")

    too_long = sum(1 for np in nanopubs if max(len(str(np.get("author_claim") or "")), len(str(np.get("minimal_evidence") or ""))) > 1200)
    inf_rep = sum(1 for np in nanopubs if np.get("evidence_type") == "inferred" and np.get("confidence") == "reported")
    c2_pass = bool(nanopubs) and too_long == 0 and inf_rep == 0

    ev_checked = int(pv_sum.get("evidence_checked") or 0)
    ev_grounded = int(pv_sum.get("evidence_grounded") or 0)
    id_ver = int(pv_sum.get("id_verified") or 0)
    loc_pres = int(pv_sum.get("locator_present") or 0)
    ev_rate = round(ev_grounded / ev_checked, 3) if ev_checked else (1.0 if nanopubs else 0.0)
    c3_pass = bool(nanopubs) and (ev_checked == 0 or ev_rate >= 0.85)

    n_checked = int(pv_sum.get("numeric_checked") or 0)
    n_ver = int(pv_sum.get("numeric_verified") or 0)
    c4_pass = (n_checked == 0) or (n_ver == n_checked)

    sep_claims = sum(1 for np in nanopubs if str(np.get("author_claim") or "").strip() and str(np.get("evidence_backed_claim") or "").strip())
    hedge_hits = int(fc.get("hedge_or_context_lost") or 0)
    c5_pass = bool(nanopubs) and sep_claims == len(nanopubs)

    sources = result.get("sources") or []
    c6_pass = bool(sources)

    has_exports = bool(result.get("export_paths"))
    ti = result.get("trusty_uri_integrity") if isinstance(result.get("trusty_uri_integrity"), dict) else None
    ti_ok = True if ti is None else bool(ti.get("ok"))
    c7_pass = bool(nanopubs) and has_exports and ti_ok
    ss = result.get("sufficiency_summary") if isinstance(result.get("sufficiency_summary"), dict) else None
    c7_parts = [f"export_views={len(result.get('export_paths') or {})}"]
    if ti is not None:
        c7_parts.append(f"trusty_uris={ti.get('verified', 0)}/{ti.get('total', 0)}")
    if ss and ss.get("total_evaluated"):
        c7_parts.append(f"mean_sufficiency={ss.get('mean_sufficiency_score', 0)}")
    c7_parts.append(f"uncertainty_items={len(result.get('uncertainty') or [])}")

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
            "id": "atomic_assertions_and_schema",
            "status": "pass" if c2_pass else "fail",
            "detail": f"n_nanopubs={len(nanopubs)}, unsplit_over_1200_chars={too_long}, inferred_as_reported={inf_rep}",
        },
        {
            "id": "provenance_and_evidence_grounding",
            "status": "pass" if c3_pass else "warn",
            "detail": f"locator_id_verified={id_ver}/{loc_pres}, evidence_grounded={ev_grounded}/{ev_checked} (rate={ev_rate})",
        },
        {
            "id": "numeric_grounding",
            "status": "pass" if c4_pass else "warn",
            "detail": f"Reported numerics verified against cited paragraphs: {n_ver}/{n_checked}",
        },
        {
            "id": "claim_vs_evidence_separation",
            "status": "pass" if c5_pass else "fail",
            "detail": f"Separated author_claim & evidence_backed_claim={sep_claims}/{len(nanopubs)}, hedge_or_context_lost_hits={hedge_hits}",
        },
        {
            "id": "source_metadata_and_dedup_audit",
            "status": "pass" if c6_pass else "warn",
            "detail": f"sources={len(sources)}, dedup_groups={len(result.get('dedup_groups') or [])}, conflict_clusters={len(result.get('conflict_clusters') or [])}",
        },
        {
            "id": "w3c_exports_and_uncertainty",
            "status": "fail" if (ti is not None and not ti.get("ok")) else ("pass" if c7_pass else "warn"),
            "detail": ", ".join(c7_parts),
        },
    ]
    passed = sum(1 for c in checks if c["status"] == "pass")
    failed = sum(1 for c in checks if c["status"] == "fail")
    return {
        "overall_pass": failed == 0 and bool(nanopubs),
        "passed_count": passed,
        "failed_count": failed,
        "total_checks": len(checks),
        "checks": checks,
    }


def quality_summary(nanopubs: List[Dict[str, Any]]) -> Dict[str, Any]:
    flag_counts = {c: 0 for c in CHECK_CODES}
    n_hits = 0
    for np in nanopubs:
        hits = [f for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")]
        if hits:
            n_hits += 1
        for f in hits:
            c = f.get("code")
            if c in flag_counts:
                flag_counts[c] += 1
            elif c:
                flag_counts[c] = flag_counts.get(c, 0) + 1
    return {"n_nanopubs": len(nanopubs), "n_with_quality_hits": n_hits, "flag_counts": flag_counts}


def collect_sources(nanopubs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for np in nanopubs:
        src = np.get("source") if isinstance(np.get("source"), dict) else {}
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        paper = src.get("paper")
        ident = src.get("identifier")
        doc_id = loc.get("source_document_id")
        key = (normalize_str(paper) or "", normalize_str(ident) or "", normalize_str(doc_id) or "")
        # Skip phantom all-unreported source entries
        if key in {("", "", ""), ("unreported", "unreported", "unreported")} or all(
            emptyish(v) or normalize_str(v) == "unreported" for v in (paper, src.get("authors"), src.get("year"), ident, doc_id)
        ) or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "paper": paper if not emptyish(paper) else "unreported",
                "authors": src.get("authors") if not emptyish(src.get("authors")) else "unreported",
                "year": src.get("year") if not emptyish(src.get("year")) else "unreported",
                "version": src.get("version") if not emptyish(src.get("version")) else "unreported",
                "identifier": ident if not emptyish(ident) else "unreported",
                "source_document_id": doc_id if not emptyish(doc_id) else "unreported",
            }
        )
    return out


def collect_uncertainty(nanopubs: List[Dict[str, Any]], anomalies: List[Any]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for np in nanopubs:
        nid = np.get("nanopub_id")
        conf = normalize_str(np.get("confidence"))
        if conf in {"insufficient", "unreported", "inferred"}:
            items.append({"nanopub_id": nid, "type": f"confidence_{conf}", "detail": f"confidence={conf}"})
        if claim_overbroad_value(np.get("claim_overbroad")) == "yes":
            items.append({"nanopub_id": nid, "type": "claim_overbroad", "detail": "author_claim broader than evidence"})
        for f in np.get("quality_flags") or []:
            if isinstance(f, dict) and f.get("hit"):
                items.append(
                    {
                        "nanopub_id": nid,
                        "type": f"quality_{f.get('code')}",
                        "detail": str(f.get("reason") or f.get("code")),
                    }
                )
    for a in anomalies or []:
        if isinstance(a, dict):
            items.append(
                {
                    "nanopub_id": a.get("nanopub_id"),
                    "type": a.get("type") or a.get("code") or "anomaly",
                    "detail": a.get("detail") or a.get("reason") or json.dumps(a, ensure_ascii=False),
                }
            )
        else:
            items.append({"nanopub_id": None, "type": "anomaly", "detail": str(a)})
    seen = set()
    out = []
    for it in items:
        key = (it.get("nanopub_id"), it.get("type"), it.get("detail"))
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out


def default_human_handoff(status: str, reason: str, anomalies: List[Any]) -> str:
    if status not in {"partial", "unknowable", "refused"}:
        return ""
    bits = []
    for a in anomalies or []:
        bit = str(a.get("code") or a.get("type") or a.get("reason") or "").strip() if isinstance(a, dict) else str(a).strip()
        if bit:
            bits.append(bit)
    parts = []
    if str(reason or "").strip():
        parts.append(str(reason).strip().rstrip("."))
    if bits:
        parts.append("anomalies: " + ", ".join(bits[:6]))
    detail = "; ".join(parts)
    prefix = {
        "partial": "Partial result",
        "unknowable": "Unknowable from supplied materials",
        "refused": "Run refused",
    }[status]
    if detail:
        prefix += f" ({detail})"
    return prefix + ". Review unread or figure-only sections manually before completing missing fields."


def append_change(result: Dict[str, Any], note: str) -> None:
    cl = result.get("change_log")
    if not isinstance(cl, list):
        cl = []
    cl.append({"at": datetime.now(timezone.utc).isoformat(), "note": note})
    result["change_log"] = cl


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble nanopub result.json and export JSON-LD/TriG/Markdown/CSV")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--case", type=Path, default=None, help="case.json / workorder path")
    ap.add_argument("--nanopubs", type=Path, default=None, help="nanopubs JSON file or shard directory")
    ap.add_argument("--dedup", type=Path, default=None, help="dedup_groups.json")
    ap.add_argument("--provenance", type=Path, default=None, help="provenance_verification.json")
    ap.add_argument("--proved", type=Path, default=None, help="nanopubs_proved.json (sufficiency & audits)")
    ap.add_argument("--graph", type=Path, default=None, help="argument_graph.json")
    ap.add_argument("--extra-fields", type=Path, default=None, help="Optional JSON dict of custom output_contract keys")
    ap.add_argument("--case-id", default="", help="Optional case_id override when only task.md exists")
    ap.add_argument("--sources", type=Path, default=None)
    ap.add_argument("--uncertainty", type=Path, default=None)
    ap.add_argument("--status", choices=sorted(RUN_STATUS), default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--human-handoff", default="")
    ap.add_argument("--partial", action="store_true")
    ap.add_argument("--merge-existing", action="store_true")
    ap.add_argument("--anomalies-json", type=Path, default=None)
    ap.add_argument("--portable-paths", action="store_true", help="Store basename-only export_paths (portable across OSes)")
    ap.add_argument("--write-snapshot", action="store_true", help="Also write work_dir/result.snapshot.json")
    ap.add_argument("--no-export", action="store_true", help="Skip JSON-LD/TriG/Markdown/CSV export")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    out_path = args.output_dir / "result.json"
    if args.merge_existing and out_path.exists():
        result = read_json(out_path)
        if not isinstance(result, dict):
            result = load_template()
    else:
        result = load_template()

    result["skill_name"] = "conditional-verifiable-assertions-quality-checks"
    result["method"] = "conditional-verifiable-assertions-quality-checks"

    case_obj = read_json(args.case) if args.case and args.case.exists() else None
    extra_p = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (args.work_dir / "contract_fields.json" if (args.work_dir / "contract_fields.json").exists() else None)
    extra_fields = read_json(extra_p) if extra_p else None
    im_obj = read_json(args.work_dir / "input_manifest.json") if (args.work_dir / "input_manifest.json").exists() else None
    pv_raw: Optional[Dict[str, Any]] = None

    # Idempotently strip managed anomalies before refreshing
    prev_anomalies = (result.get("run_status") or {}).get("anomalies") or []
    anomalies: List[Any] = [
        a for a in prev_anomalies if not (isinstance(a, dict) and a.get("type") in _MANAGED_ANOMALY_TYPES)
    ]

    if args.nanopubs and args.nanopubs.exists():
        nanopubs, wrapper = load_nanopubs_any(args.nanopubs)
        for np in nanopubs:
            if not np.get("content_hash"):
                np["content_hash"] = compute_nanopub_hash(np)
            if not np.get("discourse_role"):
                np["discourse_role"] = infer_discourse_role(np)
            if not np.get("assertion_paradigm"):
                np["assertion_paradigm"] = infer_assertion_paradigm(np)
            if not isinstance(np.get("epistemic_profile"), dict):
                np["epistemic_profile"] = extract_epistemic_profile(
                    str(np.get("author_claim") or ""), str(np.get("minimal_evidence") or "")
                )
        result["nanopubs"] = nanopubs
        if isinstance(wrapper.get("dedup_groups"), list):
            result["dedup_groups"] = wrapper["dedup_groups"]
        result["quality_summary"] = quality_summary(nanopubs)
        append_change(result, f"loaded_nanopubs n={len(nanopubs)} from {short_path(args.nanopubs)}")

    dedup_path = args.dedup or (args.work_dir / "dedup_groups.json")
    if dedup_path and dedup_path.exists():
        draw = read_json(dedup_path)
        groups = draw.get("dedup_groups") if isinstance(draw, dict) else draw
        if isinstance(groups, list):
            result["dedup_groups"] = groups
            append_change(result, f"loaded_dedup_groups n={len(groups)} from {short_path(dedup_path)}")

    prov_errors = 0
    if args.provenance and args.provenance.exists():
        pv = read_json(args.provenance)
        pv_raw = pv if isinstance(pv, dict) else None
        result["provenance_verification"] = {
            "ok": pv.get("ok"),
            "summary": pv.get("summary") or {},
            "n_issues": len(pv.get("issues") or []),
        }
        if isinstance(pv.get("trust_tier_summary"), dict):
            result["trust_tier_summary"] = pv["trust_tier_summary"]
        by_nid = pv.get("by_nanopub_id") if isinstance(pv.get("by_nanopub_id"), dict) else {}
        for np in result.get("nanopubs") or []:
            nid = str(np.get("nanopub_id") or "")
            if nid in by_nid:
                np["trust_tier"] = by_nid[nid].get("trust_tier")
                new_pd = dict(by_nid[nid].get("provenance_detail") or {})
                old_pd = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
                sp = np.get("sufficiency_proof") if isinstance(np.get("sufficiency_proof"), dict) else {}
                # Preserve exact sliced char_span when evidence_prover auto-trimmed a bloated quote
                if sp.get("auto_trimmed_from_chars") and old_pd.get("char_span") is not None:
                    new_pd["char_span"] = old_pd["char_span"]
                np["provenance_detail"] = new_pd
        prov_errors = int((pv.get("summary") or {}).get("n_errors") or 0)
        if prov_errors > 0:
            anomalies.append(
                {
                    "type": "provenance_verification_errors",
                    "count": prov_errors,
                    "sample_issues": [x for x in (pv.get("issues") or []) if x.get("severity") == "error"][:10],
                }
            )

    # Compute canonical W3C Trusty URIs & refresh content hashes after any auto-trimming
    for np in result.get("nanopubs") or []:
        if not isinstance(np, dict):
            continue
        np.pop("_auto_trimmed_from_chars", None)
        np["content_hash"] = compute_nanopub_hash(np)
        t_uri, t_code = compute_trusty_uri(np)
        np["trusty_uri"] = t_uri
        np["trusty_artifact_code"] = t_code

    # Attach Nanopub 3.0 minimal-sufficiency summary & scope/abstract audits
    proved_path = args.proved or (args.work_dir / "nanopubs_proved.json")
    if proved_path and proved_path.exists():
        pr = read_json(proved_path)
        if isinstance(pr, dict):
            if isinstance(pr.get("sufficiency_summary"), dict):
                result["sufficiency_summary"] = pr["sufficiency_summary"]
            if isinstance(pr.get("scope_shrinkage_audit"), list):
                result["scope_shrinkage_audit"] = pr["scope_shrinkage_audit"]
            if isinstance(pr.get("abstract_vs_results_audit"), list):
                result["abstract_vs_results_audit"] = pr["abstract_vs_results_audit"]

    graph_path = args.graph or (args.work_dir / "argument_graph.json")
    if graph_path and graph_path.exists():
        gobj = read_json(graph_path)
        if isinstance(gobj, dict):
            if isinstance(gobj.get("argument_graph"), dict):
                # Store compact argument_graph in result.json (omit duplicated full nodes array to keep result.json focused)
                ag_full = gobj["argument_graph"]
                result["argument_graph"] = {
                    k: v for k, v in ag_full.items() if k != "nodes"
                }
            if isinstance(gobj.get("conflict_clusters"), list):
                result["conflict_clusters"] = gobj["conflict_clusters"]

    if args.anomalies_json and args.anomalies_json.exists():
        loaded = read_json(args.anomalies_json)
        if isinstance(loaded, list):
            anomalies.extend(loaded)
        elif isinstance(loaded, dict) and isinstance(loaded.get("anomalies"), list):
            anomalies.extend(loaded["anomalies"])

    if args.sources and args.sources.exists():
        src = read_json(args.sources)
        result["sources"] = src if isinstance(src, list) else src.get("sources", [])
    else:
        result["sources"] = collect_sources(result.get("nanopubs") or [])

    if args.uncertainty and args.uncertainty.exists():
        unc = read_json(args.uncertainty)
        result["uncertainty"] = unc if isinstance(unc, list) else unc.get("uncertainty", [])
    else:
        result["uncertainty"] = collect_uncertainty(result.get("nanopubs") or [], anomalies)

    if args.case_id and args.case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = args.case_id

    status = args.status
    if args.partial and not status:
        status = "partial"
    if not status:
        status = (result.get("run_status") or {}).get("status") or "partial"
    reason = args.reason or (result.get("run_status") or {}).get("reason") or ""

    # Pre-populate export_paths deterministically so contract aliases & verification ledger see them
    if not args.no_export and (result.get("nanopubs") or []):
        def _ep(fname: str) -> str:
            return fname if args.portable_paths else str(args.output_dir / fname)

        result["export_paths"] = {
            "jsonld": _ep("nanopubs.jsonld"),
            "trig": _ep("nanopubs.trig"),
            "markdown": _ep("nanopub_report.md"),
            "obsidian": _ep("nanopub_obsidian.md"),
            "csv": _ep("nanopubs.csv"),
        }

    # Compute decoupled parse_status (reading BOTH input_manifest.json AND paragraph_map.json anomalies!)
    pmap_obj = read_json(args.work_dir / "paragraph_map.json") if (args.work_dir / "paragraph_map.json").exists() else None
    if result.get("nanopubs"):
        result["sampling_audit"] = build_sampling_audit(result["nanopubs"], pmap_obj)
    im_anoms = (im_obj.get("anomalies") or []) if isinstance(im_obj, dict) else []
    pm_anoms = (pmap_obj.get("anomalies") or []) if isinstance(pmap_obj, dict) else []
    # Idempotently refresh PDF/parse anomalies from paragraph_map.json into run_status.anomalies
    _managed_pm_codes = {"pdf_no_text_layer", "pdf_parse_failed", "pdf_needs_parse", "empty_segmentation"}
    anomalies = [
        a for a in anomalies
        if not (isinstance(a, dict) and str(a.get("type") or a.get("code") or "") in _managed_pm_codes)
    ]
    for pa in pm_anoms:
        if isinstance(pa, dict) and str(pa.get("type") or pa.get("code") or "") in _managed_pm_codes:
            anomalies.append(dict(pa))
    all_anom_types = (
        {str(a.get("type") or a.get("code") or "") for a in (list(im_anoms) + list(pm_anoms) + list(anomalies)) if isinstance(a, dict)}
    )
    # If paragraph_map.json resolved all PDFs cleanly, do not let stale input_manifest hints pin parse_status=partial
    if isinstance(pmap_obj, dict) and not any(
        isinstance(pa, dict) and str(pa.get("type") or pa.get("code") or "") in _managed_pm_codes for pa in pm_anoms
    ):
        all_anom_types -= {"pdf_parse_failed", "pdf_no_text_layer", "pdf_needs_parse"}
    if "input_missing" in all_anom_types or "no_corpus" in all_anom_types:
        parse_status = "failed"
    elif "pdf_parse_failed" in all_anom_types or "pdf_no_text_layer" in all_anom_types or "pdf_needs_parse" in all_anom_types:
        parse_status = "partial"
    else:
        parse_status = "ok"

    if args.case_id and args.case_id != "UNKNOWN_CASE_ID":
        result["case_id"] = args.case_id
    elif isinstance(case_obj, dict) and (case_obj.get("case_id") or case_obj.get("id")):
        result["case_id"] = case_obj.get("case_id") or case_obj.get("id")

    if not result.get("case_id") or result.get("case_id") == "UNKNOWN_CASE_ID":
        result["case_id"] = "UNKNOWN_CASE_ID"
        anomalies.append({"type": "missing_case_id", "detail": "case_id missing from case.json"})
        if status == "success":
            status = "partial"

    # FIX: Do not carry stale partial human_handoff into a clean success run!
    if status == "success":
        handoff = args.human_handoff or ""
    else:
        handoff = args.human_handoff or (result.get("run_status") or {}).get("human_handoff") or ""
        if not str(handoff).strip():
            handoff = default_human_handoff(status, reason, anomalies)

    result["run_status"] = {
        "status": status,
        "parse_status": parse_status,
        "case_status": "incomplete" if (args.partial or not result.get("nanopubs")) else "complete",
        "reason": reason,
        "anomalies": anomalies,
        "human_handoff": handoff,
    }
    result["quality_summary"] = quality_summary(result.get("nanopubs") or [])
    result = apply_output_contract(result, case_obj if isinstance(case_obj, dict) else None, extra_fields=extra_fields)

    # Build 7-point verification ledger & refresh contract aliases if needed
    result["verification"] = build_verification_ledger(result, pv_raw, im_obj if isinstance(im_obj, dict) else None)
    if isinstance(case_obj, dict) and case_obj.get("output_contract"):
        result = apply_output_contract(result, case_obj, extra_fields=extra_fields)
        result["verification"] = build_verification_ledger(result, pv_raw, im_obj if isinstance(im_obj, dict) else None)
        for vk in ("checks", "validation"):
            if vk in result and isinstance(result.get(vk), dict):
                result[vk] = result["verification"]

    empty_ck = (result.get("output_contract_passthrough") or {}).get("empty_or_null_keys") or []
    if parse_status == "failed":
        case_status = "blocked"
    elif args.partial or not result.get("nanopubs"):
        case_status = "blocked" if parse_status == "partial" else "incomplete"
    elif status in {"unknowable", "refused"}:
        case_status = "blocked"
    elif status == "partial" or parse_status == "partial" or empty_ck or prov_errors > 0:
        case_status = "incomplete"
    else:
        case_status = "complete"
    result["run_status"]["case_status"] = case_status
    if empty_ck:
        result["run_status"]["unfilled_contract_keys"] = empty_ck
    else:
        result["run_status"].pop("unfilled_contract_keys", None)

    append_change(result, f"assemble status={status} case_status={case_status} reason={reason}")

    exported: Dict[str, Any] = {}
    if not args.no_export and (result.get("nanopubs") or []):
        exported = export_all(result, args.output_dir)
        ti = verify_jsonld_trusty_uris(args.output_dir / "nanopubs.jsonld")
        result["trusty_uri_integrity"] = ti
        if not ti.get("ok"):
            result["run_status"]["anomalies"].append(
                {
                    "type": "trusty_uri_integrity_failed",
                    "verified": ti.get("verified", 0),
                    "total": ti.get("total", 0),
                    "tampered": ti.get("tampered", [])[:5],
                }
            )
            if result["run_status"].get("case_status") == "complete":
                result["run_status"]["case_status"] = "incomplete"
                case_status = "incomplete"
        result["verification"] = build_verification_ledger(result, pv_raw, im_obj if isinstance(im_obj, dict) else None)
        for vk in ("checks", "validation"):
            if vk in result and isinstance(result.get(vk), dict):
                result[vk] = result["verification"]
        write_markdown_report(result, args.output_dir)

    write_json_smart(out_path, result, compact_threshold_bytes=80_000)
    if args.write_snapshot:
        write_json_smart(args.work_dir / "result.snapshot.json", result, compact_threshold_bytes=80_000)

    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "case_id": result.get("case_id"),
                "status": result["run_status"]["status"],
                "parse_status": parse_status,
                "case_status": case_status,
                "n_nanopubs": len(result.get("nanopubs") or []),
                "n_sources": len(result.get("sources") or []),
                "n_uncertainty": len(result.get("uncertainty") or []),
                "n_dedup_groups": len(result.get("dedup_groups") or []),
                "provenance_errors": prov_errors,
                "verification": {
                    "overall_pass": result["verification"]["overall_pass"],
                    "passed": result["verification"]["passed_count"],
                    "total": result["verification"]["total_checks"],
                },
                "contract_coverage": result.get("output_contract_passthrough") or {},
                "exported": exported,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
