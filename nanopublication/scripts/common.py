#!/usr/bin/env python3
"""Shared helpers for nanopublication skill scripts (Python stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


def skill_root() -> Path:
    """Resolve skill root via __file__ (works for /skills/weekly-skill and local dev)."""
    return Path(__file__).resolve().parent.parent


def default_input_dir() -> Path:
    return Path(os.environ.get("NANOPUB_INPUT_DIR", "/input"))


def default_work_dir() -> Path:
    return Path(os.environ.get("NANOPUB_WORK_DIR", "/app/work"))


def default_output_dir() -> Path:
    return Path(os.environ.get("NANOPUB_OUTPUT_DIR", "/app/output"))


def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any, indent: int = 2) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def is_probably_case(name: str) -> bool:
    n = name.lower()
    return (
        n == "case.json"
        or n.endswith("-case.json")
        or n.endswith("_case.json")
        or n.endswith("workorder.json")
        or n == "comparison-workorder.json"
        or ("case" in n and n.endswith(".json") and "result" not in n and "nanopub" not in n)
    )


def is_probably_metadata_file(name: str) -> bool:
    n = name.lower()
    return (
        n in {"manifest.json", "corpus-manifest.json", "metadata.json", "readme.md", "readme.txt", "schema.json"}
        or n.endswith("-manifest.json")
        or n.endswith("_manifest.json")
    )


def normalize_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    return re.sub(r"\s+", " ", str(v).strip().lower())


def load_nanopubs_any(path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Load nanopubs from a single JSON file OR a directory of sharded JSON files."""
    if path.is_dir():
        merged: List[Dict[str, Any]] = []
        wrapper: Dict[str, Any] = {}
        for f in sorted(p for p in path.glob("*.json") if p.is_file()):
            items, w = load_nanopubs_any(f)
            merged.extend(items)
            for k, v in w.items():
                if k not in {"nanopubs", "assertions", "records", "items"} and k not in wrapper:
                    wrapper[k] = v
        return merged, wrapper

    raw = read_json(path)
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)], {}
    if isinstance(raw, dict):
        for k in ("nanopubs", "assertions", "records", "items"):
            if isinstance(raw.get(k), list):
                return [x for x in raw[k] if isinstance(x, dict)], raw
    raise SystemExit(f"Cannot find nanopubs list in {path}")


def compute_nanopub_hash(np: Dict[str, Any]) -> str:
    """Deterministic SHA-256 content hash over canonical assertion + provenance identity."""
    loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
    src = np.get("source") if isinstance(np.get("source"), dict) else {}
    canonical = {
        "subject": normalize_str(np.get("subject")),
        "relation_type": normalize_str(np.get("relation_type")),
        "relation_direction": normalize_str(np.get("relation_direction")),
        "object": normalize_str(np.get("object")),
        "evidence_backed_claim": normalize_str(np.get("evidence_backed_claim")),
        "claim_scope": normalize_str(np.get("claim_scope")),
        "statement_type": normalize_str(np.get("statement_type")),
        "source_document_id": normalize_str(loc.get("source_document_id")),
        "paragraph_id": normalize_str(loc.get("paragraph_id")),
        "identifier": normalize_str(src.get("identifier")),
    }
    payload = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()[:24]
    return f"np_sha256_{digest}"


_P_VALUE_RE = re.compile(
    r"\bp\s*(?P<op>[=<>≤≥]=?)\s*(?P<val>(?:0?\.\d+|\d+(?:\.\d+)?)(?:[eE][+-]?\d+)?)\b",
    re.I,
)


def extract_p_values(text: str) -> List[Tuple[str, float]]:
    """Parse statistical p-values such as 'p = .27', 'p = 0.08', 'p > 0.05', 'p < 1e-4'."""
    out: List[Tuple[str, float]] = []
    if not text:
        return out
    for m in _P_VALUE_RE.finditer(text):
        op = m.group("op")
        raw = m.group("val")
        try:
            v = float(raw)
        except ValueError:
            continue
        if 0.0 <= v <= 1.0:
            out.append((op, v))
    return out


def has_nonsignificant_p_value(text: str, alpha: float = 0.05) -> Optional[str]:
    """Return matched p-value expression if text contains any p > alpha (or p = x with x > alpha)."""
    for op, v in extract_p_values(text):
        if op in {"=", "=="} and v > alpha:
            return f"p = {v:g}"
        if op in {">", ">=", "≥"} and v >= alpha - 1e-9:
            return f"p {op} {v:g}"
    return None


_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)?", re.I)


def tokenize(text: Any) -> Set[str]:
    s = normalize_str(text)
    if not s:
        return set()
    return {t.lower() for t in _TOKEN_RE.findall(s) if len(t) > 1}


def claim_overbroad_value(raw: Any) -> str:
    """Normalize claim_overbroad to yes|no|unknowable."""
    if isinstance(raw, dict):
        v = normalize_str(raw.get("value") or raw.get("status") or raw.get("flag"))
    else:
        v = normalize_str(raw)
    if v in {"yes", "y", "true", "1", "overbroad"}:
        return "yes"
    if v in {"no", "n", "false", "0"}:
        return "no"
    if v in {"unknowable", "unknown", "na", "n/a"}:
        return "unknowable"
    return v or "unknowable"


def claim_overbroad_reason(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("reason") or "")
    return ""


def load_relation_vocab() -> Dict[str, Any]:
    path = skill_root() / "vocab" / "relation_types.yaml"
    if not path.exists():
        return {"ids": set(), "defaults": {}}
    ids: Set[str] = set()
    defaults: Dict[str, str] = {}
    current_id: Optional[str] = None
    for line in read_text(path).splitlines():
        if line.strip().startswith("#") or not line.strip():
            continue
        m = re.match(r"^\s+-\s+id:\s*(\S+)\s*$", line)
        if m:
            current_id = m.group(1).strip().strip('"').strip("'")
            ids.add(current_id)
            continue
        m = re.match(r"^\s+direction_default:\s*(\S+)\s*$", line)
        if m and current_id:
            defaults[current_id] = m.group(1).strip().strip('"').strip("'")
    return {"ids": ids, "defaults": defaults}


POLARITY_GROUPS = {
    "up": {"increases", "activates", "improves", "outperforms"},
    "down": {"decreases", "inhibits", "underperforms"},
    "cause": {"causes"},
    "assoc": {"associated_with", "correlates_with"},
}

EVIDENCE_VERB_TO_GROUP = [
    (re.compile(r"\b(increas\w*|elevat\w*|upregulat\w*|rais\w*|enhanc\w*|improv\w*)\b", re.I), "up"),
    (re.compile(r"\b(decreas\w*|reduc\w*|lower(?:s|ed|ing)?\b|downregulat\w*|suppress\w*|attenuat\w*)\b", re.I), "down"),
    (re.compile(r"\b(caus\w*|induc\w*|lead(?:s|ing)?\s+to|result(?:s|ing)?\s+in)\b", re.I), "cause"),
    (re.compile(r"\b(associat\w*|correlat\w*|link\w*|related\s+to)\b", re.I), "assoc"),
    (re.compile(r"\b(outperform\w*|surpass\w*|better\s+than)\b", re.I), "up"),
    (re.compile(r"\b(inhibit\w*|block\w*)\b", re.I), "down"),
]

UNIVERSAL_BOOSTERS = re.compile(
    r"\b(all|every|always|never|completely|entirely|universally|any\s+patient|no\s+one|without\s+exception|in\s+all\s+cases|guaranteed)\b",
    re.I,
)

COMPOUND_JOINERS = re.compile(
    r"\b(and|but|whereas|while|however|therefore|thus|thereby|as\s+well\s+as|leading\s+to|resulting\s+in)\b|,|;",
    re.I,
)

NUMERIC = re.compile(r"\d+(?:\.\d+)?%?")
_LIST_UNIT = r"(?:mM|mmol(?:/L)?|µM|uM|μM|nM|pM|mg(?:/kg)?|µg(?:/kg)?|ug(?:/kg)?|μg(?:/kg)?|ng/m[lL]|mg/L|%|ms)"


def _mask_stat_paren_semicolons(text: str) -> str:
    def _repl(m: re.Match) -> str:
        return m.group(0)[0] + m.group(1).replace(";", ",") + m.group(0)[-1]

    t = re.sub(r"\(([^()]{0,240})\)", _repl, text)
    t = re.sub(r"\[([^\[\]]{0,240})\]", _repl, t)
    return t


def _mask_association_between(text: str) -> str:
    return re.sub(
        r"(\bassociations?\s+between\s+(?:(?!\band\b).)+?)\s+and\s+",
        r"\1 with ",
        text,
        flags=re.I,
    )


def _mask_stat_intervals(text: str) -> str:
    t = _mask_association_between(_mask_stat_paren_semicolons(text))
    patterns = [
        r"((?:(?:\d+\s*%\s*)?(?:c\.?i\.?|ci)|confidence\s+intervals?|i\.?q\.?r\.?|iqr|range)\s*[,=:;]?\s*[\[(]?\s*[+-]?\d+(?:\.\d+)?\s*(?:%|ms|mm)?\s*)(?:and|to)(\s*[+-]?\d+(?:\.\d+)?)",
        r"([\[(]\s*[+-]?\d+(?:\.\d+)?\s*(?:%|ms|mm)?\s*)and(\s*[+-]?\d+(?:\.\d+)?\s*(?:%|ms|mm)?\s*[\])])",
        r"(\bbetween\s+[+-]?\d+(?:\.\d+)?\s*(?:%|ms|mm)?\s*)and(\s*[+-]?\d+(?:\.\d+)?)",
    ]
    for pat in patterns:
        t = re.sub(pat, r"\1to\2", t, flags=re.I)

    def _mask_same_unit_list(m: re.Match) -> str:
        u1 = (m.group("u1") or "").strip()
        u2 = (m.group("u2") or "").strip()
        if not u1 and not u2:
            return m.group(0)
        if u1 and u2 and u1.lower() != u2.lower():
            return m.group(0)
        return f"{m.group('left')}to{m.group('right')}"

    t = re.sub(
        r"(?P<left>\d+(?:\.\d+)?\s*(?P<u1>" + _LIST_UNIT + r")?\s*)and(?P<right>\s*\d+(?:\.\d+)?\s*(?P<u2>" + _LIST_UNIT + r")?)",
        _mask_same_unit_list,
        t,
        flags=re.I,
    )
    t = re.sub(
        r",?\s*but\s+not\s+(?:at|with|for)?\s*\d+(?:\.\d+)?(?:\s*(?:,|and)\s*\d+(?:\.\d+)?)*\s*(?:" + _LIST_UNIT + r")?",
        "",
        t,
        flags=re.I,
    )
    return t


_STAT_FRAGMENT = re.compile(
    r"^(?:"
    r"(?:(?:p|n|df|sd|s\.d\.|se|s\.e\.|hr|or|rr|t|f|z)\s*[=<>].*)"
    r"|(?:(?:\d+\s*%\s*)?(?:c\.?i\.?|confidence\s+intervals?).*)"
    r"|n\s*=\s*\d+"
    r"|I\s*(?:²|\^?2|-?\s*squared)\s*[=<>].*"
    r")$",
    re.I,
)

_SAME_FINDING_GLOSS = re.compile(
    r"^(?:(?:and|with|plus|showing|indicating)\s+)*(?:(?:there\s+(?:was|were|is)\s+)?)?(?:no|a|an)\s+(?:statistically\s+)?(?:significant\s+)?(?:association|difference|effect|change|result|correlation)\b.*$",
    re.I,
)


def _is_stat_fragment(part: str) -> bool:
    s = part.strip().strip(".,;:()[]")
    if not s:
        return True
    return bool(_STAT_FRAGMENT.match(s) or _SAME_FINDING_GLOSS.match(s))


def looks_compound(text: str) -> bool:
    """Heuristic: coordinating/contrastive/causal joiner linking two findings."""
    if not text:
        return False
    t = _mask_stat_intervals(text.strip())
    parts = re.split(
        r"\b(?:but|whereas|however|therefore|thus|thereby)\b|"
        r"\bleading\s+to\b|\bresulting\s+in\b|"
        r"\bas\s+well\s+as\b|"
        r"\band\b|"
        r";\s+(?=[A-Z][a-z]{2,})",
        t,
        flags=re.I,
    )
    parts = [p.strip() for p in parts if p and p.strip()]
    parts = [p for p in parts if not _is_stat_fragment(p)]
    if len(parts) < 2:
        return False
    numeric_parts = sum(1 for p in parts if NUMERIC.search(p))
    if numeric_parts >= 2:
        return True
    long_parts = [p for p in parts if len(tokenize(p)) >= 4]
    if len(long_parts) >= 2:
        claimish = sum(
            1
            for p in long_parts
            if re.search(
                r"\b(?:increas\w*|decreas\w*|reduc\w*|improv\w*|inhibit\w*|activat\w*|caus\w*|show(?:s|ed|ing)?|observ\w*|report\w*|remov\w*|degrad\w*|outperform\w*|correlat(?:e|ed|es|ing)|associat(?:e|ed|es|ing))\b",
                p,
                re.I,
            )
        )
        return claimish >= 2
    return False


def emptyish(v: Any) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    return s == "" or normalize_str(s) in {"unreported", "none", "null", "n/a", "na"}
