#!/usr/bin/env python3
"""Validate conditional consensus legality using question-scoped gates, dual-doc checks & workorder coverage.

Core guarantees:
1. true_agreement / true_contradiction require comparable or comparable_in_subset on ALL required_gate_dimensions.
2. both_unreported on an explicitly required dimension blocks true_agreement / true_contradiction (cannot claim
   same-condition contradiction when NEITHER paper reported a condition required for that question).
3. Cross-document consensus (true_agreement / false_conflict / true_contradiction / citation_distortion) MUST
   involve >= 2 distinct source_document_ids; citation_distortion MUST cite evidence from >= 2 distinct papers.
4. Optional --workorder checks 100% coverage of declared comparison_questions.
"""
from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from common import default_work_dir, ensure_dir, load_merged_workorder, read_json, write_json

ALLOWED = {
    "true_agreement",
    "false_conflict",
    "true_contradiction",
    "citation_distortion",
    "unreported_or_unknowable",
}

REQUIRES_COMPARABLE = {"true_agreement", "true_contradiction"}
EXPECTS_INCOMPARABLE = {"false_conflict"}
REQUIRES_MULTI_DOC = {"true_agreement", "false_conflict", "true_contradiction", "citation_distortion"}


def pair_key(docs: Sequence[str]) -> Tuple[str, ...]:
    return tuple(sorted(docs))


def _base_doc(entity_id: str) -> str:
    return entity_id.split("#", 1)[0] if "#" in entity_id else entity_id


def status_from_rows(rows: List[Dict[str, Any]]) -> str:
    """Aggregate status for a question's required_gate_dimensions (strict on both_unreported)."""
    if not rows:
        return "missing_gates"
    statuses = [g.get("status") or "unreported" for g in rows]
    if any(s == "not_comparable" for s in statuses):
        return "not_comparable"
    if any(s in {"unreported", "both_unreported"} for s in statuses):
        return "both_unreported" if all(s != "unreported" for s in statuses) else "unreported"
    if any(s == "comparable_in_subset" for s in statuses):
        return "comparable_in_subset"
    return "comparable"


def index_gate_rows(gates_obj: Dict[str, Any]) -> Dict[Tuple[Tuple[str, ...], str], Dict[str, Any]]:
    """(entity_pair, dimension) -> gate row."""
    idx: Dict[Tuple[Tuple[str, ...], str], Dict[str, Any]] = {}
    for g in gates_obj.get("comparability_gates") or []:
        docs = g.get("document_ids") or []
        dim = g.get("dimension")
        if len(docs) >= 2 and dim:
            idx[(pair_key(docs), str(dim))] = g
    return idx


def build_full_pair_status_index(gates_obj: Dict[str, Any]) -> Dict[Tuple[str, ...], str]:
    idx: Dict[Tuple[str, ...], str] = {}
    for p in gates_obj.get("pair_summaries") or []:
        docs = p.get("document_ids") or []
        if len(docs) >= 2:
            idx[pair_key(docs)] = p.get("overall_status") or "unreported"
    return idx


def _resolve_arm_pair(
    a: str,
    b: str,
    available_entities: Sequence[str],
    gate_row_index: Dict[Tuple[Tuple[str, ...], str], Dict[str, Any]],
    required_dims: Sequence[str],
) -> Tuple[Optional[Tuple[str, ...]], Optional[str]]:
    """If base doc IDs are given while gates used doc#arm entities, resolve unambiguously or return actionable hint."""
    cand_a = [a] if "#" in a else [e for e in available_entities if _base_doc(e) == a]
    cand_b = [b] if "#" in b else [e for e in available_entities if _base_doc(e) == b]
    if not cand_a or not cand_b:
        return None, None
    valid_pks: List[Tuple[str, ...]] = []
    for ea in cand_a:
        for eb in cand_b:
            pk = pair_key([ea, eb])
            if any((pk, d) in gate_row_index for d in required_dims):
                valid_pks.append(pk)
    valid_pks = sorted(set(valid_pks))
    if len(valid_pks) == 1:
        return valid_pks[0], None
    if len(valid_pks) > 1:
        return None, (
            f"Pair ({a!r}, {b!r}) matches multiple arm-qualified entities in comparability_gates.json: "
            f"{[list(p) for p in valid_pks[:6]]}. Specify exact doc_id#arm_id in document_ids."
        )
    return None, None


def question_status(
    entities: List[str],
    required_dims: List[str],
    gate_row_index: Dict[Tuple[Tuple[str, ...], str], Dict[str, Any]],
    available_entities: Optional[Sequence[str]] = None,
) -> Tuple[str, List[Dict[str, Any]], List[str], List[str]]:
    if len(entities) < 2:
        return "n/a_single_doc", [], [], []

    avail = list(available_entities or [])
    rows: List[Dict[str, Any]] = []
    missing: List[str] = []
    arm_hints: List[str] = []
    pair_statuses: List[str] = []
    for a, b in combinations(sorted(entities), 2):
        if _base_doc(a) == _base_doc(b):
            continue
        pk = pair_key([a, b])
        if avail and not any((pk, dim) in gate_row_index for dim in required_dims):
            resolved_pk, hint = _resolve_arm_pair(a, b, avail, gate_row_index, required_dims)
            if resolved_pk is not None:
                pk = resolved_pk
            elif hint:
                arm_hints.append(hint)
        pair_rows: List[Dict[str, Any]] = []
        pair_missing: List[str] = []
        for dim in required_dims:
            row = gate_row_index.get((pk, dim))
            if row is None:
                pair_missing.append(dim)
            else:
                pair_rows.append(row)
        rows.extend(pair_rows)
        missing.extend(pair_missing)
        if pair_missing and not pair_rows:
            pair_statuses.append("missing_gates")
        elif pair_missing:
            pair_statuses.append("unreported")
        else:
            pair_statuses.append(status_from_rows(pair_rows))

    missing = sorted(set(missing))
    if any(s == "not_comparable" for s in pair_statuses):
        return "not_comparable", rows, missing, arm_hints
    if any(s in {"unreported", "missing_gates"} for s in pair_statuses):
        return "unreported", rows, missing, arm_hints
    if any(s == "both_unreported" for s in pair_statuses):
        return "both_unreported", rows, missing, arm_hints
    if any(s == "comparable_in_subset" for s in pair_statuses):
        return "comparable_in_subset", rows, missing, arm_hints
    if not pair_statuses:
        return "missing_gates", rows, missing, arm_hints
    return "comparable", rows, missing, arm_hints


def _workorder_question_ids(workorder: Optional[Dict[str, Any]]) -> List[str]:
    if not workorder or not isinstance(workorder, dict):
        return []
    raw_qs = workorder.get("comparison_questions") or workorder.get("questions") or []
    out: List[str] = []
    for i, q in enumerate(raw_qs, start=1):
        if isinstance(q, dict):
            qid = q.get("question_id") or q.get("id")
            if qid:
                out.append(str(qid))
        elif isinstance(q, str):
            out.append(f"Q{i}")
    return out


def _build_duplicate_study_map(hygiene: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Map duplicate/multi-version document IDs to their canonical study ID so one study is never double-counted."""
    parent: Dict[str, str] = {}

    def _find(x: str) -> str:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    for pair in (hygiene or {}).get("duplicate_version_pairs") or []:
        if not isinstance(pair, dict):
            continue
        docs = [str(d) for d in (pair.get("document_ids") or []) if d]
        canon = str(pair.get("recommended_canonical") or (docs[0] if docs else ""))
        for d in docs:
            parent.setdefault(d, d)
        if canon:
            parent.setdefault(canon, canon)
            rc = _find(canon)
            for d in docs:
                rd = _find(d)
                if rd != rc:
                    parent[rd] = rc
    return {k: _find(k) for k in parent}


def validate_entries(
    consensus: List[Dict[str, Any]],
    gates_obj: Dict[str, Any],
    workorder: Optional[Dict[str, Any]] = None,
    hygiene: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    gate_row_index = index_gate_rows(gates_obj)
    full_pair = build_full_pair_status_index(gates_obj)
    dup_study_map = _build_duplicate_study_map(hygiene)
    available_entities = list(gates_obj.get("entities_compared") or [])
    if not available_entities:
        ent_set = set()
        for pk, _ in gate_row_index.keys():
            ent_set.update(pk)
        available_entities = sorted(ent_set)

    answered_qids = set()

    for i, c in enumerate(consensus):
        qid = c.get("question_id")
        if qid:
            answered_qids.add(str(qid))

        cls = c.get("classification")
        if cls not in ALLOWED:
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "unknown_classification",
                    "severity": "error",
                    "detail": f"classification {cls!r} not in {sorted(ALLOWED)}",
                    "entry": c,
                }
            )
            continue

        evidence = c.get("evidence") or []
        ev_docs = sorted({str(e.get("source_document_id")) for e in evidence if e.get("source_document_id")})
        # Entities for gate lookup: prefer explicit document_ids (may include arm_id like doc#arm), else evidence docs
        explicit_entities = [str(d) for d in (c.get("document_ids") or []) if d]
        entities = sorted(set(explicit_entities)) if explicit_entities else list(ev_docs)
        distinct_base_docs = sorted({_base_doc(x) for x in (entities + ev_docs)})

        # Multi-doc requirement (never allow single-paper degenerate consensus)
        if cls in REQUIRES_MULTI_DOC and len(distinct_base_docs) < 2:
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "single_document_consensus_forbidden",
                    "severity": "error",
                    "detail": f"Class {cls!r} requires >= 2 distinct documents; found {distinct_base_docs}.",
                    "entry": c,
                }
            )
        elif cls in REQUIRES_COMPARABLE and dup_study_map:
            independent_studies = sorted({dup_study_map.get(d, d) for d in distinct_base_docs})
            if len(independent_studies) < 2:
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "type": "duplicate_version_pseudo_agreement",
                        "severity": "error",
                        "detail": (
                            f"Documents {distinct_base_docs} were flagged by corpus_hygiene as multiple versions of "
                            f"the same study ({independent_studies}); deduplicate to the canonical version instead of "
                            f"claiming independent cross-document {cls!r}."
                        ),
                        "entry": c,
                    }
                )

        # Citation distortion MUST cite evidence from BOTH citing paper and cited original paper (distinct base docs!)
        distinct_ev_base_docs = sorted({_base_doc(d) for d in ev_docs})
        if cls == "citation_distortion" and len(distinct_ev_base_docs) < 2:
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "citation_distortion_missing_dual_locators",
                    "severity": "error",
                    "detail": (
                        "citation_distortion must point to locators in BOTH the citing paper and the original cited paper "
                        f"(>= 2 distinct base source_document_ids in evidence; found {distinct_ev_base_docs})."
                    ),
                    "entry": c,
                }
            )

        required = c.get("required_gate_dimensions") or c.get("gate_dimensions") or []
        if isinstance(required, str):
            required = [required]
        required = [str(x) for x in required]

        declared = c.get("gate_status")
        effective = declared
        used_rows: List[Dict[str, Any]] = []
        missing_dims: List[str] = []
        arm_hints: List[str] = []

        if len(entities) >= 2 and required:
            q_status, used_rows, missing_dims, arm_hints = question_status(
                entities, required, gate_row_index, available_entities=available_entities
            )
            effective = q_status
            if declared and declared != q_status:
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "type": "gate_status_mismatch_question_scoped",
                        "severity": "warning",
                        "detail": (
                            f"entry.gate_status={declared!r} but question-scoped "
                            f"required_gate_dimensions {required} => {q_status!r}"
                            + (f" ({'; '.join(arm_hints)})" if arm_hints else "")
                        ),
                        "entry": c,
                    }
                )
        elif len(entities) >= 2 and not required:
            advisory_full = full_pair.get(pair_key(entities))
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "missing_required_gate_dimensions",
                    "severity": "warning",
                    "detail": (
                        "Consensus entry lacks required_gate_dimensions; falling back to full-pair gate status "
                        f"({advisory_full or 'missing_gates'}) for legality."
                    ),
                    "advisory_full_pair_status": advisory_full,
                    "entry": c,
                }
            )
            if cls in REQUIRES_COMPARABLE:
                effective = advisory_full if advisory_full is not None else "missing_gates"
            else:
                effective = advisory_full or declared

        # Reject numeric pooling inside consensus entry if question-scoped gates fail
        if isinstance(c.get("pooled_value"), (int, float)) and effective in {
            "not_comparable",
            "unreported",
            "both_unreported",
            "missing_gates",
        }:
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "illegal_pooled_value_in_consensus",
                    "severity": "error",
                    "detail": f"pooled_value={c.get('pooled_value')!r} is forbidden when gate_status={effective!r}.",
                    "entry": c,
                }
            )

        if cls in REQUIRES_COMPARABLE:
            if effective in {"not_comparable", "unreported", "both_unreported", "missing_gates"}:
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "type": "contradiction_or_agreement_on_incomparable",
                        "severity": "error",
                        "detail": (
                            f"{cls} is illegal when question-scoped gate_status={effective!r} "
                            f"(required_gate_dimensions={required}). "
                            + (f"Arm hint: {'; '.join(arm_hints)} " if arm_hints else "")
                            + "If gates are unreported/both_unreported, either remove truly irrelevant dimensions from "
                            "required_gate_dimensions or classify as unreported_or_unknowable. "
                            "If gates are not_comparable, repair comparable_keys or classify as false_conflict deliberately."
                        ),
                        "required_gate_dimensions": required,
                        "missing_dimensions": missing_dims,
                        "entry": c,
                    }
                )
            elif effective is None:
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "type": "missing_gate_status",
                        "severity": "error",
                        "detail": f"{cls} requires comparable/comparable_in_subset under required_gate_dimensions.",
                        "entry": c,
                    }
                )
            elif effective not in {"comparable", "comparable_in_subset"}:
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "type": "noncomparable_gate_for_agreement_or_contradiction",
                        "severity": "error",
                        "detail": f"{cls} needs comparable/comparable_in_subset; got {effective!r}",
                        "entry": c,
                    }
                )

        if cls in EXPECTS_INCOMPARABLE and effective in {"comparable", "comparable_in_subset"}:
            errors.append(
                {
                    "index": i,
                    "question_id": qid,
                    "type": "false_conflict_on_comparable",
                    "severity": "warning",
                    "detail": (
                        "false_conflict usually implies not_comparable/unreported on required gates; "
                        "if required gates pass, prefer true_contradiction or true_agreement."
                    ),
                    "entry": c,
                }
            )

        for j, e in enumerate(evidence):
            if not e.get("source_document_id") or not e.get("paragraph_id"):
                errors.append(
                    {
                        "index": i,
                        "question_id": qid,
                        "evidence_index": j,
                        "type": "missing_provenance",
                        "severity": "error",
                        "detail": "Each evidence item needs source_document_id and paragraph_id.",
                        "entry": c,
                    }
                )

        c["_question_scoped_gate_status"] = effective
        c["_question_scoped_breakdown"] = {
            "matched": sorted({r["dimension"] for r in used_rows if r.get("status") in {"comparable", "comparable_in_subset"}}),
            "failed": sorted({r["dimension"] for r in used_rows if r.get("status") == "not_comparable"}),
            "unreported": sorted({r["dimension"] for r in used_rows if r.get("status") in {"unreported", "both_unreported"}}),
            "missing_from_gates": missing_dims,
        }

    # Workorder question coverage check
    expected_qids = _workorder_question_ids(workorder)
    missing_qids = [q for q in expected_qids if q not in answered_qids]
    for mq in missing_qids:
        errors.append(
            {
                "type": "missing_workorder_question",
                "severity": "warning",
                "question_id": mq,
                "detail": f"Workorder question {mq!r} has no corresponding conditional_consensus entry.",
            }
        )

    return errors


def auto_reject_fix(consensus: List[Dict[str, Any]], errors: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Only demote illegal elevation on unreported/both_unreported/missing gates. Never auto-rewrite to false_conflict."""
    demote_indexes = set()
    for e in errors:
        if e.get("severity") != "error":
            continue
        if e.get("type") not in {
            "contradiction_or_agreement_on_incomparable",
            "noncomparable_gate_for_agreement_or_contradiction",
        }:
            continue
        entry = e.get("entry") or {}
        gate = entry.get("_question_scoped_gate_status") or entry.get("gate_status")
        if gate in {"unreported", "both_unreported", "missing_gates"}:
            demote_indexes.add(e["index"])

    fixed = []
    for i, c in enumerate(consensus):
        base = {k: v for k, v in c.items() if not k.startswith("_")}
        if c.get("_question_scoped_breakdown"):
            base["gate_breakdown"] = c["_question_scoped_breakdown"]
        if i not in demote_indexes:
            gate = c.get("_question_scoped_gate_status") or base.get("gate_status")
            if base.get("classification") in REQUIRES_COMPARABLE and gate == "not_comparable":
                base = dict(base)
                base["auto_fix_skipped"] = True
                base["auto_fix_warning"] = (
                    "true_agreement/true_contradiction under not_comparable was not auto-rewritten "
                    "to false_conflict; repair comparable_key / required gates or change the class manually."
                )
            fixed.append(base)
            continue
        nc = dict(base)
        gate = c.get("_question_scoped_gate_status") or nc.get("gate_status")
        nc["classification"] = "unreported_or_unknowable"
        nc["auto_corrected"] = True
        nc["auto_correction_reason"] = (
            f"Illegal elevation: {c.get('classification')!r} with question-scoped "
            f"gate_status={gate!r}; demoted to unreported_or_unknowable."
        )
        if c.get("_question_scoped_gate_status"):
            nc["gate_status"] = c["_question_scoped_gate_status"]
        fixed.append(nc)
    return fixed


def finalize_entries(consensus: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for c in consensus:
        rec = {k: v for k, v in c.items() if not str(k).startswith("_")}
        if c.get("_question_scoped_breakdown") and "gate_breakdown" not in rec:
            rec["gate_breakdown"] = c["_question_scoped_breakdown"]
        out.append(rec)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate conditional consensus (question-scoped gates)")
    ap.add_argument("--consensus", type=Path, required=True)
    ap.add_argument("--gates", type=Path, required=True)
    ap.add_argument("--workorder", type=Path, default=None, help="Optional workorder to verify question coverage")
    ap.add_argument("--hygiene", type=Path, default=None, help="Optional corpus_hygiene.json to block duplicate-version double-counting")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--auto-fix", action="store_true")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    raw = read_json(args.consensus)
    if isinstance(raw, dict):
        consensus = raw.get("conditional_consensus") or raw.get("consensus") or []
    else:
        consensus = raw

    gates_obj = read_json(args.gates)
    workorder = load_merged_workorder(args.workorder, args.work_dir)
    hygiene_p = args.hygiene if (args.hygiene and args.hygiene.exists()) else (args.work_dir / "corpus_hygiene.json" if (args.work_dir / "corpus_hygiene.json").exists() else None)
    hygiene = read_json(hygiene_p) if hygiene_p else None

    errors = validate_entries(consensus, gates_obj, workorder, hygiene=hygiene)
    hard = [e for e in errors if e.get("severity") == "error"]

    if args.auto_fix:
        fixed = auto_reject_fix(consensus, errors)
        errors_after = validate_entries(fixed, gates_obj, workorder, hygiene=hygiene)
        hard_after = [e for e in errors_after if e.get("severity") == "error"]
        fixed = finalize_entries(fixed)
        errors_out = errors + [
            {**e, "phase": "after_auto_fix"} for e in errors_after if e.get("severity") == "error"
        ]
        hard = hard_after
        ok = len(hard_after) == 0
        auto_fix_applied = True
    else:
        fixed = finalize_entries(consensus)
        errors_out = errors
        ok = len(hard) == 0
        auto_fix_applied = False

    # Strip heavy internal copies from errors list
    clean_errors = []
    for e in errors_out:
        ce = dict(e)
        if isinstance(ce.get("entry"), dict):
            ce["entry"] = {k: v for k, v in ce["entry"].items() if not str(k).startswith("_")}
        clean_errors.append(ce)

    out = {
        "ok": ok,
        "n_entries": len(consensus),
        "errors": clean_errors,
        "n_hard_errors": len(hard),
        "conditional_consensus": fixed,
        "auto_fix_applied": auto_fix_applied,
        "rule": (
            "true_agreement/true_contradiction require comparable/comparable_in_subset on required_gate_dimensions; "
            "both_unreported on an explicitly required dimension blocks elevation; cross-doc classes require >=2 papers; "
            "citation_distortion requires dual-document locators."
        ),
    }
    out_path = args.work_dir / "consensus_validation.json"
    write_json(out_path, out)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "ok": out["ok"],
                "n_hard_errors": out["n_hard_errors"],
                "n_warnings": len([e for e in clean_errors if e.get("severity") == "warning"]),
                "errors_preview": [
                    {
                        "question_id": e.get("question_id"),
                        "type": e.get("type"),
                        "detail": str(e.get("detail") or "")[:180],
                    }
                    for e in hard[:3]
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
