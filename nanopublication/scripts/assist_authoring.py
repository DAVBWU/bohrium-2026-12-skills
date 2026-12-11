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
    load_nanopubs_any,
    load_relation_vocab,
    normalize_str,
    read_json,
    write_json,
)

# Synonym canonicalization so natural LLM verb choices never trigger validate_result exit code 2
_RELATION_SYNONYMS: Dict[str, str] = {
    "reduces": "decreases",
    "reduced": "decreases",
    "lowers": "decreases",
    "attenuates": "decreases",
    "diminishes": "decreases",
    "elevates": "increases",
    "raises": "increases",
    "enhances": "increases",
    "boosts": "increases",
    "amplifies": "increases",
    "shows": "reports",
    "finds": "reports",
    "observes": "reports",
    "demonstrates": "reports",
    "reveals": "reports",
    "indicates": "reports",
    "links": "associated_with",
    "relates_to": "associated_with",
    "linked_to": "associated_with",
    "blocks": "inhibits",
    "suppresses": "inhibits",
    "induces": "causes",
    "drives": "causes",
    "triggers": "causes",
    "beats": "outperforms",
    "surpasses": "outperforms",
    "exceeds": "outperforms",
    "challenges": "critiques",
    "questions": "critiques",
    "limits": "demonstrates_limitation_of",
    "proposes": "proposes_framework",
    "introduces": "proposes_framework",
    "uses": "measures",
    "employs": "measures",
    "evaluates": "measures",
    "quantifies": "measures",
    "confirms": "supports",
    "corroborates": "supports",
    "replicates": "supports",
    "disagrees_with": "contradicts",
    "conflicts_with": "contradicts",
    "refutes": "contradicts",
}

_ST_SYNONYMS = {
    "finding": "own_finding",
    "primary": "own_finding",
    "own": "own_finding",
    "citation": "citation_of_others",
    "cited": "citation_of_others",
    "prior": "citation_of_others",
    "hypothesis": "speculation",
    "speculative": "speculation",
}

_EV_SYNONYMS = {
    "direct": "direct_evidence",
    "empirical": "direct_evidence",
    "indirect": "inferred",
    "indirect_evidence": "inferred",
}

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
    elif rel_explicit and rel_explicit in _RELATION_SYNONYMS and (not vocab_ids or _RELATION_SYNONYMS[rel_explicit] in vocab_ids):
        rel_type = _RELATION_SYNONYMS[rel_explicit]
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


def normalize_draft_nanopubs(
    nanopubs: List[Dict[str, Any]],
    case_id: str,
    vocab: Dict[str, Any],
    doc_sources: Optional[Dict[str, Dict[str, str]]] = None,
    para_map: Optional[Dict[str, Any]] = None,
    default_source: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Universal draft normalizer & auto-hydrator: maps aliases/synonyms and fills boilerplate so DeepSeek never hits exit-2 retries."""
    vocab_ids = {normalize_str(x): x for x in (vocab.get("ids") or [])}
    defaults = dict(vocab.get("defaults") or {})
    doc_sources = doc_sources or {}
    default_source = default_source or {}
    by_doc = (para_map or {}).get("by_document") if isinstance(para_map, dict) else {}
    remapped_count = 0
    out: List[Dict[str, Any]] = []

    for idx, raw_np in enumerate(nanopubs or [], start=1):
        if not isinstance(raw_np, dict):
            continue
        np = dict(raw_np)
        # Field aliases
        if not np.get("author_claim") and np.get("claim"):
            np["author_claim"] = str(np["claim"])
        if not np.get("minimal_evidence") and (np.get("evidence") or np.get("quote")):
            np["minimal_evidence"] = str(np.get("evidence") or np.get("quote"))
        if not np.get("evidence_backed_claim") and np.get("author_claim"):
            np["evidence_backed_claim"] = str(np["author_claim"])
        if not np.get("claim_scope") and np.get("scope"):
            np["claim_scope"] = str(np["scope"])
        np.setdefault("claim_scope", "unreported")

        # Relation synonym canonicalization
        raw_rel = str(np.get("relation_type") or "").strip()
        rl = normalize_str(raw_rel)
        if rl in vocab_ids:
            np["relation_type"] = vocab_ids[rl]
        elif rl in _RELATION_SYNONYMS and _RELATION_SYNONYMS[rl] in vocab_ids:
            np["raw_relation_type"] = raw_rel
            np["relation_type"] = vocab_ids[_RELATION_SYNONYMS[rl]]
            remapped_count += 1
        elif not rl:
            inferred_rel, _ = infer_relation_from_text(str(np.get("author_claim") or ""), set(vocab_ids.values()))
            np["relation_type"] = inferred_rel
        else:
            np["raw_relation_type"] = raw_rel
            np["relation_type"] = "unknown"
            remapped_count += 1

        if not np.get("relation_direction") or np["relation_direction"] not in {"subject_to_object", "object_to_subject", "bidirectional", "undirected", "unknown"}:
            np["relation_direction"] = defaults.get(np["relation_type"], "subject_to_object")

        # Enum aliases
        st = normalize_str(np.get("statement_type"))
        if st in _ST_SYNONYMS:
            np["statement_type"] = _ST_SYNONYMS[st]
        elif st not in {"own_finding", "citation_of_others", "speculation"}:
            np["statement_type"] = "own_finding"

        ev_t = normalize_str(np.get("evidence_type"))
        if ev_t in _EV_SYNONYMS:
            np["evidence_type"] = _EV_SYNONYMS[ev_t]
        elif ev_t not in {"direct_evidence", "inferred"}:
            np["evidence_type"] = "inferred" if np["statement_type"] == "speculation" else "direct_evidence"

        conf = normalize_str(np.get("confidence"))
        if conf not in {"reported", "inferred", "unreported", "insufficient"}:
            np["confidence"] = "inferred" if np["evidence_type"] == "inferred" else ("insufficient" if not np.get("minimal_evidence") else "reported")
        if np["evidence_type"] == "inferred" and np["confidence"] == "reported":
            np["confidence"] = "inferred"

        # Locator auto-hydration from flat keys + paragraph_map.json
        loc = dict(np["locator"]) if isinstance(np.get("locator"), dict) else {}
        doc_id = str(loc.get("source_document_id") or loc.get("source_id") or np.get("source_document_id") or np.get("source_id") or "unreported")
        pid = str(loc.get("paragraph_id") or np.get("paragraph_id") or "unreported")
        p_rec = (by_doc.get(doc_id) or {}).get(pid) if isinstance(by_doc, dict) else None
        loc["source_document_id"] = doc_id
        loc["paragraph_id"] = pid
        loc["page"] = str(loc.get("page") or np.get("page") or (p_rec.get("page") if isinstance(p_rec, dict) and p_rec.get("page") else None) or "unreported")
        loc["figure_or_table"] = str(loc.get("figure_or_table") or np.get("figure_or_table") or (p_rec.get("figure_or_table") if isinstance(p_rec, dict) and p_rec.get("figure_or_table") else None) or "unreported")
        loc["formula_or_equation"] = str(loc.get("formula_or_equation") or np.get("formula_or_equation") or "unreported")
        np["locator"] = loc

        # Source metadata auto-hydration strictly per source_document_id (field-by-field priority: item -> doc_sources[doc_id] -> top-level default_source)
        src = dict(np["source"]) if isinstance(np.get("source"), dict) else {}
        ds_doc = doc_sources.get(doc_id) if isinstance(doc_sources.get(doc_id), dict) else {}
        for sk in ("paper", "authors", "year", "version", "identifier"):
            cur_v = str(src.get(sk) or "").strip()
            if not cur_v or cur_v.lower() == "unreported":
                cand_doc = str(ds_doc.get(sk) or "").strip()
                cand_def = str(default_source.get(sk) or "").strip()
                if cand_doc and cand_doc.lower() != "unreported":
                    src[sk] = cand_doc
                elif cand_def and cand_def.lower() != "unreported":
                    src[sk] = cand_def
                else:
                    src[sk] = "unreported"
        np["source"] = src

        # Core defaults (prevent validate_result.py exit-code-2 loops on omitted/empty boilerplate or duplicate shard IDs)
        np.setdefault("author_claim", "")
        if not np.get("evidence_backed_claim"):
            np["evidence_backed_claim"] = str(np.get("author_claim") or "")
        if "minimal_evidence" not in np or np.get("minimal_evidence") is None:
            np["minimal_evidence"] = ""
        if not str(np.get("nanopub_id") or "").strip():
            np["nanopub_id"] = f"{case_id}:np{idx:03d}"
        if not str(np.get("subject") or "").strip() or not str(np.get("object") or "").strip():
            s_def, o_def = _split_subject_object(str(np.get("author_claim") or ""), None)
            if not str(np.get("subject") or "").strip():
                np["subject"] = s_def
            if not str(np.get("object") or "").strip():
                np["object"] = o_def
        cov = np.get("claim_overbroad")
        if not isinstance(cov, dict):
            val = str(cov) if str(cov) in {"yes", "no", "unknowable"} else "no"
            np["claim_overbroad"] = {"value": val, "reason": "Normalized draft; audited by quality_check.py."}
        if not str(np.get("confidence_rationale") or "").strip():
            np["confidence_rationale"] = f"Grounded via {np['evidence_type']} ({np['confidence']})."
        if not isinstance(np.get("quality_flags"), list):
            np["quality_flags"] = []
        out.append(np)

    # Auto-disambiguate duplicate nanopub_ids across sharded draft files
    seen_ids: Dict[str, int] = {}
    for item in out:
        nid = str(item.get("nanopub_id") or "")
        if nid in seen_ids:
            seen_ids[nid] += 1
            item["nanopub_id"] = f"{nid}_dup{seen_ids[nid]}"
        else:
            seen_ids[nid] = 1
    return out, remapped_count


def main() -> int:
    ap = argparse.ArgumentParser(description="Expand compact notes OR normalize draft nanopubs with synonym/source auto-hydration")
    ap.add_argument("--notes", type=Path, default=None, help="Compact notes JSON ({case_id, source, notes: [...]})")
    ap.add_argument("--normalize", type=Path, default=None, help="Draft nanopubs file or shard directory to normalize & auto-hydrate")
    ap.add_argument("--case", type=Path, default=None, help="Optional case.json to supply default case_id")
    ap.add_argument("--case-id", default="", help="Optional case_id override")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="nanopubs_draft.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    case_id = str(args.case_id or "").strip()
    if not case_id and args.case and args.case.exists():
        cobj = read_json(args.case)
        if isinstance(cobj, dict):
            case_id = str(cobj.get("case_id") or cobj.get("id") or "")

    vocab = load_relation_vocab()
    doc_sources = read_json(args.work_dir / "document_sources.json") if (args.work_dir / "document_sources.json").exists() else {}
    para_map = read_json(args.work_dir / "paragraph_map.json") if (args.work_dir / "paragraph_map.json").exists() else {}

    if args.normalize:
        raw_nps, wrapper = load_nanopubs_any(args.normalize)
        case_id = case_id or str(wrapper.get("case_id") or "case")
        default_src = wrapper.get("source") if isinstance(wrapper.get("source"), dict) else {}
        norm_nps, n_remap = normalize_draft_nanopubs(raw_nps, case_id, vocab, doc_sources=doc_sources, para_map=para_map, default_source=default_src)
        out_path = args.work_dir / args.out_name
        write_json(out_path, {"case_id": case_id, "nanopubs": norm_nps, "normalized_via": "scripts/assist_authoring.py"})
        print(json.dumps({"wrote": str(out_path), "n_normalized": len(norm_nps), "n_relations_remapped": n_remap}, ensure_ascii=False))
        return 0

    if not args.notes:
        raise SystemExit("Provide either --notes or --normalize")

    raw = read_json(args.notes)
    notes = raw if isinstance(raw, list) else (raw.get("notes") or raw.get("items") or raw.get("nanopubs") or [])
    default_source = raw.get("source") if isinstance(raw, dict) and isinstance(raw.get("source"), dict) else {}
    case_id = (raw.get("case_id") if isinstance(raw, dict) else None) or case_id or "case"

    expanded = [expand_note(n, i, case_id, default_source, vocab) for i, n in enumerate(notes, start=1) if isinstance(n, dict)]
    # Run universal normalizer on expanded notes too so doc_sources, page, synonyms & inferred guard always apply!
    expanded, _ = normalize_draft_nanopubs(expanded, case_id, vocab, doc_sources=doc_sources, para_map=para_map, default_source=default_source)
    out_obj = {"case_id": case_id, "nanopubs": expanded, "authored_via": "scripts/assist_authoring.py"}
    out_path = args.work_dir / args.out_name
    write_json(out_path, out_obj)
    print(json.dumps({"wrote": str(out_path), "n_expanded": len(expanded)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
