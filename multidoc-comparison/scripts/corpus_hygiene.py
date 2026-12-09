#!/usr/bin/env python3
"""Deterministic offline corpus hygiene gate: duplicate/multi-version paper detection + off-topic outlier alerts.

Python 3 stdlib only. Runs in milliseconds on 2-20 papers without external NLP packages.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import default_work_dir, ensure_dir, load_merged_workorder, read_json, write_json

_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "were", "have", "has", "been",
    "are", "was", "not", "but", "can", "also", "into", "more", "than", "their", "these",
    "those", "which", "such", "when", "where", "while", "using", "used", "based", "study",
    "paper", "results", "method", "methods", "table", "figure", "fig", "section", "data",
    "analysis", "model", "models", "however", "between", "under", "over", "after", "before",
    "about", "through", "other", "both", "each", "some", "most", "only", "very", "well",
    "our", "we", "they", "its", "all", "any", "may", "might", "could", "would", "should",
}

_DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", re.I)
_PREPRINT_HINT_RE = re.compile(r"\b(?:arxiv|biorxiv|medrxiv|chemrxiv|ssrn|preprint|working\s+paper|v1|draft)\b", re.I)
_JOURNAL_HINT_RE = re.compile(r"\b(?:published\s+in|journal\s+of|accepted|peer[- ]reviewed|vol\.?\s*\d+|doi\s*:|final\s+version|v2)\b", re.I)
_YEAR_RE = re.compile(r"\b(19\d{2}|20[0-3]\d)\b")
_SIG_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)(?:\s*%)?")


def _tokenize(text: str) -> List[str]:
    """Tokenize Latin/numeric words and CJK character bigrams so both English and Chinese corpora work cleanly."""
    out: List[str] = []
    for m in re.finditer(r"[a-z0-9]{2,}|[\u4e00-\u9fff]+", (text or "").lower()):
        tok = m.group(0)
        if "\u4e00" <= tok[0] <= "\u9fff":
            if len(tok) == 1:
                out.append(tok)
            else:
                for i in range(len(tok) - 1):
                    out.append(tok[i : i + 2])
        else:
            out.append(tok)
    return out


def _content_tokens(text: str) -> List[str]:
    return [t for t in _tokenize(text) if t not in _STOPWORDS and not t.isdigit()]


def _ngrams(tokens: List[str], n: int = 5) -> Set[Tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _extract_doc_signature(doc_id: str, pdict: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    texts = [str(rec.get("text") or "") for rec in pdict.values() if isinstance(rec, dict)]
    full_text = "\n".join(texts)
    head_text = "\n".join(texts[:3])[:1200]
    toks = _tokenize(full_text)
    ctoks = _content_tokens(full_text)
    grams5 = _ngrams(toks, 5)
    # Extract non-trivial numeric fingerprint (decimals or numbers >= 10)
    nums = set()
    for m in _SIG_NUM_RE.finditer(full_text):
        raw = m.group(1)
        if "." in raw or (raw.lstrip("-").isdigit() and 10 <= abs(int(raw)) <= 999999):
            nums.add(raw)
    # Extract DOIs ONLY from header/metadata (first 600 chars) so shared cited DOIs in References NEVER cause false duplicates!
    header_doi_zone = head_text[:600]
    dois = {m.group(0).lower().rstrip(".,;)") for m in _DOI_RE.finditer(header_doi_zone)}
    years = [int(m.group(1)) for m in _YEAR_RE.finditer(head_text)]
    title_line = ""
    for t in texts[:2]:
        s = t.strip().splitlines()[0].strip() if t.strip() else ""
        if len(s) >= 12:
            title_line = s[:180]
            break
    is_preprint = bool(_PREPRINT_HINT_RE.search(doc_id + " " + head_text))
    is_journal = bool(_JOURNAL_HINT_RE.search(doc_id + " " + head_text))
    return {
        "doc_id": doc_id,
        "n_paragraphs": len(pdict),
        "n_tokens": len(toks),
        "content_counts": Counter(ctoks),
        "grams5": grams5,
        "nums": nums,
        "dois": dois,
        "title_tokens": set(_content_tokens(title_line)),
        "max_year": max(years) if years else None,
        "is_preprint": is_preprint,
        "is_journal": is_journal,
        "placeholder": len(toks) < 15,
    }


def _choose_canonical_version(sa: Dict[str, Any], sb: Dict[str, Any]) -> Tuple[str, str, str]:
    """Recommend (canonical_doc_id, superseded_doc_id, reason) for a duplicate/multi-version pair."""
    # 1. Peer-reviewed/journal beats preprint
    if sa["is_journal"] and not sb["is_journal"] and sb["is_preprint"]:
        return sa["doc_id"], sb["doc_id"], "peer_reviewed_over_preprint"
    if sb["is_journal"] and not sa["is_journal"] and sa["is_preprint"]:
        return sb["doc_id"], sa["doc_id"], "peer_reviewed_over_preprint"
    # 2. Non-preprint beats explicit preprint
    if sb["is_preprint"] and not sa["is_preprint"]:
        return sa["doc_id"], sb["doc_id"], "final_over_preprint"
    if sa["is_preprint"] and not sb["is_preprint"]:
        return sb["doc_id"], sa["doc_id"], "final_over_preprint"
    # 3. Later publication year
    if sa["max_year"] and sb["max_year"] and sa["max_year"] != sb["max_year"]:
        if sa["max_year"] > sb["max_year"]:
            return sa["doc_id"], sb["doc_id"], f"newer_year_{sa['max_year']}_over_{sb['max_year']}"
        return sb["doc_id"], sa["doc_id"], f"newer_year_{sb['max_year']}_over_{sa['max_year']}"
    # 4. More complete text / paragraphs
    if sa["n_tokens"] >= sb["n_tokens"]:
        return sa["doc_id"], sb["doc_id"], "more_complete_text"
    return sb["doc_id"], sa["doc_id"], "more_complete_text"


def _tfidf_cosine(ca: Counter, cb: Counter, idf: Dict[str, float]) -> float:
    if not ca or not cb:
        return 0.0
    common = set(ca.keys()) & set(cb.keys())
    if not common:
        return 0.0
    dot = sum((ca[t] * idf.get(t, 1.0)) * (cb[t] * idf.get(t, 1.0)) for t in common)
    na = math.sqrt(sum((v * idf.get(t, 1.0)) ** 2 for t, v in ca.items()))
    nb = math.sqrt(sum((v * idf.get(t, 1.0)) ** 2 for t, v in cb.items()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _query_text_from_workorder(workorder: Optional[Dict[str, Any]], task_text: str = "") -> str:
    parts: List[str] = []
    if task_text:
        parts.append(task_text[:2000])
    if isinstance(workorder, dict):
        for k in ("title", "topic", "research_question", "task", "description"):
            if workorder.get(k):
                parts.append(str(workorder[k]))
        for q in workorder.get("comparison_questions") or workorder.get("questions") or []:
            if isinstance(q, dict):
                parts.append(str(q.get("question") or q.get("text") or q.get("prompt") or ""))
            elif isinstance(q, str):
                parts.append(q)
    return " ".join(parts)


def analyze_corpus_hygiene(
    para_map: Dict[str, Any],
    workorder: Optional[Dict[str, Any]] = None,
    task_text: str = "",
) -> Dict[str, Any]:
    """Run deterministic multi-version duplicate detection and off-topic outlier detection."""
    by_doc = para_map.get("by_document") or {}
    if not by_doc and isinstance(para_map.get("documents"), list):
        for d in para_map["documents"]:
            sid = d.get("source_document_id")
            if sid and isinstance(d.get("paragraphs"), list):
                by_doc[sid] = {str(p.get("paragraph_id")): p for p in d["paragraphs"] if p.get("paragraph_id")}

    sigs: Dict[str, Dict[str, Any]] = {}
    for doc_id in sorted(by_doc.keys()):
        pdict = by_doc.get(doc_id) or {}
        sigs[doc_id] = _extract_doc_signature(doc_id, pdict)

    active_ids = [did for did, s in sigs.items() if not s["placeholder"]]

    # 1. Duplicate / Multi-Version Paper Detection
    duplicate_pairs: List[Dict[str, Any]] = []
    for a, b in combinations(active_ids, 2):
        sa, sb = sigs[a], sigs[b]
        ga, gb = sa["grams5"], sb["grams5"]
        min_g = max(1, min(len(ga), len(gb)))
        inter_g = len(ga & gb)
        containment = inter_g / min_g
        jaccard = inter_g / max(1, len(ga | gb))

        shared_doi = sorted(sa["dois"] & sb["dois"])
        t_a, t_b = sa["title_tokens"], sb["title_tokens"]
        title_jacc = len(t_a & t_b) / max(1, len(t_a | t_b)) if (t_a and t_b) else 0.0
        n_a, n_b = sa["nums"], sb["nums"]
        num_contain = len(n_a & n_b) / max(1, min(len(n_a), len(n_b))) if (len(n_a) >= 3 and len(n_b) >= 3) else 0.0

        reasons: List[str] = []
        if shared_doi and (containment >= 0.20 or title_jacc >= 0.50):
            reasons.append(f"identical_header_doi:{shared_doi[0]}")
        if inter_g >= 15 and ((containment >= 0.55 and jaccard >= 0.30) or containment >= 0.70):
            reasons.append(f"high_5gram_containment:{containment:.2f},jaccard={jaccard:.2f},shared={inter_g}")
        elif inter_g >= 10 and containment >= 0.25 and title_jacc >= 0.70 and min(len(t_a), len(t_b)) >= 4:
            reasons.append(f"matching_title_and_text:5gram={containment:.2f},title={title_jacc:.2f}")

        if reasons:
            keep_id, drop_id, pref_reason = _choose_canonical_version(sa, sb)
            duplicate_pairs.append(
                {
                    "type": "same_study_multi_version",
                    "document_ids": [a, b],
                    "recommended_canonical": keep_id,
                    "superseded_version": drop_id,
                    "preference_reason": pref_reason,
                    "containment_5gram": round(containment, 3),
                    "jaccard_5gram": round(jaccard, 3),
                    "title_overlap": round(title_jacc, 3),
                    "numeric_overlap": round(num_contain, 3),
                    "signals": reasons,
                    "action": (
                        f"Deduplicate {drop_id} into {keep_id} (pass --anomaly duplicate_paper_version:{drop_id}=>{keep_id}); "
                        "do NOT count both versions as independent papers supporting true_agreement."
                    ),
                }
            )

    # 2. Off-Topic Outlier Detection (conservative: only triggers when corpus N >= 3 and clear separation exists)
    off_topic_candidates: List[Dict[str, Any]] = []
    if len(active_ids) >= 3:
        n_docs = len(active_ids)
        df: Counter = Counter()
        for did in active_ids:
            for tok in sigs[did]["content_counts"].keys():
                df[tok] += 1
        idf = {tok: math.log((n_docs + 1.0) / (cnt + 1.0)) + 1.0 for tok, cnt in df.items()}

        q_text = _query_text_from_workorder(workorder, task_text)
        q_counts = Counter(_content_tokens(q_text)) if q_text.strip() else Counter()

        peer_means: Dict[str, float] = {}
        query_sims: Dict[str, Optional[float]] = {}
        for did in active_ids:
            others = [o for o in active_ids if o != did]
            sims = [_tfidf_cosine(sigs[did]["content_counts"], sigs[o]["content_counts"], idf) for o in others]
            peer_means[did] = sum(sims) / max(1, len(sims))
            query_sims[did] = _tfidf_cosine(sigs[did]["content_counts"], q_counts, idf) if q_counts else None

        sorted_means = sorted(peer_means.values())
        median_peer = sorted_means[len(sorted_means) // 2]

        for did in active_ids:
            p_sim = peer_means[did]
            q_sim = query_sims[did]
            # Strict outlier rule: peer similarity < 0.055 while corpus median >= 0.14 AND (no query or query_sim < 0.05)
            if p_sim < 0.055 and median_peer >= 0.14 and (q_sim is None or q_sim < 0.05):
                off_topic_candidates.append(
                    {
                        "type": "potential_off_topic_document",
                        "source_document_id": did,
                        "mean_peer_cosine": round(p_sim, 4),
                        "corpus_median_cosine": round(median_peer, 4),
                        "query_cosine": None if q_sim is None else round(q_sim, 4),
                        "action": (
                            f"Verify relevance of {did}; if off-topic, exclude from cross-document synthesis "
                            f"and pass --anomaly off_topic_document_excluded:{did}."
                        ),
                    }
                )

    alerts = duplicate_pairs + off_topic_candidates
    return {
        "n_documents_scanned": len(sigs),
        "n_active_text_docs": len(active_ids),
        "duplicate_version_pairs": duplicate_pairs,
        "off_topic_candidates": off_topic_candidates,
        "n_alerts": len(alerts),
        "alerts": alerts,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run deterministic corpus hygiene scan (multi-version duplicates + off-topic outliers)")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--workorder", type=Path, default=None)
    ap.add_argument("--task-md", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_path.exists():
        out = {"n_documents_scanned": 0, "n_active_text_docs": 0, "duplicate_version_pairs": [], "off_topic_candidates": [], "n_alerts": 0, "alerts": []}
        write_json(args.work_dir / "corpus_hygiene.json", out)
        print(json.dumps(out, ensure_ascii=False))
        return 0

    para_map = read_json(pmap_path)
    workorder = load_merged_workorder(args.workorder, args.work_dir)
    task_text = ""
    if args.task_md and args.task_md.is_file():
        task_text = args.task_md.read_text(encoding="utf-8", errors="ignore")

    report = analyze_corpus_hygiene(para_map, workorder=workorder, task_text=task_text)
    out_path = args.work_dir / "corpus_hygiene.json"
    write_json(out_path, report)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "n_documents_scanned": report["n_documents_scanned"],
                "n_duplicate_version_pairs": len(report["duplicate_version_pairs"]),
                "n_off_topic_candidates": len(report["off_topic_candidates"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
