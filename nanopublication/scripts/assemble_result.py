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
)
from export_nanopub import export_all

RUN_STATUS = {"success", "partial", "unknowable", "refused"}
_MANAGED_ANOMALY_TYPES = {"missing_case_id", "provenance_verification_errors"}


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


def apply_output_contract(
    result: Dict[str, Any],
    case_obj: Optional[Dict[str, Any]],
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if isinstance(extra_fields, dict):
        for k, v in extra_fields.items():
            if k != "output_contract_passthrough":
                result[k] = v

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
    empty_or_null_keys: List[str] = []
    for k, default_v in parsed:
        required_keys.append(k)
        if k not in result:
            result[k] = default_v
        v = result.get(k)
        if v is None or v == "" or v == [] or v == {}:
            empty_or_null_keys.append(k)
        else:
            populated_keys.append(k)

    # Lean coverage manifest rather than duplicating multi-KB arrays inside passthrough
    result["output_contract_passthrough"] = {
        "mode": "top_level_contract_coverage_audit",
        "required_keys": required_keys,
        "populated_keys": populated_keys,
        "empty_or_null_keys": empty_or_null_keys,
        "all_keys_present": all(k in result for k in required_keys),
    }
    return result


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
        if key == ("", "", "") or key in seen:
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
    ap.add_argument("--graph", type=Path, default=None, help="argument_graph.json")
    ap.add_argument("--extra-fields", type=Path, default=None, help="Optional JSON dict of custom output_contract keys")
    ap.add_argument("--sources", type=Path, default=None)
    ap.add_argument("--uncertainty", type=Path, default=None)
    ap.add_argument("--status", choices=sorted(RUN_STATUS), default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--human-handoff", default="")
    ap.add_argument("--partial", action="store_true")
    ap.add_argument("--merge-existing", action="store_true")
    ap.add_argument("--anomalies-json", type=Path, default=None)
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
    extra_fields = read_json(args.extra_fields) if args.extra_fields and args.extra_fields.exists() else None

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
                np["provenance_detail"] = by_nid[nid].get("provenance_detail")
        prov_errors = int((pv.get("summary") or {}).get("n_errors") or 0)
        if prov_errors > 0:
            anomalies.append(
                {
                    "type": "provenance_verification_errors",
                    "count": prov_errors,
                    "sample_issues": [x for x in (pv.get("issues") or []) if x.get("severity") == "error"][:10],
                }
            )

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

    result = apply_output_contract(result, case_obj if isinstance(case_obj, dict) else None, extra_fields=extra_fields)

    status = args.status
    if args.partial and not status:
        status = "partial"
    if not status:
        status = (result.get("run_status") or {}).get("status") or "partial"
    reason = args.reason or (result.get("run_status") or {}).get("reason") or ""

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
        "reason": reason,
        "anomalies": anomalies,
        "human_handoff": handoff,
    }
    append_change(result, f"assemble status={status} reason={reason}")
    result["quality_summary"] = quality_summary(result.get("nanopubs") or [])

    write_json(out_path, result)
    write_json(args.work_dir / "result.snapshot.json", result)

    exported: Dict[str, Any] = {}
    if not args.no_export and (result.get("nanopubs") or []):
        exported = export_all(result, args.output_dir)

    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "case_id": result.get("case_id"),
                "status": result["run_status"]["status"],
                "n_nanopubs": len(result.get("nanopubs") or []),
                "n_sources": len(result.get("sources") or []),
                "n_uncertainty": len(result.get("uncertainty") or []),
                "n_dedup_groups": len(result.get("dedup_groups") or []),
                "provenance_errors": prov_errors,
                "contract_coverage": result.get("output_contract_passthrough") or {},
                "exported": exported,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
