#!/usr/bin/env python3
"""Deterministic provenance, quote-grounding, and numeric-grounding verifier against paragraph_map.json."""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    default_work_dir,
    ensure_dir,
    load_extractions,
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

_WORD_TO_NUM = {
    "zero": 0.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "twelve": 12.0,
    "fifteen": 15.0,
    "twenty": 20.0,
    "thirty": 30.0,
    "forty": 40.0,
    "fifty": 50.0,
    "sixty": 60.0,
    "hundred": 100.0,
}

_LOCATOR_ONLY_RE = re.compile(
    r"^(?:table|fig(?:ure)?|section|sec\.?|page|p\.?|eq(?:uation)?|appendix|line|col(?:umn)?)\b",
    re.IGNORECASE,
)


def _norm_text(s: str) -> str:
    s = s.translate(_NORM_TRANS).lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff.%+/-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _content_tokens(s: str) -> Set[str]:
    toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]", _norm_text(s))
    return {t for t in toks if t not in _STOPWORDS and (len(t) >= 2 or t.isdigit() or "\u4e00" <= t <= "\u9fff")}


_SUP_DIGITS = str.maketrans(
    {
        "⁰": "0",
        "¹": "1",
        "²": "2",
        "³": "3",
        "⁴": "4",
        "⁵": "5",
        "⁶": "6",
        "⁷": "7",
        "⁸": "8",
        "⁹": "9",
        "⁻": "-",
        "⁺": "+",
        "−": "-",
    }
)


def _normalize_sci_text(text: str) -> str:
    """Convert Unicode superscript powers of 10 (e.g. '3.5 × 10⁻⁴', '10⁵') into ASCII '10^-4'."""
    s = text.translate(_NORM_TRANS)
    s = re.sub(
        r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)",
        lambda m: "10^" + m.group(1).translate(_SUP_DIGITS),
        s,
    )
    return s


_SCI_E_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))[eE]\s*([+-]?\d+)(?![0-9_])")
_SCI_X10_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))(?![0-9_])")
_SCI_POW10_RE = re.compile(r"(?<![A-Za-z0-9_])10\s*\^\s*([+-]?\d+)(?![0-9_])")
_P_VAL_SRC_RE = re.compile(
    r"(?<![A-Za-z0-9_])p\s*(<|<=|≤|=|>|>=|≥)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))|10\s*\^\s*([+-]?\d+))",
    re.I,
)
_P_BOUND_CELL_RE = re.compile(
    r"(?:^|(?<![A-Za-z0-9_])p\s*)(<|<=|≤|>|>=|≥)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))|10\s*\^\s*([+-]?\d+))",
    re.I,
)
_EXPLICIT_P_INEQ_RE = re.compile(r"(?<![A-Za-z0-9_])p\s*(?:<|<=|≤|>|>=|≥)", re.I)
_REF_SEC_RE = re.compile(r"\b(?:references|bibliography|acknowledg)\b|(?:参考文献|致谢)", re.I)


def _parse_p_match(m: re.Match) -> Tuple[str, Optional[float]]:
    op = (m.group(1) or "").strip()
    try:
        v: Optional[float] = None
        if m.group(2):
            v = float(m.group(2))
        elif m.group(3) and m.group(4):
            v = float(f"{m.group(3)}e{m.group(4)}")
        elif m.group(5):
            exp = m.group(6) if m.group(6) is not None else m.group(7)
            v = float(m.group(5)) * (10.0 ** int(exp))
        elif m.group(8) is not None:
            v = 10.0 ** int(m.group(8))
        if v is not None and math.isfinite(v):
            return op, v
    except (ValueError, OverflowError):
        return op, None
    return op, None


def _is_p_bound_cell(cell_value: Any, field_path: str) -> bool:
    if not isinstance(cell_value, str):
        return False
    s_cell = _normalize_sci_text(cell_value).strip()
    m_c = _P_BOUND_CELL_RE.search(s_cell)
    if not m_c:
        return False
    fp_l = (field_path or "").lower()
    is_p_field = ("p_val" in fp_l) or ("pval" in fp_l) or ("significance" in fp_l)
    if not _EXPLICIT_P_INEQ_RE.search(s_cell) and not is_p_field:
        return False
    _, bound = _parse_p_match(m_c)
    return bound is not None and (0.0 < bound <= 0.5)


def _p_bound_cell_satisfied(cell_value: Any, field_path: str, para_text: str) -> bool:
    """Return True if a p-value inequality bound cell (e.g. 'p < 0.01' or 'p > 0.05') is mathematically satisfied by a reported p-value in para_text."""
    if not _is_p_bound_cell(cell_value, field_path):
        return False
    s_cell = _normalize_sci_text(str(cell_value)).strip()
    m_c = _P_BOUND_CELL_RE.search(s_cell)
    if not m_c:
        return False
    c_op, bound = _parse_p_match(m_c)
    if bound is None:
        return False
    s_para = _normalize_sci_text(para_text)
    for m_p in _P_VAL_SRC_RE.finditer(s_para):
        s_op, sp = _parse_p_match(m_p)
        if sp is None or sp < 0.0:
            continue
        if c_op == "<":
            if (s_op == "<" and sp <= bound + 1e-12) or (s_op in {"=", "<=", "≤"} and sp < bound - 1e-12):
                return True
        elif c_op in {"<=", "≤"}:
            if s_op in {"=", "<", "<=", "≤"} and sp <= bound + 1e-12:
                return True
        elif c_op == ">":
            if (s_op == ">" and sp >= bound - 1e-12) or (s_op in {"=", ">=", "≥"} and sp > bound + 1e-12):
                return True
        elif c_op in {">=", "≥"}:
            if s_op in {"=", ">", ">=", "≥"} and sp >= bound - 1e-12:
                return True
    return False


def _extract_number_sets(text: str) -> Tuple[Set[float], Set[float]]:
    """Return (raw_nums, expanded_nums) including sci-notation, APA leading-dot decimals, and % <-> fraction."""
    raw_nums: Set[float] = set()
    expanded_nums: Set[float] = set()
    clean = _normalize_sci_text(text)

    # 1. Scientific notation: 1.2e-4, -3.5E+2, 1.2e-4M (allow trailing unit letters)
    for m in _SCI_E_RE.finditer(clean):
        try:
            v = float(f"{m.group(1)}e{m.group(2)}")
            if math.isfinite(v):
                raw_nums.add(v)
                expanded_nums.add(v)
        except (ValueError, OverflowError):
            continue

    # 2. Explicit × 10^k OR flattened PDF × 10-4 / × 10+5 (without caret)
    for m in _SCI_X10_RE.finditer(clean):
        try:
            exp = m.group(2) if m.group(2) is not None else m.group(3)
            v = float(m.group(1)) * (10.0 ** int(exp))
            if math.isfinite(v):
                raw_nums.add(v)
                expanded_nums.add(v)
        except (ValueError, OverflowError):
            continue

    # 3. Bare powers of ten: 10^-4, 10^5
    for m in _SCI_POW10_RE.finditer(clean):
        try:
            v = 10.0 ** int(m.group(1))
            if math.isfinite(v):
                raw_nums.add(v)
                expanded_nums.add(v)
        except (ValueError, OverflowError):
            continue

    # Mask scientific-notation spans so mantissas/exponents never leak as standalone numbers
    clean_plain = _SCI_POW10_RE.sub(" ", _SCI_X10_RE.sub(" ", _SCI_E_RE.sub(" ", clean)))
    # 4. Standard decimals/integers (1,200.5, -3.4, 95%) AND APA leading-dot decimals (p = .001, r = -.42)
    for m in re.finditer(
        r"(?<![A-Za-z0-9_.])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?|-?\.\d+)(\s*%)?",
        clean_plain,
    ):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        raw_nums.add(v)
        expanded_nums.add(v)
        if m.group(2):
            expanded_nums.add(round(v / 100.0, 10))
        elif 0.0 < abs(v) < 1.0:
            expanded_nums.add(round(v * 100.0, 10))

    # 5. Small number words (e.g. "three times", "one hour")
    low = clean.lower()
    for w, val in _WORD_TO_NUM.items():
        if re.search(rf"\b{w}\b", low):
            raw_nums.add(val)
            expanded_nums.add(val)
    return raw_nums, expanded_nums


def _extract_numbers_from_text(text: str) -> Set[float]:
    """Extract numeric values from paragraph text (compat wrapper returning expanded set)."""
    _, expanded = _extract_number_sets(text)
    return expanded


def _parse_numeric_value(val: Any) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        s = _normalize_sci_text(val).strip().replace(",", "")
        s = re.sub(r"^(?:p\s*=\s*)", "", s, flags=re.I)
        s = re.sub(r"^[~≈<>≤≥]+\s*", "", s)
        # Handle "91.5 ± 1.2" or "91.5 +/- 1.2" -> primary measurement 91.5
        if "±" in s:
            s = s.split("±", 1)[0].strip()
        elif "+/-" in s:
            s = s.split("+/-", 1)[0].strip()
        if s.endswith("%"):
            s = s[:-1].strip()
        m_sci = re.fullmatch(r"(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))", s)
        if m_sci:
            try:
                exp = m_sci.group(2) if m_sci.group(2) is not None else m_sci.group(3)
                v = float(m_sci.group(1)) * (10.0 ** int(exp))
                return v if math.isfinite(v) else None
            except (ValueError, OverflowError):
                return None
        m_pow = re.fullmatch(r"10\s*\^\s*([+-]?\d+)", s)
        if m_pow:
            try:
                v = 10.0 ** int(m_pow.group(1))
                return v if math.isfinite(v) else None
            except (ValueError, OverflowError):
                return None
        try:
            v = float(s)
            return v if math.isfinite(v) else None
        except ValueError:
            return None
    return None


def _number_matches_any(
    target: float,
    candidates: Set[float],
    unit: Optional[str] = None,
    raw_candidates: Optional[Set[float]] = None,
    allow_diff: bool = True,
) -> bool:
    targets = {target}
    u = (unit or "").strip().lower()
    if u in {"fraction", "ratio", "proportion"} and 0.0 < abs(target) < 1.0:
        targets.add(target * 100.0)
    if u in {"%", "percent", "pct"}:
        targets.add(target / 100.0)

    def _tol(t: float) -> float:
        if abs(t) < 0.1 and t != 0.0:
            return max(1e-9, abs(t) * 0.02)
        return max(1e-3, abs(t) * 0.01)

    # Direct match with rounding tolerance (handles 91.5 vs 91.48 and small sci-notation like 1.2e-4)
    for t in targets:
        tol = _tol(t)
        for c in candidates:
            if abs(t - c) <= tol:
                return True
    # Allow simple pairwise difference ONLY on raw source numbers in the cited paragraph (never cross-paragraph!)
    diff_pool = raw_candidates if raw_candidates is not None else candidates
    if allow_diff and 2 <= len(diff_pool) <= 20:
        cand_list = list(diff_pool)
        for i in range(len(cand_list)):
            for j in range(i + 1, len(cand_list)):
                diff = abs(cand_list[i] - cand_list[j])
                for t in targets:
                    if abs(abs(t) - diff) <= _tol(t):
                        return True
    return False


def _resolve_doc_id(doc_id: Any, known_docs: Set[str]) -> Optional[str]:
    if not doc_id:
        return None
    s = str(doc_id)
    if "#" in s:
        s = s.split("#", 1)[0]
    if s in known_docs:
        return s
    low = s.lower()
    for kd in known_docs:
        if kd.lower() == low:
            return kd
    stem = Path(s).stem.lower()
    matches = [kd for kd in known_docs if Path(kd).stem.lower() == stem]
    if len(matches) == 1:
        return matches[0]
    return None


def _is_placeholder_doc(pdict: Dict[str, Dict[str, Any]]) -> bool:
    if not pdict:
        return True
    return all(
        (rec.get("source") == "placeholder") or not str(rec.get("text") or "").strip()
        for rec in pdict.values()
    )


def _build_lookup(
    para_map: Dict[str, Any],
) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], Dict[str, List[str]]]:
    """Build (by_doc[doc_id][pid] -> para_rec, pid_to_docs[pid] -> [doc_ids])."""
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

    for d in para_map.get("documents") or []:
        doc_id = d.get("source_document_id")
        if not doc_id:
            continue
        bucket = by_doc.setdefault(doc_id, {})
        for p in d.get("paragraphs") or []:
            pid = str(p.get("paragraph_id") or "")
            if pid:
                bucket[pid] = {
                    "source_document_id": doc_id,
                    "text": p.get("text", ""),
                    "source": p.get("source"),
                }
                pid_to_docs.setdefault(pid, []).append(doc_id)

    if not by_doc and isinstance(para_map.get("paragraph_id_map"), dict):
        for pid, rec in para_map["paragraph_id_map"].items():
            if not isinstance(rec, dict):
                continue
            doc_id = rec.get("source_document_id")
            if doc_id:
                by_doc.setdefault(doc_id, {})[pid] = rec
                pid_to_docs.setdefault(pid, []).append(doc_id)

    return by_doc, pid_to_docs


def _check_quote_grounded(quote: Optional[str], para_text: str) -> Tuple[bool, float, str]:
    """Return (grounded, score, method)."""
    if not quote or not str(quote).strip():
        return True, 1.0, "no_quote_supplied"
    q_str = str(quote).strip()
    if _LOCATOR_ONLY_RE.match(q_str) and len(q_str) <= 60:
        return True, 1.0, "structural_locator_tag"
    norm_para = _norm_text(para_text)
    if not norm_para:
        return False, 0.0, "empty_paragraph_text"

    # Split quote on ellipsis ('...' or '…') and check each meaningful chunk
    chunks = [c.strip() for c in re.split(r"\.{2,}|…", q_str) if len(c.strip()) >= 3]
    if not chunks:
        chunks = [q_str]

    matched_chunks = 0
    for ch in chunks:
        nc = _norm_text(ch)
        if not nc or nc in norm_para:
            matched_chunks += 1
    if matched_chunks == len(chunks):
        return True, 1.0, "exact_substring"

    # Fallback: content token overlap ratio
    q_toks = _content_tokens(q_str)
    if not q_toks:
        return True, 1.0, "short_punctuation_only"
    p_toks = _content_tokens(para_text)
    overlap = len(q_toks & p_toks) / max(1, len(q_toks))
    return (overlap >= 0.55), round(overlap, 3), "token_overlap"


def _find_char_span(quote: Optional[str], para_text: str) -> Optional[List[int]]:
    """Compute exact character offsets [start, end] for quote_or_locator inside paragraph text."""
    if not quote or not para_text:
        return None
    q_str = str(quote).strip()
    if not q_str or (_LOCATOR_ONLY_RE.match(q_str) and len(q_str) <= 60):
        return None
    pos = para_text.find(q_str)
    if pos != -1:
        return [pos, pos + len(q_str)]
    pos = para_text.lower().find(q_str.lower())
    if pos != -1:
        return [pos, pos + len(q_str)]
    # Whitespace-flexible match handles PDF intra-paragraph line wraps
    toks = [t for t in re.split(r"\s+", q_str) if t]
    if 2 <= len(toks) <= 60:
        m = re.search(r"\s+".join(re.escape(t) for t in toks), para_text, re.I)
        if m:
            return [m.start(), m.end()]
    # Fallback to longest ellipsis chunk
    chunks = sorted([c.strip() for c in re.split(r"\.{2,}|…", q_str) if len(c.strip()) >= 10], key=len, reverse=True)
    for ch in chunks:
        pos = para_text.lower().find(ch.lower())
        if pos != -1:
            return [pos, pos + len(ch)]
    return None


def verify(
    records: List[Dict[str, Any]],
    para_map: Dict[str, Any],
    consensus: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    by_doc, pid_to_docs = _build_lookup(para_map)
    known_docs = set(by_doc.keys())
    issues: List[Dict[str, Any]] = []
    cell_spans: Dict[str, List[int]] = {}
    doc_para_num_cache: Dict[str, List[Tuple[str, Set[float], Set[float]]]] = {}

    def _find_numeric_in_other_same_doc_para(doc: str, skip_pid: str, target: float, unit: Optional[str]) -> Optional[str]:
        if doc not in doc_para_num_cache:
            doc_para_num_cache[doc] = [
                (opid, *_extract_number_sets(str(orec.get("text") or "")))
                for opid, orec in (by_doc.get(doc) or {}).items()
                if isinstance(orec, dict)
                and orec.get("source") != "placeholder"
                and str(orec.get("text") or "").strip()
                and not _REF_SEC_RE.search(str(orec.get("section") or ""))
            ]
        for opid, r_nums, e_nums in doc_para_num_cache[doc]:
            if opid == skip_pid:
                continue
            # Require direct match (allow_diff=False) on cross-paragraph fallback so unrelated Methods numbers never cancel out
            if _number_matches_any(target, e_nums, unit, raw_candidates=r_nums, allow_diff=False):
                return opid
        return None

    def _find_pbound_in_other_same_doc_para(doc: str, skip_pid: str, cell_val: Any, fpath: str) -> Optional[str]:
        for opid, orec in (by_doc.get(doc) or {}).items():
            if opid == skip_pid or not isinstance(orec, dict) or orec.get("source") == "placeholder":
                continue
            if _REF_SEC_RE.search(str(orec.get("section") or "")):
                continue
            otxt = str(orec.get("text") or "")
            if otxt.strip() and _p_bound_cell_satisfied(cell_val, fpath, otxt):
                return opid
        return None

    id_verified = 0
    quote_checked = 0
    quote_grounded = 0
    numeric_checked = 0
    numeric_verified = 0

    for idx, cell in enumerate(records):
        raw_doc_id = cell.get("source_document_id")
        doc_id = _resolve_doc_id(raw_doc_id, known_docs)
        pid = cell.get("paragraph_id")
        fp = cell.get("field_path")
        conf = cell.get("confidence")

        if not doc_id:
            issues.append(
                {
                    "scope": "matrix",
                    "index": idx,
                    "field_path": fp,
                    "source_document_id": raw_doc_id,
                    "paragraph_id": pid,
                    "type": "unindexed_document_id",
                    "severity": "warning",
                    "detail": (
                        f"source_document_id {raw_doc_id!r} not indexed in paragraph_map "
                        f"(known: {sorted(known_docs)}); skipping strict paragraph check."
                    ),
                }
            )
            continue

        if _is_placeholder_doc(by_doc[doc_id]):
            issues.append(
                {
                    "scope": "matrix",
                    "index": idx,
                    "field_path": fp,
                    "source_document_id": doc_id,
                    "paragraph_id": pid,
                    "type": "unindexed_pdf_paragraph",
                    "severity": "warning",
                    "detail": (
                        f"Document {doc_id!r} has placeholder paragraphs in paragraph_map; "
                        "skipping strict paragraph/numeric check."
                    ),
                }
            )
            continue

        para_rec = by_doc[doc_id].get(str(pid)) if pid else None
        # Allow graceful match if user wrote 'doc:p001' while native map stores 'p001' (still warn)
        if para_rec is None and isinstance(pid, str) and ":" in pid:
            bare = pid.split(":", 1)[1]
            if bare in by_doc[doc_id]:
                para_rec = by_doc[doc_id][bare]
                issues.append(
                    {
                        "scope": "matrix",
                        "index": idx,
                        "field_path": fp,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "paragraph_id_prefix_mismatch",
                        "severity": "warning",
                        "detail": f"Used {pid!r}, but native paragraph_id in corpus is {bare!r}; prefer exact native ID.",
                    }
                )

        if para_rec is None:
            owner_docs = pid_to_docs.get(str(pid), [])
            if owner_docs and doc_id not in owner_docs:
                issues.append(
                    {
                        "scope": "matrix",
                        "index": idx,
                        "field_path": fp,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "cross_document_paragraph_mismatch",
                        "severity": "error",
                        "detail": f"paragraph_id {pid!r} belongs to {owner_docs}, NOT {doc_id!r} (cross-paper misattribution!).",
                    }
                )
            else:
                issues.append(
                    {
                        "scope": "matrix",
                        "index": idx,
                        "field_path": fp,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "unknown_paragraph_id",
                        "severity": "warning",
                        "detail": f"paragraph_id {pid!r} not found in paragraph_map for {doc_id!r}; verify locator if needed.",
                    }
                )
            continue

        id_verified += 1
        para_text = str(para_rec.get("text") or "")

        # Placeholder unparsed PDF paragraph: cannot check quote/number grounding
        if para_rec.get("source") == "placeholder" or not para_text.strip():
            continue

        quote = cell.get("quote_or_locator")
        if quote:
            quote_checked += 1
            ok_q, score, method = _check_quote_grounded(quote, para_text)
            if ok_q:
                quote_grounded += 1
                span = _find_char_span(quote, para_text)
                if span is not None and fp:
                    cell_spans[f"{doc_id}|{pid}|{fp}"] = span
            else:
                issues.append(
                    {
                        "scope": "matrix",
                        "index": idx,
                        "field_path": fp,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "quote_not_grounded_in_paragraph",
                        "severity": "warning",
                        "overlap_score": score,
                        "method": method,
                        "detail": f"quote_or_locator {quote!r} did not match cited paragraph {pid!r} (overlap={score}).",
                    }
                )

        # Numeric grounding for confidence == 'reported' (check p-value bounds FIRST so bare '< 0.01' never bypasses)
        if conf == "reported":
            if _is_p_bound_cell(cell.get("value"), str(fp or "")):
                numeric_checked += 1
                if _p_bound_cell_satisfied(cell.get("value"), str(fp or ""), para_text):
                    numeric_verified += 1
                else:
                    other_p = _find_pbound_in_other_same_doc_para(doc_id, str(pid), cell.get("value"), str(fp or ""))
                    if other_p is not None:
                        numeric_verified += 1
                        issues.append(
                            {
                                "scope": "matrix",
                                "index": idx,
                                "field_path": fp,
                                "source_document_id": doc_id,
                                "paragraph_id": pid,
                                "matched_paragraph_id": other_p,
                                "value": cell.get("value"),
                                "type": "numeric_in_other_same_doc_paragraph",
                                "severity": "warning",
                                "detail": f"Reported p-value bound {cell.get('value')!r} was not satisfied in cited paragraph {pid!r} but matched {other_p!r} of {doc_id!r}.",
                            }
                        )
                    else:
                        issues.append(
                            {
                                "scope": "matrix",
                                "index": idx,
                                "field_path": fp,
                                "source_document_id": doc_id,
                                "paragraph_id": pid,
                                "value": cell.get("value"),
                                "type": "reported_numeric_not_in_paragraph",
                                "severity": "error",
                                "detail": f"Reported p-value bound {cell.get('value')!r} is NOT satisfied by any p-value in cited paragraph {pid!r} or elsewhere in {doc_id!r}.",
                            }
                        )
            else:
                num_val = _parse_numeric_value(cell.get("value"))
                if num_val is not None:
                    numeric_checked += 1
                    raw_nums, para_nums = _extract_number_sets(para_text)
                    if _number_matches_any(num_val, para_nums, cell.get("unit"), raw_candidates=raw_nums):
                        numeric_verified += 1
                    else:
                        other_pid = _find_numeric_in_other_same_doc_para(doc_id, str(pid), num_val, cell.get("unit"))
                        if other_pid is not None:
                            numeric_verified += 1
                            issues.append(
                                {
                                    "scope": "matrix",
                                    "index": idx,
                                    "field_path": fp,
                                    "source_document_id": doc_id,
                                    "paragraph_id": pid,
                                    "matched_paragraph_id": other_pid,
                                    "type": "numeric_in_other_same_doc_paragraph",
                                    "severity": "warning",
                                    "value": cell.get("value"),
                                    "unit": cell.get("unit"),
                                    "detail": (
                                        f"Numeric value {cell.get('value')!r} was not in {pid!r}, but WAS verified in "
                                        f"same-document paragraph {other_pid!r}; consider updating paragraph_id."
                                    ),
                                }
                            )
                        else:
                            issues.append(
                                {
                                    "scope": "matrix",
                                    "index": idx,
                                "field_path": fp,
                                "source_document_id": doc_id,
                                "paragraph_id": pid,
                                "type": "reported_numeric_not_in_paragraph",
                                "severity": "error",
                                "value": cell.get("value"),
                                "unit": cell.get("unit"),
                                "detail": (
                                    f"Cell marked confidence='reported' with numeric value {cell.get('value')!r} "
                                    f"(unit={cell.get('unit')!r}), but this number was not found in paragraph {pid!r} "
                                    f"or any other paragraph of {doc_id!r}. Fix value or mark confidence='inferred'."
                                ),
                            }
                        )

    # Verify consensus evidence locators
    ev_total = 0
    ev_id_verified = 0
    ev_quote_checked = 0
    ev_quote_grounded = 0
    for c_idx, c in enumerate(consensus or []):
        qid = c.get("question_id")
        for e_idx, e in enumerate(c.get("evidence") or []):
            ev_total += 1
            raw_doc_id = e.get("source_document_id")
            doc_id = _resolve_doc_id(raw_doc_id, known_docs)
            pid = e.get("paragraph_id")
            if not doc_id:
                issues.append(
                    {
                        "scope": "consensus_evidence",
                        "question_id": qid,
                        "consensus_index": c_idx,
                        "evidence_index": e_idx,
                        "source_document_id": raw_doc_id,
                        "paragraph_id": pid,
                        "type": "unindexed_document_id",
                        "severity": "warning",
                        "detail": f"Consensus evidence cites unindexed source_document_id {raw_doc_id!r}.",
                    }
                )
                continue
            if _is_placeholder_doc(by_doc[doc_id]):
                issues.append(
                    {
                        "scope": "consensus_evidence",
                        "question_id": qid,
                        "consensus_index": c_idx,
                        "evidence_index": e_idx,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": "unindexed_pdf_paragraph",
                        "severity": "warning",
                        "detail": f"Document {doc_id!r} has placeholder paragraphs; skipping strict evidence check.",
                    }
                )
                continue
            para_rec = by_doc[doc_id].get(str(pid)) if pid else None
            if para_rec is None and isinstance(pid, str) and ":" in pid:
                bare = pid.split(":", 1)[1]
                if bare in by_doc[doc_id]:
                    para_rec = by_doc[doc_id][bare]
            if para_rec is None:
                owner_docs = pid_to_docs.get(str(pid), [])
                is_cross = bool(owner_docs and doc_id not in owner_docs)
                err_type = "cross_document_paragraph_mismatch" if is_cross else "unknown_paragraph_id"
                issues.append(
                    {
                        "scope": "consensus_evidence",
                        "question_id": qid,
                        "consensus_index": c_idx,
                        "evidence_index": e_idx,
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "type": err_type,
                        "severity": "error" if is_cross else "warning",
                        "detail": f"Consensus evidence paragraph_id {pid!r} invalid for document {doc_id!r}.",
                    }
                )
                continue
            ev_id_verified += 1
            para_text = str(para_rec.get("text") or "")
            if para_text.strip() and e.get("quote_or_locator"):
                ev_quote_checked += 1
                ok_q, score, _ = _check_quote_grounded(e.get("quote_or_locator"), para_text)
                if ok_q:
                    ev_quote_grounded += 1
                    span = _find_char_span(e.get("quote_or_locator"), para_text)
                    if span is not None and qid:
                        cell_spans[f"{doc_id}|{pid}|{qid}"] = span
                else:
                    issues.append(
                        {
                            "scope": "consensus_evidence",
                            "question_id": qid,
                            "consensus_index": c_idx,
                            "evidence_index": e_idx,
                            "source_document_id": doc_id,
                            "paragraph_id": pid,
                            "type": "quote_not_grounded_in_paragraph",
                            "severity": "warning",
                            "overlap_score": score,
                            "detail": f"Consensus quote {e.get('quote_or_locator')!r} did not ground in {pid!r} (overlap={score}).",
                        }
                    )

    hard_errors = [i for i in issues if i.get("severity") == "error"]
    warnings = [i for i in issues if i.get("severity") == "warning"]
    total_checks = len(records) + ev_total
    verified_total = id_verified + ev_id_verified
    grounding_rate = round(verified_total / total_checks, 4) if total_checks else 1.0

    return {
        "ok": len(hard_errors) == 0,
        "summary": {
            "total_matrix_cells": len(records),
            "id_verified_cells": id_verified,
            "quote_checked_cells": quote_checked,
            "quote_grounded_cells": quote_grounded,
            "numeric_checked_cells": numeric_checked,
            "numeric_verified_cells": numeric_verified,
            "total_consensus_evidence": ev_total,
            "evidence_id_verified": ev_id_verified,
            "evidence_quote_checked": ev_quote_checked,
            "evidence_quote_grounded": ev_quote_grounded,
            "id_grounding_rate": grounding_rate,
            "char_spans_found": len(cell_spans),
            "n_errors": len(hard_errors),
            "n_warnings": len(warnings),
        },
        "cell_spans": cell_spans,
        "issues": issues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify matrix & consensus provenance against paragraph_map.json")
    ap.add_argument("--extractions", type=Path, required=True, help="Extractions JSON file or shard directory")
    ap.add_argument("--paragraph-map", type=Path, default=None, help="Defaults to work-dir/paragraph_map.json")
    ap.add_argument("--consensus", type=Path, default=None, help="Optional consensus draft/validation JSON")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 when hard provenance errors exist")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_path.exists():
        out = {
            "ok": True,
            "summary": {"n_errors": 0, "n_warnings": 1},
            "issues": [{"type": "missing_paragraph_map", "severity": "warning", "detail": f"Not found: {pmap_path}"}],
        }
        write_json(args.work_dir / "provenance_verification.json", out)
        print(json.dumps(out["summary"], ensure_ascii=False))
        return 1 if args.strict else 0

    records = load_extractions(args.extractions)
    para_map = read_json(pmap_path)
    consensus: List[Dict[str, Any]] = []
    if args.consensus and args.consensus.exists():
        raw_c = read_json(args.consensus)
        if isinstance(raw_c, dict):
            consensus = raw_c.get("conditional_consensus") or raw_c.get("consensus") or []
        elif isinstance(raw_c, list):
            consensus = raw_c

    report = verify(records, para_map, consensus)
    out_path = args.work_dir / "provenance_verification.json"
    write_json(out_path, report)
    print(json.dumps({"wrote": str(out_path), "ok": report["ok"], **report["summary"]}, ensure_ascii=False))
    if args.strict and not report["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
