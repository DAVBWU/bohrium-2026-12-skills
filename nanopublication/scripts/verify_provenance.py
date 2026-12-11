#!/usr/bin/env python3
"""Deterministic provenance verifier: IDs, char_span, Methods anchors, quote/numeric grounding, and trust_tier."""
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
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "by",
    "with", "from", "as", "is", "are", "was", "were", "be", "been", "that",
    "this", "these", "those", "it", "its",
}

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

_METHOD_ANCHOR_RE = re.compile(
    r"\b(?:methods?|materials?|participants?|(?:human|study|experimental)\s+subjects?|cohort|control\s+group|dark\s+control|"
    r"protocol|apparatus|randomiz\w*|blinding|eyelink|exclusions?|exclusion\s+criteria|sampling|survey\s+design|"
    r"interview\s+protocol|archival\s+corpus|inclusion\s+criteria|instrument)\b",
    re.I,
)

_HIGH_SEVERITY_FLAGS = {
    "overbroad",
    "insufficient_evidence",
    "wrong_relation",
    "subject_mixup",
    "missing_source",
    "compound_not_split",
    "claim_evidence_conflict",
    "hedge_or_context_lost",
}


def _norm_text(s: str) -> str:
    s = s.translate(_NORM_TRANS).lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff.%+/-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _content_tokens(s: str) -> Set[str]:
    toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]", _norm_text(s))
    return {t for t in toks if t not in _STOPWORDS and (len(t) >= 2 or t.isdigit() or "\u4e00" <= t <= "\u9fff")}


_CLAIM_SKIP_ID_RE = re.compile(
    r"\b(?:fig(?:ure)?\.?|table|tab\.?|eq(?:uation)?\.?|section|sec\.?|ref\.?|p\.?|"
    r"covid|sars[- ]cov|il|tnf|ifn|cd|mmp|tgf|vegf|her|brca|tp|mir|cyp|hla|igg|"
    r"phase|stage|type|grade|tier|level|step|model|version|v)\s*[- ]?\s*\d+[a-z]?\b|\b[234][dD]\b",
    re.I,
)


_SUP_DIGITS = str.maketrans(
    {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-", "⁺": "+", "−": "-"}
)


_SCI_E_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[eE]\s*([+-]?\d+)(?![0-9_])")
_SCI_X10_RE = re.compile(r"(?<![A-Za-z0-9_])(-?(?:\d+(?:\.\d+)?|\.\d+))\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+))(?![0-9_])")


def _extract_numbers(text: str, *, expand_percent: bool = True, include_words: bool = True) -> Set[float]:
    nums: Set[float] = set()
    clean = (text or "").translate(_NORM_TRANS)
    clean = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_DIGITS), clean)
    # Scientific notation (1.2e-4, 3.5 × 10^-4, flattened 3.5 × 10-4, 1.2e-4M)
    for m in _SCI_E_RE.finditer(clean):
        try:
            v = float(f"{m.group(1)}e{m.group(2)}")
            nums.add(v)
            nums.add(abs(v))
        except ValueError:
            pass
    for m in _SCI_X10_RE.finditer(clean):
        try:
            exp = m.group(2) if m.group(2) is not None else m.group(3)
            v = float(m.group(1)) * (10.0 ** int(exp))
            nums.add(v)
            nums.add(abs(v))
        except (ValueError, OverflowError):
            pass
    clean_plain = _SCI_X10_RE.sub(" ", _SCI_E_RE.sub(" ", clean))
    # Supports APA leading-dot decimals (p = .001, r = -.21) and skips hyphen-attached identifiers (COVID-19, IL-6)
    for m in re.finditer(r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)([+-]?(?:\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))(\s*%)?", clean_plain):
        raw = m.group(1).replace(",", "").lstrip("+")
        try:
            v = float(raw)
        except ValueError:
            continue
        nums.add(v)
        nums.add(abs(v))
        if expand_percent:
            if m.group(2):
                nums.add(round(v / 100.0, 10))
                nums.add(round(abs(v) / 100.0, 10))
            elif 0.0 < abs(v) < 1.0:
                nums.add(round(abs(v) * 100.0, 10))
    if include_words:
        low = clean.lower()
        for m in _COMPOUND_WORD_NUM_RE.finditer(low):
            val = _TENS[m.group(1)] + (_ONES[m.group(2)] if m.group(2) else 0)
            nums.add(float(val))
        for m in _SINGLE_WORD_NUM_RE.finditer(low):
            nums.add(float(_ONES[m.group(1)]))
    return nums


_P_BOUND_RE = re.compile(
    r"\bp\s*(?:<|<=|≤)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)\s*[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+)))",
    re.I,
)
_P_VAL_RE = re.compile(
    r"\bp\s*(?:<|<=|≤|=)\s*(?:(0?\.\d+)|(\d+(?:\.\d+)?)\s*[eE]\s*([+-]?\d+)|(\d+(?:\.\d+)?)\s*[x×*]\s*10(?:\s*\^\s*([+-]?\d+)|\s*([+-]\d+)))",
    re.I,
)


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
    """Return claim p-value inequality thresholds (e.g. p < 0.01) satisfied by a smaller reported p-value in source_text (e.g. p = 0.003)."""
    c_clean = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_DIGITS), (claim_text or "").translate(_NORM_TRANS))
    s_clean = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", lambda m: "10^" + m.group(1).translate(_SUP_DIGITS), (source_text or "").translate(_NORM_TRANS))
    src_ps = [v for m in _P_VAL_RE.finditer(s_clean) for v in [_parse_p_match(m)] if v is not None and 0.0 <= v <= 1.0]
    if not src_ps:
        return set()
    satisfied: Set[float] = set()
    for m in _P_BOUND_RE.finditer(c_clean):
        bound = _parse_p_match(m)
        if bound is not None and any(sp <= bound + 1e-12 for sp in src_ps):
            satisfied.add(bound)
    return satisfied


def _num_in_set(target: float, pool: Set[float]) -> bool:
    tol = max(1e-5, abs(target) * 1e-3)
    return any(abs(target - c) <= tol or abs(abs(target) - abs(c)) <= tol for c in pool)


def _find_char_span(evidence: str, para_text: str) -> Optional[List[int]]:
    """Locate exact character offsets [start, end] of minimal_evidence (whitespace-flexible for PDF wraps)."""
    if not evidence or not para_text:
        return None
    idx = para_text.find(evidence)
    if idx != -1:
        return [idx, idx + len(evidence)]
    low_p = para_text.lower()
    low_e = evidence.lower()
    idx = low_p.find(low_e)
    if idx != -1:
        return [idx, idx + len(evidence)]
    # Whitespace-flexible match handles PDF intra-paragraph line wraps cleanly
    e_toks = [t for t in re.split(r"\s+", evidence.strip()) if t]
    if 2 <= len(e_toks) <= 80:
        pat = r"\s+".join(re.escape(t) for t in e_toks)
        m = re.search(pat, para_text, re.I)
        if m:
            return [m.start(), m.end()]
    # Check longest chunk split on ellipsis
    chunks = sorted([c.strip() for c in re.split(r"\.{2,}|…", evidence) if len(c.strip()) >= 12], key=len, reverse=True)
    for ch in chunks:
        idx = low_p.find(ch.lower())
        if idx != -1:
            return [idx, idx + len(ch)]
    return None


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


def _find_doc_method_anchors(doc_paras: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Identify Methods / Sample / Control paragraphs in a document to lower verification overhead."""
    anchors: List[Tuple[int, str, Dict[str, Any]]] = []
    for pid, rec in doc_paras.items():
        txt = str(rec.get("text") or "").strip()
        if len(txt) < 30:
            continue
        sec = str(rec.get("section") or "")
        if re.search(r"\babstract\b", sec, re.I):
            continue
        score = len(_METHOD_ANCHOR_RE.findall(txt))
        if re.search(r"\b(?:method|material|design|participant|sample|procedure)\b", sec, re.I):
            score += 3
        if score >= 2:
            anchors.append(
                (
                    score,
                    pid,
                    {
                        "paragraph_id": pid,
                        "section": sec or None,
                        "preview": (txt[:140] + "…") if len(txt) > 140 else txt,
                    },
                )
            )
    anchors.sort(key=lambda x: (-x[0], x[1]))
    return [a[2] for a in anchors[:3]]


def _check_evidence_grounded(evidence: str, para_text: str) -> Tuple[bool, float, str]:
    norm_p = _norm_text(para_text)
    if not norm_p:
        return False, 0.0, "empty_paragraph"
    chunks = [c.strip() for c in re.split(r"\.{2,}|…", evidence.strip()) if len(c.strip()) >= 4]
    if not chunks:
        chunks = [evidence.strip()]
    if sum(1 for ch in chunks if _norm_text(ch) in norm_p) == len(chunks):
        return True, 1.0, "exact_substring"
    etoks = _content_tokens(evidence)
    if not etoks:
        return True, 1.0, "short_text"
    ptoks = _content_tokens(para_text)
    overlap = len(etoks & ptoks) / max(1, len(etoks))
    return (overlap >= 0.55), round(overlap, 3), "token_overlap"


def _hit_codes(np: Dict[str, Any]) -> Set[str]:
    return {str(f.get("code")) for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit") and f.get("code")}


def compute_trust_tier(
    np: Dict[str, Any],
    *,
    id_verified: bool,
    evidence_grounded: bool,
    has_prov_error: bool,
) -> str:
    hits = _hit_codes(np)
    conf = normalize_str(np.get("confidence"))
    ev_type = normalize_str(np.get("evidence_type"))
    st = normalize_str(np.get("statement_type"))
    ep = np.get("epistemic_profile") if isinstance(np.get("epistemic_profile"), dict) else {}
    modality = normalize_str(ep.get("modality_strength"))
    if has_prov_error or (hits & _HIGH_SEVERITY_FLAGS) or conf in {"insufficient", "unreported"}:
        return "tier3_flagged_review"
    if st in {"citation_of_others", "speculation"} or modality == "tentative":
        return "tier2_scoped_or_inferred"
    if id_verified and evidence_grounded and ev_type == "direct_evidence" and conf == "reported" and not hits:
        return "tier1_verified_direct"
    return "tier2_scoped_or_inferred"


def verify(nanopubs: List[Dict[str, Any]], para_map: Dict[str, Any]) -> Dict[str, Any]:
    by_doc, pid_to_docs = _build_lookup(para_map)
    known_docs = set(by_doc.keys())
    doc_method_anchors = {doc_id: _find_doc_method_anchors(pdict) for doc_id, pdict in by_doc.items()}

    issues: List[Dict[str, Any]] = []
    by_nanopub_id: Dict[str, Dict[str, Any]] = {}
    tier_counts = {"tier1_verified_direct": 0, "tier2_scoped_or_inferred": 0, "tier3_flagged_review": 0}

    locator_present = 0
    id_verified_total = 0
    evidence_checked = 0
    evidence_grounded_total = 0
    numeric_checked = 0
    numeric_verified = 0

    for idx, np in enumerate(nanopubs):
        nid = str(np.get("nanopub_id") or f"idx_{idx}")
        loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
        doc_id = str(loc.get("source_document_id") or "").strip()
        pid = str(loc.get("paragraph_id") or "").strip()
        hits = _hit_codes(np)

        if emptyish(doc_id) or emptyish(pid):
            if "missing_source" not in hits:
                issues.append(
                    {
                        "index": idx,
                        "nanopub_id": nid,
                        "type": "missing_locator_unflagged",
                        "severity": "warning",
                        "detail": "locator missing source_document_id or paragraph_id.",
                    }
                )
            tier = compute_trust_tier(np, id_verified=False, evidence_grounded=False, has_prov_error=False)
            tier_counts[tier] += 1
            by_nanopub_id[nid] = {
                "trust_tier": tier,
                "provenance_detail": {"id_verified": False, "evidence_grounded": False, "char_span": None, "method_anchors": []},
            }
            continue

        locator_present += 1
        item_has_error = False
        if doc_id not in known_docs:
            # Advisory warning when document wasn't indexed (e.g., PDF extracted directly by runtime tool)
            issues.append(
                {
                    "index": idx,
                    "nanopub_id": nid,
                    "source_document_id": doc_id,
                    "paragraph_id": pid,
                    "type": "unindexed_document_id",
                    "severity": "warning",
                    "detail": f"source_document_id {doc_id!r} not in paragraph_map (known: {sorted(known_docs)}).",
                }
            )
            tier = compute_trust_tier(np, id_verified=False, evidence_grounded=False, has_prov_error=False)
            tier_counts[tier] += 1
            by_nanopub_id[nid] = {
                "trust_tier": tier,
                "provenance_detail": {"id_verified": False, "evidence_grounded": False, "char_span": None, "method_anchors": []},
            }
            continue

        # If document in paragraph_map only has placeholder(s) (un-ingested PDF), skip strict check without error
        doc_paras = by_doc[doc_id]
        if all(isinstance(r, dict) and r.get("source") == "placeholder" for r in doc_paras.values()):
            tier = compute_trust_tier(np, id_verified=False, evidence_grounded=False, has_prov_error=False)
            tier_counts[tier] += 1
            by_nanopub_id[nid] = {
                "trust_tier": tier,
                "provenance_detail": {"id_verified": False, "evidence_grounded": False, "char_span": None, "method_anchors": []},
            }
            continue

        para_rec = doc_paras.get(pid)
        if para_rec is None and ":" in pid:
            bare = pid.split(":", 1)[1]
            if bare in doc_paras:
                para_rec = doc_paras[bare]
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
            is_cross = bool(owners and doc_id not in owners)
            err_type = "cross_document_paragraph_mismatch" if is_cross else "unknown_paragraph_id"
            sev = "error" if is_cross else "warning"
            item_has_error = is_cross
            issues.append(
                {
                    "index": idx,
                    "nanopub_id": nid,
                    "source_document_id": doc_id,
                    "paragraph_id": pid,
                    "type": err_type,
                    "severity": sev,
                    "detail": (
                        f"paragraph_id {pid!r} belongs to {owners}, not {doc_id!r}."
                        if is_cross
                        else f"paragraph_id {pid!r} not found in document {doc_id!r}."
                    ),
                }
            )
            tier = compute_trust_tier(np, id_verified=False, evidence_grounded=False, has_prov_error=item_has_error)
            tier_counts[tier] += 1
            by_nanopub_id[nid] = {
                "trust_tier": tier,
                "provenance_detail": {
                    "id_verified": False,
                    "evidence_grounded": False,
                    "char_span": None,
                    "method_anchors": doc_method_anchors.get(doc_id, []),
                },
            }
            continue

        id_verified_total += 1
        para_text = str(para_rec.get("text") or "")
        ev_grounded = False
        char_span: Optional[List[int]] = None

        if para_rec.get("source") != "placeholder" and para_text.strip():
            evid = str(np.get("minimal_evidence") or "").strip()
            if evid and not emptyish(evid):
                evidence_checked += 1
                ok_e, score, method = _check_evidence_grounded(evid, para_text)
                ev_grounded = ok_e
                char_span = _find_char_span(evid, para_text)
                if ok_e:
                    evidence_grounded_total += 1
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

            conf = normalize_str(np.get("confidence"))
            if conf == "reported" and "claim_evidence_conflict" not in hits and "insufficient_evidence" not in hits:
                backed = str(np.get("evidence_backed_claim") or "")
                backed_clean = _CLAIM_SKIP_ID_RE.sub(" ", backed)
                claim_nums = {
                    x for x in _extract_numbers(backed_clean, expand_percent=False, include_words=False)
                    if (0 < abs(x) < 1) or (2 <= abs(x) < 1900) or abs(x) > 2099
                }
                if claim_nums:
                    numeric_checked += 1
                    source_nums = _extract_numbers(para_text + " " + evid, expand_percent=True, include_words=True)
                    raw_s_list = sorted(_extract_numbers(para_text + " " + evid, expand_percent=False, include_words=False))[:60]
                    derived = {abs(a - b) for a in raw_s_list for b in raw_s_list}
                    pool = source_nums | derived | _p_bounds_satisfied(backed, para_text + " " + evid)
                    missing_nums = [x for x in sorted(claim_nums) if not _num_in_set(x, pool)]
                    if not missing_nums:
                        numeric_verified += 1
                    else:
                        # Check whether missing numbers (e.g., Methods n=48) exist elsewhere in the SAME document before raising hard error
                        doc_nums: Set[float] = set()
                        matched_pids: List[str] = []
                        for other_pid, other_rec in by_doc.get(doc_id, {}).items():
                            if other_pid == pid:
                                continue
                            if re.search(r"\b(?:references|bibliography|acknowledg)\b", str(other_rec.get("section") or ""), re.I):
                                continue
                            o_nums = _extract_numbers(str(other_rec.get("text") or ""))
                            if any(_num_in_set(mn, o_nums) for mn in missing_nums):
                                matched_pids.append(other_pid)
                            doc_nums |= o_nums
                        still_missing = [x for x in missing_nums if not _num_in_set(x, doc_nums)]
                        if not still_missing:
                            numeric_verified += 1
                            issues.append(
                                {
                                    "index": idx,
                                    "nanopub_id": nid,
                                    "source_document_id": doc_id,
                                    "paragraph_id": pid,
                                    "type": "numeric_from_other_paragraph",
                                    "severity": "warning",
                                    "numbers": missing_nums,
                                    "matched_paragraphs": matched_pids[:4],
                                    "detail": (
                                        f"Numbers {missing_nums} in evidence_backed_claim appear elsewhere in {doc_id} "
                                        f"({matched_pids[:4]}), not directly in {pid!r}."
                                    ),
                                }
                            )
                        else:
                            item_has_error = True
                            issues.append(
                                {
                                    "index": idx,
                                    "nanopub_id": nid,
                                    "source_document_id": doc_id,
                                    "paragraph_id": pid,
                                    "type": "reported_numeric_not_in_paragraph",
                                    "severity": "error",
                                    "missing_numbers": still_missing,
                                    "detail": (
                                        f"evidence_backed_claim (confidence=reported) contains numbers {still_missing} "
                                        f"not present in minimal_evidence, paragraph {pid!r}, or document {doc_id!r}."
                                    ),
                                }
                            )

        tier = compute_trust_tier(np, id_verified=True, evidence_grounded=ev_grounded, has_prov_error=item_has_error)
        tier_counts[tier] += 1
        # Filter out self-anchor if cited paragraph itself is a method paragraph
        doc_anchors = doc_method_anchors.get(doc_id, [])
        is_self_method = any(a["paragraph_id"] == pid for a in doc_anchors)
        m_anchors = [
            {"paragraph_id": a["paragraph_id"], "section": a.get("section"), "preview": str(a.get("preview") or "")[:100]}
            for a in doc_anchors
            if a["paragraph_id"] != pid
        ][:1]
        by_nanopub_id[nid] = {
            "trust_tier": tier,
            "provenance_detail": {
                "id_verified": True,
                "evidence_grounded": ev_grounded,
                "char_span": char_span,
                "section": para_rec.get("section"),
                "cited_paragraph_is_method": is_self_method,
                "method_anchors": m_anchors,
            },
        }

    hard_errors = [i for i in issues if i.get("severity") == "error"]
    warnings = [i for i in issues if i.get("severity") == "warning"]
    rate = round(id_verified_total / locator_present, 4) if locator_present else 1.0

    return {
        "ok": len(hard_errors) == 0,
        "summary": {
            "total_nanopubs": len(nanopubs),
            "locator_present": locator_present,
            "id_verified": id_verified_total,
            "evidence_checked": evidence_checked,
            "evidence_grounded": evidence_grounded_total,
            "numeric_checked": numeric_checked,
            "numeric_verified": numeric_verified,
            "id_grounding_rate": rate,
            "n_errors": len(hard_errors),
            "n_warnings": len(warnings),
        },
        "trust_tier_summary": tier_counts,
        "by_nanopub_id": by_nanopub_id,
        "issues": issues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify nanopub provenance, char spans, Methods anchors & trust tiers")
    ap.add_argument("--nanopubs", type=Path, required=True, help="Nanopubs JSON file or shard directory")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_path.exists():
        out = {
            "ok": False,
            "summary": {"n_errors": 1, "n_warnings": 0},
            "trust_tier_summary": {},
            "by_nanopub_id": {},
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
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "ok": report["ok"],
                **report["summary"],
                "trust_tier_summary": report["trust_tier_summary"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
