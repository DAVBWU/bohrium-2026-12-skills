#!/usr/bin/env python3
"""Pre-extraction Scientific Claim Candidate Miner & Compound-Clause Splitter (Nanopublication 3.0).

Scans segmented paragraphs (paragraph_map.json) using zero-dependency discourse & statistical cues and emits
a compact <=5 KB /app/work/claim_candidates.md so LLM agents achieve near-100% coverage of quantitative findings,
negative/null results, limitations, citations, and compound sentences that must be split into atomic nanopubs.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import default_work_dir, ensure_dir, read_json, write_json

_SENT_SPLIT_RE = re.compile(
    r"(?<=[。！？])\s*|"
    r"(?<=[.!?])(?<!\bet al\.)(?<!\bFig\.)(?<!\bFigs\.)(?<!\bTab\.)(?<!\bEq\.)(?<!\bSec\.)(?<!\bRef\.)(?<!\bDr\.)(?<!\bProf\.)"
    r"(?<!\bvs\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bNo\.)(?<!\bVol\.)(?<!\bpp\.)\s+(?=[A-Z0-9(\[\u4e00-\u9fff])"
)
_QUANT_CUE_RE = re.compile(
    r"(?:\bp\s*[<=>≤≥]\s*0?\.\d+|\b(?:95%\s*ci|ci\s*[:=]|or\s*[:=]|hr\s*[:=]|rr\s*[:=]|r\s*=\s*-?0?\.\d+|"
    r"f\(\d+,\s*\d+\)|t\(\d+\)|χ2|chi-square|auc\s*[:=]|rmse|f1\s*[:=])|"
    r"\d+(?:\.\d+)?\s*(?:%|±|ms\b|mg/l|g/l|mg/kg|fold\b|times\b|mmhg|mmol|umol|nm\b|gpu-h)|"
    r"\bn\s*=\s*\d+)",
    re.I,
)
_NULL_NEG_RE = re.compile(
    r"\b(?:did\s+not\s+(?:survive|reach|achieve|differ|improve|reduce|increase|change|show)|"
    r"no\s+(?:statistically\s+)?significant\s+(?:difference|effect|change|improvement|association|correlation)|"
    r"not\s+statistically\s+significant|null\s+(?:effect|result|finding)|failed\s+to\s+(?:reach|generalize|improve|replicate)|"
    r"p\s*(?:>=|≥|>|=)\s*0?\.(?:0[5-9]|[1-9]\d*)|no\s+evidence\s+of|absence\s+of)\b|"
    r"(?:无显著差异|未达到统计学显著|不显著|未观察到明显)",
    re.I,
)
_LIMIT_RE = re.compile(
    r"\b(?:limitation|limitations|caveat|pilot\s+study|preliminary|exploratory|in\s+vitro|ex\s+vivo|"
    r"single[- ]center|small\s+sample|cross[- ]sectional|retrospective|cannot\s+establish\s+causality|"
    r"confound(?:ed|ing)|generaliz(?:e|ability)|short\s+follow[- ]up|underpowered|not\s+tested\s+in\s+vivo)\b|"
    r"(?:局限性|样本量较小|仅在体外|探索性研究|横断面|无法确立因果)",
    re.I,
)
_CITATION_RE = re.compile(
    r"\b(?:et\s+al\.?|previously\s+reported|prior\s+(?:work|studies)|according\s+to|in\s+contrast\s+to|"
    r"consistent\s+with\s+(?:previous|prior)|earlier\s+findings)\b|\[\d+(?:\s*[-,]\s*\d+)*\]",
    re.I,
)
_PREDICATE_VERB_RE = re.compile(
    r"\b(?:increas\w*|decreas\w*|reduc\w*|improv\w*|inhibit\w*|activat\w*|caus\w*|outperform\w*|"
    r"correlat\w*|associat\w*|predict\w*|differ\w*|yield\w*|achiev\w*|show\w*|demonstrat\w*|find\w*|found)\b|"
    r"(?:增加|升高|降低|减少|改善|抑制|激活|导致|显著|提高|优于|相关|表明|显示|发现|证明)",
    re.I,
)
_COMPOUND_JOIN_RE = re.compile(
    r"(?:;\s*|；\s*|\b(?:whereas|while|however|but|and\s+(?:also|simultaneously|consequently|therefore))\b|(?:然而|但是|不过|同时|并且))",
    re.I,
)
_FIG_TABLE_RE = re.compile(r"\b(?:fig(?:ure)?\.?\s*\d+[a-z]?|table\s*\d+[a-z]?|supplementary\s+(?:fig|table))\b|(?:图\s*\d+|表\s*\d+)", re.I)

_MAX_CANDIDATES_TOTAL = 48
_MAX_MD_CHARS = 5200


def _min_sent_len(s: str) -> int:
    return 8 if re.search(r"[\u4e00-\u9fff]", s) else 18


def _split_sentences(text: str) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    parts = [p.strip() for p in _SENT_SPLIT_RE.split(clean) if len(p.strip()) >= _min_sent_len(p.strip())]
    return parts or ([clean] if len(clean) >= _min_sent_len(clean) else [])


def _is_compound_multi_clause(sent: str) -> bool:
    min_len = 24 if re.search(r"[\u4e00-\u9fff]", sent) else 70
    if len(sent) < min_len:
        return False
    m_join = _COMPOUND_JOIN_RE.search(sent)
    if not m_join:
        # Check 'and' joining two separate predicate clauses with distinct numbers/effects
        m_and = re.search(r"\band\b", sent, re.I)
        if not m_and:
            return False
        left, right = sent[: m_and.start()], sent[m_and.end() :]
        return (
            len(left) >= 25
            and len(right) >= 25
            and bool(_PREDICATE_VERB_RE.search(left))
            and bool(_PREDICATE_VERB_RE.search(right))
            and (bool(_QUANT_CUE_RE.search(left)) or bool(_QUANT_CUE_RE.search(right)))
        )
    left, right = sent[: m_join.start()], sent[m_join.end() :]
    side_min = 8 if re.search(r"[\u4e00-\u9fff]", sent) else 20
    return len(left) >= side_min and len(right) >= side_min and bool(_PREDICATE_VERB_RE.search(left)) and bool(_PREDICATE_VERB_RE.search(right))


def _bucket_section(section: str, pid: str) -> str:
    s = (section or "").lower()
    if "abstract" in s or "摘要" in s:
        return "Abstract"
    if "result" in s or "finding" in s or "结果" in s:
        return "Results"
    if "limit" in s or "caveat" in s or "局限" in s:
        return "Limitations"
    if "method" in s or "material" in s or "experimental" in s or "participant" in s or "方法" in s or "材料" in s or "实验" in s:
        return "Methods"
    if "discuss" in s or "conclu" in s or "讨论" in s or "结论" in s:
        return "Discussion"
    if "intro" in s or "background" in s or "引言" in s or "背景" in s:
        return "Introduction"
    if pid.endswith(":p001") or pid.endswith(":p002"):
        return "Abstract/Intro"
    return "Body"


def mine_from_paragraph_map(para_map: Dict[str, Any]) -> Dict[str, Any]:
    """Mine stratified scientific claim candidates and compound-split alerts from paragraph_map.json."""
    docs_iter: List[Tuple[str, List[Dict[str, Any]]]] = []
    docs_obj = para_map.get("documents")
    if isinstance(docs_obj, dict) and docs_obj:
        for doc_id, doc_rec in sorted(docs_obj.items()):
            if isinstance(doc_rec, dict):
                docs_iter.append((str(doc_id), list(doc_rec.get("paragraphs") or [])))
    elif isinstance(para_map.get("by_document"), dict):
        for doc_id, pdict in sorted(para_map["by_document"].items()):
            if isinstance(pdict, dict):
                paras_list = []
                for pid, prec in pdict.items():
                    if isinstance(prec, dict):
                        row = dict(prec)
                        row.setdefault("paragraph_id", pid)
                        paras_list.append(row)
                docs_iter.append((str(doc_id), paras_list))

    candidates: List[Dict[str, Any]] = []

    for doc_id, paras in docs_iter:
        for p in paras:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("paragraph_id") or "")
            text = str(p.get("text") or "")
            if not pid or len(text) < 20 or p.get("source") == "placeholder":
                continue
            sec = _bucket_section(str(p.get("section") or ""), pid)
            pg = p.get("page")

            for sent in _split_sentences(text):
                tags: List[str] = []
                score = 0
                if _NULL_NEG_RE.search(sent):
                    tags.append("NULL/NEG")
                    score += 5
                if _QUANT_CUE_RE.search(sent):
                    tags.append("QUANT")
                    score += 4
                if _LIMIT_RE.search(sent) or sec == "Limitations":
                    tags.append("LIMIT")
                    score += 4
                if _CITATION_RE.search(sent):
                    tags.append("CITE")
                    score += 2
                if _FIG_TABLE_RE.search(sent):
                    tags.append("FIG/TBL")
                    score += 2
                needs_split = _is_compound_multi_clause(sent)
                if needs_split:
                    tags.append("SPLIT")
                    score += 2
                if not tags and sec in {"Abstract", "Results", "Discussion"} and _PREDICATE_VERB_RE.search(sent):
                    tags.append("CLAIM")
                    score += 2

                if score < 2:
                    continue
                if sec in {"Results", "Limitations", "Abstract"}:
                    score += 1

                candidates.append(
                    {
                        "source_document_id": doc_id,
                        "paragraph_id": pid,
                        "section": sec,
                        "page": pg if pg not in (None, "", "unreported") else None,
                        "tags": tags,
                        "needs_split": needs_split,
                        "priority_score": score,
                        "sentence": sent[:260] + ("…" if len(sent) > 260 else ""),
                    }
                )

    # Stratified selection: guarantee coverage of NULL/NEG, LIMIT, QUANT, Abstract, Results, Methods, Discussion
    candidates.sort(key=lambda c: (-c["priority_score"], c["source_document_id"], c["paragraph_id"]))
    selected: List[Dict[str, Any]] = []
    seen_sent = set()

    def _pick(predicate, quota: int) -> None:
        picked = 0
        for c in candidates:
            if len(selected) >= _MAX_CANDIDATES_TOTAL or picked >= quota:
                break
            key = (c["source_document_id"], c["paragraph_id"], c["sentence"][:80])
            if key in seen_sent:
                continue
            if predicate(c):
                seen_sent.add(key)
                selected.append(c)
                picked += 1

    _pick(lambda c: "NULL/NEG" in c["tags"], 10)
    _pick(lambda c: "LIMIT" in c["tags"], 8)
    _pick(lambda c: c["section"] == "Abstract", 6)
    _pick(lambda c: "QUANT" in c["tags"], 14)
    _pick(lambda c: "CITE" in c["tags"], 5)
    _pick(lambda c: True, _MAX_CANDIDATES_TOTAL)

    selected.sort(key=lambda c: (c["source_document_id"], c["paragraph_id"]))

    tag_counts: Dict[str, int] = {}
    for c in selected:
        for t in c["tags"]:
            tag_counts[t] = tag_counts.get(t, 0) + 1

    return {
        "n_candidates_found": len(candidates),
        "n_selected": len(selected),
        "tag_counts": tag_counts,
        "candidates": selected,
    }


def render_candidates_markdown(mined: Dict[str, Any]) -> str:
    lines: List[str] = [
        "# Pre-Extraction Scientific Claim Candidates (`claim_candidates.md`)",
        "",
        f"- **Selected**: `{mined.get('n_selected', 0)}` of `{mined.get('n_candidates_found', 0)}` candidate sentences",
        f"- **Signal Mix**: `{json.dumps(mined.get('tag_counts') or {}, ensure_ascii=False)}`",
        "- **Guidance**: Extract atomic nanopubs covering **QUANT**, **NULL/NEG** (never skip non-significant results!), **LIMIT** (boundaries), and **CITE**; split every `[SPLIT]` multi-clause sentence into separate atomic assertions.",
        "",
    ]
    by_sec: Dict[str, List[Dict[str, Any]]] = {}
    for c in mined.get("candidates") or []:
        by_sec.setdefault(str(c.get("section") or "Body"), []).append(c)

    sec_order = ["Abstract", "Abstract/Intro", "Results", "Methods", "Discussion", "Limitations", "Introduction", "Body"]
    ordered_secs = [s for s in sec_order if s in by_sec] + [s for s in sorted(by_sec.keys()) if s not in sec_order]

    total_chars = sum(len(x) for x in lines)
    for sec in ordered_secs:
        sec_hdr = f"## {sec}"
        if total_chars + len(sec_hdr) + 120 > _MAX_MD_CHARS:
            break
        lines.append(sec_hdr)
        lines.append("")
        total_chars += len(sec_hdr) + 2
        for c in by_sec[sec]:
            tags = " ".join(f"[{t}]" for t in (c.get("tags") or []))
            pg = f" (p.{c['page']})" if c.get("page") is not None else ""
            bullet = f"- `[§{c['paragraph_id']}]`{pg} {tags} {c['sentence']}"
            if total_chars + len(bullet) + 2 > _MAX_MD_CHARS:
                lines.append("- _(truncated to keep candidate map <= 5 KB; inspect `indexed_docs/` for full text)_")
                total_chars = _MAX_MD_CHARS
                break
            lines.append(bullet)
            total_chars += len(bullet) + 1
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_candidates_artifacts(para_map: Dict[str, Any], work_dir: Path) -> Tuple[Path, Path, Dict[str, Any]]:
    ensure_dir(work_dir)
    mined = mine_from_paragraph_map(para_map)
    json_path = work_dir / "claim_candidates.json"
    md_path = work_dir / "claim_candidates.md"
    write_json(json_path, mined)
    md_path.write_bytes(render_candidates_markdown(mined).encode("utf-8"))
    return md_path, json_path, mined


def main() -> int:
    ap = argparse.ArgumentParser(description="Mine scientific claim candidates and compound split alerts from paragraph_map.json")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    args = ap.parse_args()
    pmap_path = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_path.exists():
        print(json.dumps({"ok": False, "error": f"Missing {pmap_path}"}, ensure_ascii=False))
        return 1
    md_p, json_p, mined = write_candidates_artifacts(read_json(pmap_path), args.work_dir)
    print(
        json.dumps(
            {
                "wrote_md": str(md_p),
                "wrote_json": str(json_p),
                "n_selected": mined["n_selected"],
                "tag_counts": mined["tag_counts"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
