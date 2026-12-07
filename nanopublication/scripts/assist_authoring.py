#!/usr/bin/env python3
"""Low-friction authoring helper: expands compact reading notes into schema-ready atomic nanopubs.

Accepts lightweight notes containing as little as {claim, evidence, source_document_id, paragraph_id}
plus document-level source metadata, infers controlled relation_type/direction, epistemic_profile,
discourse_role, assertion_paradigm, and marks unmapped novel concepts without forcing external URIs.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    compute_nanopub_hash,
    default_work_dir,
    ensure_dir,
    extract_epistemic_profile,
    infer_assertion_paradigm,
    infer_discourse_role,
    load_relation_vocab,
    normalize_str,
    read_json,
    write_json,
)

# Ordered predicate inference rules matching vocab/relation_types.yaml (domain-agnostic)
_RELATION_RULES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:propos\w*\s+(?:a\s+)?(?:framework|model|taxonomy|method)|introduc\w*\s+(?:a\s+)?(?:framework|model))\b", re.I), "proposes_framework"),
    (re.compile(r"\b(?:critiqu\w*|challeng\w*|problematiz\w*|question(?:s|ed)?\s+the\s+assumption)\b", re.I), "critiques"),
    (re.compile(r"\b(?:reinterpret\w*|refram\w*|reconceptualiz\w*)\b", re.I), "reinterprets"),
    (re.compile(r"\b(?:argues?\s+(?:for|that)|contends?\s+that|maintains?\s+that|posits?\s+that)\b", re.I), "argues_for"),
    (re.compile(r"\b(?:fail(?:s|ed)?\s+to\s+generalize|limitation\s+of|restricted\s+to|confined\s+to|does\s+not\s+hold\s+for)\b", re.I), "demonstrates_limitation_of"),
    (re.compile(r"\b(?:contradict\w*|conflicts?\s+with|disagree\w*\s+with)\b", re.I), "contradicts"),
    (re.compile(r"\b(?:contrasts?\s+with|diverges?\s+from|differs?\s+from)\b", re.I), "contrasts_with"),
    (re.compile(r"\b(?:according\s+to|previously\s+reported|et\s+al\.?\s+reported)\b", re.I), "cites"),
    (re.compile(r"\b(?:outperform\w*|surpass\w*|exceed(?:s|ed)?)\b", re.I), "outperforms"),
    (re.compile(r"\b(?:underperform\w*)\b", re.I), "underperforms"),
    (re.compile(r"\b(?:inhibit\w*|block(?:s|ed)?|suppress\w*)\b", re.I), "inhibits"),
    (re.compile(r"\b(?:activat\w*|stimulat\w*)\b", re.I), "activates"),
    (re.compile(r"\b(?:improv\w*|ameliorat\w*|restor\w*)\b", re.I), "improves"),
    (re.compile(r"\b(?:increas\w*|elevat\w*|upregulat\w*|rais(?:es|ed)?|enhanc\w*)\b", re.I), "increases"),
    (re.compile(r"\b(?:decreas\w*|reduc\w*|lower(?:s|ed)?|downregulat\w*|attenuat\w*)\b", re.I), "decreases"),
    (re.compile(r"\b(?:caus(?:es|ed)|induc(?:es|ed)|leads?\s+to|results?\s+in)\b", re.I), "causes"),
    (re.compile(r"\b(?:correlat\w*)\b", re.I), "correlates_with"),
    (re.compile(r"\b(?:associat\w*|link(?:s|ed)?\s+(?:to|with))\b", re.I), "associated_with"),
    (re.compile(r"\b(?:predict\w*)\b", re.I), "predicts"),
    (re.compile(r"\b(?:treats?|treated)\b", re.I), "treats"),
    (re.compile(r"\b(?:measur\w*)\b", re.I), "measures"),
    (re.compile(r"\b(?:supports?|consistent\s+with)\b", re.I), "supports"),
    (re.compile(r"\b(?:compar(?:es|ed))\b", re.I), "compares"),
]


def infer_relation_from_text(text: str, vocab_ids: set) -> Tuple[str, Optional[re.Match]]:
    for rx, rel_id in _RELATION_RULES:
        m = rx.search(text or "")
        if m and (not vocab_ids or rel_id in vocab_ids):
            return rel_id, m
    return ("reports" if (not vocab_ids or "reports" in vocab_ids) else "unknown"), None


def _split_subject_object(claim: str, match: Optional[re.Match]) -> Tuple[str, str]:
    c = (claim or "").strip().rstrip(".")
    if match:
        left = c[: match.start()].strip(" ,;:")
        right = c[match.end() :].strip(" ,;:")
        if left and right:
            return left[:120], right[:180]
    parts = re.split(r"\s+(?:is|are|was|were|shows?|showed|demonstrates?|found)\s+", c, maxsplit=1, flags=re.I)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip()[:120], parts[1].strip()[:180]
    return (c[:80] or "unreported"), (c[:160] or "unreported")


def expand_note(
    note: Dict[str, Any],
    idx: int,
    case_id: str,
    default_source: Dict[str, Any],
    vocab: Dict[str, Any],
) -> Dict[str, Any]:
    vocab_ids = set(vocab.get("ids") or [])
    defaults = dict(vocab.get("defaults") or {})

    author_claim = str(note.get("author_claim") or note.get("claim") or "").strip()
    evidence = str(note.get("minimal_evidence") or note.get("evidence") or "").strip()
    backed = str(note.get("evidence_backed_claim") or author_claim).strip()
    scope = str(note.get("claim_scope") or note.get("scope") or "unreported").strip()

    rel_explicit = normalize_str(note.get("relation_type"))
    match_obj = None
    if rel_explicit and (not vocab_ids or rel_explicit in vocab_ids):
        rel_type = rel_explicit
    else:
        rel_type, match_obj = infer_relation_from_text(author_claim, vocab_ids)

    rel_dir = str(note.get("relation_direction") or defaults.get(rel_type) or "subject_to_object")
    subj_default, obj_default = _split_subject_object(author_claim, match_obj)
    subject = str(note.get("subject") or subj_default).strip()
    obj = str(note.get("object") or obj_default).strip()

    # Statement type inference
    st = normalize_str(note.get("statement_type"))
    if st not in {"own_finding", "citation_of_others", "speculation"}:
        if rel_type == "cites" or re.search(r"\b(?:et\s+al\.?|previously\s+reported|according\s+to)\b", author_claim, re.I):
            st = "citation_of_others"
        elif re.search(r"\b(?:may\s+further|could\s+potentially|future\s+work|hypothes)\b", author_claim, re.I):
            st = "speculation"
        else:
            st = "own_finding"

    ev_type = str(note.get("evidence_type") or ("inferred" if st == "speculation" else "direct_evidence"))
    conf = str(note.get("confidence") or ("insufficient" if not evidence else ("inferred" if ev_type == "inferred" else "reported")))

    loc_in = note.get("locator") if isinstance(note.get("locator"), dict) else {}
    locator = {
        "source_document_id": str(loc_in.get("source_document_id") or note.get("source_document_id") or "unreported"),
        "paragraph_id": str(loc_in.get("paragraph_id") or note.get("paragraph_id") or "unreported"),
        "page": str(loc_in.get("page") or note.get("page") or "unreported"),
        "figure_or_table": str(loc_in.get("figure_or_table") or note.get("figure_or_table") or "unreported"),
        "formula_or_equation": str(loc_in.get("formula_or_equation") or note.get("formula_or_equation") or "unreported"),
    }

    src_in = note.get("source") if isinstance(note.get("source"), dict) else {}
    source = {
        "paper": str(src_in.get("paper") or default_source.get("paper") or "unreported"),
        "authors": str(src_in.get("authors") or default_source.get("authors") or "unreported"),
        "year": str(src_in.get("year") or default_source.get("year") or "unreported"),
        "version": str(src_in.get("version") or default_source.get("version") or "unreported"),
        "identifier": str(src_in.get("identifier") or default_source.get("identifier") or "unreported"),
    }

    cov = note.get("claim_overbroad")
    if not isinstance(cov, dict):
        cov = {"value": str(cov) if cov in {"yes", "no", "unknowable"} else "no", "reason": "Drafted via assist_authoring; re-evaluated by quality_check.py."}

    ep = extract_epistemic_profile(author_claim, evidence)

    # Lightweight ontology alignment slot: preserves novel terms honestly instead of forcing fabricated URIs
    ont_in = note.get("ontology_alignment") if isinstance(note.get("ontology_alignment"), dict) else {}
    ontology_alignment = {
        "subject_status": ont_in.get("subject_status") or ("mapped" if ont_in.get("subject_uri") else "unmapped_novel_term"),
        "subject_uri": ont_in.get("subject_uri"),
        "object_status": ont_in.get("object_status") or ("mapped" if ont_in.get("object_uri") else "unmapped_novel_term"),
        "object_uri": ont_in.get("object_uri"),
    }

    item: Dict[str, Any] = {
        "nanopub_id": str(note.get("nanopub_id") or f"{case_id}:np{idx:03d}"),
        "author_claim": author_claim,
        "evidence_backed_claim": backed,
        "claim_scope": scope,
        "claim_overbroad": cov,
        "statement_type": st,
        "subject": subject,
        "object": obj,
        "relation_type": rel_type,
        "relation_direction": rel_dir,
        "minimal_evidence": evidence,
        "evidence_type": ev_type,
        "locator": locator,
        "source": source,
        "confidence": conf,
        "confidence_rationale": str(
            note.get("confidence_rationale")
            or f"Auto-expanded from reading note ({ev_type}; modality={ep['modality_strength']})."
        ),
        "epistemic_profile": ep,
        "ontology_alignment": ontology_alignment,
        "quality_flags": [],
    }
    if note.get("discourse_role"):
        item["discourse_role"] = note["discourse_role"]
    if note.get("assertion_paradigm"):
        item["assertion_paradigm"] = note["assertion_paradigm"]
    if note.get("premise"):
        item["premise"] = note["premise"]
    if note.get("interpretive_frame"):
        item["interpretive_frame"] = note["interpretive_frame"]
    if isinstance(note.get("links"), list):
        item["links"] = note["links"]

    item["discourse_role"] = infer_discourse_role(item)
    item["assertion_paradigm"] = infer_assertion_paradigm(item)
    item["content_hash"] = compute_nanopub_hash(item)
    return item


def main() -> int:
    ap = argparse.ArgumentParser(description="Expand compact reading notes into full atomic nanopublications")
    ap.add_argument("--notes", type=Path, required=True, help="Compact notes JSON ({case_id, source, notes: [...]})")
    ap.add_argument("--case", type=Path, default=None, help="Optional case.json to supply default case_id")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="nanopubs_draft.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    raw = read_json(args.notes)
    notes = raw if isinstance(raw, list) else (raw.get("notes") or raw.get("items") or raw.get("nanopubs") or [])
    default_source = raw.get("source") if isinstance(raw, dict) and isinstance(raw.get("source"), dict) else {}
    case_id = (raw.get("case_id") if isinstance(raw, dict) else None) or ""
    if not case_id and args.case and args.case.exists():
        cobj = read_json(args.case)
        if isinstance(cobj, dict):
            case_id = str(cobj.get("case_id") or cobj.get("id") or "")
    case_id = case_id or "case"

    vocab = load_relation_vocab()
    expanded = [expand_note(n, i, case_id, default_source, vocab) for i, n in enumerate(notes, start=1) if isinstance(n, dict)]
    out_obj = {"case_id": case_id, "nanopubs": expanded, "authored_via": "scripts/assist_authoring.py"}
    out_path = args.work_dir / args.out_name
    write_json(out_path, out_obj)
    print(json.dumps({"wrote": str(out_path), "n_expanded": len(expanded)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
