#!/usr/bin/env python3
"""Deterministic provenance verifier for KG nodes & edges: IDs, char_span, multimodal grounding, numerics, and trust_tier."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    canonical_term,
    default_work_dir,
    emptyish,
    ensure_dir,
    load_list_any,
    normalize_str,
    read_json,
    write_json,
)

_NORM_TRANS = str.maketrans({"–": "-", "—": "-", "−": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "µ": "u", "μ": "u", "\u00a0": " "})
_STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "by", "with", "from", "as", "is", "are", "was", "were", "that", "this"}
_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_COMPOUND_NUM_RE = re.compile(r"\b(" + "|".join(_TENS) + r")(?:[\s-]+(" + "|".join(k for k in _ONES if 1 <= _ONES[k] <= 9) + r"))?\b", re.I)


def _norm(s: str) -> str:
    s = canonical_term(s.translate(_NORM_TRANS))
    return s


def _tokens(s: str) -> Set[str]:
    return {t for t in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]", _norm(s)) if t not in _STOP and (len(t) >= 2 or t.isdigit())}


_NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?<![A-Za-z]-)([+-]?(?:\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)(\s*%)?"
    r"(\s*(?:nm|um|µm|μm|mm|cm|m|mg|ug|µg|μg|g|kg|ms|sec|s|min|hrs?|h|mV|V|mA|A|uM|µM|μM|mM|M))?(?![A-Za-z0-9_])"
)
_CLAIM_SKIP_REF_RE = re.compile(
    r"\b(?:fig(?:ure)?\.?|table|tab\.?|eq(?:uation)?\.?|section|sec\.?|ref\.?|p\.?|"
    r"phase|stage|type|grade|tier|level|step|version|covid|sars[- ]cov|il|tnf|ifn|cd|mmp|tgf|vegf|her|brca|tp|mir|cyp|hla|igg)\s*[- ]?\s*\d+[a-z]?\b|"
    r"\b[234][dD]\b",
    re.I,
)


def _extract_claim_numbers(text: str) -> Set[float]:
    """Extract raw numeric literals from a claim (NO unit expansion, NO word numbers, ignoring structural/bio IDs)."""
    nums: Set[float] = set()
    cleaned = _CLAIM_SKIP_REF_RE.sub(" ", (text or "").translate(_NORM_TRANS))
    for m in _NUM_UNIT_RE.finditer(cleaned):
        raw_num = m.group(1).replace(",", "").lstrip("+")
        try:
            v = float(raw_num)
        except ValueError:
            continue
        nums.add(v)
    return nums


def _extract_source_number_pool(text: str) -> Set[float]:
    """Extract source numeric pool with English word numbers and case-sensitive family-accurate unit conversions."""
    nums: Set[float] = set()
    raw = (text or "").translate(_NORM_TRANS)
    for m in _NUM_UNIT_RE.finditer(raw):
        raw_num = m.group(1).replace(",", "").lstrip("+")
        try:
            v = float(raw_num)
        except ValueError:
            continue
        nums.add(v)
        nums.add(abs(v))
        if m.group(2):
            nums.add(round(v / 100.0, 8))
        elif 0 < abs(v) < 1.0:
            nums.add(round(v * 100.0, 8))
        u_raw = (m.group(3) or "").strip()
        if u_raw in {"nm", "um", "µm", "μm", "mm", "mg", "ug", "µg", "μg", "ms", "mV", "mA", "uM", "µM", "μM", "mM"}:
            nums.add(round(v / 1000.0, 8))
            nums.add(round(v * 1000.0, 8))
        elif u_raw == "cm":
            nums.add(round(v * 10.0, 8))
            nums.add(round(v / 100.0, 8))
        elif u_raw in {"m", "g", "kg", "V", "A", "M"}:
            nums.add(round(v * 1000.0, 8))
            nums.add(round(v / 1000.0, 8))
        elif u_raw.lower() in {"s", "sec", "min", "h", "hr", "hrs"}:
            nums.add(round(v * 60.0, 8))
            nums.add(round(v / 60.0, 8))
            if u_raw.lower() in {"s", "sec"}:
                nums.add(round(v * 1000.0, 8))
    clean_words = canonical_term(raw)
    for w, val in _ONES.items():
        if re.search(rf"\b{w}\b", clean_words):
            nums.add(float(val))
    for m in _COMPOUND_NUM_RE.finditer(clean_words):
        nums.add(float(_TENS[m.group(1)] + (_ONES[m.group(2)] if m.group(2) else 0)))
    return nums


def _extract_numbers(text: str) -> Set[float]:
    return _extract_source_number_pool(text)


def _num_in_set(target: float, pool: Set[float]) -> bool:
    tol = max(1e-3, abs(target) * 0.01)
    return any(abs(target - c) <= tol or abs(abs(target) - abs(c)) <= tol for c in pool)


def _find_char_span(quote: str, para_text: str) -> Optional[List[int]]:
    if not quote or not para_text:
        return None
    idx = para_text.find(quote)
    if idx != -1:
        return [idx, idx + len(quote)]
    low_p, low_q = para_text.lower(), quote.lower()
    idx = low_p.find(low_q)
    if idx != -1:
        return [idx, idx + len(quote)]
    # Whitespace-flexible regex match (handles PDF line wraps cleanly)
    q_toks = [t for t in re.split(r"\s+", quote.strip()) if t]
    if 2 <= len(q_toks) <= 80:
        pat = r"\s+".join(re.escape(t) for t in q_toks)
        m = re.search(pat, para_text, re.I)
        if m:
            return [m.start(), m.end()]
    chunks = sorted([c.strip() for c in re.split(r"\.{2,}|…", quote) if len(c.strip()) >= 10], key=len, reverse=True)
    for ch in chunks:
        idx = low_p.find(ch.lower())
        if idx != -1:
            return [idx, idx + len(ch)]
    return None


def _check_quote_grounded(quote: str, para_text: str) -> Tuple[bool, float, str]:
    np_txt = _norm(para_text)
    if not np_txt:
        return False, 0.0, "empty_paragraph"
    chunks = [c.strip() for c in re.split(r"\.{2,}|…", quote.strip()) if len(c.strip()) >= 4] or [quote.strip()]
    if all(_norm(ch) in np_txt for ch in chunks):
        return True, 1.0, "exact_substring"
    qt = _tokens(quote)
    if not qt:
        return True, 1.0, "short_text"
    pt = _tokens(para_text)
    ov = len(qt & pt) / max(1, len(qt))
    return (ov >= 0.55), round(ov, 3), "token_overlap"


def _build_lookup(para_map: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], Dict[str, List[str]]]:
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    pid_to_docs: Dict[str, List[str]] = {}
    if isinstance(para_map.get("by_document"), dict):
        for sid, pdict in para_map["by_document"].items():
            if isinstance(pdict, dict):
                by_doc[str(sid)] = dict(pdict)
                for pid in pdict.keys():
                    pid_to_docs.setdefault(str(pid), []).append(str(sid))
        return by_doc, pid_to_docs
    for p in para_map.get("paragraphs") or []:
        if isinstance(p, dict) and p.get("source_id") and p.get("paragraph_id"):
            sid, pid = str(p["source_id"]), str(p["paragraph_id"])
            by_doc.setdefault(sid, {})[pid] = p
            pid_to_docs.setdefault(pid, []).append(sid)
    return by_doc, pid_to_docs


def _trust_tier(item: Dict[str, Any], *, id_ok: bool, quote_ok: bool, has_err: bool) -> str:
    conf = normalize_str(item.get("confidence"))
    st = normalize_str(item.get("statement_type"))
    ev_s = normalize_str(item.get("evidence_strength") or item.get("evidence_type") or "direct_evidence")
    retr = normalize_str(item.get("retraction_status"))
    ep = item.get("epistemic_profile") if isinstance(item.get("epistemic_profile"), dict) else {}
    mod = normalize_str(ep.get("modality_strength"))

    if has_err or retr == "retracted" or conf == "insufficient":
        return "tier3_flagged_review"
    if conf == "unreported" or st in {"citation_of_others", "speculation"} or ev_s == "inferred" or conf == "inferred" or mod == "tentative":
        return "tier2_scoped_or_inferred"
    if id_ok and quote_ok and conf == "reported":
        return "tier1_verified_direct"
    return "tier2_scoped_or_inferred"


def verify(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    para_map: Dict[str, Any],
) -> Dict[str, Any]:
    by_doc, pid_to_docs = _build_lookup(para_map)
    known_docs = set(by_doc.keys())
    issues: List[Dict[str, Any]] = []
    node_prov: Dict[str, Dict[str, Any]] = {}
    edge_prov: Dict[str, Dict[str, Any]] = {}
    tier_counts = {"tier1_verified_direct": 0, "tier2_scoped_or_inferred": 0, "tier3_flagged_review": 0}
    stats = {"checked": 0, "id_verified": 0, "quote_grounded": 0, "numeric_checked": 0, "numeric_verified": 0}

    def _audit(kind: str, item: Dict[str, Any], idx: int) -> Dict[str, Any]:
        iid = str(item.get("node_id" if kind == "node" else "edge_id") or f"{kind}_{idx}")
        sid = str(item.get("source_id") or "").strip()
        pid = str(item.get("paragraph_id") or "").strip()
        quote = str(item.get("quote") or "").strip()

        if emptyish(sid) or normalize_str(pid) == "unreported" or emptyish(pid):
            tier = _trust_tier(item, id_ok=False, quote_ok=False, has_err=False)
            tier_counts[tier] += 1
            return {"trust_tier": tier, "provenance_detail": {"id_verified": False, "quote_grounded": False, "char_span": None, "modality": item.get("evidence_modality") or "unreported"}}

        stats["checked"] += 1
        has_err = False
        if not known_docs or sid not in known_docs:
            issues.append({"kind": kind, "id": iid, "type": "unindexed_source_id", "severity": "warning", "detail": f"source_id {sid!r} not in paragraph_map ({sorted(known_docs)})."})
            tier = _trust_tier(item, id_ok=False, quote_ok=False, has_err=False)
            tier_counts[tier] += 1
            return {"trust_tier": tier, "provenance_detail": {"id_verified": False, "quote_grounded": False, "char_span": None, "modality": item.get("evidence_modality") or "unreported"}}

        rec = by_doc.get(sid, {}).get(pid)
        if rec is None and ":" in pid:
            bare = pid.split(":", 1)[1]
            rec = by_doc.get(sid, {}).get(bare)
        if rec is None:
            owners = pid_to_docs.get(pid, [])
            is_cross = bool(owners and sid not in owners)
            etype = "cross_document_paragraph_mismatch" if is_cross else "unknown_paragraph_id"
            sev = "error" if is_cross else "warning"
            has_err = is_cross
            issues.append({"kind": kind, "id": iid, "source_id": sid, "paragraph_id": pid, "type": etype, "severity": sev, "detail": f"paragraph_id {pid!r} not found under {sid!r} (owners={owners})."})
            tier = _trust_tier(item, id_ok=False, quote_ok=False, has_err=has_err)
            tier_counts[tier] += 1
            return {"trust_tier": tier, "provenance_detail": {"id_verified": False, "quote_grounded": False, "char_span": None, "modality": item.get("evidence_modality") or "unreported"}}

        stats["id_verified"] += 1
        ptxt = str(rec.get("text") or "")
        q_ok, q_score, q_method = _check_quote_grounded(quote, ptxt) if quote else (False, 0.0, "empty_quote")
        span = _find_char_span(quote, ptxt) if quote else None
        if q_ok:
            stats["quote_grounded"] += 1
        elif quote:
            issues.append({"kind": kind, "id": iid, "source_id": sid, "paragraph_id": pid, "type": "quote_not_grounded", "severity": "warning", "overlap": q_score, "method": q_method, "detail": f"Quote did not ground in {sid}:{pid} (overlap={q_score})."})

        # Numeric grounding check on reported nodes/edges (raw digits only for claim; full unit/word pool for source)
        if normalize_str(item.get("confidence")) == "reported":
            claim_txt = str(item.get("evidence_backed_claim") or "") if kind == "node" else ""
            c_nums = {x for x in _extract_claim_numbers(claim_txt) if (0 < abs(x) < 1 or (2 <= abs(x) < 1900) or abs(x) > 2099)}
            if c_nums:
                stats["numeric_checked"] += 1
                s_nums = _extract_source_number_pool(ptxt + " " + quote)
                raw_s = sorted(_extract_claim_numbers(ptxt + " " + quote))[:40]
                pool = s_nums | {abs(a - b) for a in raw_s for b in raw_s}
                missing = [x for x in sorted(c_nums) if not _num_in_set(x, pool)]
                if not missing:
                    stats["numeric_verified"] += 1
                else:
                    # Check if missing numbers appear elsewhere in the SAME document (e.g., Methods n=48 cited in Results)
                    doc_nums: Set[float] = set()
                    for other_rec in by_doc.get(sid, {}).values():
                        doc_nums |= _extract_source_number_pool(str(other_rec.get("text") or ""))
                    still_missing = [x for x in missing if not _num_in_set(x, doc_nums)]
                    if not still_missing:
                        stats["numeric_verified"] += 1
                        issues.append({"kind": kind, "id": iid, "source_id": sid, "paragraph_id": pid, "type": "numeric_from_other_paragraph", "severity": "warning", "numbers": missing, "detail": f"Numbers {missing} verified elsewhere in {sid} (not in {pid})."})
                    else:
                        has_err = True
                        issues.append({"kind": kind, "id": iid, "source_id": sid, "paragraph_id": pid, "type": "reported_numeric_not_in_paragraph", "severity": "error", "missing_numbers": still_missing, "detail": f"Reported numbers {still_missing} not found in {sid}:{pid}."})

        tier = _trust_tier(item, id_ok=True, quote_ok=q_ok, has_err=has_err)
        tier_counts[tier] += 1
        return {
            "trust_tier": tier,
            "provenance_detail": {
                "id_verified": True,
                "quote_grounded": q_ok,
                "char_span": span,
                "section": rec.get("section") or None,
                "modality": rec.get("modality") or item.get("evidence_modality") or "text",
            },
        }

    for i, n in enumerate(nodes):
        nid = str(n.get("node_id") or f"node_{i}")
        node_prov[nid] = _audit("node", n, i)
    for i, e in enumerate(edges):
        eid = str(e.get("edge_id") or f"edge_{i}")
        edge_prov[eid] = _audit("edge", e, i)

    errs = [x for x in issues if x.get("severity") == "error"]
    warns = [x for x in issues if x.get("severity") == "warning"]
    rate = round(stats["id_verified"] / stats["checked"], 4) if stats["checked"] else 1.0

    return {
        "ok": len(errs) == 0,
        "summary": {**stats, "id_grounding_rate": rate, "n_errors": len(errs), "n_warnings": len(warns)},
        "trust_tier_summary": tier_counts,
        "by_node_id": node_prov,
        "by_edge_id": edge_prov,
        "issues": issues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify KG node & edge provenance against paragraph_map.json")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--nodes", type=Path, default=None)
    ap.add_argument("--edges", type=Path, default=None)
    ap.add_argument("--paragraph-map", type=Path, default=None)
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    pmap_p = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if not pmap_p.exists():
        rep = {"ok": False, "summary": {"n_errors": 1, "n_warnings": 0}, "trust_tier_summary": {}, "by_node_id": {}, "by_edge_id": {}, "issues": [{"type": "missing_paragraph_map", "severity": "error", "detail": str(pmap_p)}]}
        write_json(args.work_dir / "provenance_verification.json", rep)
        print(json.dumps(rep["summary"], ensure_ascii=False))
        return 1

    nodes_p = args.nodes or (args.work_dir / "nodes_draft.json")
    edges_p = args.edges or (args.work_dir / "edges_gated.json" if (args.work_dir / "edges_gated.json").exists() else args.work_dir / "edges_draft.json")
    nodes, _ = load_list_any(nodes_p, "nodes")
    edges, _ = load_list_any(edges_p, "edges")
    report = verify(nodes, edges, read_json(pmap_p))
    out = args.work_dir / "provenance_verification.json"
    write_json(out, report)
    print(json.dumps({"wrote": str(out), "ok": report["ok"], **report["summary"], "trust_tier_summary": report["trust_tier_summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
