#!/usr/bin/env python3
"""Minimal-Sufficiency Evidence Slicer, 4-Slot Proof [S, O, #, ~], Abstract-vs-Results Overclaim Detector,
Claim-Scope Shrinkage Diff, and Stratified Sampling Audit (Nanopublication 3.0).

Supports two-phase execution for zero stale flags:
  - `--slice-only` (before quality_check & verify_provenance): trims bloated quotes (>350 chars) safely.
  - `--prove-only --provenance provenance_verification.json` (after verify_provenance): proves [S,O,#,~] with live method_anchors.

Python 3 stdlib only. Runs deterministically in milliseconds with strictly bounded output sizes.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    claim_overbroad_value,
    default_work_dir,
    ensure_dir,
    load_nanopubs_any,
    normalize_str,
    read_json,
    write_json,
)

# Split CJK sentences without requiring whitespace, and protect common Latin abbreviations (et al., Fig., vs., etc.)
_SENT_SPLIT_RE = re.compile(
    r"(?<=[。！？])\s*|"
    r"(?<=[.!?])(?<!\bet al\.)(?<!\bFig\.)(?<!\bFigs\.)(?<!\bTab\.)(?<!\bEq\.)(?<!\bSec\.)(?<!\bRef\.)(?<!\bDr\.)(?<!\bProf\.)"
    r"(?<!\bvs\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bNo\.)(?<!\bVol\.)(?<!\bpp\.)\s+(?=[A-Z0-9(\[\u4e00-\u9fff])"
)
_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "were", "have", "has", "been",
    "are", "was", "not", "but", "can", "also", "into", "more", "than", "their", "these",
    "those", "which", "such", "when", "where", "while", "using", "used", "based", "study",
    "results", "showed", "found", "reported", "significantly", "between", "under", "after",
    "compared", "relative", "group", "groups", "effect", "effects",
}
_SUP_TRANS = str.maketrans(
    {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-", "⁺": "+", "−": "-", "–": "-"}
)
_STAT_CAVEAT_RE = re.compile(
    r"\b(?:p\s*(?:>=|≥|>|=)\s*0?\.(?:0[5-9]|[1-9]\d*)|not\s+statistically\s+significant|"
    r"no\s+(?:statistically\s+)?significant|did\s+not\s+(?:survive|reach|achieve|differ)|null\s+effect)\b|"
    r"(?:无显著差异|未达到统计学显著|不显著|未通过多重检验)",
    re.I,
)
_SCOPE_CAVEAT_RE = re.compile(
    r"\b(?:in\s+vitro|ex\s+vivo|pilot\s+study|preliminary|exploratory|single[- ]center|small\s+sample|"
    r"animal\s+model|mouse\s+model|mice|murine|rats?|cross[- ]sectional|cannot\s+establish\s+causality)\b|"
    r"(?:仅在体外|探索性|初步|单中心|小样本|动物模型|小鼠|横断面|无法确立因果)",
    re.I,
)
_CAVEAT_RE = re.compile(
    _STAT_CAVEAT_RE.pattern + "|" + _SCOPE_CAVEAT_RE.pattern,
    re.I,
)
_NEG_CUE_RE = re.compile(
    r"\b(?:not|no|never|neither|nor|failed\s+to|did\s+not|does\s+not|without|lack\s+of|absence\s+of|null)\b|"
    r"(?:无显著|未达到|不显著|未观察到|没有|并非)",
    re.I,
)
_SIG_P_RE = re.compile(
    r"\bp\s*(?:<|<=|≤|=)\s*(?:0?\.0(?:[0-4]\d*|50*\b)|\d+(?:\.\d+)?\s*(?:[eE]\s*-\s*\d+|[x×*]\s*10(?:\s*\^?\s*-\s*\d+|[⁻][⁰¹²³⁴⁵⁶⁷⁸⁹]+)))",
    re.I,
)
_P_BOUND_RE = re.compile(
    r"\bp\s*(?:<|<=|≤)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)\s*[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+)))",
    re.I,
)
_P_VAL_RE = re.compile(
    r"\bp\s*(?:<|<=|≤|=)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)\s*[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+)))",
    re.I,
)
_CLAIM_SKIP_ID_RE = re.compile(
    r"\b(?:fig(?:ure)?\.?|table|tab\.?|eq(?:uation)?\.?|section|sec\.?|ref\.?|p\.?|"
    r"covid|sars[- ]cov|il|tnf|ifn|cd|mmp|tgf|vegf|her|brca|tp|mir|cyp|hla|igg|"
    r"phase|stage|type|grade|tier|level|step|model|version|v)\s*[- ]?\s*\d+[a-z]?\b|\b[234][dD]\b",
    re.I,
)

# Boundary categories for Claim-Scope Shrinkage Diff
_SHRINKAGE_RULES: List[Tuple[str, re.Pattern]] = [
    ("sample_size", re.compile(r"\b(?:n\s*=\s*\d+|\d+\s+(?:patients|participants|subjects|bilinguals|mice|rats|samples|trials|adults|students))\b", re.I)),
    ("population_or_model", re.compile(r"\b(?:in\s+vitro|ex\s+vivo|in\s+vivo|mice|murine|rats|cell\s+line|bilinguals|outpatients|elderly|pediatric|single[- ]center|laboratory|silent[- ]reading)\b", re.I)),
    ("statistical_caveat", re.compile(r"\b(?:p\s*(?:[<=>≤≥])\s*0?\.\d+|fdr|bonferroni|95%\s*ci|did\s+not\s+survive|not\s+significant|trend|exploratory|pilot)\b", re.I)),
    ("condition_or_dose", re.compile(r"\b(?:\d+(?:\.\d+)?\s*(?:mg|g/l|mg/l|ug|mm|um|nm|ms|min|hours?|weeks?|months?|°c|degc|hz)|placebo|control\s+group|critical\s+region)\b", re.I)),
    ("hedged_modality", re.compile(r"\b(?:may|might|could|suggests?|appears?\s+to|associated\s+with|correlates?\s+with|limited\s+to|only\s+in|restricted\s+to)\b", re.I)),
]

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
_SCI_E_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[eE]\s*([+-]?\d+)(?![0-9_])")
_SCI_X10_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))(?![0-9_])")
_METHOD_SECTION_RE = re.compile(
    r"\b(?:methods?|materials?|participants?|subjects?|samples?|cohorts?|experimental|procedures?|protocols?|design|datasets?|settings?|apparatus|tables?)\b|"
    r"(?:方法|材料|实验|样本|对象|设计)",
    re.I,
)
_REF_SECTION_RE = re.compile(r"\b(?:references|bibliography|acknowledg)\b|(?:参考文献|致谢)", re.I)


def _content_tokens(text: str) -> Set[str]:
    out: Set[str] = set()
    for m in re.finditer(r"[a-z0-9]{2,}|[\u4e00-\u9fff]+", (text or "").lower()):
        tok = m.group(0)
        if "\u4e00" <= tok[0] <= "\u9fff":
            if len(tok) == 1:
                out.add(tok)
            else:
                for i in range(len(tok) - 1):
                    out.add(tok[i : i + 2])
        elif tok not in _STOPWORDS and not tok.isdigit():
            out.add(tok)
    return out


def _parse_p_match(m: re.Match) -> Optional[float]:
    try:
        if m.group(1):
            return float(m.group(1))
        if m.group(2) and m.group(3):
            return float(f"{m.group(2)}e{m.group(3)}")
        if m.group(4):
            exp = m.group(5) if m.group(5) is not None else m.group(6)
            return float(m.group(4)) * (10.0 ** int(exp))
    except (ValueError, OverflowError):
        return None
    return None


def _p_bounds_satisfied(claim_text: str, source_text: str) -> Set[float]:
    c_clean = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_TRANS), (claim_text or "").replace("−", "-").replace("–", "-"))
    s_clean = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_TRANS), (source_text or "").replace("−", "-").replace("–", "-"))
    src_ps = [v for m in _P_VAL_RE.finditer(s_clean) for v in [_parse_p_match(m)] if v is not None and 0.0 <= v <= 1.0]
    if not src_ps:
        return set()
    satisfied: Set[float] = set()
    for m in _P_BOUND_RE.finditer(c_clean):
        bound = _parse_p_match(m)
        if bound is not None and any(sp <= bound + 1e-12 for sp in src_ps):
            satisfied.add(bound)
    return satisfied


def _extract_nums(
    text: str,
    expand_pct: bool = True,
    include_words: bool = False,
    add_abs: bool = True,
) -> Set[float]:
    s = (text or "").replace("−", "-").replace("–", "-")
    s = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_TRANS), s)
    nums: Set[float] = set()
    for m in _SCI_E_RE.finditer(s):
        try:
            v = float(f"{m.group(1)}e{m.group(2)}")
            nums.add(abs(v) if not add_abs else v)
            if add_abs:
                nums.add(abs(v))
        except ValueError:
            pass
    for m in _SCI_X10_RE.finditer(s):
        try:
            exp = m.group(2) if m.group(2) is not None else m.group(3)
            v = float(m.group(1)) * (10.0 ** int(exp))
            nums.add(abs(v) if not add_abs else v)
            if add_abs:
                nums.add(abs(v))
        except (ValueError, OverflowError):
            pass
    s_plain = _SCI_X10_RE.sub(" ", _SCI_E_RE.sub(" ", s))
    for m in re.finditer(r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)([+-]?(?:\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))(\s*%)?", s_plain):
        raw = m.group(1).replace(",", "").lstrip("+")
        try:
            v = float(raw)
        except ValueError:
            continue
        nums.add(abs(v) if not add_abs else v)
        if add_abs:
            nums.add(abs(v))
        if expand_pct:
            if m.group(2):
                nums.add(round(abs(v) / 100.0, 10))
            elif 0.0 < abs(v) < 1.0:
                nums.add(round(abs(v) * 100.0, 10))
    if include_words:
        low = s.lower()
        for m in _COMPOUND_WORD_NUM_RE.finditer(low):
            val = _TENS[m.group(1)] + (_ONES[m.group(2)] if m.group(2) else 0)
            nums.add(float(val))
        for m in _SINGLE_WORD_NUM_RE.finditer(low):
            nums.add(float(_ONES[m.group(1)]))
    return nums


def _num_close(target: float, pool: Set[float]) -> bool:
    at = abs(target)
    tol = max(1e-9, at * 0.02) if (0 < at < 0.1) else max(1e-3, at * 0.015)
    return any(abs(target - c) <= tol or abs(at - abs(c)) <= tol for c in pool)


def _find_char_span(quote: str, para_text: str) -> Optional[List[int]]:
    if not quote or not para_text:
        return None
    pos = para_text.find(quote)
    if pos != -1:
        return [pos, pos + len(quote)]
    pos = para_text.lower().find(quote.lower())
    if pos != -1:
        return [pos, pos + len(quote)]
    toks = [t for t in re.split(r"\s+", quote.strip()) if t]
    if 2 <= len(toks) <= 80:
        m = re.search(r"\s+".join(re.escape(t) for t in toks), para_text, re.I)
        if m:
            return [m.start(), m.end()]
    return None


def _split_sentence_spans(para_text: str) -> List[Tuple[int, int, str]]:
    """Return list of (start_idx, end_idx, sentence_text) verbatim inside para_text."""
    if not para_text or not para_text.strip():
        return []
    spans: List[Tuple[int, int, str]] = []
    cursor = 0
    for m in _SENT_SPLIT_RE.finditer(para_text):
        seg = para_text[cursor : m.start()].strip()
        if seg:
            s_pos = para_text.find(seg, cursor)
            spans.append((s_pos, s_pos + len(seg), seg))
        cursor = m.end()
    tail = para_text[cursor:].strip()
    if tail:
        s_pos = para_text.find(tail, cursor)
        spans.append((s_pos, s_pos + len(tail), tail))
    return spans


def _index_para_map(para_map: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Normalize paragraph_map into {doc_id: {paragraph_id: para_rec}} supporting both by_document and documents formats."""
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    if not isinstance(para_map, dict):
        return by_doc
    if isinstance(para_map.get("by_document"), dict):
        for did, pdict in para_map["by_document"].items():
            if isinstance(pdict, dict):
                by_doc[str(did)] = {str(pid): prec for pid, prec in pdict.items() if isinstance(prec, dict)}
        return by_doc
    docs_obj = para_map.get("documents")
    if isinstance(docs_obj, dict):
        for did, drec in docs_obj.items():
            if not isinstance(drec, dict):
                continue
            bucket = by_doc.setdefault(str(did), {})
            for p in drec.get("paragraphs") or []:
                if isinstance(p, dict) and p.get("paragraph_id"):
                    bucket[str(p["paragraph_id"])] = p
    elif isinstance(docs_obj, list):
        for drec in docs_obj:
            if not isinstance(drec, dict) or not drec.get("source_document_id"):
                continue
            bucket = by_doc.setdefault(str(drec["source_document_id"]), {})
            for p in drec.get("paragraphs") or []:
                if isinstance(p, dict) and p.get("paragraph_id"):
                    bucket[str(p["paragraph_id"])] = p
    return by_doc


def _lookup_para_rec(doc_paras: Dict[str, Dict[str, Any]], pid: str) -> Dict[str, Any]:
    if not pid or not doc_paras:
        return {}
    rec = doc_paras.get(pid)
    if rec is not None:
        return rec
    if ":" in pid:
        bare = pid.split(":", 1)[1]
        if bare in doc_paras:
            return doc_paras[bare]
    return {}


def slice_minimal_evidence(
    np: Dict[str, Any],
    para_text: str,
    max_chars: int = 350,
    auto_trim: bool = True,
) -> Dict[str, Any]:
    """Check evidence minimality and safely auto-trim bloated quotes (>350 chars) to shortest sufficient verbatim span.

    Numeric coverage ranks highest so an unrelated background sentence containing 'pilot study' can never
    displace the actual empirical finding sentence.
    """
    ev = str(np.get("minimal_evidence") or "").strip()
    orig_len = len(ev)
    para_len = len(para_text or "")
    if not para_text or not ev:
        return {
            "trimmed": False,
            "original_chars": orig_len,
            "final_chars": orig_len,
            "minimality_ratio": round(orig_len / max(1, para_len), 3) if para_len else None,
            "char_span": _find_char_span(ev, para_text) if para_text else None,
        }

    sents = _split_sentence_spans(para_text)
    if auto_trim and orig_len > max_chars and len(sents) >= 2:
        claim_text = f"{np.get('subject') or ''} {np.get('object') or ''} {np.get('evidence_backed_claim') or np.get('author_claim') or ''}"
        claim_and_scope = f"{claim_text} {np.get('claim_scope') or ''}"
        target_toks = _content_tokens(claim_text)
        target_nums = {
            x for x in _extract_nums(_CLAIM_SKIP_ID_RE.sub(" ", claim_text), expand_pct=False, add_abs=False)
            if (0 < abs(x) < 1) or (2 <= abs(x) < 1900) or abs(x) > 2099
        }
        orig_has_caveat = bool(_CAVEAT_RE.search(ev))
        claim_has_caveat = bool(_CAVEAT_RE.search(claim_and_scope))

        # Collect candidate 1- and 2-sentence windows <= max_chars
        cands: List[Tuple[int, int, int, int, int, int, str]] = []
        for i in range(len(sents)):
            for win in (1, 2):
                j = i + win - 1
                if j >= len(sents):
                    continue
                s0 = sents[i][0]
                e0 = sents[j][1]
                cand = para_text[s0:e0].strip()
                if not cand or len(cand) > max_chars:
                    continue
                c_toks = _content_tokens(cand)
                c_nums = _extract_nums(cand, expand_pct=True, include_words=True)
                n_hits = sum(1 for tn in target_nums if _num_close(tn, c_nums))
                t_hits = len(target_toks & c_toks)
                if t_hits < 2 and n_hits < 1:
                    continue
                cand_has_caveat = int(bool(_CAVEAT_RE.search(cand)))
                cands.append((n_hits, cand_has_caveat, t_hits, -len(cand), s0, e0, cand))

        if cands:
            max_n_hits = max(c[0] for c in cands)
            # If the quote is grounded in the paragraph AND carries a caveat that also appears in the best numeric window
            # (or in the claim itself), prefer caveat-preserving spans that do NOT sacrifice numeric matches.
            best_cands = [c for c in cands if c[0] == max_n_hits]
            if orig_has_caveat and not any(c[1] for c in best_cands):
                # Check if original quote was a multi-paragraph paste containing a caveat missing from this paragraph
                if not _CAVEAT_RE.search(para_text):
                    # Refuse to silently strip a cross-paragraph caveat
                    best_cands = []
                elif claim_has_caveat:
                    # Only enforce caveat if some window achieves at least max_n_hits
                    cav_cands = [c for c in cands if c[1] and c[0] >= max_n_hits]
                    if cav_cands:
                        best_cands = cav_cands
            if best_cands:
                # Rank by: (n_hits, caveat_kept, token_hits, -char_len)
                best = max(best_cands, key=lambda x: (x[0], x[1], x[2], x[3]))
                if len(best[6]) < orig_len:
                    np["minimal_evidence"] = best[6]
                    return {
                        "trimmed": True,
                        "original_chars": orig_len,
                        "final_chars": len(best[6]),
                        "minimality_ratio": round(len(best[6]) / max(1, para_len), 3),
                        "char_span": [best[4], best[5]],
                    }

    return {
        "trimmed": False,
        "original_chars": orig_len,
        "final_chars": orig_len,
        "minimality_ratio": round(orig_len / max(1, para_len), 3),
        "char_span": _find_char_span(ev, para_text),
    }


def prove_sufficiency(
    np: Dict[str, Any],
    para_text: str,
    doc_paras: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministic 4-slot proof [S, O, #, ~] verifying minimal evidence actually entails the assertion."""
    ev = str(np.get("minimal_evidence") or "")
    ev_and_para = f"{ev} {para_text or ''}".strip()
    ev_toks = _content_tokens(ev)
    para_toks = _content_tokens(ev_and_para)

    subj_toks = _content_tokens(str(np.get("subject") or ""))
    obj_toks = _content_tokens(str(np.get("object") or ""))
    s_ok = (not subj_toks) or bool(subj_toks & ev_toks) or (len(subj_toks & para_toks) / max(1, len(subj_toks)) >= 0.5)
    o_ok = (not obj_toks) or bool(obj_toks & ev_toks) or (len(obj_toks & para_toks) / max(1, len(obj_toks)) >= 0.5)

    # Numeric slot [#]: check minimal_evidence first, then cited paragraph + |a-b| diffs + p-bounds, then Methods anchors
    backed = str(np.get("evidence_backed_claim") or np.get("author_claim") or "")
    claim_nums = sorted(
        {
            x
            for x in _extract_nums(_CLAIM_SKIP_ID_RE.sub(" ", backed), expand_pct=False, add_abs=False)
            if (0 < abs(x) < 1) or (2 <= abs(x) < 1900) or abs(x) > 2099
        }
    )

    ev_nums_direct = _extract_nums(ev, expand_pct=True, include_words=True)
    raw_ev_list = sorted(_extract_nums(ev, expand_pct=False, include_words=False))[:40]
    ev_derived = {abs(a - b) for a in raw_ev_list for b in raw_ev_list}
    ev_pool = ev_nums_direct | ev_derived | _p_bounds_satisfied(backed, ev)

    para_pool: Optional[Set[float]] = None
    methods_nums: Optional[Set[float]] = None
    matched_nums = 0
    matched_in_ev = 0
    methods_anchored = False

    for cn in claim_nums:
        if _num_close(cn, ev_pool):
            matched_nums += 1
            matched_in_ev += 1
            continue
        if para_text:
            if para_pool is None:
                p_nums = _extract_nums(para_text, expand_pct=True, include_words=True)
                raw_p = sorted(_extract_nums(para_text, expand_pct=False, include_words=False))[:60]
                p_der = {abs(a - b) for a in raw_p for b in raw_p}
                para_pool = p_nums | p_der | _p_bounds_satisfied(backed, para_text)
            if _num_close(cn, para_pool):
                matched_nums += 1
                continue
        if doc_paras:
            if methods_nums is None:
                methods_nums = set()
                pdet = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
                anchor_pids = {
                    str(a.get("paragraph_id"))
                    for a in (pdet.get("method_anchors") or [])
                    if isinstance(a, dict) and a.get("paragraph_id")
                }
                for pid_k, prec in doc_paras.items():
                    if not isinstance(prec, dict):
                        continue
                    sec = str(prec.get("section") or "")
                    if _REF_SECTION_RE.search(sec):
                        continue
                    if (
                        (pid_k in anchor_pids)
                        or _METHOD_SECTION_RE.search(sec)
                        or (not sec and re.search(r"\b(?:n\s*=\s*\d+|participants?|patients?|cohort|randomized|protocol)\b", str(prec.get("text") or ""), re.I))
                    ):
                        methods_nums |= _extract_nums(str(prec.get("text") or ""), expand_pct=True, include_words=True)
            if _num_close(cn, methods_nums):
                matched_nums += 1
                methods_anchored = True

    # Guard: if claim has numbers and minimal_evidence is non-empty, require at least 1 claim number (when any exist in para)
    # to appear in minimal_evidence itself (unless all claim numbers are cohort-level Methods anchors).
    n_ok = (len(claim_nums) == 0) or (matched_nums == len(claim_nums))
    if claim_nums and ev.strip() and matched_in_ev == 0 and not methods_anchored:
        n_ok = False

    # Polarity & caveat preservation slot [~] (check backed + claim_scope!)
    claim_scope_blob = f"{backed} {np.get('claim_scope') or ''}".strip()
    ev_text = ev or para_text or ""
    ev_has_scope_cav = bool(_SCOPE_CAVEAT_RE.search(ev_text))
    ev_has_stat_cav = bool(_STAT_CAVEAT_RE.search(ev_text))
    claim_has_scope_cav = bool(_SCOPE_CAVEAT_RE.search(claim_scope_blob))
    claim_has_stat_cav = bool(_STAT_CAVEAT_RE.search(claim_scope_blob) or _NEG_CUE_RE.search(claim_scope_blob))
    claim_has_sig_p = bool(_SIG_P_RE.search(backed))

    caveat_ok = True
    if ev_has_scope_cav and not claim_has_scope_cav:
        caveat_ok = False
    elif ev_has_stat_cav and not claim_has_stat_cav:
        # Don't falsely penalize a cleanly split significant finding whose verbatim sentence also mentions a secondary null clause
        if not (claim_has_sig_p and _SIG_P_RE.search(ev_text)):
            caveat_ok = False
    elif bool(_NEG_CUE_RE.search(ev or "")) and not bool(_NEG_CUE_RE.search(claim_scope_blob)) and normalize_str(np.get("relation_type")) not in {
        "decreases", "inhibits", "underperforms", "demonstrates_limitation_of", "contradicts", "critiques"
    }:
        if re.search(r"\b(?:no\s+significant|did\s+not|not\s+statistically\s+significant|failed\s+to)\b|(?:无显著差异|未达到统计学显著)", ev, re.I):
            if not (claim_has_sig_p and _SIG_P_RE.search(ev_text)):
                caveat_ok = False

    missing_slots: List[str] = []
    if not s_ok:
        missing_slots.append("subject_ungrounded")
    if not o_ok:
        missing_slots.append("object_ungrounded")
    if not n_ok:
        missing_slots.append("numeric_ungrounded")
    if not caveat_ok:
        missing_slots.append("caveat_or_polarity_dropped")

    score = round((int(s_ok) + int(o_ok) + int(n_ok) + int(caveat_ok)) / 4.0, 2)
    return {
        "S_subject": s_ok,
        "O_object": o_ok,
        "N_numerics": f"{matched_nums}/{len(claim_nums)}" + (" (methods_anchored)" if methods_anchored else ""),
        "H_caveat_preserved": caveat_ok,
        "sufficiency_score": score,
        "missing_slots": missing_slots,
    }


def compute_scope_shrinkage(np: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Compute exact boundary qualifiers restored when narrowing author_claim -> evidence_backed_claim."""
    ac = str(np.get("author_claim") or "").strip()
    ec = str(np.get("evidence_backed_claim") or "").strip()
    if not ac or not ec or normalize_str(ac) == normalize_str(ec):
        return None
    restored: Dict[str, List[str]] = {}
    for cat, rx in _SHRINKAGE_RULES:
        ec_hits = {m.group(0).strip() for m in rx.finditer(ec)}
        ac_low = ac.lower()
        new_hits = sorted(h for h in ec_hits if h.lower() not in ac_low)
        if new_hits:
            restored[cat] = new_hits[:3]
    cov = claim_overbroad_value(np.get("claim_overbroad"))
    if not restored and cov != "yes":
        return None
    return {
        "nanopub_id": np.get("nanopub_id"),
        "claim_overbroad": cov,
        "author_claim": ac[:180],
        "evidence_backed_claim": ec[:200],
        "restored_boundaries": restored,
        "scope_note": str((np.get("claim_overbroad") or {}).get("reason") or "")[:140] if isinstance(np.get("claim_overbroad"), dict) else "",
    }


def detect_abstract_vs_results_overclaims(
    nanopubs: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Cross-section audit: detect when an Abstract claim drops a p>=0.05 / null / narrow-scope caveat reported in Results/Limitations."""
    by_doc = _index_para_map(para_map)
    sec_lookup: Dict[Tuple[str, str], str] = {}
    for did, pdict in by_doc.items():
        for pid, p in pdict.items():
            sec_lookup[(did, pid)] = str(p.get("section") or "")

    by_doc_abs: Dict[str, List[Dict[str, Any]]] = {}
    by_doc_body: Dict[str, List[Dict[str, Any]]] = {}

    for np in nanopubs:
        if not isinstance(np, dict):
            continue
        if normalize_str(np.get("statement_type")) == "citation_of_others":
            continue
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        did = str(loc.get("source_document_id") or "")
        pid = str(loc.get("paragraph_id") or "")
        sec = sec_lookup.get((did, pid), "").strip().lower()
        if not sec and ":" in pid:
            sec = sec_lookup.get((did, pid.split(":", 1)[1]), "").strip().lower()
        is_abs = ("abstract" in sec or "摘要" in sec) or (not sec and pid.endswith(":p001"))
        if is_abs:
            by_doc_abs.setdefault(did, []).append(np)
        else:
            by_doc_body.setdefault(did, []).append(np)

    overclaims: List[Dict[str, Any]] = []
    seen = set()
    for did, abs_items in by_doc_abs.items():
        body_items = by_doc_body.get(did) or []
        if not body_items:
            continue
        for a in abs_items:
            a_ac = str(a.get("author_claim") or "")
            if _CAVEAT_RE.search(a_ac) or _NEG_CUE_RE.search(a_ac):
                continue
            a_toks = _content_tokens(f"{a.get('subject') or ''} {a.get('object') or ''}")
            a_obj_toks = _content_tokens(str(a.get("object") or ""))
            if len(a_toks) < 2:
                continue
            for b in body_items:
                b_flags = {str(f.get("code")) for f in (b.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")}
                if "evidence_not_minimal" in b_flags:
                    continue
                b_ev = f"{b.get('evidence_backed_claim') or ''} {b.get('claim_scope') or ''}"
                m_cav = _CAVEAT_RE.search(b_ev)
                if not m_cav:
                    continue
                b_toks = _content_tokens(f"{b.get('subject') or ''} {b.get('object') or ''}")
                overlap = len(a_toks & b_toks) / max(1, min(len(a_toks), len(b_toks)))
                if overlap < 0.45:
                    continue
                # For endpoint-specific statistical caveats (p >= 0.05 / null), require shared outcome/object tokens
                is_stat_cav = bool(_STAT_CAVEAT_RE.search(m_cav.group(0)))
                if is_stat_cav and a_obj_toks:
                    b_obj_toks = _content_tokens(str(b.get("object") or ""))
                    if b_obj_toks:
                        # Strip shared generic container words like 'serum' / 'level' / 'rate' when checking distinct markers
                        generic_obj = {"serum", "plasma", "blood", "level", "levels", "rate", "score", "scores", "time", "mean", "total", "change", "risk", "count", "value", "index", "biomarker", "marker", "secondary", "primary", "outcome"}
                        a_spec = a_obj_toks - generic_obj
                        b_spec = b_obj_toks - generic_obj
                        if a_spec and b_spec and not (a_spec & b_spec):
                            continue
                key = (a.get("nanopub_id"), b.get("nanopub_id"))
                if key in seen:
                    continue
                seen.add(key)
                overclaims.append(
                    {
                        "type": "abstract_overclaim_vs_results",
                        "source_document_id": did,
                        "abstract_nanopub_id": a.get("nanopub_id"),
                        "results_or_limitation_nanopub_id": b.get("nanopub_id"),
                        "dropped_caveat": m_cav.group(0),
                        "abstract_claim": a_ac[:160],
                        "body_constraint": str(b.get("evidence_backed_claim") or b.get("minimal_evidence") or "")[:180],
                        "detail": (
                            f"Abstract claim ({a.get('nanopub_id')}) omits boundary/caveat {m_cav.group(0)!r} "
                            f"reported in {b.get('nanopub_id')}."
                        ),
                    }
                )
                if len(overclaims) >= 15:
                    return overclaims
    return overclaims


def build_sampling_audit(
    nanopubs: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
    max_items: int = 15,
) -> List[Dict[str, Any]]:
    """Select <=15 stratified high-risk & representative nanopubs with exact char_span and sufficiency score."""
    by_doc = _index_para_map(para_map)
    para_lookup: Dict[Tuple[str, str], str] = {}
    for did, pdict in by_doc.items():
        for pid, p in pdict.items():
            para_lookup[(did, pid)] = str(p.get("text") or "")

    samples: List[Dict[str, Any]] = []
    seen: Set[str] = set()

    def _add(stratum: str, np: Dict[str, Any]) -> None:
        if len(samples) >= max_items:
            return
        nid = str(np.get("nanopub_id") or "")
        if not nid or nid in seen:
            return
        seen.add(nid)
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        did = str(loc.get("source_document_id") or "")
        pid = str(loc.get("paragraph_id") or "")
        pd = np.get("provenance_detail") if isinstance(np.get("provenance_detail"), dict) else {}
        sp = np.get("sufficiency_proof") if isinstance(np.get("sufficiency_proof"), dict) else {}
        span = pd.get("char_span")
        ev = str(np.get("minimal_evidence") or "")
        if span is None:
            ptxt = para_lookup.get((did, pid)) or (para_lookup.get((did, pid.split(":", 1)[1])) if ":" in pid else "")
            if ptxt:
                span = _find_char_span(ev, ptxt)
        samples.append(
            {
                "stratum": stratum,
                "nanopub_id": nid,
                "trusty_uri": np.get("trusty_uri"),
                "source_document_id": did,
                "paragraph_id": pid,
                "char_span": span,
                "sufficiency_score": sp.get("sufficiency_score"),
                "trust_tier": np.get("trust_tier"),
                "evidence_snippet": ev.replace("\n", " ").strip()[:150],
            }
        )

    for np in nanopubs:
        if claim_overbroad_value(np.get("claim_overbroad")) == "yes":
            _add("claim_overbroad", np)
    for np in nanopubs:
        if np.get("trust_tier") == "tier3_flagged_review":
            _add("tier3_flagged_review", np)
    for np in nanopubs:
        if np.get("confidence") == "inferred":
            _add("inferred_claim", np)
    for np in nanopubs:
        sp = np.get("sufficiency_proof") if isinstance(np.get("sufficiency_proof"), dict) else {}
        if sp.get("missing_slots"):
            _add("incomplete_sufficiency_slot", np)
    for np in nanopubs:
        if np.get("trust_tier") == "tier1_verified_direct":
            _add("stratified_tier1_verified", np)

    return samples


def slice_nanopubs(
    nanopubs: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Phase 1 (pre-quality_check): trim bloated quotes (>350 chars) safely and record pre-trim char count."""
    by_doc = _index_para_map(para_map)
    trimmed_count = 0
    out: List[Dict[str, Any]] = []
    for orig in nanopubs:
        if not isinstance(orig, dict):
            continue
        np = dict(orig)
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        did = str(loc.get("source_document_id") or "")
        pid = str(loc.get("paragraph_id") or "")
        para_rec = _lookup_para_rec(by_doc.get(did) or {}, pid)
        para_text = str(para_rec.get("text") or "")
        sl = slice_minimal_evidence(np, para_text, auto_trim=True)
        if sl["trimmed"]:
            trimmed_count += 1
            np["_auto_trimmed_from_chars"] = sl["original_chars"]
        out.append(np)
    return out, trimmed_count


def run_prover(
    nanopubs: List[Dict[str, Any]],
    para_map: Optional[Dict[str, Any]] = None,
    auto_trim: bool = True,
    prov_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run minimal-evidence slicing (optional), 4-slot proof (with live method_anchors), scope shrinkage, abstract-vs-results & sampling audit."""
    by_doc = _index_para_map(para_map)
    prov_by_id = prov_by_id or {}

    trimmed_count = 0
    scores: List[float] = []
    shrinkage_items: List[Dict[str, Any]] = []
    out_nps: List[Dict[str, Any]] = []

    for orig in nanopubs:
        if not isinstance(orig, dict):
            continue
        np = dict(orig)
        nid = str(np.get("nanopub_id") or "")
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        did = str(loc.get("source_document_id") or "")
        pid = str(loc.get("paragraph_id") or "")
        doc_paras = by_doc.get(did) or {}
        para_rec = _lookup_para_rec(doc_paras, pid)
        para_text = str(para_rec.get("text") or "")

        # Attach provenance_detail + trust_tier from verify_provenance.py BEFORE proving so method_anchors are live
        if nid in prov_by_id and isinstance(prov_by_id[nid], dict):
            if prov_by_id[nid].get("trust_tier"):
                np["trust_tier"] = prov_by_id[nid]["trust_tier"]
            if isinstance(prov_by_id[nid].get("provenance_detail"), dict):
                np["provenance_detail"] = dict(prov_by_id[nid]["provenance_detail"])

        prior_trim_chars = np.pop("_auto_trimmed_from_chars", None)
        sl = slice_minimal_evidence(np, para_text, auto_trim=auto_trim)
        if sl["trimmed"] or prior_trim_chars:
            trimmed_count += 1
        proof = prove_sufficiency(np, para_text, doc_paras=doc_paras)
        proof["minimality_ratio"] = sl["minimality_ratio"]
        if sl["trimmed"]:
            proof["auto_trimmed_from_chars"] = sl["original_chars"]
        elif prior_trim_chars:
            proof["auto_trimmed_from_chars"] = int(prior_trim_chars)
        np["sufficiency_proof"] = proof
        scores.append(float(proof["sufficiency_score"]))

        if sl["char_span"] is not None:
            pd = dict(np.get("provenance_detail") or {}) if isinstance(np.get("provenance_detail"), dict) else {}
            pd["char_span"] = sl["char_span"]
            np["provenance_detail"] = pd

        sh = compute_scope_shrinkage(np)
        if sh and len(shrinkage_items) < 25:
            shrinkage_items.append(sh)

        out_nps.append(np)

    abs_audit = detect_abstract_vs_results_overclaims(out_nps, para_map)
    sampling = build_sampling_audit(out_nps, para_map)
    avg_score = round(sum(scores) / max(1, len(scores)), 3) if scores else 0.0
    full_proved = sum(1 for s in scores if s >= 1.0)

    return {
        "nanopubs": out_nps,
        "sufficiency_summary": {
            "total_evaluated": len(out_nps),
            "fully_proved_4of4": full_proved,
            "mean_sufficiency_score": avg_score,
            "auto_trimmed_bloated_quotes": trimmed_count,
        },
        "scope_shrinkage_audit": shrinkage_items,
        "abstract_vs_results_audit": abs_audit,
        "sampling_audit": sampling,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run minimal-evidence slicer/prover, scope shrinkage diff, abstract-vs-results audit & sampling pack")
    ap.add_argument("--nanopubs", type=Path, required=True)
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--provenance", type=Path, default=None, help="Optional provenance_verification.json to supply live method_anchors")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--slice-only", action="store_true", help="Phase 1: trim bloated quotes before quality_check & verify_provenance")
    ap.add_argument("--prove-only", action="store_true", help="Phase 2: run 4-slot proof & audits without mutating minimal_evidence")
    ap.add_argument("--no-auto-trim", action="store_true")
    ap.add_argument("--out-name", default="")
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    nps, wrapper = load_nanopubs_any(args.nanopubs)
    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    para_map = read_json(pmap_path) if pmap_path.exists() else None

    if args.slice_only:
        sliced, n_trim = slice_nanopubs(nps, para_map=para_map)
        out_name = args.out_name or "nanopubs_sliced.json"
        out_path = args.work_dir / out_name
        out_obj = {"case_id": wrapper.get("case_id"), "nanopubs": sliced, "auto_trimmed_bloated_quotes": n_trim}
        write_json(out_path, out_obj)
        print(json.dumps({"wrote": str(out_path), "n_nanopubs": len(sliced), "auto_trimmed_bloated_quotes": n_trim}, ensure_ascii=False))
        return 0

    prov_by_id: Dict[str, Dict[str, Any]] = {}
    prov_path = args.provenance or (args.work_dir / "provenance_verification.json")
    if prov_path and prov_path.exists():
        pv = read_json(prov_path)
        if isinstance(pv, dict) and isinstance(pv.get("by_nanopub_id"), dict):
            prov_by_id = pv["by_nanopub_id"]

    do_trim = (not args.prove_only) and (not args.no_auto_trim)
    res = run_prover(nps, para_map=para_map, auto_trim=do_trim, prov_by_id=prov_by_id)
    out_name = args.out_name or "nanopubs_proved.json"
    out_path = args.work_dir / out_name
    write_json(out_path, res)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                **res["sufficiency_summary"],
                "n_scope_shrinkage": len(res["scope_shrinkage_audit"]),
                "n_abstract_overclaims": len(res["abstract_vs_results_audit"]),
                "n_sampling_audit": len(res["sampling_audit"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
