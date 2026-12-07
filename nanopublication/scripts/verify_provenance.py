#!/usr/bin/env python3
"""Deterministic provenance, quote-grounding, and numeric-grounding verifier against paragraph_map.json."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    default_work_dir,
    emptyish,
    ensure_dir,
    load_nanopubs_any,
    normalize_str,
    read_json,
    write_json,
)

_NORM_TRANS = str.maketrans(
    {
        "–": "-",
        "—": "-",
        "−": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "µ": "u",
        "μ": "u",
        "℃": "c",
        "°": " ",
        "\u00a0": " ",
    }
)

_STOPWORDS = {
    "the",
    "a",
    "an",
    "of",
    "in",
    "on",
    "at",
    "to",
    "for",
    "and",
    "or",
    "by",
    "with",
    "from",
    "as",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "that",
    "this",
    "these",
    "those",
    "it",
    "its",
}


def _norm_text(s: str) -> str:
    s = s.translate(_NORM_TRANS).lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff.%+/-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _content_tokens(s: str) -> Set[str]:
    toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]", _norm_text(s))
    return {t for t in toks if t not in _STOPWORDS and (len(t) >= 2 or t.isdigit() or "\u4e00" <= t <= "\u9fff")}


_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_COMPOUND_WORD_NUM_RE = re.compile(
    r"\b(" + "|".join(_TENS.keys()) + r")(?:[\s-]+(" + "|".join(k for k in _ONES if 1 <= _ONES[k] <= 9) + r"))?\b",
    re.I,
)
_SINGLE_WORD_NUM_RE = re.compile(r"\b(" + "|".join(_ONES.keys()) + r")\b", re.I)


def _extract_numbers(text: str) -> Set[float]:
    nums: Set[float] = set()
    clean = text.translate(_NORM_TRANS)
    for m in re.finditer(r"(?<![A-Za-z0-9_])([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|[+-]?\d+(?:\.\d+)?)(\s*%)?", clean):
        raw = m.group(1).replace(",", "").lstrip("+")
        try:
            v = float(raw)
        except ValueError:
            continue
        nums.add(v)
        nums.add(abs(v))
        if m.group(2):
            nums.add(round(v / 100.0, 10))
            nums.add(round(abs(v) / 100.0, 10))
        elif 0.0 < abs(v) <= 1.0:
            nums.add(round(abs(v) * 100.0, 10))
    # Parse spelled-out English numbers (e.g., APA sentence-initial "Forty-eight participants")
    low = clean.lower()
    for m in _COMPOUND_WORD_NUM_RE.finditer(low):
        val = _TENS[m.group(1)] + (_ONES[m.group(2)] if m.group(2) else 0)
        nums.add(float(val))
    for m in _SINGLE_WORD_NUM_RE.finditer(low):
        nums.add(float(_ONES[m.group(1)]))
    return nums


def _num_in_set(target: float, pool: Set[float]) -> bool:
    tol = max(1e-5, abs(target) * 1e-3)
    return any(abs(target - c) <= tol or abs(abs(target) - abs(c)) <= tol for c in pool)


def _build_lookup(para_map: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], Dict[str, List[str]]]:
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    pid_to_docs: Dict[str, List[str]] = {}
    if isinstance(para_map.get("by_document"), dict):
        for doc_id, pdict in para_map["by_document"].items():
            if not isinstance(pdict, dict):
                continue
            by_doc[doc_id] = dict(pdict)
            for pid in pdict.keys():
                pid_to_docs.setdefault(pid, []).append(doc_id)
        return by_doc, pid_to_docs

    docs_obj = para_map.get("documents")
    if isinstance(docs_obj, dict):
        for doc_id, rec in docs_obj.items():
            bucket = by_doc.setdefault(doc_id, {})
            for p in (rec.get("paragraphs") or []) if isinstance(rec, dict) else []:
                pid = str(p.get("paragraph_id") or "")
                if pid:
                    bucket[pid] = p
                    pid_to_docs.setdefault(pid, []).append(doc_id)
    elif isinstance(docs_obj, list):
        for rec in docs_obj:
            if not isinstance(rec, dict):
                continue
            doc_id = rec.get("source_document_id")
            if not doc_id:
                continue
            bucket = by_doc.setdefault(doc_id, {})
            for p in rec.get("paragraphs") or []:
                pid = str(p.get("paragraph_id") or "")
                if pid:
                    bucket[pid] = p
                    pid_to_docs.setdefault(pid, []).append(doc_id)
    return by_doc, pid_to_docs


def _check_evidence_grounded(evidence: str, para_text: str) -> Tuple[bool, float, str]:
    norm_p = _norm_text(para_text)
    if not norm_p:
        return False, 0.0, "empty_paragraph"
    chunks = [c.strip() for c in re.split(r"\.{2,}|…", evidence.strip()) if len(c.strip()) >= 4]
    if not chunks:
        chunks = [evidence.strip()]
    matched = sum(1 for ch in chunks if _norm_text(ch) in norm_p)
    if matched == len(chunks):
        return True, 1.0, "exact_substring"
    etoks = _content_tokens(evidence)
    if not etoks:
        return True, 1.0, "short_text"
    ptoks = _content_tokens(para_text)
    overlap = len(etoks & ptoks) / max(1, len(etoks))
    return (overlap >= 0.55), round(overlap, 3), "token_overlap"


def _has_flag(np: Dict[str, Any], code: str) -> bool:
    return any(isinstance(f, dict) and f.get("code") == code and f.get("hit") for f in (np.get("quality_flags") or []))


def verify(nanopubs: List[Dict[str, Any]], para_map: Dict[str, Any]) -> Dict[str, Any]:
    by_doc, pid_to_docs = _build_lookup(para_map)
    known_docs = set(by_doc.keys())
    issues: List[Dict[str, Any]] = []

    locator_present = 0
    id_verified = 0
    evidence_checked = 0
    evidence_grounded = 0
    numeric_checked = 0
    numeric_verified = 0

    for idx, np in enumerate(nanopubs):
        nid = np.get("nanopub_id") or f"idx_{idx}"
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        doc_id = str(loc.get("source_document_id") or "").strip()
        pid = str(loc.get("paragraph_id") or "").strip()

        # Deliberately incomplete / missing-source records are handled by missing_source flag
        if emptyish(doc_id) or emptyish(pid):
            if not _has_flag(np, "missing_source"):
                issues.append(
                    {
                        "index": idx,
                        "nanopub_id": nid,
                        "type": "missing_locator_unflagged",
                        "severity": "warning",
                        "detail": "locator missing source_document_id or paragraph_id.",
                    }
                )
            continue

        locator_present += 1
        if doc_id not in known_docs:
            issues.append(
                {
                    "index": idx,
                    "nanopub_id": nid,
                    "source_document_id": doc_id,
                    "paragraph_id": pid,
                    "type": "unknown_document_id",
                    "severity": "error",
                    "detail": f"source_document_id {doc_id!r} not in paragraph_map (known: {sorted(known_docs)}).",
                }
            )
            continue

        para_rec = by_doc[doc_id].get(pid)
        if para_rec is None and ":" in pid:
            bare = pid.split(":", 1)[1]
            if bare in by_doc[doc_id]:
                para_rec = by_doc[doc_id][bare]
                issues.append(
                    {
                        "index": idx,
                        "nanopub_id": nid,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "paragraph_id_prefix_mismatch",
                        "severity": "warning",
                        "detail": f"Used {pid!r}, but native paragraph_id is {bare!r}.",
                    }
                )

        if para_rec is None:
            owners = pid_to_docs.get(pid, [])
            err_type = "cross_document_paragraph_mismatch" if (owners and doc_id not in owners) else "unknown_paragraph_id"
            issues.append(
                {
                    "index": idx,
                    "nanopub_id": nid,
                    "source_document_id": doc_id,
                    "paragraph_id": pid,
                    "type": err_type,
                    "severity": "error",
                    "detail": (
                        f"paragraph_id {pid!r} belongs to {owners}, not {doc_id!r}."
                        if err_type == "cross_document_paragraph_mismatch"
                        else f"paragraph_id {pid!r} not found in document {doc_id!r}."
                    ),
                }
            )
            continue

        id_verified += 1
        para_text = str(para_rec.get("text") or "")
        if para_rec.get("source") == "placeholder" or not para_text.strip():
            continue

        evid = str(np.get("minimal_evidence") or "").strip()
        if evid and not emptyish(evid):
            evidence_checked += 1
            ok_e, score, method = _check_evidence_grounded(evid, para_text)
            if ok_e:
                evidence_grounded += 1
            else:
                issues.append(
                    {
                        "index": idx,
                        "nanopub_id": nid,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "evidence_not_grounded_in_paragraph",
                        "severity": "warning",
                        "overlap_score": score,
                        "method": method,
                        "detail": f"minimal_evidence did not ground in {pid!r} (overlap={score}).",
                    }
                )

        # For confidence='reported' without conflict/insufficient flags, check numeric grounding
        conf = normalize_str(np.get("confidence"))
        if conf == "reported" and not _has_flag(np, "claim_evidence_conflict") and not _has_flag(np, "insufficient_evidence"):
            backed = str(np.get("evidence_backed_claim") or "")
            claim_nums = {x for x in _extract_numbers(backed) if abs(x) >= 2 or (0 < abs(x) < 1)}
            if claim_nums:
                numeric_checked += 1
                source_nums = _extract_numbers(para_text + " " + evid)
                missing_nums = [x for x in sorted(claim_nums) if not _num_in_set(x, source_nums)]
                if not missing_nums:
                    numeric_verified += 1
                else:
                    issues.append(
                        {
                            "index": idx,
                            "nanopub_id": nid,
                            "source_document_id": doc_id,
                            "paragraph_id": pid,
                            "type": "reported_numeric_not_in_paragraph",
                            "severity": "error",
                            "missing_numbers": missing_nums,
                            "detail": (
                                f"evidence_backed_claim (confidence=reported) contains numbers {missing_nums} "
                                f"not present in minimal_evidence or paragraph {pid!r}."
                            ),
                        }
                    )

    hard_errors = [i for i in issues if i.get("severity") == "error"]
    warnings = [i for i in issues if i.get("severity") == "warning"]
    rate = round(id_verified / locator_present, 4) if locator_present else 1.0

    return {
        "ok": len(hard_errors) == 0,
        "summary": {
            "total_nanopubs": len(nanopubs),
            "locator_present": locator_present,
            "id_verified": id_verified,
            "evidence_checked": evidence_checked,
            "evidence_grounded": evidence_grounded,
            "numeric_checked": numeric_checked,
            "numeric_verified": numeric_verified,
            "id_grounding_rate": rate,
            "n_errors": len(hard_errors),
            "n_warnings": len(warnings),
        },
        "issues": issues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify nanopub provenance and evidence grounding")
    ap.add_argument("--nanopubs", type=Path, required=True, help="Nanopubs JSON file or shard directory")
    ap.add_argument("--paragraph-map", type=Path, default=None, help="Defaults to work-dir/paragraph_map.json")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_path.exists():
        out = {
            "ok": False,
            "summary": {"n_errors": 1, "n_warnings": 0},
            "issues": [{"type": "missing_paragraph_map", "severity": "error", "detail": f"Not found: {pmap_path}"}],
        }
        write_json(args.work_dir / "provenance_verification.json", out)
        print(json.dumps(out["summary"], ensure_ascii=False))
        return 1

    nanopubs, _ = load_nanopubs_any(args.nanopubs)
    para_map = read_json(pmap_path)
    report = verify(nanopubs, para_map)
    out_path = args.work_dir / "provenance_verification.json"
    write_json(out_path, report)
    print(json.dumps({"wrote": str(out_path), "ok": report["ok"], **report["summary"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
