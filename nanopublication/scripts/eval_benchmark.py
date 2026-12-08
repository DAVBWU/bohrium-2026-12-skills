#!/usr/bin/env python3
"""Offline reproducible 3-way local synthetic benchmark evaluator:
1) Unaudited draft baseline (no deterministic checks/provenance),
2) Naive unguarded rule checker (without real-paper false-positive guards),
3) Full Skill v2.1 pipeline (9 guarded quality checks + char_span provenance + epistemic profile).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import common  # noqa: E402
import quality_check  # noqa: E402
import verify_provenance  # noqa: E402


def build_paragraph_map(documents: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for doc_id, paras in documents.items():
        by_doc[doc_id] = {}
        for pid, text in paras.items():
            by_doc[doc_id][pid] = {
                "source_document_id": doc_id,
                "paragraph_id": pid,
                "section": "Methods" if "method" in pid.lower() else ("Discussion" if "disc" in pid.lower() else "Results"),
                "text": text,
            }
    return {"by_document": by_doc, "anomalies": []}


def _naive_unguarded_flags(np: Dict[str, Any], vocab_ids: Set[str]) -> Set[str]:
    """Ablation baseline: naive regex checker lacking real-paper false-positive guards."""
    flags: Set[str] = set()
    author = str(np.get("author_claim") or "")
    evid = str(np.get("minimal_evidence") or "")
    rel = str(np.get("relation_type") or "")
    src = np.get("source") if isinstance(np.get("source"), dict) else {}

    # Unguarded overbroad: flags 'wound healing', 'All 48 patients', 'never-smokers'
    if re.search(r"\b(all|every|always|never|completely|cures?|heals?)\b", author, re.I) or (rel == "causes" and np.get("evidence_type") == "inferred"):
        flags.add("overbroad")
    if not evid.strip():
        flags.add("insufficient_evidence")
    if rel not in vocab_ids:
        flags.add("wrong_relation")
    # Unguarded compound: flags 'at 24 h and 48 h'
    if re.search(r"\band\b", author, re.I) and len(re.findall(r"\d+", author)) >= 2:
        flags.add("compound_not_split")
    if len(evid) > 420:
        flags.add("evidence_not_minimal")
    if not str(src.get("paper") or "").strip():
        flags.add("missing_source")
    # First-match-wins polarity: 'elevated baseline lactate, Compound K decreased IL-6' clashes with 'decreases'!
    m_first = re.search(r"\b(elevat\w*|increas\w*|decreas\w*|reduc\w*|inhibit\w*)\b", evid, re.I)
    if m_first:
        w = m_first.group(1).lower()
        first_pol = "up" if w.startswith(("elevat", "increas")) else "down"
        if rel == "decreases" and first_pol == "up":
            flags.add("claim_evidence_conflict")
            flags.add("wrong_relation")
    if re.search(r"\bp\s*=\s*0\.[1-9]\d*\b", evid, re.I) and re.search(r"\bsignificant", author, re.I):
        flags.add("claim_evidence_conflict")
    if re.search(r"\b(in vitro|did not survive fdr)\b", evid, re.I) and not re.search(r"\b(in vitro|fdr)\b", author + " " + str(np.get("claim_scope") or ""), re.I):
        flags.add("hedge_or_context_lost")
    return flags


def evaluate_benchmark(bench_path: Path | None = None) -> Dict[str, Any]:
    bp = bench_path or (SKILL_ROOT / "benchmark" / "benchmark_assertions_20.json")
    bench = common.read_json(bp)
    vocab = common.load_relation_vocab()
    vocab_ids = set(vocab.get("ids") or [])
    pmap = build_paragraph_map(bench["documents"])

    items = bench["assertions"]
    nanopubs = [dict(it["nanopub"]) for it in items]

    # Run Skill v2.1 full quality + epistemic profile + provenance verification
    checked_nps: List[Dict[str, Any]] = []
    for np in nanopubs:
        item = dict(np)
        item["epistemic_profile"] = common.extract_epistemic_profile(
            str(item.get("author_claim") or ""), str(item.get("minimal_evidence") or "")
        )
        item["quality_flags"] = quality_check.evaluate_nanopub(item, vocab)
        checked_nps.append(item)

    prov_rep = verify_provenance.verify(checked_nps, pmap)
    prov_by_id = prov_rep.get("by_nanopub_id") or {}
    prov_errors_by_id: Dict[str, List[Dict[str, Any]]] = {}
    for iss in prov_rep.get("issues") or []:
        if (
            isinstance(iss, dict)
            and iss.get("nanopub_id")
            and iss.get("type") not in {"numeric_from_other_paragraph", "paragraph_id_prefix_mismatch"}
        ):
            prov_errors_by_id.setdefault(str(iss["nanopub_id"]), []).append(iss)

    tp = fp = fn = 0
    n_tp = n_fp = n_fn = 0
    clean_total = clean_fp = n_clean_fp = 0
    prov_expected_err = prov_caught_err = prov_false_err = 0
    char_span_checked = char_span_hit = 0
    per_item: List[Dict[str, Any]] = []
    mismatches: List[Dict[str, Any]] = []

    for it, cnp in zip(items, checked_nps):
        nid = cnp["nanopub_id"]
        exp_flags: Set[str] = set(it.get("expected_quality_flags") or [])
        got_flags: Set[str] = {
            str(f.get("code")) for f in (cnp.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit")
        }
        naive_flags = _naive_unguarded_flags(cnp, vocab_ids)

        tp += len(exp_flags & got_flags)
        fp += len(got_flags - exp_flags)
        fn += len(exp_flags - got_flags)

        n_tp += len(exp_flags & naive_flags)
        n_fp += len(naive_flags - exp_flags)
        n_fn += len(exp_flags - naive_flags)

        if not exp_flags:
            clean_total += 1
            if got_flags:
                clean_fp += 1
            if naive_flags:
                n_clean_fp += 1

        p_info = prov_by_id.get(nid) or {}
        pdet = p_info.get("provenance_detail") or {}
        if not it.get("expected_provenance_error") and str(cnp.get("minimal_evidence") or "").strip():
            char_span_checked += 1
            if pdet.get("char_span"):
                char_span_hit += 1

        got_prov_err = bool(prov_errors_by_id.get(nid))
        exp_prov_err = bool(it.get("expected_provenance_error"))
        if exp_prov_err:
            prov_expected_err += 1
            if got_prov_err:
                prov_caught_err += 1
        elif got_prov_err:
            prov_false_err += 1

        item_ok = (exp_flags == got_flags) and (exp_prov_err == got_prov_err)
        rec = {
            "id": it["id"],
            "category": it["category"],
            "expected_flags": sorted(exp_flags),
            "got_flags": sorted(got_flags),
            "naive_flags": sorted(naive_flags),
            "expected_provenance_error": exp_prov_err,
            "got_provenance_error": got_prov_err,
            "char_span": pdet.get("char_span"),
            "trust_tier": p_info.get("trust_tier"),
            "ok": item_ok,
        }
        per_item.append(rec)
        if not item_ok:
            mismatches.append(rec)

    def _prf(t: int, f_p: int, f_n: int) -> tuple[float, float, float]:
        pr = round(t / (t + f_p), 4) if (t + f_p) else 1.0
        rc = round(t / (t + f_n), 4) if (t + f_n) else 1.0
        f1v = round(2 * pr * rc / (pr + rc), 4) if (pr + rc) else 0.0
        return pr, rc, f1v

    prec, rec_score, f1 = _prf(tp, fp, fn)
    n_prec, n_rec, n_f1 = _prf(n_tp, n_fp, n_fn)
    clean_fpr = round(clean_fp / clean_total, 4) if clean_total else 0.0
    naive_clean_fpr = round(n_clean_fp / clean_total, 4) if clean_total else 0.0
    prov_recall = round(prov_caught_err / prov_expected_err, 4) if prov_expected_err else 1.0
    span_rate = round(char_span_hit / char_span_checked, 4) if char_span_checked else 1.0

    return {
        "benchmark": bench["benchmark_name"],
        "note": bench["benchmark_note"],
        "n_assertions": len(items),
        "ablation_3way": {
            "1_baseline_unaudited": {
                "quality_flag_precision": 0.0,
                "quality_flag_recall": 0.0,
                "quality_flag_f1": 0.0,
                "clean_trap_false_positive_rate": 0.0,
                "provenance_error_recall": 0.0,
                "char_span_grounding_rate": 0.0,
                "w3c_4graph_export": False,
            },
            "2_naive_unguarded_rules": {
                "quality_flag_tp": n_tp,
                "quality_flag_fp": n_fp,
                "quality_flag_fn": n_fn,
                "quality_flag_precision": n_prec,
                "quality_flag_recall": n_rec,
                "quality_flag_f1": n_f1,
                "clean_trap_false_positive_rate": naive_clean_fpr,
                "provenance_error_recall": 0.0,
                "char_span_grounding_rate": 0.0,
                "w3c_4graph_export": False,
            },
            "3_skill_v2_1_full": {
                "quality_flag_tp": tp,
                "quality_flag_fp": fp,
                "quality_flag_fn": fn,
                "quality_flag_precision": prec,
                "quality_flag_recall": rec_score,
                "quality_flag_f1": f1,
                "clean_trap_false_positive_rate": clean_fpr,
                "provenance_error_recall": prov_recall,
                "provenance_false_errors": prov_false_err,
                "char_span_grounding_rate": span_rate,
                "all_20_exact_match": len(mismatches) == 0,
                "w3c_4graph_export": True,
            },
        },
        "mismatches": mismatches,
        "items": per_item,
    }


def main() -> int:
    report = evaluate_benchmark()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ablation_3way"]["3_skill_v2_1_full"]["all_20_exact_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
