#!/usr/bin/env python3
"""Group near-duplicate nanopubs (domain-agnostic); keep all members; mark primary vs duplicate_merged."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    EVIDENCE_VERB_TO_GROUP,
    POLARITY_GROUPS,
    default_work_dir,
    emptyish,
    ensure_dir,
    load_nanopubs_any,
    normalize_str,
    tokenize,
    write_json,
)

UNITISH = re.compile(r"\b(?:ms|msec|%|hz|min|sec|mg/l|mg/g|mm|um|μm|nm|s\.d\.|sd|se)\b", re.I)
NUM = re.compile(r"\d+(?:\.\d+)?")

# Strip sample-size, degrees-of-freedom, and p-value numbers so distinct findings
# from the same study are not grouped merely because they share n=N or t(df).
_STAT_META_NUM_RE = re.compile(
    r"\b(?:n|df)\s*=\s*\d+|"
    r"\b[tfz]\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\)|"
    r"\bp\s*[=<>≤≥]\s*(?:0?\.\d+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)|"
    r"\b(?:among|in|of)\s+\d+\s+(?:patients?|participants?|subjects?|adults?|children|bilinguals?|monolinguals?|samples?|runs?|trials?|studies)\b",
    re.I,
)

NEG_RE = re.compile(
    r"\b(?:did not|didn't|does not|do not|was not|were not|not reliably|"
    r"not significant|nonsignificant|non-significant|no significant|"
    r"failed to|no evidence|not supported)\b",
    re.I,
)


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _measurement_numbers(text: str) -> Set[str]:
    """Extract effect/measurement numbers after removing sample size, df, and p-value metadata."""
    cleaned = _STAT_META_NUM_RE.sub(" ", text or "")
    return {n for n in NUM.findall(cleaned) if n not in {"0", "1", "2", "3"}}


def signature(np: Dict[str, Any]) -> Dict[str, Any]:
    author = normalize_str(np.get("author_claim"))
    subj = normalize_str(np.get("subject"))
    rel = normalize_str(np.get("relation_type"))
    obj = normalize_str(np.get("object"))
    scope = normalize_str(np.get("claim_scope"))
    blob = " ".join([author, obj, scope])
    return {
        "author": author,
        "subj": subj,
        "rel": rel,
        "obj_toks": tokenize(obj),
        "scope_toks": tokenize(scope),
        "claim_toks": tokenize(author),
        "nums": _measurement_numbers(blob),
        "claim_nums": _measurement_numbers(author),
        "units": {m.group(0).lower() for m in UNITISH.finditer(blob)},
    }


def claim_polarity(text: str) -> str:
    return "neg" if NEG_RE.search(text or "") else "pos"


def verb_polarities(text: str) -> Set[str]:
    found: Set[str] = set()
    for rx, group in EVIDENCE_VERB_TO_GROUP:
        if group in {"up", "down"} and rx.search(text or ""):
            found.add(group)
    return found


def relation_polarity_group(rel: str) -> Optional[str]:
    r = normalize_str(rel)
    if not r:
        return None
    for group, members in POLARITY_GROUPS.items():
        if group in {"up", "down"} and (r == group or r in members):
            return group
    return None


def opposite_effect_direction(a: Dict[str, Any], b: Dict[str, Any], sa: Dict[str, Any], sb: Dict[str, Any]) -> bool:
    va, vb = verb_polarities(sa["author"]), verb_polarities(sb["author"])
    if ("up" in va and "down" in vb) or ("down" in va and "up" in vb):
        return True
    ga, gb = relation_polarity_group(a.get("relation_type")), relation_polarity_group(b.get("relation_type"))
    return bool(ga and gb and ga != gb and {ga, gb} == {"up", "down"})


def has_flag(np: Dict[str, Any], code: str) -> bool:
    return any(isinstance(f, dict) and f.get("code") == code and f.get("hit") for f in (np.get("quality_flags") or []))


def near_duplicate(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[str]:
    sa, sb = signature(a), signature(b)
    if claim_polarity(sa["author"]) != claim_polarity(sb["author"]):
        return None
    if opposite_effect_direction(a, b, sa, sb):
        return None
    if has_flag(a, "compound_not_split") != has_flag(b, "compound_not_split"):
        return None

    jac = jaccard(sa["claim_toks"], sb["claim_toks"])
    if jac >= 0.72:
        return f"author_claim token Jaccard={jac:.2f}"
    if sa["author"] and sb["author"] and (sa["author"] in sb["author"] or sb["author"] in sa["author"]):
        if len(sa["author"]) >= 40 and len(sb["author"]) >= 40:
            return "one author_claim contains the other after normalize"

    if sa["subj"] and sa["subj"] == sb["subj"] and sa["rel"] and sa["rel"] == sb["rel"]:
        shared_nums = sa["nums"] & sb["nums"]
        shared_claim_nums = sa["claim_nums"] & sb["claim_nums"]
        distinctive = shared_claim_nums | {n for n in shared_nums if "." in n or (n.isdigit() and float(n) < 200)}
        obj_ov = jaccard(sa["obj_toks"], sb["obj_toks"])
        claim_ov = jaccard(sa["claim_toks"], sb["claim_toks"])
        if distinctive and (obj_ov >= 0.4 or claim_ov >= 0.55):
            return f"same subject+relation_type, shared measurement numbers {sorted(distinctive)[:4]}, object/claim overlap"
        if distinctive and (sa["units"] & sb["units"]) and claim_ov >= 0.45:
            return f"same subject+relation_type and shared measurement signature nums={sorted(distinctive)[:4]}"
    return None


def n_quality_hits(np: Dict[str, Any]) -> int:
    return sum(1 for f in (np.get("quality_flags") or []) if isinstance(f, dict) and f.get("hit"))


def locator_score(np: Dict[str, Any]) -> int:
    loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
    score = 0
    if not emptyish(loc.get("source_document_id")):
        score += 2
    if not emptyish(loc.get("paragraph_id")):
        score += 2
    if not emptyish(loc.get("figure_or_table")) and normalize_str(loc.get("figure_or_table")) != "unreported":
        score += 1
    if not emptyish(loc.get("page")) and normalize_str(loc.get("page")) != "unreported":
        score += 1
    return score


def primary_key(np: Dict[str, Any]) -> Tuple:
    conf = normalize_str(np.get("confidence"))
    conf_rank = {"reported": 0, "inferred": 1, "unreported": 2, "insufficient": 3}.get(conf, 4)
    evid_len = len(str(np.get("minimal_evidence") or ""))
    evid_pref = 0 if 40 <= evid_len <= 450 else 1
    return (-locator_score(np), evid_pref, conf_rank, n_quality_hits(np), str(np.get("nanopub_id") or ""))


def choose_groups(nanopubs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    edges: List[Tuple[int, int, str]] = []
    for i in range(len(nanopubs)):
        for j in range(i + 1, len(nanopubs)):
            reason = near_duplicate(nanopubs[i], nanopubs[j])
            if reason:
                edges.append((i, j, reason))
    if not edges:
        return []

    parent = list(range(len(nanopubs)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j, _ in edges:
        ra, rb = find(i), find(j)
        if ra != rb:
            parent[rb] = ra

    buckets: Dict[int, List[int]] = {}
    for i in range(len(nanopubs)):
        buckets.setdefault(find(i), []).append(i)

    groups: List[Dict[str, Any]] = []
    gid = 0
    for members in buckets.values():
        if len(members) < 2:
            continue
        gid += 1
        ranked = sorted(members, key=lambda idx: primary_key(nanopubs[idx]))
        primary = ranked[0]
        reason = next((r for i, j, r in edges if i in members and j in members), "near-duplicate measurement/claim")
        groups.append(
            {
                "group_id": f"dedup-{gid:03d}",
                "primary_nanopub_id": nanopubs[primary].get("nanopub_id"),
                "members": [
                    {"nanopub_id": nanopubs[idx].get("nanopub_id"), "role": "primary" if idx == primary else "duplicate_merged"}
                    for idx in ranked
                ],
                "reason": reason,
            }
        )
    return groups


def main() -> int:
    ap = argparse.ArgumentParser(description="Deduplicate / merge near-duplicate nanopubs")
    ap.add_argument("--nanopubs", type=Path, required=True, help="Nanopubs JSON file or shard directory")
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="dedup_groups.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    nanopubs, _ = load_nanopubs_any(args.nanopubs)
    groups = choose_groups(nanopubs)
    out = {
        "dedup_groups": groups,
        "n_groups": len(groups),
        "n_nanopubs": len(nanopubs),
        "rule": "rules/dedup_merge.yaml",
        "note": "Duplicates are retained in nanopubs; primary is preferred for downstream display.",
    }
    out_path = args.work_dir / args.out_name
    write_json(out_path, out)
    print(json.dumps({"wrote": str(out_path), "n_groups": len(groups), "groups": groups}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
