#!/usr/bin/env python3
"""Pre-Extraction Cross-Document Alignment Radar & Automated Citation-Fidelity Auditor (Multidoc 4.0).

Runs immediately after paragraph segmentation (before LLM extraction) with zero third-party dependencies:
  1. Mines per-paper 7-group extraction cues (OBJECT, DATA, METHOD, CONDITION, METRIC/QUANT, NULL/NEG, LIMIT).
  2. Discovers corpus-defined scientific acronyms ("methylene blue (MB)") & early cross-paper unit/condition divergences.
  3. Automatically scans in-corpus citations (Paper B citing Paper A) and audits Citation Fidelity
     (caveat erasure, polarity flip, numeric drift) with exact dual (citing_pid <-> cited_pid) locators.
  4. Maps every workorder comparison_question to top candidate [§paragraph_id] locations across all papers.

Emits a single <=6 KB /app/work/alignment_radar.md + /app/work/alignment_radar.json so Agent extraction achieves
higher recall/accuracy in fewer turns.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import default_work_dir, ensure_dir, load_merged_workorder, read_json, write_json

_MAX_RADAR_MD_BYTES = 6000
_MAX_CITATION_AUDITS = 15

# Abbreviation-safe & CJK-aware sentence splitter
_SENT_SPLIT_RE = re.compile(
    r"(?<=[。！？])\s*|"
    r"(?<=[.!?])(?<!\bet al\.)(?<!\bFig\.)(?<!\bFigs\.)(?<!\bTab\.)(?<!\bEq\.)(?<!\bSec\.)(?<!\bRef\.)(?<!\bDr\.)(?<!\bProf\.)"
    r"(?<!\bvs\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bNo\.)(?<!\bVol\.)(?<!\bpp\.)\s+(?=[A-Z0-9(\[\u4e00-\u9fff])"
)

_QUANT_RE = re.compile(
    r"(?:(?<![A-Za-z0-9_])p\s*[<=>≤≥]\s*0?\.\d+|\b(?:95%\s*ci|or\s*[:=]|hr\s*[:=]|rr\s*[:=]|r\s*=\s*-?0?\.\d+|"
    r"f\(\d+,\s*\d+\)|t\(\d+\)|auc|auroc|auprc|f1|rmse|mae|accuracy|yield|removal|degradation|"
    r"(?:mean|median|sd|gpa|score|gain|effect\s+size)\s*(?:=|of|was|:)?\s*-?\d+(?:\.\d+)?)\b|"
    r"\d+(?:\.\d+)?\s*(?:%|±|mg/l|g/l|mg/kg|ug/l|μg/l|µg/l|mmhg|mmol|μmol|umol|nm\b|ml\b|ms\b|min(?:utes?)?\b|h\b|hours?|gpu-h|°c|℃|w/m2)|"
    r"\bn\s*=\s*\d+)",
    re.I,
)
_UNIT_SCAN_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(%|mg/L|g/L|mg/mL|μg/L|µg/L|ug/L|μM|µM|uM|mM|mmol/L|mmHg|mL|nm|ms|minutes?|min|hours?|h|GPU-h|W/m2|mW/cm2|°C|℃|K|mg/kg|g/cm3|m2/g)(?=\b|[^A-Za-z0-9_]|$)",
    re.I,
)
_NULL_NEG_RE = re.compile(
    r"\b(?:did\s+not\s+(?:survive|reach|achieve|differ|improve|reduce|increase|change|show)|"
    r"no\s+(?:statistically\s+)?significant\s+(?:difference|effect|change|improvement|association)|"
    r"not\s+statistically\s+significant|null\s+(?:effect|result|finding)|failed\s+to\s+(?:reach|generalize|improve|replicate)|"
    r"p\s*(?:>=|≥|>|=)\s*0?\.(?:0[5-9]|[1-9]\d*)|no\s+evidence\s+of|unchanged)\b|"
    r"(?:无显著差异|未达到统计学显著|不显著|未观察到明显|未通过多重检验)",
    re.I,
)
_SIG_P_RE = re.compile(r"(?<![A-Za-z0-9_])p\s*(?:<|<=|≤|=)\s*(?:0?\.0[0-4]\d*|0?\.00\d*|\d+(?:\.\d+)?[eE]-\d+|10\s*\^\s*-\d+)", re.I)
_LIMIT_RE = re.compile(
    r"\b(?:limitation|limitations|caveat|pilot\s+study|preliminary|exploratory|in\s+vitro|ex\s+vivo|"
    r"single[- ]center|small\s+sample|cross[- ]sectional|retrospective|cannot\s+establish\s+causality|"
    r"only\s+(?:in|for|under|tested)|restricted\s+to|limited\s+to|did\s+not\s+test|underpowered|dark\s+control|"
    r"were\s+not\s+(?:studied|measured|collected|reported|tested)|was\s+not\s+(?:studied|measured|collected|reported|tested)|"
    r"grade-\d+\s+only|single\s+cohort|not\s+generaliz\w*)\b|"
    r"(?:局限性|样本量较小|仅在体外|探索性|初步|单中心|横断面|无法确立因果|仅适用于|未(?:检测|研究|测量|纳入))",
    re.I,
)
_METHOD_COND_RE = re.compile(
    r"\b(?:methods?|protocol|catalyst|dye|pollutant|methylene\s+blue|rhodamine|methyl\s+orange|dataset|split|"
    r"benchmark|cohort|randomized|double[- ]blind|placebo|wavelength|uv|visible\s+light|ph\s*=?\s*\d|"
    r"temperature|dosage|budget|epochs?|gpu|baseline|survey|sampling|tutoring|classroom|curriculum)\b|"
    r"(?:方法|协议|催化剂|染料|污染物|数据集|队列|随机对照|波长|光照|剂量|预算|基线)",
    re.I,
)
_ACRONYM_DEF_RE = re.compile(
    r"\b([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9][A-Za-z0-9\-]*){0,5})\s*\(([A-Z][A-Za-z0-9\-]{1,7})\)"
)
_CITE_INLINE_ETAL_RE = re.compile(r"\b([A-Z][A-Za-z\-]{1,})\s+et\s+al\.?,?\s*\(?\s*((?:19|20)\d{2}[a-z]?)\s*\)?")
_CITE_INLINE_TWO_RE = re.compile(r"\b([A-Z][A-Za-z\-]{1,})\s+(?:and|&)\s+([A-Z][A-Za-z\-]{1,})\s*,?\s*\(\s*((?:19|20)\d{2}[a-z]?)\s*\)")
_CITE_PAREN_BLOCK_RE = re.compile(r"\(([^()]{5,180})\)")
_CITE_PAREN_ITEM_RE = re.compile(
    r"^\s*(?:(?:e\.g\.|see|cf\.|also)\s*,?\s*)?([A-Z][A-Za-z\-]{1,})(?:\s+(?:et\s+al\.?|(?:and|&)\s+([A-Z][A-Za-z\-]{1,})))?,?\s*((?:19|20)\d{2}[a-z]?)\s*$"
)
_CITE_CJK_INLINE_RE = re.compile(r"([\u4e00-\u9fff]{2,4})\s*等人?\s*[（(\[]\s*((?:19|20)\d{2}[a-z]?)\s*[）)\]]")
_CITE_CJK_PAREN_RE = re.compile(r"[（(]\s*([\u4e00-\u9fff]{2,4})\s*等人?[，,\s]+((?:19|20)\d{2}[a-z]?)\s*[）)]")
_NOISE_NUM_RE = re.compile(
    r"\[\s*\d+(?:[\s,–\-]+\d+)*\s*\]|"
    r"\b(?:Table|Tab\.?|Fig\.?|Figures?|Section|Sec\.?|Eq\.?|Equation|Ref\.?|Experiment|Exp\.?|Study|Group)\s*\d+(?:\.\d+)*|"
    r"(?<![A-Za-z0-9_])p\s*(?:<|<=|≤|>|>=|≥)\s*(?:0?\.\d+|\d+(?:\.\d+)?[eE][+-]?\d+|10\s*\^\s*[+-]?\d+)",
    re.I,
)
_CLAUSE_SPLIT_RE = re.compile(r"(?:\b(?:while|whereas|however|although|but)\b|[;；]|(?:而|但是?|然而|相反))", re.I)
_UP_POL_RE = re.compile(
    r"\b(?:increas\w*|improv\w*|enhanc\w*|elevat\w*|higher|outperform\w*|effective|confirm\w*|demonstrat\w*\s+(?:strong|broad|universal|significant)|superior|achieves?|achieved|9[0-9]%|8[0-9]%)\b|"
    r"(?:显著提高|显著增加|有效|优于|证实|普遍有效)",
    re.I,
)
_DOWN_NULL_POL_RE = re.compile(
    r"\b(?:decreas\w*|reduc\w*|lower\w*|underperform\w*|ineffective|no\s+(?:statistically\s+)?significant|did\s+not\s+(?:improve|differ|reach|survive)|failed\s+to|null\s+effect)\b|"
    r"(?:降低|减少|无效|无显著差异|未达到统计学显著|未能)",
    re.I,
)
_UNIVERSAL_BOOST_RE = re.compile(
    r"\b(?:all\s+(?:dyes|patients|datasets|conditions|populations|cases)|universally|broad[- ]spectrum|definitively|proves?|proved|clinically\s+effective|generalizes?\s+across)\b|"
    r"(?:所有|普遍|全面有效|确立了因果|临床有效)",
    re.I,
)
_CONTRAST_CITE_RE = re.compile(
    r"\b(?:unlike|in\s+contrast\s+to|contrary\s+to|compared\s+(?:with|to)|differ\w*\s+from|whereas|by\s+contrast|our\s+(?:study|method|model|approach|catalyst|trial|results?)|we\s+(?:achieved|observed|found|obtained))\b|"
    r"(?:与.*不同|相比之下|相反|本研究|我们(?:获得|发现|取得))",
    re.I,
)
_META_HEADER_RE = re.compile(r"^(?:title|authors?|abstract|keywords?|doi|journal|published)\s*[:：]", re.I)
_META_STOP = {"title", "authors", "author", "abstract", "keywords", "doi", "journal", "published", "pilot", "evaluation", "follow"}
_STOPWORDS = {
    "in", "on", "at", "by", "of", "to", "as", "is", "be", "an", "or", "we", "it", "all", "our", "its", "via", "per", "may",
    "the", "and", "for", "that", "with", "this", "from", "were", "have", "has", "been", "are", "was", "not",
    "but", "can", "also", "into", "more", "than", "their", "these", "those", "which", "such", "when", "where",
    "while", "using", "used", "based", "study", "paper", "results", "showed", "found", "reported", "between",
    "under", "after", "compared", "relative", "group", "groups", "effect", "effects", "method", "analysis",
    "data", "table", "figure", "section", "et", "al",
}
_ACRONYM_BLACKLIST = {"CI", "SD", "SE", "IQR", "OR", "HR", "RR", "DF", "ID", "VS", "EG", "IE", "US", "UK", "EU", "UN", "NO", "FIG", "TAB", "EQ", "REF", "DOI", "URL", "PDF", "XML", "JSON", "CSV", "HTTP"}


def _tokens(text: str) -> Set[str]:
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


def _split_sentences(text: str) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    out = []
    for seg in _SENT_SPLIT_RE.split(clean):
        s = seg.strip()
        min_l = 8 if re.search(r"[\u4e00-\u9fff]", s) else 16
        if len(s) >= min_l:
            out.append(s)
    return out or ([clean] if len(clean) >= 10 else [])


def _extract_nums(text: str, expand_pct: bool = False) -> Set[float]:
    nums: Set[float] = set()
    cleaned = _NOISE_NUM_RE.sub(" ", text or "")
    for m in re.finditer(r"(?<![A-Za-z0-9_.])(-?(?:\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))(\s*%)?", cleaned):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        if 1900 <= abs(v) <= 2099:
            continue
        av = abs(v)
        if av >= 2 or (0 < av < 1):
            nums.add(av)
            if expand_pct:
                if m.group(2):
                    nums.add(round(av / 100.0, 6))
                elif 0 < av < 1:
                    nums.add(round(av * 100.0, 6))
    return nums


def _extract_corpus_acronyms(by_doc: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, str]:
    """Learn strictly unambiguous parenthetical acronym definitions across the corpus (drops any conflicting/ambiguous acronym)."""
    _LEAD_STOP = {"the", "a", "an", "of", "in", "for", "with", "by", "to", "on", "and", "or", "whereas", "while", "using", "from", "at", "as", "is", "are", "was", "were", "that", "this", "degraded", "tested", "evaluated"}
    meanings: Dict[str, Set[str]] = {}
    for pdict in by_doc.values():
        if not isinstance(pdict, dict):
            continue
        for prec in pdict.values():
            txt = str((prec or {}).get("text") or "")
            for m in _ACRONYM_DEF_RE.finditer(txt):
                raw_phrase = re.sub(r"\s+", " ", m.group(1)).strip()
                acr = m.group(2).strip()
                if acr.upper() in _ACRONYM_BLACKLIST or len(acr) < 2 or len(acr) > 7:
                    continue
                words = [w for w in raw_phrase.split() if w]
                if not words:
                    continue
                acr_l = acr.lower()
                acr_digits = "".join(ch for ch in acr_l if ch.isdigit())
                matched_phrase: Optional[str] = None
                # Pick shortest right-hand suffix whose letters & digits strictly align with acr (no suffix-ignoring!)
                for k in range(1, min(len(words), 5) + 1):
                    sub = words[-k:]
                    if sub[0].lower() in _LEAD_STOP:
                        continue
                    sub_str = " ".join(sub)
                    sub_l = sub_str.lower()
                    if len(sub_l) < len(acr_l) + 2:
                        continue
                    # Reject acronyms with digits (e.g. CG1, TP53) unless the exact digits appear in the expanded phrase
                    if acr_digits and acr_digits not in sub_l:
                        continue
                    content_w = [w for w in sub if w.lower() not in {"of", "and", "in", "for", "the", "on", "to"}]
                    initials = "".join(w[0].lower() for w in content_w if w)
                    ok_align = (initials == acr_l)
                    if not ok_align and sub[0][0].lower() == acr_l[0]:
                        # Ordered subsequence match across phrase (e.g. RhB -> Rhodamine B), every char of acr_l must match
                        pos = 0
                        hits = 0
                        for ch in acr_l:
                            idx = sub_l.find(ch, pos)
                            if idx != -1:
                                hits += 1
                                pos = idx + 1
                        ok_align = (hits == len(acr_l)) and (len(sub) >= 2 or len(acr_l) >= 3)
                    if ok_align:
                        matched_phrase = sub_l
                        break
                if matched_phrase:
                    meanings.setdefault(acr_l, set()).add(matched_phrase)

    # Strictly keep ONLY acronyms that have a single unambiguous expansion across the entire corpus
    return {acr_l: next(iter(phrases)) for acr_l, phrases in meanings.items() if len(phrases) == 1}


def _extract_citation_mentions(sent: str) -> List[Tuple[str, Optional[str], str]]:
    """Extract (first_author_surname_or_cjk, optional_second_surname, year) from English/APA/CJK citations."""
    hits: List[Tuple[str, Optional[str], str]] = []
    seen: Set[Tuple[str, Optional[str], str]] = set()

    def _add(s1: str, s2: Optional[str], yr: str) -> None:
        a = (s1 or "").strip().lower()
        b = (s2 or "").strip().lower() or None
        y = re.sub(r"[a-z]$", "", (yr or "").strip())
        if a and y and (a, b, y) not in seen:
            seen.add((a, b, y))
            hits.append((a, b, y))

    for m in _CITE_INLINE_ETAL_RE.finditer(sent):
        _add(m.group(1), None, m.group(2))
    for m in _CITE_INLINE_TWO_RE.finditer(sent):
        _add(m.group(1), m.group(2), m.group(3))
    for bm in _CITE_PAREN_BLOCK_RE.finditer(sent):
        for seg in re.split(r"[;；]", bm.group(1)):
            im = _CITE_PAREN_ITEM_RE.match(seg)
            if im:
                _add(im.group(1), im.group(2), im.group(3))
    for m in _CITE_CJK_INLINE_RE.finditer(sent):
        span = m.group(1)
        for k in range(2, min(len(span), 4) + 1):
            _add(span[-k:], None, m.group(2))
    for m in _CITE_CJK_PAREN_RE.finditer(sent):
        span = m.group(1)
        for k in range(2, min(len(span), 4) + 1):
            _add(span[-k:], None, m.group(2))
    return hits


def _build_doc_signatures(
    by_doc: Dict[str, Dict[str, Dict[str, Any]]],
    workorder: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Build lightweight first-author/co-author/year/title/alias signature for every corpus paper."""
    sigs: Dict[str, Dict[str, Any]] = {}
    wo_docs: Dict[str, Dict[str, Any]] = {}
    if isinstance(workorder, dict):
        for lk in ("documents", "corpus", "papers", "sources"):
            if isinstance(workorder.get(lk), list):
                for d in workorder[lk]:
                    if isinstance(d, dict):
                        sid = str(d.get("source_document_id") or d.get("source_id") or d.get("id") or "")
                        if sid:
                            wo_docs[sid] = d

    def _parse_author_list(raw_str: str, first_out: Set[str], all_out: Set[str]) -> None:
        parts = [p.strip() for p in re.split(r"[;；\n、]+|(?:\band\b)|[&和与]", raw_str) if p.strip()]
        # Also split comma-separated full names when no semicolons exist (e.g. "J. Smith, K. Chen")
        if len(parts) == 1 and "," in parts[0]:
            c_parts = [p.strip() for p in parts[0].split(",") if p.strip()]
            if len(c_parts) >= 2 and all(len(p.split()) >= 2 or re.search(r"[\u4e00-\u9fff]", p) for p in c_parts):
                parts = c_parts
        for idx_p, seg in enumerate(parts):
            cjk_names = re.findall(r"[\u4e00-\u9fff]{2,4}", seg)
            lat_toks = [t for t in re.findall(r"[A-Z][a-zA-Z\-]{1,}", seg) if t.lower() not in _STOPWORDS]
            found_for_seg: List[str] = []
            if cjk_names:
                found_for_seg.append(cjk_names[0].lower())
                if len(cjk_names[0]) >= 2:
                    found_for_seg.append(cjk_names[0][0].lower())
            if lat_toks:
                found_for_seg.append(lat_toks[-1].lower())
            for nm in found_for_seg:
                all_out.add(nm)
                if idx_p == 0:
                    first_out.add(nm)

    for doc_id, pdict in by_doc.items():
        if not isinstance(pdict, dict):
            continue
        first_texts = [str((r or {}).get("text") or "") for r in list(pdict.values())[:3]]
        head_blob = "\n".join(first_texts[:2])
        wd = wo_docs.get(doc_id) or {}

        first_surnames: Set[str] = set()
        all_surnames: Set[str] = set()
        years: Set[str] = set()
        # 1. From workorder metadata if available
        raw_auth = wd.get("authors") or wd.get("author") or ""
        if isinstance(raw_auth, list):
            raw_auth = "; ".join(str(x) for x in raw_auth)
        if raw_auth:
            _parse_author_list(str(raw_auth), first_surnames, all_surnames)
        if wd.get("year") and re.match(r"^(19|20)\d{2}$", str(wd["year"])):
            years.add(str(wd["year"]))

        # 2. From explicit author/header lines in first 2 header paragraphs (stop before body sentences after year/period)
        for m in re.finditer(r"(?:authors?|by|作者)\s*[:：]\s*([^\n]{2,160})", head_blob, re.I):
            raw_line = m.group(1)
            for ym in re.finditer(r"\b((?:19|20)\d{2})\b", raw_line[:120]):
                years.add(ym.group(1))
            auth_part = re.split(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)|(?<![A-Z])\.\s+(?=[A-Z\u4e00-\u9fff])|。", raw_line, maxsplit=1)[0]
            _parse_author_list(auth_part, first_surnames, all_surnames)
        for line in head_blob.splitlines()[:6]:
            if _META_HEADER_RE.match(line.strip()) or re.search(r"(?:作者|年份|发表|DOI|arXiv|Journal)", line, re.I):
                for ym in re.finditer(r"\b((?:19|20)\d{2})\b", line):
                    years.add(ym.group(1))
        # Fallback: surname/year embedded in doc_id (e.g. "Smith2022", "Li_2024", "Zhang2023")
        m_id = re.match(r"^([A-Z][a-z]{1,})[_\-\s]?((?:19|20)\d{2})\b", doc_id)
        if m_id:
            first_surnames.add(m_id.group(1).lower())
            all_surnames.add(m_id.group(1).lower())
            years.add(m_id.group(2))
        m_cjk_id = re.match(r"^([\u4e00-\u9fff]{2,4})[_\-\s]?((?:19|20)\d{2})\b", doc_id)
        if m_cjk_id:
            first_surnames.add(m_cjk_id.group(1).lower())
            all_surnames.add(m_cjk_id.group(1).lower())
            years.add(m_cjk_id.group(2))

        # 3. Title tokens
        title = str(wd.get("title") or wd.get("paper") or (first_texts[0].splitlines()[0] if first_texts and first_texts[0] else ""))
        title_toks = _tokens(title)

        # 4. Also allow matching by explicit doc_id token (e.g., "Paper A", "Study S1")
        doc_alias_re = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(doc_id.replace('_', ' '))}(?![A-Za-z0-9_])", re.I)

        sigs[doc_id] = {
            "first_surnames": first_surnames,
            "surnames": all_surnames,
            "years": years,
            "title_toks": title_toks,
            "doc_alias_re": doc_alias_re,
        }
    return sigs


def audit_in_corpus_citations(
    by_doc: Dict[str, Dict[str, Dict[str, Any]]],
    workorder: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Detect Paper B citing Paper A inside the same corpus and audit caveat erasure, polarity flip, and numeric drift."""
    if len(by_doc) < 2:
        return []
    sigs = _build_doc_signatures(by_doc, workorder)

    # Pre-index non-Reference paragraphs for each potential cited paper
    doc_body_paras: Dict[str, List[Tuple[str, str, Set[str], Set[float]]]] = {}
    for did, pdict in by_doc.items():
        if not isinstance(pdict, dict):
            continue
        rows = []
        for pid, prec in pdict.items():
            if not isinstance(prec, dict) or prec.get("source") == "placeholder":
                continue
            sec = str(prec.get("section") or "")
            if re.search(r"\b(?:references|bibliography|acknowledg)\b|(?:参考文献|致谢)", sec, re.I):
                continue
            txt = str(prec.get("text") or "")
            if len(txt) < 20:
                continue
            rows.append((pid, txt, _tokens(txt), _extract_nums(txt, expand_pct=True)))
        doc_body_paras[did] = rows

    best_by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    for citing_doc, pdict in sorted(by_doc.items()):
        if not isinstance(pdict, dict):
            continue
        for citing_pid, prec in pdict.items():
            if not isinstance(prec, dict) or prec.get("source") == "placeholder":
                continue
            sec = str(prec.get("section") or "")
            if re.search(r"\b(?:references|bibliography)\b|(?:参考文献)", sec, re.I):
                continue
            para_txt = str(prec.get("text") or "")
            for sent in _split_sentences(para_txt):
                sent_toks = _tokens(sent)
                # Check which other corpus paper(s) this sentence cites
                cited_targets: List[Tuple[str, str]] = []
                ay_hits = _extract_citation_mentions(sent)

                for target_doc, tsig in sigs.items():
                    if target_doc == citing_doc:
                        continue
                    matched_basis = ""
                    for sur1, sur2, yr in ay_hits:
                        if sur1 in tsig["first_surnames"]:
                            if sur2 and len(tsig["surnames"]) >= 2 and sur2 not in tsig["surnames"]:
                                continue
                            yr_ok = (yr in tsig["years"]) or (not tsig["years"] and len(sent_toks & tsig["title_toks"]) >= 2)
                            if yr_ok:
                                matched_basis = f"author_year:{sur1}_{yr}"
                                break
                    if not matched_basis and len(target_doc) >= 4 and tsig["doc_alias_re"].search(sent):
                        if re.search(r"\b(?:report\w*|show\w*|found|demonstrat\w*|claim\w*|suggest\w*|accord\w*|cit\w*|prior|previous|earlier|study|paper)\b|(?:报道|显示|发现|指出|认为|研究)", sent, re.I):
                            matched_basis = f"doc_ref:{target_doc}"
                    if matched_basis:
                        cited_targets.append((target_doc, matched_basis))

                if not cited_targets:
                    continue

                sent_nums = _extract_nums(sent, expand_pct=False)
                sent_has_cav = bool(_LIMIT_RE.search(sent) or _NULL_NEG_RE.search(sent))
                sent_up = bool(_UP_POL_RE.search(sent)) and not bool(_DOWN_NULL_POL_RE.search(sent))
                sent_boost = bool(_UNIVERSAL_BOOST_RE.search(sent))
                sent_contrast = bool(_CONTRAST_CITE_RE.search(sent))

                for target_doc, basis in cited_targets:
                    target_paras = doc_body_paras.get(target_doc) or []
                    if not target_paras:
                        continue
                    tsig = sigs[target_doc]
                    # Exclude cited author surnames & header labels so author blocks ("Authors: J. Smith") don't beat empirical results paragraphs
                    match_sent_toks = sent_toks - tsig["surnames"] - _META_STOP
                    if not match_sent_toks:
                        match_sent_toks = sent_toks
                    # Find best matching original paragraph in target_doc (content overlap + empirical/caveat relevance)
                    best_row = None
                    best_score = -1.0
                    has_non_header = any(
                        not (_META_HEADER_RE.match(r[1].strip()) and not (_QUANT_RE.search(r[1]) or _NULL_NEG_RE.search(r[1])))
                        for r in target_paras
                    )
                    for t_pid, t_txt, t_toks, t_nums in target_paras:
                        clean_t_toks = t_toks - tsig["surnames"] - _META_STOP
                        shared = match_sent_toks & clean_t_toks
                        ov = len(shared) / max(4, min(len(match_sent_toks), len(clean_t_toks))) if (match_sent_toks and clean_t_toks) else 0.0
                        raw_ov = len(shared) / max(1, min(len(match_sent_toks), len(clean_t_toks))) if (match_sent_toks and clean_t_toks) else 0.0
                        is_meta_header = bool(_META_HEADER_RE.match(t_txt.strip()) and not (_QUANT_RE.search(t_txt) or _NULL_NEG_RE.search(t_txt)))
                        num_bonus = 0.25 if (sent_nums and t_nums and any(any(abs(a - b) <= max(0.5, 0.02 * a) for b in t_nums) for a in sent_nums)) else 0.0
                        emp_bonus = 0.12 if _QUANT_RE.search(t_txt) else 0.0
                        cav_bonus = 0.18 if (_NULL_NEG_RE.search(t_txt) or _LIMIT_RE.search(t_txt)) else 0.0
                        hdr_pen = -0.40 if (is_meta_header and has_non_header) else 0.0
                        sc = ov + min(0.24, 0.06 * len(shared)) + num_bonus + emp_bonus + cav_bonus + hdr_pen
                        if sc > best_score:
                            best_score = sc
                            best_row = (t_pid, t_txt, t_toks, t_nums, raw_ov, len(shared))

                    if best_row is None or (best_row[4] < 0.12 and best_row[5] < 2):
                        continue
                    t_pid, t_txt, _, t_nums, tok_ov, _ = best_row

                    # Check the 3 distortion signals (suppressed if citing sentence explicitly contrasts itself with cited paper)
                    signals: List[str] = []
                    details: List[str] = []

                    orig_null = _NULL_NEG_RE.search(t_txt)
                    orig_lim = _LIMIT_RE.search(t_txt)
                    if not sent_contrast:
                        if (orig_null or orig_lim) and not sent_has_cav and (sent_up or sent_boost):
                            signals.append("caveat_erasure")
                            cav_phrase = (orig_null or orig_lim).group(0)
                            details.append(f"Citing sentence omits original caveat/boundary '{cav_phrase}' from {target_doc} §{t_pid}.")

                        if orig_null and sent_up and not _DOWN_NULL_POL_RE.search(sent):
                            # Clause-level mixed-outcome guard: if cited paragraph has BOTH a significant positive clause AND a separate null clause,
                            # only flag polarity_flip if citing sentence targets the null clause's topic OR makes a universal boost claim.
                            clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(t_txt) if len(c.strip()) >= 8]
                            null_clauses = [c for c in clauses if _NULL_NEG_RE.search(c)]
                            pos_clauses = [c for c in clauses if not _NULL_NEG_RE.search(c) and (_SIG_P_RE.search(c) or _UP_POL_RE.search(c) or _QUANT_RE.search(c))]
                            is_mixed_faithful = False
                            if null_clauses and pos_clauses and not sent_boost:
                                pos_toks = set().union(*(_tokens(c) for c in pos_clauses)) - tsig["surnames"]
                                null_only_toks = (set().union(*(_tokens(c) for c in null_clauses)) - pos_toks) - tsig["surnames"]
                                pos_nums = set().union(*(_extract_nums(c, expand_pct=True) for c in pos_clauses))
                                hits_pos_num = bool(sent_nums and pos_nums and any(any(abs(a - b) <= max(1e-3, abs(a) * 0.02) for b in pos_nums) for a in sent_nums))
                                hits_null_topic = bool(match_sent_toks & null_only_toks)
                                if (hits_pos_num or _SIG_P_RE.search(" ".join(pos_clauses))) and not hits_null_topic:
                                    is_mixed_faithful = True
                            if not is_mixed_faithful:
                                signals.append("polarity_flip")
                                details.append(f"Original paragraph {target_doc} §{t_pid} reports null/non-significant outcome while citing text states positive effect.")

                        # Numeric drift: skip when multiple papers are cited in the same sentence; check expanded %<->fraction across whole target_doc
                        all_target_nums = set().union(*(r[3] for r in target_paras)) if target_paras else set()
                        if len(cited_targets) == 1 and sent_nums and all_target_nums:
                            drifted = [
                                n for n in sorted(sent_nums)
                                if not any(abs(n - tn) <= max(1e-3, abs(n) * 0.02) for tn in all_target_nums)
                            ]
                            if drifted:
                                signals.append("numeric_drift")
                                details.append(f"Citing sentence quotes value(s) {drifted[:3]} not found in {target_doc}.")

                    key = (citing_doc, citing_pid, target_doc)
                    status = "potential_citation_distortion" if signals else "faithful_or_unflagged_citation"
                    rec_audit = {
                        "citing_document_id": citing_doc,
                        "citing_paragraph_id": citing_pid,
                        "cited_document_id": target_doc,
                        "cited_paragraph_id": t_pid,
                        "match_basis": basis,
                        "token_overlap": round(tok_ov, 3),
                        "status": status,
                        "distortion_signals": signals,
                        "citing_sentence": sent[:220] + ("…" if len(sent) > 220 else ""),
                        "cited_excerpt": t_txt[:220] + ("…" if len(t_txt) > 220 else ""),
                        "detail": " ".join(details) if details else f"In-corpus citation link ({citing_doc} §{citing_pid} -> {target_doc} §{t_pid}); verify scope fidelity.",
                    }
                    # Keep the highest-risk sentence per (citing_doc, citing_pid, target_doc) so neutral S1 never hides distorted S2
                    prev = best_by_key.get(key)
                    if prev is None or (len(signals), tok_ov) > (len(prev["distortion_signals"]), prev["token_overlap"]):
                        best_by_key[key] = rec_audit

    audits = list(best_by_key.values())
    # Sort distortions first so Agent & Judge see the highest-risk citation issues immediately
    audits.sort(key=lambda a: (0 if a["distortion_signals"] else 1, -len(a["distortion_signals"]), a["citing_document_id"], a["citing_paragraph_id"]))
    return audits[:_MAX_CITATION_AUDITS]


def build_alignment_radar(
    para_map: Dict[str, Any],
    workorder: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build complete pre-extraction alignment radar across all segmented corpus documents."""
    by_doc = para_map.get("by_document") if isinstance(para_map, dict) else {}
    if not isinstance(by_doc, dict):
        by_doc = {}

    corpus_acronyms = _extract_corpus_acronyms(by_doc)
    citation_audits = audit_in_corpus_citations(by_doc, workorder)

    per_doc_radar: Dict[str, Dict[str, Any]] = {}
    doc_units: Dict[str, Set[str]] = {}

    for doc_id, pdict in sorted(by_doc.items()):
        if not isinstance(pdict, dict):
            continue
        units_found: Set[str] = set()
        cues: List[Dict[str, Any]] = []
        for pid, prec in pdict.items():
            if not isinstance(prec, dict) or prec.get("source") == "placeholder":
                continue
            txt = str(prec.get("text") or "")
            sec = str(prec.get("section") or "")
            if re.search(r"\b(?:references|bibliography)\b|(?:参考文献)", sec, re.I):
                continue
            for um in _UNIT_SCAN_RE.finditer(txt):
                units_found.add(um.group(1))
            for sent in _split_sentences(txt):
                tags: List[str] = []
                score = 0
                if _NULL_NEG_RE.search(sent):
                    tags.append("NULL/NEG")
                    score += 5
                if _QUANT_RE.search(sent):
                    tags.append("QUANT")
                    score += 4
                if _LIMIT_RE.search(sent) or "limit" in sec.lower() or "局限" in sec:
                    tags.append("LIMIT")
                    score += 4
                if _METHOD_COND_RE.search(sent) or "method" in sec.lower() or "方法" in sec:
                    tags.append("COND/METH")
                    score += 2
                if score >= 2:
                    cues.append(
                        {
                            "paragraph_id": pid,
                            "section": sec or None,
                            "tags": tags,
                            "score": score,
                            "sentence": sent[:190] + ("…" if len(sent) > 190 else ""),
                        }
                    )
        # Keep top 5 highest-signal stratified cues per document (guaranteeing NULL/NEG, LIMIT, QUANT & COND/METH visibility)
        cues.sort(key=lambda c: (-c["score"], c["paragraph_id"]))
        picked: List[Dict[str, Any]] = []
        seen_c = set()
        for want_tag, quota in (("NULL/NEG", 1), ("LIMIT", 1), ("QUANT", 2), ("COND/METH", 1), (None, 5)):
            added = 0
            for c in cues:
                if len(picked) >= 5 or added >= quota:
                    break
                k = (c["paragraph_id"], c["sentence"][:60])
                if k in seen_c:
                    continue
                if want_tag is None or want_tag in c["tags"]:
                    seen_c.add(k)
                    picked.append(c)
                    added += 1
        picked.sort(key=lambda c: c["paragraph_id"])
        doc_units[doc_id] = units_found
        per_doc_radar[doc_id] = {
            "n_paragraphs": len(pdict),
            "detected_units": sorted(units_found)[:10],
            "top_cues": picked,
        }

    # Early cross-paper unit divergence radar
    unit_families_by_doc: Dict[str, Set[str]] = {}
    for did, us in doc_units.items():
        unit_families_by_doc[did] = {u.lower() for u in us}
    all_units = sorted({u for us in unit_families_by_doc.values() for u in us})
    early_divergences: List[str] = []
    if len(doc_units) >= 2 and len(all_units) >= 2:
        # Highlight papers that use distinct units
        unit_sets = {did: sorted(us)[:6] for did, us in doc_units.items() if us}
        if len({tuple(v) for v in unit_sets.values()}) >= 2:
            early_divergences.append(
                "Cross-paper unit mix detected: " + "; ".join(f"{d}: {', '.join(v)}" for d, v in sorted(unit_sets.items())[:8])
            )

    # Workorder question -> top candidate [§pid] per paper
    question_map: List[Dict[str, Any]] = []
    raw_qs = []
    if isinstance(workorder, dict):
        raw_qs = workorder.get("comparison_questions") or workorder.get("questions") or []
    for i, q in enumerate(raw_qs[:10], start=1):
        if isinstance(q, dict):
            qid = str(q.get("question_id") or q.get("id") or f"Q{i}")
            qtxt = str(q.get("question") or q.get("text") or q.get("prompt") or q.get("description") or "")
        else:
            qid = f"Q{i}"
            qtxt = str(q or "")
        qtoks = _tokens(qtxt)
        if not qtoks:
            continue
        hits_by_doc: Dict[str, List[str]] = {}
        for did, pdict in sorted(by_doc.items()):
            scored_p = []
            for pid, prec in pdict.items():
                if not isinstance(prec, dict) or prec.get("source") == "placeholder":
                    continue
                if re.search(r"\b(?:references|bibliography|acknowledg)\b|(?:参考文献|致谢)", str(prec.get("section") or ""), re.I):
                    continue
                ptoks = _tokens(str(prec.get("text") or ""))
                ov = len(qtoks & ptoks)
                if ov >= 2:
                    scored_p.append((ov, pid))
            scored_p.sort(key=lambda x: (-x[0], x[1]))
            if scored_p:
                hits_by_doc[did] = [x[1] for x in scored_p[:2]]
        question_map.append({"question_id": qid, "question": qtxt[:160], "candidate_paragraphs": hits_by_doc})

    return {
        "n_documents": len(by_doc),
        "corpus_acronyms": corpus_acronyms,
        "early_divergences": early_divergences,
        "citation_fidelity_audit": citation_audits,
        "question_evidence_map": question_map,
        "per_document_radar": per_doc_radar,
    }


def render_radar_markdown(radar: Dict[str, Any]) -> str:
    """Render alignment_radar.md strictly bounded to <= 6,000 UTF-8 bytes across ALL sections (incl. CJK)."""
    lines: List[str] = []
    used_bytes = 0
    trunc_note = "_(truncated <= 6 KB UTF-8; inspect `/app/work/indexed_docs/` for full text)_"
    reserve_bytes = len(trunc_note.encode("utf-8")) + 4
    truncated = False

    def _try_add(line: str) -> bool:
        nonlocal used_bytes, truncated
        b = len(line.encode("utf-8")) + 1
        if used_bytes + b + reserve_bytes > _MAX_RADAR_MD_BYTES:
            truncated = True
            return False
        lines.append(line)
        used_bytes += b
        return True

    for hdr_line in (
        "# Pre-Extraction Cross-Document Alignment Radar (`alignment_radar.md`)",
        "",
        f"- **Corpus Documents**: `{radar.get('n_documents', 0)}` | "
        f"**Learned Acronyms**: `{len(radar.get('corpus_acronyms') or {})}` | "
        f"**In-Corpus Citations Audited**: `{len(radar.get('citation_fidelity_audit') or [])}` "
        f"(potential distortions: `{sum(1 for a in (radar.get('citation_fidelity_audit') or []) if a.get('distortion_signals'))}`)",
        "- **Fast Workflow**: Use this radar + `/app/work/indexed_docs/<doc_id>.txt` to extract all 7 field groups accurately in one pass without overlooking null results, units, limits, or citation distortions.",
        "",
    ):
        _try_add(hdr_line)

    acrs = radar.get("corpus_acronyms") or {}
    if acrs and not truncated:
        acr_str = ", ".join(f"`{k.upper()}` = {v}" for k, v in sorted(acrs.items())[:12])
        _try_add("## Corpus-Defined Acronyms (Auto-Linked in Comparability Gates)")
        _try_add(f"- {acr_str}")
        _try_add("")

    divs = radar.get("early_divergences") or []
    if divs and not truncated:
        _try_add("## Early Cross-Paper Divergence Hints")
        for d in divs[:5]:
            if not _try_add(f"- {d}"):
                break
        _try_add("")

    cits = radar.get("citation_fidelity_audit") or []
    if cits and not truncated:
        _try_add("## Automated In-Corpus Citation-Fidelity Radar")
        for c in cits[:6]:
            sig_tag = " ".join(f"[{s}]" for s in (c.get("distortion_signals") or [])) or "[verify]"
            if not _try_add(
                f"- {sig_tag} `{c['citing_document_id']}` `[§{c['citing_paragraph_id']}]` → `{c['cited_document_id']}` `[§{c['cited_paragraph_id']}]`: {c['detail']}"
            ):
                break
        _try_add("")

    qmap = radar.get("question_evidence_map") or []
    if qmap and not truncated:
        _try_add("## Workorder Question Evidence Map")
        for q in qmap[:8]:
            locs = "; ".join(f"`{d}`: {', '.join(f'§{p}' for p in ps)}" for d, ps in (q.get("candidate_paragraphs") or {}).items())
            if not _try_add(f"- **`{q['question_id']}`** ({q['question']}): {locs or 'scan full indexed_docs'}"):
                break
        _try_add("")

    if not truncated and _try_add("## Per-Document High-Signal Extraction Cues (`QUANT` / `NULL/NEG` / `LIMIT` / `COND/METH`)"):
        _try_add("")
        for did, rec in sorted((radar.get("per_document_radar") or {}).items()):
            if not _try_add(f"### `{did}` ({rec.get('n_paragraphs', 0)} paras)"):
                break
            for cue in rec.get("top_cues") or []:
                tags = " ".join(f"[{t}]" for t in (cue.get("tags") or []))
                if not _try_add(f"- `[§{cue['paragraph_id']}]` {tags} {cue['sentence']}"):
                    break
            if truncated:
                break
            _try_add("")

    if truncated:
        lines.append(trunc_note)
    text = "\n".join(lines).rstrip() + "\n"
    raw_b = text.encode("utf-8")
    if len(raw_b) > _MAX_RADAR_MD_BYTES:
        text = raw_b[: _MAX_RADAR_MD_BYTES - 1].decode("utf-8", errors="ignore").rstrip() + "\n"
    return text


def write_radar_artifacts(
    para_map: Dict[str, Any],
    work_dir: Path,
    workorder: Optional[Dict[str, Any]] = None,
) -> Tuple[Path, Path, Dict[str, Any]]:
    ensure_dir(work_dir)
    radar = build_alignment_radar(para_map, workorder=workorder)
    json_p = work_dir / "alignment_radar.json"
    md_p = work_dir / "alignment_radar.md"
    write_json(json_p, radar)
    md_p.write_bytes(render_radar_markdown(radar).encode("utf-8"))
    return md_p, json_p, radar


def main() -> int:
    ap = argparse.ArgumentParser(description="Build pre-extraction Cross-Document Alignment Radar & Citation-Fidelity Audit")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--workorder", type=Path, default=None)
    args = ap.parse_args()
    pmap_p = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_p.exists():
        print(json.dumps({"ok": False, "error": f"Missing {pmap_p}"}, ensure_ascii=False))
        return 1
    wo = load_merged_workorder(args.workorder, args.work_dir, None)
    md_p, json_p, radar = write_radar_artifacts(read_json(pmap_p), args.work_dir, workorder=wo)
    print(
        json.dumps(
            {
                "wrote_md": str(md_p),
                "wrote_json": str(json_p),
                "n_documents": radar["n_documents"],
                "n_acronyms": len(radar["corpus_acronyms"]),
                "n_citation_audits": len(radar["citation_fidelity_audit"]),
                "n_potential_distortions": sum(1 for a in radar["citation_fidelity_audit"] if a.get("distortion_signals")),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
