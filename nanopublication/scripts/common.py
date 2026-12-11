#!/usr/bin/env python3
"""Shared helpers for nanopublication skill scripts (Python stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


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


def write_json(path: Path, obj: Any, indent: Optional[int] = 2) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        if indent is None:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def write_json_smart(path: Path, obj: Any, compact_threshold_bytes: int = 80_000) -> None:
    """Write pretty JSON <= threshold, compact JSON > threshold so large paper outputs stay lean for Judge."""
    ensure_dir(path.parent)
    pretty = json.dumps(obj, ensure_ascii=False, indent=2)
    if len(pretty.encode("utf-8")) > compact_threshold_bytes:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = pretty + "\n"
    path.write_bytes(text.encode("utf-8"))


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


CHECK_CODES = [
    "overbroad",
    "insufficient_evidence",
    "wrong_relation",
    "subject_mixup",
    "missing_source",
    "compound_not_split",
    "evidence_not_minimal",
    "claim_evidence_conflict",
    "hedge_or_context_lost",
]

DISCOURSE_ROLES = {
    "research_gap",
    "hypothesis",
    "method_design",
    "empirical_finding",
    "inference",
    "limitation",
    "prior_claim",
}

ASSERTION_PARADIGMS = {
    "empirical_triple",
    "theoretical_proposition",
    "methodological_claim",
    "interpretive_argument",
}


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
    return f"np_sha256_{hashlib.sha256(payload).hexdigest()[:24]}"


_P_VALUE_RE = re.compile(
    r"\bp\s*(?P<op>[=<>≤≥]=?)\s*(?P<val>(?:0?\.\d+|\d+(?:\.\d+)?)(?:[eE][+-]?\d+)?)\b",
    re.I,
)
_SAMPLE_N_RE = re.compile(r"\bn\s*=\s*(\d+)\b", re.I)
_CI_RE = re.compile(
    r"(?:\d+\s*%\s*)?(?:c\.?i\.?|confidence\s+interval)\s*[,:=]?\s*[\[(]?\s*[+-]?\d+(?:\.\d+)?\s*(?:to|–|-|,|and)\s*[+-]?\d+(?:\.\d+)?\s*[\])]?",
    re.I,
)
_EFFECT_RE = re.compile(
    r"(?:cohen(?:'|’)?s\s*d\s*=\s*[+-]?\d+(?:\.\d+)?|\b(?:hr|or|rr|r|beta|β|Δ|delta)\s*=\s*[+-]?\d+(?:\.\d+)?|[+-]\d+(?:\.\d+)?\s*(?:ms|%|mmhg|mg/dl))",
    re.I,
)

HEDGE_PATTERNS = [
    (re.compile(r"\b(?:may|might|could|possibly|potentially)\b", re.I), "modal_hedge"),
    (re.compile(r"\b(?:suggests?|indicates?|appears?\s+to|seems?\s+to|compatible\s+with)\b", re.I), "epistemic_hedge"),
    (re.compile(r"\b(?:preliminary|exploratory|pilot|tentative|initial|provisional)\b", re.I), "preliminary_qualifier"),
    (re.compile(r"\b(?:did\s+not\s+survive\s+(?:fdr|bonferroni|multiple[- ]testing|correction)|uncorrected|marginal(?:ly)?|trend\s+toward)\b", re.I), "statistical_caution"),
    (re.compile(r"\b(?:only\s+(?:in|under|at|for)|limited\s+to|confined\s+to|restricted\s+to|single[- ](?:center|lab|campus|cohort))\b", re.I), "scope_boundary"),
]

_NEGATION_MODALITY_RE = re.compile(
    r"\b(?:did\s+not|does\s+not|do\s+not|no\s+significant|not\s+significant|non[- ]significant|no\s+reliable|no\s+evidence|failed\s+to|absent)\b",
    re.I,
)


def extract_p_values(text: str) -> List[Tuple[str, float]]:
    out: List[Tuple[str, float]] = []
    if not text:
        return out
    for m in _P_VALUE_RE.finditer(text):
        op = m.group("op")
        try:
            v = float(m.group("val"))
        except ValueError:
            continue
        if 0.0 <= v <= 1.0:
            out.append((op, v))
    return out


def has_nonsignificant_p_value(text: str, alpha: float = 0.05) -> Optional[str]:
    for op, v in extract_p_values(text):
        if op in {"=", "=="} and v > alpha:
            return f"p = {v:g}"
        if op in {">", ">=", "≥"} and v >= alpha - 1e-9:
            return f"p {op} {v:g}"
    return None


def detect_hedges(text: str) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    seen = set()
    if not text:
        return found
    for rx, cat in HEDGE_PATTERNS:
        for m in rx.finditer(text):
            phrase = m.group(0).strip()
            key = (cat, phrase.lower())
            if key not in seen:
                seen.add(key)
                found.append({"category": cat, "phrase": phrase})
    return found


def extract_epistemic_profile(claim_text: str, evidence_text: str = "") -> Dict[str, Any]:
    """Extract modality strength, hedges, and structured statistical anchors from claim + evidence."""
    claim_hedges = detect_hedges(claim_text)
    evid_hedges = detect_hedges(evidence_text)
    claim_no_fdr = re.sub(
        r"\bdid\s+not\s+survive\s+(?:fdr|bonferroni|multiple[- ]testing|correction)\b",
        "",
        claim_text or "",
        flags=re.I,
    )
    if _NEGATION_MODALITY_RE.search(claim_no_fdr):
        modality = "negated"
    elif any(h["category"] in {"modal_hedge", "preliminary_qualifier", "statistical_caution"} for h in claim_hedges):
        modality = "tentative"
    elif claim_hedges:
        modality = "moderate"
    else:
        modality = "strong"

    blob = f"{claim_text or ''} {evidence_text or ''}"
    p_vals = [f"p {op} {v:g}" for op, v in extract_p_values(blob)]
    ns = sorted({int(m.group(1)) for m in _SAMPLE_N_RE.finditer(blob)})
    cis = [m.group(0).strip() for m in _CI_RE.finditer(blob)]
    effects = list(dict.fromkeys(m.group(0).strip() for m in _EFFECT_RE.finditer(blob)))

    return {
        "modality_strength": modality,
        "claim_hedges": [h["phrase"] for h in claim_hedges],
        "evidence_hedges": [h["phrase"] for h in evid_hedges],
        "stats": {
            "sample_sizes": ns,
            "p_values": list(dict.fromkeys(p_vals)),
            "confidence_intervals": list(dict.fromkeys(cis)),
            "effect_sizes": effects[:6],
        },
    }


def infer_discourse_role(np: Dict[str, Any]) -> str:
    """Assign a paper-level discourse role when not explicitly provided."""
    explicit = normalize_str(np.get("discourse_role"))
    if explicit in DISCOURSE_ROLES:
        return explicit
    st = normalize_str(np.get("statement_type"))
    rel = normalize_str(np.get("relation_type"))
    author = str(np.get("author_claim") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    blob = f"{author} {backed}".lower()

    if st == "citation_of_others" or rel == "cites":
        return "prior_claim"
    if rel == "demonstrates_limitation_of" or re.search(
        r"\b(?:limitation|caveat|not\s+collected|absent\s+from\s+this|did\s+not\s+measure|only\s+tested|single\s+lab|no\s+external\s+validation)\b",
        blob,
    ):
        return "limitation"
    if st == "speculation" or re.search(r"\b(?:may\s+further|hypothes|future\s+work|could\s+potentially|we\s+propose\s+that)\b", blob):
        return "inference"
    if re.search(r"\b(?:research\s+gap|remains\s+unknown|poorly\s+understood|few\s+studies)\b", blob):
        return "research_gap"
    if rel in {"measures", "measured_by", "proposes_framework"} and not extract_p_values(blob):
        return "method_design"
    if np.get("evidence_type") == "inferred":
        return "inference"
    return "empirical_finding"


def infer_assertion_paradigm(np: Dict[str, Any]) -> str:
    explicit = normalize_str(np.get("assertion_paradigm"))
    if explicit in ASSERTION_PARADIGMS:
        return explicit
    rel = normalize_str(np.get("relation_type"))
    if rel in {"argues_for", "reinterprets"}:
        return "interpretive_argument"
    if rel in {"proposes_framework", "demonstrates_limitation_of", "measures", "measured_by"}:
        return "methodological_claim"
    if rel in {"critiques"}:
        return "theoretical_proposition"
    if normalize_str(np.get("statement_type")) == "speculation" and not extract_p_values(str(np.get("minimal_evidence") or "")):
        return "theoretical_proposition"
    return "empirical_triple"


_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)?|[\u4e00-\u9fff]+", re.I)


def tokenize(text: Any) -> Set[str]:
    s = normalize_str(text)
    if not s:
        return set()
    out: Set[str] = set()
    for t in _TOKEN_RE.findall(s):
        if "\u4e00" <= t[0] <= "\u9fff":
            if len(t) == 1:
                out.add(t)
            else:
                for i in range(len(t) - 1):
                    out.add(t[i : i + 2])
        elif len(t) > 1:
            out.add(t.lower())
    return out


def claim_overbroad_value(raw: Any) -> str:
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
    (re.compile(r"\b(increas(?:e|es|ed|ing)|elevat(?:e|es|ed|ing|ion)|upregulat(?:e|es|ed|ing|ion)|rais(?:e|es|ed|ing)|enhanc(?:e|es|ed|ing|ement)|improv(?:e|es|ed|ing|ement))\b", re.I), "up"),
    (re.compile(r"\b(decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing|tion)|lower(?:s|ed|ing)?|downregulat(?:e|es|ed|ing|ion)|suppress(?:es|ed|ing|ion)?|attenuat(?:e|es|ed|ing|ion))\b", re.I), "down"),
    (re.compile(r"\b(caus(?:e|es|ed|ing)|induc(?:e|es|ed|ing|tion)|lead(?:s|ing)?\s+to|result(?:s|ing)?\s+in)\b", re.I), "cause"),
    (re.compile(r"\b(associat(?:e|es|ed|ing|ion)|correlat(?:e|es|ed|ing|ion)|link(?:s|ed|ing)?|related\s+to)\b", re.I), "assoc"),
    (re.compile(r"\b(outperform(?:s|ed|ing)?|surpass(?:es|ed|ing)?|better\s+than)\b", re.I), "up"),
    (re.compile(r"\b(inhibit(?:s|ed|ing|ion)?|block(?:s|ed|ing|ade)?)\b", re.I), "down"),
]

UNIVERSAL_BOOSTERS = re.compile(
    r"\b(all|every|always|never|completely|entirely|universally|any\s+patient|no\s+one|without\s+exception|in\s+all\s+cases|guaranteed)\b",
    re.I,
)
_FACTUAL_UNIVERSAL_GUARD = re.compile(
    r"\b(?:all[- ]cause|all\s+(?:the\s+)?\d+|in\s+all\s+\d+|never[- ]smokers?|completely\s+randomized|"
    r"every\s+(?:\d+\s+)?(?:seconds?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|other\s+\w+)|"
    r"all\s+(?:participants|patients|subjects|samples|trials|assays|groups)\s+(?:were|had|received|completed|underwent))\b",
    re.I,
)


def find_overbroad_universal_booster(text: str) -> Optional[re.Match]:
    """Match UNIVERSAL_BOOSTERS while ignoring factual sample/method descriptions like 'all 48 patients' or 'never-smokers'."""
    cleaned = _FACTUAL_UNIVERSAL_GUARD.sub(" ", text or "")
    return UNIVERSAL_BOOSTERS.search(cleaned)


def evidence_polarities(text: str) -> set:
    """Return ALL verb polarity groups present in text (prevents first-match-wins on 'elevated X -> drug decreased Y')."""
    out = set()
    for cre, grp in EVIDENCE_VERB_TO_GROUP:
        if cre.search(text or ""):
            out.add(grp)
    return out

COMPOUND_JOINERS = re.compile(
    r"\b(and|but|whereas|while|however|therefore|thus|thereby|as\s+well\s+as|leading\s+to|resulting\s+in)\b|,|;",
    re.I,
)

NUMERIC = re.compile(r"\d+(?:\.\d+)?%?")
_LIST_UNIT = (
    r"(?:mM|mmol(?:/L)?|µM|uM|μM|nM|pM|mg(?:/kg)?|µg(?:/kg)?|ug(?:/kg)?|μg(?:/kg)?|"
    r"ng/m[lL]|mg/L|%|ms|min|s|sec|h|hr|hrs|hours?|days?|weeks?|months?|years?|"
    r"kg|g|cm|mm|mL|L|°C|℃|Hz|kHz|mmHg|kDa|bp|kb|Mb)"
)


def _mask_stat_paren_semicolons(text: str) -> str:
    def _repl(m: re.Match) -> str:
        return m.group(0)[0] + m.group(1).replace(";", ",") + m.group(0)[-1]

    t = re.sub(r"\(([^()]{0,240})\)", _repl, text)
    t = re.sub(r"\[([^\[\]]{0,240})\]", _repl, t)
    return t


def _mask_association_between(text: str) -> str:
    t = re.sub(
        r"(\b(?:associations?|differences?|comparisons?|contrasts?|ratios?|correlations?|comparable|similar|differed|consistent)\s+between\s+(?:(?!\band\b).)+?)\s+and\s+",
        r"\1 with ",
        text,
        flags=re.I,
    )
    # Mask single-metric two-arm contrasts like "412 ms (SD 55) in A and 498 ms (SD 61) in B" or "34.2% of Drug X and 41.5% of placebo"
    t = re.sub(
        r"(\d+(?:\.\d+)?\s*(?:" + _LIST_UNIT + r")(?:\s*\([^()]{1,30}\))?\s+(?:for|in|of|under|with)\s+(?:the\s+)?[A-Za-z0-9\- ]{1,32}?)\s+and\s+(\d+(?:\.\d+)?\s*(?:" + _LIST_UNIT + r")(?:\s*\([^()]{1,30}\))?\s+(?:for|in|of|under|with))",
        r"\1 vs \2",
        t,
        flags=re.I,
    )
    return t


def load_pipeline_config() -> Dict[str, Any]:
    """Read key numeric thresholds from config/pipeline_config.yaml using stdlib only."""
    cfg: Dict[str, Any] = {
        "minimal_evidence_max_chars": 420,
        "minimal_evidence_max_words": 70,
        "claim_max_chars": 1200,
        "outline_max_preview_chars": 220,
    }
    p = skill_root() / "config" / "pipeline_config.yaml"
    if not p.exists():
        return cfg
    for line in read_text(p).splitlines():
        m = re.match(r"^\s*([a-z0-9_]+)\s*:\s*(\d+)\s*$", line)
        if m and m.group(1) in cfg:
            cfg[m.group(1)] = int(m.group(2))
    return cfg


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
    if sum(1 for p in parts if NUMERIC.search(p)) >= 2:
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
