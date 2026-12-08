#!/usr/bin/env python3
"""Shared helpers for literature KG skill scripts (Python stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


def skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_input_dir() -> Path:
    return Path(os.environ.get("KG_INPUT_DIR", "/input"))


def default_work_dir() -> Path:
    return Path(os.environ.get("KG_WORK_DIR", "/app/work"))


def default_output_dir() -> Path:
    return Path(os.environ.get("KG_OUTPUT_DIR", "/app/output"))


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


def normalize_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    return re.sub(r"\s+", " ", str(v).strip().lower())


def canonical_term(v: Any) -> str:
    """Normalize surface forms, hyphenation, and linearized chemical subscript spaces (e.g. 'LiClO 4' -> 'liclo4', 'Si 3 N 4' -> 'si3n4')."""
    if v is None:
        return ""
    raw = str(v).strip()
    if not raw:
        return ""
    raw = raw.replace("–", "-").replace("—", "-").replace("−", "-")
    # Case-sensitive chemical formula spacing collapse BEFORE lowercasing:
    # e.g. "LiClO 4" -> "LiClO4", "Si 3 N 4" -> "Si3N4", "Li 2 CO 3" -> "Li2CO3", "Li 2 O" -> "Li2O"
    raw = re.sub(r"\b([A-Z][A-Za-z]{0,5})\s+(\d{1,2})\b", r"\1\2", raw)
    for _ in range(3):
        raw = re.sub(r"\b([A-Z][a-z]?\d{1,2})\s+([A-Z][A-Za-z]?\d{0,2})\b", r"\1\2", raw)
    s = normalize_str(raw)
    # Catch already-lowercased simple formula patterns like "liclo 4" -> "liclo4"
    s = re.sub(r"\b([a-z]{1,6})\s+(\d{1,2})\b", r"\1\2", s)
    # Normalize hyphen vs space for compound terms (solid-electrolyte == solid electrolyte)
    s = re.sub(r"[-/]+", " ", s)
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff.%+\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def emptyish(v: Any) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    return s == "" or normalize_str(s) in {"unreported", "none", "null", "n/a", "na"}


def is_probably_case(name: str) -> bool:
    n = name.lower()
    return (
        n == "case.json"
        or n.endswith("-case.json")
        or n.endswith("_case.json")
        or n.endswith("workorder.json")
        or n == "comparison-workorder.json"
    )


KNOWN_INPUT_NAMES = {
    "case.json": "case",
    "task.md": "task",
    "task.txt": "task",
    "corpus-manifest.json": "corpus_manifest",
    "material.json": "material_index",
    "primary-material.json": "primary_material",
    "secondary-material.json": "secondary_material",
    "secondary-publisher.xml": "secondary_publisher_xml",
}

CITATION_STANCES = {
    "own_primary_relation",
    "uses_as_baseline",
    "extends_core",
    "supports_or_replicates",
    "background_mention",
    "critiques_or_limits",
    "refutes_or_contradicts",
    "retracted_or_superseded",
}

NODE_PARADIGMS = {
    "empirical_entity",
    "theoretical_construct",
    "methodological_artifact",
    "interpretive_claim",
}

EVIDENCE_MODALITIES = {"text", "table", "figure_caption", "formula", "unreported"}
TRUST_TIERS = {"tier1_verified_direct", "tier2_scoped_or_inferred", "tier3_flagged_review"}
RETRACTION_STATUSES = {"active", "corrected", "expression_of_concern", "retracted"}


def load_list_any(path: Path, key: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Load items from a single JSON file OR a directory of sharded JSON files."""
    if not path.exists():
        return [], {}
    if path.is_dir():
        merged: List[Dict[str, Any]] = []
        wrapper: Dict[str, Any] = {}
        for f in sorted(p for p in path.glob("*.json") if p.is_file()):
            items, w = load_list_any(f, key)
            merged.extend(items)
            for k, v in w.items():
                if k != key and k not in wrapper:
                    wrapper[k] = v
        return merged, wrapper
    raw = read_json(path)
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)], {}
    if isinstance(raw, dict):
        for candidate in (key, key.rstrip("s"), "items", "records"):
            if isinstance(raw.get(candidate), list):
                return [x for x in raw[candidate] if isinstance(x, dict)], raw
        return [], raw
    return [], {}


def load_entity_types() -> Set[str]:
    path = skill_root() / "vocab" / "entity_types.yaml"
    ids: Set[str] = set()
    if not path.exists():
        return {"researcher", "material", "method", "task", "metric", "conclusion", "dataset_or_corpus", "concept_or_theory"}
    for line in read_text(path).splitlines():
        m = re.match(r"^\s+-\s+id:\s*(\S+)\s*$", line)
        if m:
            ids.add(m.group(1).strip().strip('"').strip("'"))
    return ids or {"researcher", "material", "method", "task", "metric", "conclusion", "dataset_or_corpus", "concept_or_theory"}


def load_relation_types() -> Set[str]:
    path = skill_root() / "vocab" / "relation_types.yaml"
    ids: Set[str] = set()
    if not path.exists():
        return set()
    for line in read_text(path).splitlines():
        m = re.match(r"^\s+-\s+id:\s*(\S+)\s*$", line)
        if m:
            ids.add(m.group(1).strip().strip('"').strip("'"))
    return ids


def load_relation_defaults_and_aliases() -> Tuple[Dict[str, str], Dict[str, str]]:
    path = skill_root() / "vocab" / "relation_types.yaml"
    defaults: Dict[str, str] = {}
    aliases: Dict[str, str] = {}
    if not path.exists():
        return defaults, aliases
    current_id: Optional[str] = None
    in_aliases = False
    for line in read_text(path).splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("open_to_core_aliases:"):
            in_aliases = True
            current_id = None
            continue
        if in_aliases:
            if not line.startswith((" ", "\t")):
                in_aliases = False
            else:
                m = re.match(r"^\s+([^:\s]+)\s*:\s*(\S+)\s*$", line)
                if m:
                    aliases[m.group(1).strip().lower()] = m.group(2).strip().strip('"').strip("'")
                continue
        m_id = re.match(r"^\s+-\s+id:\s*(\S+)\s*$", line)
        if m_id:
            current_id = m_id.group(1).strip().strip('"').strip("'")
            continue
        m_dir = re.match(r"^\s+direction_default:\s*(\S+)\s*$", line)
        if m_dir and current_id:
            defaults[current_id] = m_dir.group(1).strip().strip('"').strip("'")
    return defaults, aliases


def canonicalize_relation(raw_rel: Any) -> Tuple[str, Optional[str]]:
    """Map free-form OpenIE relation strings onto the controlled core spine while preserving raw wording."""
    raw = str(raw_rel or "").strip()
    if not raw:
        return "unknown", None
    core_ids = load_relation_types()
    norm = re.sub(r"[\s-]+", "_", raw.lower()).strip("_")
    if norm in core_ids:
        return norm, None
    _, aliases = load_relation_defaults_and_aliases()
    if norm in aliases and aliases[norm] in core_ids:
        return aliases[norm], raw
    # Token-boundary fuzzy fallback (never invert negated predicates or match substrings like "cites" in "excites")
    has_neg = bool(re.search(r"(?:^|_)(?:not|non|no|never|fail|fails|failed|cannot|cant|without)(?:_|$)", norm))
    if not has_neg:
        for alias, target in sorted(aliases.items(), key=lambda kv: -len(kv[0])):
            if target in core_ids and re.search(rf"(?:^|_){re.escape(alias)}(?:_|$)", norm):
                return target, raw
    return raw, None


def load_default_gates() -> List[str]:
    path = skill_root() / "rules" / "alignment_and_gates.yaml"
    defaults = [
        "task", "metric", "units", "material", "budget",
        "sample_population", "protocol", "dataset_version", "electrode", "electrolyte",
    ]
    if not path.exists():
        return defaults
    gates: List[str] = []
    in_list = False
    for line in read_text(path).splitlines():
        if line.strip().startswith("default_gate_dimensions:"):
            in_list = True
            continue
        if in_list:
            if line.startswith((" ", "\t")):
                item = line.strip()
                if item.startswith("- "):
                    gates.append(item[2:].strip().strip('"').strip("'"))
                elif item and not item.startswith("#"):
                    break
            else:
                if line.strip() == "" or line.strip().startswith("#"):
                    continue
                break
    return gates or defaults


def merge_gate_dimensions(case_obj: Optional[Dict[str, Any]]) -> List[str]:
    gates = load_default_gates()
    extras: List[str] = []
    if case_obj:
        for key in ("comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"):
            val = case_obj.get(key)
            if isinstance(val, list):
                extras.extend(str(x) for x in val)
    seen: Set[str] = set()
    out: List[str] = []
    for g in gates + extras:
        if g not in seen:
            seen.add(g)
            out.append(g)
    return out


_P_VALUE_RE = re.compile(r"\bp\s*(?P<op>[=<>≤≥]=?)\s*(?P<val>(?:0?\.\d+|\d+(?:\.\d+)?)(?:[eE][+-]?\d+)?)\b", re.I)
_SAMPLE_N_RE = re.compile(r"\bn\s*=\s*(\d+)\b", re.I)
_HEDGE_PATTERNS = [
    (re.compile(r"\b(?:may|might|could|possibly|potentially)\b", re.I), "modal_hedge"),
    (re.compile(r"\b(?:suggests?|indicates?|appears?\s+to|seems?\s+to)\b", re.I), "epistemic_hedge"),
    (re.compile(r"\b(?:preliminary|exploratory|pilot|tentative|provisional)\b", re.I), "preliminary_qualifier"),
    (re.compile(r"\b(?:did\s+not\s+survive\s+(?:fdr|bonferroni|correction)|uncorrected|marginal(?:ly)?|trend\s+toward)\b", re.I), "statistical_caution"),
    (re.compile(r"\b(?:depending\s+on|under\s+specific|limited\s+to|restricted\s+to|only\s+(?:in|under|at|for))\b", re.I), "scope_boundary"),
]
_NEG_MOD_RE = re.compile(
    r"\b(?:did\s+not|does\s+not|do\s+not|not\s+significant|non[- ]significant|no\s+significant|failed\s+to|no\s+evidence|absent)\b",
    re.I,
)
_FDR_RE = re.compile(r"\bdid\s+not\s+survive\s+(?:fdr|bonferroni|multiple[- ]testing|correction)\b", re.I)


def extract_epistemic_profile(claim_text: str, evidence_text: str = "") -> Dict[str, Any]:
    """Capture author modality strength, hedging qualifiers, and statistical anchors."""
    hedges: List[Dict[str, str]] = []
    seen = set()
    for rx, cat in _HEDGE_PATTERNS:
        for m in rx.finditer(claim_text or ""):
            ph = m.group(0).strip()
            if (cat, ph.lower()) not in seen:
                seen.add((cat, ph.lower()))
                hedges.append({"category": cat, "phrase": ph})

    cleaned = _FDR_RE.sub("", claim_text or "")
    if _NEG_MOD_RE.search(cleaned):
        modality = "negated"
    elif any(h["category"] in {"modal_hedge", "preliminary_qualifier", "statistical_caution"} for h in hedges):
        modality = "tentative"
    elif hedges:
        modality = "moderate"
    else:
        modality = "strong"

    blob = f"{claim_text or ''} {evidence_text or ''}"
    p_vals = list(dict.fromkeys(f"p {m.group('op')} {m.group('val')}" for m in _P_VALUE_RE.finditer(blob)))
    ns = sorted({int(m.group(1)) for m in _SAMPLE_N_RE.finditer(blob)})
    return {
        "modality_strength": modality,
        "hedges": [h["phrase"] for h in hedges],
        "stats": {"sample_sizes": ns, "p_values": p_vals},
    }


def infer_citation_stance(edge: Dict[str, Any], subj: Optional[Dict[str, Any]] = None, obj: Optional[Dict[str, Any]] = None) -> str:
    explicit = normalize_str(edge.get("citation_stance"))
    if explicit in CITATION_STANCES:
        return explicit
    rel = normalize_str(edge.get("relation_type"))
    if rel == "refutes":
        return "refutes_or_contradicts"
    if rel in {"contradicts", "true_contradiction"}:
        return "refutes_or_contradicts"
    if rel in {"critiques", "demonstrates_limitation_of", "citation_distortion"}:
        return "critiques_or_limits"
    if rel == "extends_method":
        return "extends_core"
    if rel == "background_cites":
        return "background_mention"
    if rel == "supersedes":
        return "retracted_or_superseded"
    if rel in {"restates_or_replicates", "supports"} and subj and obj and subj.get("source_id") != obj.get("source_id"):
        return "supports_or_replicates"
    if rel in {"compares", "outperforms"} and subj and obj and subj.get("source_id") != obj.get("source_id"):
        return "uses_as_baseline"
    if subj and normalize_str(subj.get("statement_type")) == "citation_of_others":
        return "background_mention"
    return "own_primary_relation"


def compute_content_hash(obj: Dict[str, Any], fields: List[str]) -> str:
    canonical = {k: normalize_str(obj.get(k)) for k in fields}
    payload = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return f"kg_sha256_{hashlib.sha256(payload).hexdigest()[:20]}"


def short_quote(text: str, limit: int = 220) -> str:
    t = " ".join(str(text).split())
    if len(t) <= limit:
        return t
    return t[: limit - 1] + "…"
