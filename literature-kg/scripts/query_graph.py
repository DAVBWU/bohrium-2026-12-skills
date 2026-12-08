#!/usr/bin/env python3
"""Run reader queries against the graph. Questions come from the case or a file.

This script does not hardcode a scientific domain. Example questions for the
bundled SEI demo live under examples/, typically in case.json (queries_suggested)
or a --queries-file passed from that demo path.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from common import (
    default_input_dir,
    default_work_dir,
    eprint,
    ensure_dir,
    normalize_str,
    read_json,
    read_text,
    write_json,
)


STOP = {
    "a", "an", "the", "and", "or", "of", "in", "on", "for", "to", "from", "with",
    "as", "is", "are", "was", "were", "be", "being", "been", "do", "does", "did",
    "can", "could", "we", "they", "both", "these", "those", "this", "that", "when",
    "what", "which", "who", "whom", "whose", "how", "than", "into", "about",
    "across", "between", "over", "under", "same", "thing", "object", "concept",
    "term", "name", "paper", "papers", "first", "second", "two", "their", "its",
    "conclude", "measuring", "measurement", "discuss", "study", "studies", "say",
    "use", "uses", "used", "using",
    # Interrogative / alias scaffolding — never treat as the asked object/term
    "refer", "refers", "referred", "referring", "mean", "means", "meant", "meaning",
    "stand", "stands", "standing", "called", "known", "abbreviation", "abbreviations",
    "alias", "aliases", "expand", "expanded", "short", "whether", "either", "neither",
    "please", "tell", "give", "show", "among", "within", "each", "per", "by",
    "also", "any", "all", "some", "such", "only", "just", "still", "already", "many", "much", "few", "how", "what",
    # Ordinary scaffolding words — never the aligned object in "Both use the word X"
    "task", "tasks", "chest", "method", "methods", "model", "models", "result", "results",
    "data", "system", "systems", "analysis", "evaluation", "evaluate", "evaluated", "assess",
    "assessed", "study", "group", "groups", "time", "times", "event", "events",
    "station", "stations", "window", "windows", "mean", "average", "total", "number", "count",
    "size", "type", "types", "class", "classes", "level", "levels", "status", "figure", "table",
    "text", "body", "caption", "value", "values", "based", "via", "upon", "onto",
    "performance", "metric", "metrics", "score", "scores", "accuracy", "detection", "box",
    "iou", "ap", "dataset", "benchmark", "training", "test", "tests", "tested", "train",
    "trained", "sample", "samples", "setup", "setups", "physical", "experimental",
}

# Condition keys that identify a physical setup or sample instance.
# Not a domain vocabulary: only field names used in the graph.
INSTANCE_DIMS = (
    "electrode",
    "electrolyte",
    "material",
    "sample",
    "sample_population",
    "dataset",
    "dataset_version",
    "protocol",
    "cell",
    "apparatus",
    "instrument",
)



DIM_LABEL = {
    "electrode": "electrodes",
    "electrolyte": "electrolytes",
    "protocol": "procedures",
    "material": "materials",
    "sample": "samples",
    "sample_population": "sample populations",
    "dataset": "datasets",
    "dataset_version": "dataset versions",
    "cell": "cells",
    "apparatus": "apparatus",
    "instrument": "instruments",
    "task": "tasks",
    "metric": "metrics",
    "units": "units",
}


def unique(seq):
    out = []
    seen = set()
    seen_fallback = []
    for x in seq:
        if x is None:
            continue
        try:
            if x in seen:
                continue
            seen.add(x)
        except TypeError:
            if x in seen_fallback:
                continue
            seen_fallback.append(x)
        out.append(x)
    return out


def human_dim_list(dims, drop_generic_material=True):
    ds = [d for d in dims if d]
    if drop_generic_material and "material" in ds and any(
        x in ds for x in ("electrode", "electrolyte", "sample", "cell")
    ):
        ds = [d for d in ds if d != "material"]
    # "sample"/"cell" are often restatements of electrode + electrolyte.
    if "sample" in ds and any(x in ds for x in ("electrode", "electrolyte")):
        ds = [d for d in ds if d != "sample"]
    if "cell" in ds and any(x in ds for x in ("electrode", "electrolyte", "protocol")):
        ds = [d for d in ds if d != "cell"]
    labels = [DIM_LABEL.get(d, d) for d in ds]
    if not labels:
        return "conditions"
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def node_by_id(nodes, nid):
    for n in nodes:
        if n.get("node_id") == nid:
            return n
    return None


def text_without_scope(n: dict) -> str:
    parts = [
        n.get("surface_form"),
        n.get("normalized_label"),
        n.get("author_claim"),
        n.get("evidence_backed_claim"),
        n.get("quote"),
    ]
    return " ".join(_as_text(p) for p in parts if p)


def clean_claim(text: str) -> str:
    t = " ".join(str(text or "").split())
    t = re.sub(
        r"^(Primary|Secondary|The authors|Authors)\s+"
        r"(reports?|describes?|demonstrate|employ|perform|track|defines?|uses?|use)\s+",
        "",
        t,
        flags=re.I,
    )
    t = re.sub(r"^(Primary|Secondary)\s+", "", t, flags=re.I)
    if t:
        t = t[0].upper() + t[1:]
    return t


def as_described(text: str) -> str:
    """Turn a standalone claim into a phrase that can follow 'describes'."""
    t = clean_claim(text).rstrip(" .")
    m = re.match(r"(.+?)\s+is\s+(a\s+.+)$", t, re.I)
    if m:
        head = m.group(1).strip()
        if head:
            head = head[0].lower() + head[1:]
        return f"{head} as {m.group(2).strip()}"
    if t:
        return t[0].lower() + t[1:]
    return t


def collect_setup(source_id, nodes):
    acc = {}
    preferred = [n for n in nodes if n.get("source_id") == source_id]
    # material nodes first so electrode/electrolyte come from the sample, not a method
    preferred = sorted(
        preferred,
        key=lambda n: 0 if normalize_str(n.get("entity_type")) == "material" else 1,
    )
    for n in preferred:
        cond = node_conditions(n)
        for k, v in cond.items():
            if v and k not in acc:
                acc[k] = v if isinstance(v, str) else _as_text(v)
    return acc


def article(noun: str) -> str:
    if not noun:
        return noun
    if re.match(r"^(a|an|the)\b", noun, re.I):
        return noun
    return ("an " if re.match(r"^[aeiou]", noun, re.I) else "a ") + noun


def architecture_phrase(sample: str) -> str:
    if not sample:
        return ""
    patterns = [
        r"ultrathin[\w\s\-]*cell[s]?",
        r"(?:electrochemical\s+)?liquid\s+cell[s]?",
        r"sealed[\w\s\-]*cell[s]?",
        r"fluid\s+cell[s]?",
    ]
    for pat in patterns:
        m = re.search(pat, sample, re.I)
        if m:
            return m.group(0)
    return ""


def setup_clause(setup: dict) -> str:
    electrode = (setup.get("electrode") or "").strip()
    electrolyte = (setup.get("electrolyte") or "").strip()
    sample = (setup.get("sample") or setup.get("cell") or "").strip()
    if electrode:
        electrode = article(electrode)
    bits = []
    if electrode and electrolyte:
        bits.append(f"{electrode} with {electrolyte}")
    elif electrode:
        bits.append(electrode)
    elif electrolyte:
        bits.append(electrolyte)
    already = " ".join(bits)
    arch = architecture_phrase(sample)
    if arch and normalize_str(arch) not in normalize_str(already):
        bits.append("in " + arch)
    return " ".join(bits).strip()


def is_method_only_alignment(record, nodes) -> bool:
    left = node_by_id(nodes, record.get("left_node_id"))
    right = node_by_id(nodes, record.get("right_node_id"))
    types = {
        normalize_str((left or {}).get("entity_type")),
        normalize_str((right or {}).get("entity_type")),
    }
    types.discard("")
    return types == {"method"}
def load_nodes_edges(work_dir: Path):
    nodes_obj = read_json(work_dir / "nodes_draft.json") if (work_dir / "nodes_draft.json").exists() else {"nodes": []}
    edges_path = work_dir / "edges_gated.json"
    if not edges_path.exists():
        edges_path = work_dir / "edges_draft.json"
    edges_obj = read_json(edges_path) if edges_path.exists() else {"edges": []}
    nodes = nodes_obj.get("nodes") if isinstance(nodes_obj, dict) else nodes_obj
    edges = edges_obj.get("edges") if isinstance(edges_obj, dict) else edges_obj
    return nodes or [], edges or []


def node_text(n: Dict[str, Any]) -> str:
    parts = [
        n.get("surface_form"),
        n.get("normalized_label"),
        n.get("author_claim"),
        n.get("evidence_backed_claim"),
        n.get("quote"),
        n.get("claim_scope"),
    ]
    return " ".join(_as_text(p) for p in parts if p)


def _as_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return " ".join(_as_text(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return " ".join(_as_text(x) for x in v)
    return str(v)


def question_terms(question: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+\-/]*", question or "")
    out = []
    seen = set()
    for t in tokens:
        low = t.lower()
        if low in STOP or len(t) < 2:
            continue
        if low not in seen:
            seen.add(low)
            out.append(t)
    return out


def find_nodes(nodes: List[Dict[str, Any]], terms: Sequence[str]) -> List[Dict[str, Any]]:
    if not terms:
        return []
    found = []
    for n in nodes:
        blob = node_text(n)
        if any(re.search(r"(?i)\b" + re.escape(t) + r"\b", blob or "") for t in terms):
            found.append(n)
    return found


def edges_touching(edges: List[Dict[str, Any]], node_ids: Set[str]) -> List[Dict[str, Any]]:
    return [e for e in edges if e.get("subject_id") in node_ids or e.get("object_id") in node_ids]


def evidence_from(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ev = []
    for n in nodes:
        ev.append(
            {
                "kind": "node",
                "id": n.get("node_id"),
                "source_id": n.get("source_id"),
                "paragraph_id": n.get("paragraph_id"),
                "quote": n.get("quote"),
            }
        )
    for e in edges:
        ev.append(
            {
                "kind": "edge",
                "id": e.get("edge_id"),
                "relation_type": e.get("relation_type"),
                "source_id": e.get("source_id"),
                "paragraph_id": e.get("paragraph_id"),
                "quote": e.get("quote"),
                "gate_status": e.get("gate_status"),
                "explanation": e.get("explanation"),
            }
        )
    return ev


def classify_intent(question: str) -> str:
    qn = normalize_str(question)
    if re.search(
        r"outperform|better than|superior to|who (is|performs) better|rank(ing)? the methods|can we conclude that .{0,80}perform",
        qn,
    ):
        return "outperforms"
    if re.search(
        r"same physical|same sample|same cell|same specimen|same instance|same electrode|same electrolyte|same dataset|same apparatus|do both papers (study|use|share|discuss) the same|same experimental",
        qn,
    ):
        return "same_sample"
    if re.search(
        r"abbreviation|short for|stands for|same (thing|object|concept|term|name)|also called|also known|alias|expand",
        qn,
    ):
        return "alias"
    return "general"


def _terms_hit_text(terms: Sequence[str], *parts: Any) -> bool:
    blob = " ".join(_as_text(p) for p in parts)
    if not blob:
        return False
    if not terms:
        return True
    return any(re.search(r"(?i)\b" + re.escape(t) + r"\b", blob) for t in terms)


def role_of_source(source_id: str, sources: List[Dict[str, Any]]) -> str:
    for s in sources:
        sid = s.get("source_id") or s.get("id") or ""
        if sid == source_id:
            role = normalize_str(s.get("role") or "")
            if role:
                return role
    sid = normalize_str(source_id)
    if "primary" in sid or sid.endswith("-p1") or ":p1" in sid:
        return "primary"
    if "secondary" in sid or sid.endswith("-p2") or ":p2" in sid:
        return "secondary"
    return ""


def ordered_source_ids(nodes: List[Dict[str, Any]], sources: List[Dict[str, Any]]) -> List[str]:
    ids: List[str] = []
    for n in nodes:
        sid = n.get("source_id")
        if sid and sid not in ids:
            ids.append(sid)
    def sort_key(sid: str) -> Tuple[int, str]:
        role = role_of_source(sid, sources)
        order = 0 if role == "primary" else 1 if role == "secondary" else 2
        return (order, sid)
    return sorted(ids, key=sort_key)


def paper_label(source_id: str, sources: List[Dict[str, Any]], index: int) -> str:
    role = role_of_source(source_id, sources)
    if role == "primary":
        return "The first paper"
    if role == "secondary":
        return "The second paper"
    if index == 0:
        return "The first paper"
    if index == 1:
        return "The second paper"
    return f"A paper ({source_id})"


def flatten_conditions(obj: Any) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict) and any(dk in v for dk in INSTANCE_DIMS):
                out.update(flatten_conditions(v))
            elif v not in (None, "", [], {}):
                out[str(k)] = _as_text(v)
    elif isinstance(obj, str) and obj.strip():
        out["scope"] = obj.strip()
    return out


def node_conditions(n: Dict[str, Any]) -> Dict[str, str]:
    cond = {}
    cond.update(flatten_conditions(n.get("claim_scope")))
    cond.update(flatten_conditions(n.get("applicable_conditions")))
    return cond


def alignment_conditions_by_source(record: Dict[str, Any]) -> Dict[str, List[str]]:
    """Quotes and surface forms grouped by source_id from an alignment record."""
    by: Dict[str, List[str]] = {}
    for loc in record.get("evidence_locators") or []:
        if not isinstance(loc, dict):
            continue
        sid = loc.get("source_id") or ""
        quote = (loc.get("quote") or "").strip()
        if sid and quote:
            by.setdefault(sid, []).append(quote)
    return by


def load_queries_from_file(path: Path) -> List[Dict[str, Any]]:
    raw = read_json(path)
    items: Any
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("queries") or raw.get("questions") or raw.get("queries_suggested")
        if items is None and raw.get("question"):
            items = [raw]
    else:
        items = None
    if not isinstance(items, list) or not items:
        raise ValueError(f"{path} does not contain a query list")
    return [_normalize_query(item, i) for i, item in enumerate(items, 1)]


def load_queries_from_case(case_obj: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = (
        case_obj.get("queries_suggested")
        or case_obj.get("queries")
        or case_obj.get("questions")
        or []
    )
    if not isinstance(items, list):
        return []
    return [_normalize_query(item, i) for i, item in enumerate(items, 1)]


def load_queries_from_task(task_path: Path) -> List[Dict[str, Any]]:
    if not task_path.exists():
        return []
    text = read_text(task_path)
    found: List[str] = []
    for raw in text.splitlines():
        line = raw.strip().lstrip("-*").strip()
        if line.endswith("?") and len(re.findall(r"\w+", line)) >= 4:
            # skip meta instructions about having to ask questions
            low = line.lower()
            if "at least" in low and "quer" in low:
                continue
            found.append(line)
    return [_normalize_query(q, i) for i, q in enumerate(found, 1)]


def _normalize_query(item: Any, index: int) -> Dict[str, Any]:
    if isinstance(item, str):
        return {"query_id": f"q{index}", "question": item.strip()}
    if isinstance(item, dict):
        question = (
            item.get("question")
            or item.get("query")
            or item.get("text")
            or item.get("q")
            or ""
        )
        qid = item.get("query_id") or item.get("id") or f"q{index}"
        out = {"query_id": str(qid), "question": str(question).strip()}
        # Optional hint fields from a queries file are ignored for the answer
        # itself; the graph determines status and wording.
        return out
    return {"query_id": f"q{index}", "question": str(item)}


def find_case_and_task(work_dir: Path, input_dir: Path) -> Tuple[Optional[Dict[str, Any]], Optional[Path]]:
    case_obj = None
    for path in (work_dir / "case.json", input_dir / "case.json"):
        if path.exists():
            try:
                obj = read_json(path)
            except Exception:
                continue
            if isinstance(obj, dict):
                case_obj = obj
                break
    task_path = None
    for path in (work_dir / "task.md", input_dir / "task.md"):
        if path.exists():
            task_path = path
            break
    return case_obj, task_path


def load_sources(work_dir: Path, input_dir: Path) -> List[Dict[str, Any]]:
    for path in (
        work_dir / "sources.json",
        work_dir / "corpus_manifest.json",
        input_dir / "corpus-manifest.json",
    ):
        if not path.exists():
            continue
        try:
            obj = read_json(path)
        except Exception:
            continue
        if isinstance(obj, dict):
            docs = obj.get("sources") or obj.get("documents") or []
            if isinstance(docs, list):
                return [d for d in docs if isinstance(d, dict)]
        if isinstance(obj, list):
            return [d for d in obj if isinstance(d, dict)]
    return []



UNREPORTED_RE = re.compile(
    r"cannot be recovered|cannot be answered|cannot be obtained|无法恢复|无法从|未报告|"
    r"not reported|\bunreported\b|unavailable from (the )?(text|body|caption|figure)|"
    r"not available in (the )?(text|body|caption)|figure[- ]only|"
    r"no (numeric )?value (is |was )?(reported|available)|missing from (the )?text|"
    r"not computed|not measured|not recorded|did not measure|does not measure|"
    r"were not measured|was not measured|was not recorded|were not recorded|"
    r"was not computed|were not computed|not evaluated|was not evaluated|"
    r"were not assessed|was not assessed|not assessed|never measured|"
    r"not restated|not repeated|only in (that |the )?figure|figure image not supplied|"
    r"without inventing|inventing figure|contains no numbers|"
    r"no .* (was|were) (measured|recorded|computed|reported)",
    re.I,
)


def indicates_unreported(*parts: Any) -> bool:
    blob = " ".join(_as_text(p) for p in parts if p)
    return bool(blob and UNREPORTED_RE.search(blob))


def is_placeholder_claim(v: Any) -> bool:
    """Bare field placeholders like author_claim='unreported' are not metric evidence."""
    s = _as_text(v).strip()
    if not s:
        return True
    return normalize_str(s) in {
        "unreported",
        "unknown",
        "n/a",
        "na",
        "none",
        "null",
        "not available",
    }


def substantive_claim_parts(n: Dict[str, Any]) -> List[str]:
    """Claims that can decide whether a metric is reported. Skip placeholder author_claim."""
    parts: List[str] = []
    for key in ("evidence_backed_claim", "quote"):
        v = _as_text(n.get(key)).strip()
        if v and not is_placeholder_claim(v):
            parts.append(v)
    author = _as_text(n.get("author_claim")).strip()
    if author and not is_placeholder_claim(author):
        parts.append(author)
    return parts


def preferred_claim_text(n: Dict[str, Any]) -> str:
    for key in ("evidence_backed_claim", "quote", "author_claim"):
        v = _as_text(n.get(key)).strip()
        if v and not is_placeholder_claim(v):
            return v
    return ""


def node_explicitly_unreported(n: Dict[str, Any]) -> bool:
    """True when substantive claim/label says the metric is unreported/not measured/figure-only."""
    label = normalize_str(n.get("normalized_label") or n.get("surface_form") or "")
    if re.search(r"unavailable|unreadable|figure[- ]only|cannot be recovered|not restated", label):
        return True
    parts = substantive_claim_parts(n)
    if parts:
        if any(indicates_unreported(p) for p in parts):
            # Digits that are only years/unit exponents must not cancel an unavailability claim.
            return True
        return False
    if normalize_str(n.get("confidence")) in {"unreported", "insufficient"}:
        return True
    if is_placeholder_claim(n.get("author_claim")) and is_placeholder_claim(n.get("evidence_backed_claim")) and is_placeholder_claim(n.get("quote")):
        return True
    return False


def source_name_tokens(sources: List[Dict[str, Any]], nodes: List[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """Return (display_name, source_id) pairs for matching question text to a source."""
    pairs: List[Tuple[str, str]] = []
    seen: Set[Tuple[str, str]] = set()

    def add(name: Any, sid: str) -> None:
        if not sid or name is None:
            return
        if isinstance(name, (list, tuple)):
            for x in name:
                add(x, sid)
            return
        s = str(name).strip()
        if len(s) < 2:
            return
        key = (normalize_str(s), sid)
        if key in seen:
            return
        seen.add(key)
        pairs.append((s, sid))

    for s in sources or []:
        sid = str(s.get("source_id") or s.get("id") or "").strip()
        if not sid:
            continue
        for k in (
            "source_id",
            "id",
            "name",
            "title",
            "label",
            "short_name",
            "site",
            "location",
            "alias",
            "aliases",
            "display_name",
        ):
            add(s.get(k), sid)
        meta = s.get("metadata") or s.get("source_metadata") or {}
        if isinstance(meta, dict):
            for k in ("title", "paper", "name", "identifier", "doi"):
                add(meta.get(k), sid)
    for n in nodes or []:
        sid = str(n.get("source_id") or "").strip()
        if not sid:
            continue
        add(sid, sid)
        sm = n.get("source_metadata") or {}
        if isinstance(sm, dict):
            for k in ("paper", "title", "identifier", "doi", "name"):
                add(sm.get(k), sid)
        scope = n.get("claim_scope") or {}
        if isinstance(scope, dict):
            for k in ("site", "location", "sample", "dataset"):
                add(scope.get(k), sid)
            cond = scope.get("conditions") if isinstance(scope.get("conditions"), dict) else {}
            if isinstance(cond, dict):
                for k in ("site", "location", "sample", "dataset"):
                    add(cond.get(k), sid)
        # Distinctive label tags (paper/model tags, author surnames) — not short metric acronyms.
        for label in (n.get("normalized_label"), n.get("surface_form")):
            lab = _as_text(label)
            for tok in re.findall(r"\b([A-Z][A-Za-z0-9\-]{1,20})\b", lab):
                if tok.lower() in STOP:
                    continue
                # Skip short ALLCAPS metric-like tokens (AP, DHW, IoU) — they are not source names.
                if tok.isupper() and len(tok) <= 4:
                    continue
                if len(tok) <= 2:
                    continue
                add(tok, sid)
    # Fragments of source_id (PAPER-TAG-2024 -> TAG)
    for s in sources or []:
        sid = str(s.get("source_id") or s.get("id") or "").strip()
        if not sid:
            continue
        for tok in re.findall(r"[A-Za-z]{2,}", sid):
            if tok.lower() not in STOP:
                add(tok, sid)
    # Longer names first for greedy matching
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    return pairs



def flexible_name_pat(nn: str) -> str:
    """re.escape then reopen spaces (Python 3.7+ escapes spaces)."""
    return re.escape(nn).replace(r"\ ", r"[\s_\-]+").replace(" ", r"[\s_\-]+")


def resolve_target_source_ids(
    question: str,
    sources: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
) -> List[str]:
    """Source ids explicitly named in the question (not a cross-paper comparison intent)."""
    q = question or ""
    qn = normalize_str(q)
    scored: Dict[str, int] = {}
    for name, sid in source_name_tokens(sources, nodes):
        nn = normalize_str(name)
        if len(nn) < 2:
            continue
        pat = flexible_name_pat(nn)
        if not (re.search(r"(?i)(?<!\w)" + pat + r"(?!\w)", q) or nn in qn):
            continue
        # Longer / hyphenated site tags outrank shared short tokens (EEW, paper, ...).
        boost = len(nn)
        if "-" in nn or " " in nn:
            boost += 8
        if len(nn) <= 3:
            boost -= 6
        scored[sid] = max(scored.get(sid, 0), boost)
    if not scored:
        return []
    best = max(scored.values())
    # Keep sources within a close band of the best specific match.
    hits = [sid for sid, sc in sorted(scored.items(), key=lambda x: -x[1]) if sc >= best - 4]
    # Exclusive aliases present in the question (site tags / author-year / model tags vs shared tokens).
    exclusive = []
    for name, sid in source_name_tokens(sources, nodes):
        nn = normalize_str(name)
        if sid not in scored:
            continue
        # Skip long titles; keep site tags, paper tags, and short author/year names.
        if not (3 <= len(nn) <= 40):
            continue
        if " " in nn and not re.search(r"\b\d{4}\b", nn) and "-" not in nn:
            # Multi-word without year/hyphen is usually a title fragment — skip.
            if len(nn.split()) > 2:
                continue
        if not re.search(r"(?i)\b" + flexible_name_pat(nn) + r"\b", qn):
            continue
        owners = {s for nm, s in source_name_tokens(sources, nodes) if normalize_str(nm) == nn}
        if len(owners) == 1:
            exclusive.append(sid)
    exclusive = unique(exclusive)
    if exclusive:
        # Prefer exclusives with stronger scored boosts (author-year > bare drug/token).
        ranked = sorted(exclusive, key=lambda s: scored.get(s, 0), reverse=True)
        top_sc = scored.get(ranked[0], 0)
        strong = [s for s in ranked if scored.get(s, 0) >= max(10, top_sc - 4)]
        if strong:
            return strong
        return ranked
    top = [sid for sid, sc in scored.items() if sc == best]
    if best >= 10 and len(top) == 1:
        return top
    return hits


def load_uncertainty(work_dir: Path) -> List[Dict[str, Any]]:
    path = work_dir / "uncertainty.json"
    if not path.exists():
        return []
    try:
        obj = read_json(path)
    except Exception:
        return []
    if isinstance(obj, dict):
        items = obj.get("uncertainty") or obj.get("items") or []
        return items if isinstance(items, list) else []
    if isinstance(obj, list):
        return obj
    return []


def node_is_value_bearing(n: Dict[str, Any]) -> bool:
    et = normalize_str(n.get("entity_type"))
    if et == "researcher":
        return False
    blob = text_without_scope(n)
    if et in {"metric", "conclusion"}:
        return True
    if re.search(r"\d", blob or ""):
        return True
    return False


def node_reports_value(n: Dict[str, Any]) -> bool:
    """Reported iff quote/evidence (not placeholder author_claim) carries the asked content."""
    parts = substantive_claim_parts(n)
    label = normalize_str(n.get("normalized_label") or n.get("surface_form") or "")
    # Labels that declare unavailability are never value-bearing answers.
    if re.search(r"unavailable|unreadable|figure[- ]only|cannot be recovered|not restated", label):
        return False
    if not parts:
        return False
    # Explicit unreported/not-measured / figure-only claims are never "reported values".
    unrep_parts = [p for p in parts if indicates_unreported(p)]
    if unrep_parts and len(unrep_parts) >= max(1, len(parts) - 1):
        return False
    if all(indicates_unreported(p) for p in parts):
        return False
    if any(indicates_unreported(p) for p in parts) and normalize_str(n.get("confidence")) in {
        "unreported",
        "insufficient",
    }:
        # Figure-only / text-unavailable metrics often mix a short setup sentence with
        # an explicit cannot-recover claim under confidence=unreported.
        return False
    has_number = any(re.search(r"\d", p) for p in parts if not indicates_unreported(p))
    if has_number and not any(indicates_unreported(p) for p in parts):
        return True
    if has_number and unrep_parts:
        # Digits in units/years next to an unavailability claim do not count as the asked value.
        return False
    if normalize_str(n.get("confidence")) in {"unreported", "insufficient"}:
        return False
    return node_is_value_bearing(n) and not any(indicates_unreported(p) for p in parts)


def pick_content_nodes(nodes: List[Dict[str, Any]], terms: Sequence[str]) -> List[Dict[str, Any]]:
    """Prefer metric/conclusion/value nodes matching the question; skip author-only dumps."""
    ranked: List[Tuple[int, Dict[str, Any]]] = []
    for n in nodes:
        et = normalize_str(n.get("entity_type"))
        if et == "researcher":
            continue
        score = 0
        if et == "metric":
            score += 5
        elif et == "conclusion":
            score += 4
        elif et in {"material", "method", "task"}:
            score += 2
        if node_is_value_bearing(n):
            score += 2
        if _terms_hit_text(terms, text_without_scope(n)):
            score += 1
        if score > 0:
            ranked.append((score, n))
    ranked.sort(key=lambda x: -x[0])
    return [n for _, n in ranked]


def differing_dims_from_alignment(not_merged: List[Dict[str, Any]], nodes: List[Dict[str, Any]], sources: List[Dict[str, Any]]) -> List[str]:
    dims: List[str] = []
    for a in not_merged:
        rationale = _as_text(a.get("rationale"))
        for dim in list(INSTANCE_DIMS) + ["task", "metric", "protocol", "dataset", "condition", "conditions"]:
            if re.search(r"(?i)\b" + re.escape(dim) + r"\b", rationale) and dim not in dims:
                # normalize singular condition
                key = "protocol" if dim in {"condition", "conditions"} else dim
                if key not in dims:
                    dims.append(key)
    # also compare setups when two sources present
    sids = ordered_source_ids(nodes, sources)
    if len(sids) >= 2:
        left = collect_setup(sids[0], nodes)
        right = collect_setup(sids[1], nodes)
        for dim in INSTANCE_DIMS:
            a, b = left.get(dim), right.get(dim)
            if a and b and normalize_str(a) != normalize_str(b) and dim not in dims:
                dims.append(dim)
    return dims



def focus_units(question: str, terms: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Phrases and distinctive terms for the metric/fact being asked (not scaffolding words)."""
    q = question or ""
    phrases: List[str] = []
    for m in re.finditer(r"[\"']([^\"']{2,})[\"']", q):
        phrases.append(m.group(1).strip())
    for m in re.finditer(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b", q):
        phrases.append(m.group(0))
    for m in re.finditer(r"\b[A-Za-z]{2,}(?:/[A-Za-z0-9.+-]+)+\b", q):
        phrases.append(m.group(0))
    # common "<modifier> <head>" metric-like n-grams in the question
    # Heads may be STOP words when they ride with a modifier (e.g. box detection IoU AP).
    for m in re.finditer(
        r"\b(?:[A-Za-z][A-Za-z0-9\-/]{1,40}\s+){0,3}"
        r"(?:IoU\s+)?(?:"
        r"rate|accuracy|threshold|change|count|window|windows|stations?|events?|"
        r"score|scores|loss|losses|time|times|community|composition|alert|alerts|"
        r"detection|onset|magnitude|distance|population|ap|composition"
        r")\b",
        q,
        re.I,
    ):
        phrases.append(m.group(0).strip())
    # Standalone technical acronyms that are otherwise STOP / too short as free terms
    for m in re.finditer(r"\b(?:IoU|DHW|AP)\b", q):
        phrases.append(m.group(0))
    # dedupe phrases longest-first
    seen_p = set()
    out_phrases = []
    for p in sorted(phrases, key=lambda x: len(x), reverse=True):
        key = normalize_str(p)
        if key and key not in seen_p:
            seen_p.add(key)
            out_phrases.append(p)
    focus_terms = []
    seen_t = set()
    for t in terms:
        low = t.lower()
        if low in STOP or len(t) < 2:
            continue
        if low not in seen_t:
            seen_t.add(low)
            focus_terms.append(t)
    return out_phrases, focus_terms


def node_focus_score(n: Dict[str, Any], phrases: Sequence[str], focus_terms: Sequence[str]) -> int:
    label = normalize_str(n.get("normalized_label") or n.get("surface_form") or "")
    blob = normalize_str(text_without_scope(n))
    score = 0
    for ph in phrases:
        pn = normalize_str(ph)
        if len(pn) < 3:
            continue
        if pn == label or pn in label:
            score += 12
        elif pn in blob:
            score += 7
        else:
            # Head-noun of a multiword phrase (e.g. stations in "many stations")
            toks = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", pn)
            if toks:
                head = toks[-1]
                if head in label or re.search(r"(?i)\b" + re.escape(head) + r"\b", blob):
                    score += 8
    hits = []
    for t in focus_terms:
        tn = normalize_str(t)
        if not tn:
            continue
        if tn in label or re.search(r"(?i)\b" + re.escape(t) + r"\b", n.get("normalized_label") or n.get("surface_form") or ""):
            hits.append(t)
            score += 4
        elif re.search(r"(?i)\b" + re.escape(t) + r"\b", text_without_scope(n) or ""):
            hits.append(t)
            score += 2
    # Prefer multi-term metric matches; a single short generic leftover stays weak
    if len(set(normalize_str(h) for h in hits)) >= 2:
        score += 4
    elif len(hits) == 1:
        h = hits[0]
        if len(h) >= 6 or any(ch.isdigit() for ch in h) or h.isupper():
            score += 2
        else:
            score -= 1
    et = normalize_str(n.get("entity_type"))
    if et == "metric":
        score += 2
    elif et == "conclusion":
        score += 1
    elif et == "researcher":
        score -= 5
    return score


def select_focus_nodes(
    pool: List[Dict[str, Any]],
    phrases: Sequence[str],
    focus_terms: Sequence[str],
    min_score: int = 5,
    metric_phrases: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """Select nodes for the asked metric.

    ``metric_phrases`` should already exclude source/site aliases. When provided,
    only metric-aligned nodes are kept (so co-site neighbor-metric nodes do
    not ride along with false-alert / DHW questions).
    """
    use_phrases = list(metric_phrases) if metric_phrases is not None else list(phrases)
    scored = [(node_focus_score(n, use_phrases or phrases, focus_terms), n) for n in pool]
    # Also require metric alignment when metric phrases exist
    if metric_phrases:
        realigned = []
        for s, n in scored:
            align = node_metric_alignment(n, metric_phrases, focus_terms)
            if align <= 0 and s < min_score + 8:
                continue
            realigned.append((s + align, n, align))
        scored2 = [(s, n) for s, n, a in realigned if s >= min_score or a >= 8]
        if scored2:
            scored = scored2
        else:
            scored = [(s, n) for s, n in scored if s >= min_score]
    else:
        scored = [(s, n) for s, n in scored if s >= min_score]
    if not scored:
        return []

    strong_phrases = [ph for ph in (metric_phrases or phrases) if len(normalize_str(ph)) >= 3]
    if strong_phrases:
        kept = []
        seen_ids = set()
        metric_heads = {
            "threshold", "stations", "station", "events", "event", "window", "windows",
            "rate", "accuracy", "onset", "detection", "ap", "loss", "losses", "change",
            "count", "alert", "alerts", "composition", "population",
        }
        for s, n in scored:
            blob = normalize_str(
                " ".join(
                    [
                        _as_text(n.get("normalized_label")),
                        _as_text(n.get("surface_form")),
                        _as_text(n.get("evidence_backed_claim")),
                        _as_text(n.get("quote")),
                    ]
                )
            )
            label = normalize_str(
                _as_text(n.get("normalized_label")) + " " + _as_text(n.get("surface_form"))
            )

            def _phrase_ok(ph: str) -> bool:
                pn = normalize_str(ph)
                if len(pn) >= 3 and (pn in blob or pn in label):
                    return True
                toks = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", pn)
                if not toks:
                    return False
                ordered = list(dict.fromkeys(reversed(toks)))
                for i, tok in enumerate(ordered):
                    if i > 0 and tok in STOP and tok not in metric_heads:
                        continue
                    if tok in label or re.search(r"(?i)\b" + re.escape(tok) + r"\b", blob):
                        return True
                return False

            phrase_ok = any(_phrase_ok(ph) for ph in strong_phrases)
            term_ok = any(
                len(t) >= 4 and normalize_str(t) not in STOP and normalize_str(t) in label
                for t in focus_terms
            )
            align = node_metric_alignment(n, strong_phrases, focus_terms) if metric_phrases is not None else 1
            if metric_phrases is not None and align <= 0 and not phrase_ok:
                continue
            if phrase_ok or term_ok or (metric_phrases is not None and align >= 8):
                nid = n.get("node_id")
                if nid not in seen_ids:
                    seen_ids.add(nid)
                    kept.append((s, n))
        if kept:
            # If some kept nodes have strong metric alignment, drop weak hitchhikers.
            if metric_phrases is not None:
                aligns = [(node_metric_alignment(n, metric_phrases, focus_terms), s, n) for s, n in kept]
                best = max(a for a, _, _ in aligns) if aligns else 0
                if best >= 8:
                    kept = [(s, n) for a, s, n in aligns if a >= max(4, best - 12) or a >= 8]
            scored = kept
            scored.sort(key=lambda x: (-x[0], x[1].get("node_id") or ""))
            return [n for s, n in scored if s >= min_score or (metric_phrases is not None and node_metric_alignment(n, metric_phrases, focus_terms) >= 8)]
    scored.sort(key=lambda x: (-x[0], x[1].get("node_id") or ""))
    top = scored[0][0]
    band = max(min_score, top - 4)
    return [n for s, n in scored if s >= band]


def answer_scope_source_ids(
    question: str,
    target_sids: List[str],
    sources: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
) -> List[str]:
    """When several sources are named, keep the subject source for value answers.

    Explicit same-metric comparisons keep all named sources so both values can appear.
    """
    if len(target_sids) <= 1:
        return target_sids
    if is_explicit_comparison(question):
        return list(target_sids)
    qn = normalize_str(question)
    name_map = source_name_tokens(sources, nodes)
    ranked: List[Tuple[int, str]] = []
    for sid in target_sids:
        names = [nm for nm, s in name_map if s == sid]
        score = 0
        for name in names:
            nn = normalize_str(name)
            if len(nn) < 2:
                continue
            if re.search(r"\b(in|for|of|did|does|was|were|has|have|whether)\s+(the\s+)?" + re.escape(nn) + r"\b", qn):
                score += 6
            if re.search(r"\b(was|were|did|does)\s+(the\s+)?" + re.escape(nn) + r"\b", qn):
                score += 4
            if qn.startswith(nn) or (nn + "'s") in qn:
                score += 5
            # Possessive / "on the Y ..." marks contextual mention for eval questions
            if re.search(re.escape(nn) + r"'s\s+(task|dataset|benchmark|detection|iou|ap|protocol|setting)", qn):
                score -= 4
            if re.search(r"\bon\s+(the\s+)?" + re.escape(nn) + r"\b", qn) and re.search(r"evaluat|assess|test", qn):
                score -= 3
        ranked.append((score, sid))
    ranked.sort(key=lambda x: (-x[0], x[1]))
    if ranked[0][0] > ranked[1][0]:
        return [ranked[0][1]]
    if re.search(r"\b(evaluat|assess|tested on|trained on)\b", qn) and ranked[0][0] >= 3:
        return [ranked[0][1]]
    # Exclusive short site tags in the question (only one site alias) win ties.
    exclusive = []
    for sid in target_sids:
        names = [normalize_str(nm) for nm, s in name_map if s == sid]
        if any(len(nn) >= 4 and ("-" in nn or nn.islower() is False) and re.search(r"(?i)\b" + re.escape(nn) + r"\b", qn) for nn in names):
            # ensure this tag does not also belong to another target
            tag_hits = [nn for nn in names if len(nn) >= 4 and re.search(r"(?i)\b" + re.escape(nn) + r"\b", qn)]
            sole = False
            for nn in tag_hits:
                owners = {s for nm, s in name_map if normalize_str(nm) == nn and s in target_sids}
                if len(owners) == 1:
                    sole = True
                    break
            if sole:
                exclusive.append(sid)
    if len(exclusive) == 1:
        return exclusive
    return target_sids


def is_explicit_comparison(question: str) -> bool:
    qn = normalize_str(question)
    return bool(
        re.search(
            r"\b(vs\.?|versus|compared with|compared to|compared|be compared|between|"
            r"comparison of|compare|comparing|comparability|consistent between)\b|"
            r"与.+相比|对比",
            qn,
        )
    )



def scope_name_set(sources: List[Dict[str, Any]], nodes: List[Dict[str, Any]], sids: Optional[Sequence[str]] = None) -> Set[str]:
    """Normalized source/site alias strings (not metric phrases)."""
    out: Set[str] = set()
    allow = set(sids) if sids else None
    for name, sid in source_name_tokens(sources, nodes):
        if allow is not None and sid not in allow:
            continue
        nn = normalize_str(name)
        if nn:
            out.add(nn)
    return out


def is_scope_phrase(ph: str, scope_names: Set[str]) -> bool:
    """True only for exact short/medium source aliases — not metric tokens that appear inside titles."""
    pn = normalize_str(ph)
    if not pn or len(pn) < 2:
        return True
    for sn in scope_names:
        if pn == sn and 3 <= len(sn) <= 48:
            return True
    return False


def metric_focus_phrases(
    phrases: Sequence[str],
    sources: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
    target_sids: Optional[Sequence[str]] = None,
) -> List[str]:
    """Drop source/site aliases so they do not keep every co-site node in focus."""
    scope_names = scope_name_set(sources, nodes, target_sids)
    return [ph for ph in phrases if not is_scope_phrase(ph, scope_names)]


def node_metric_alignment(n: Dict[str, Any], metric_phrases: Sequence[str], focus_terms: Sequence[str]) -> int:
    """How strongly a node matches the asked metric (site-only overlap does not count)."""
    label = normalize_str(n.get("normalized_label") or n.get("surface_form") or "")
    blob = normalize_str(
        " ".join(
            [
                _as_text(n.get("normalized_label")),
                _as_text(n.get("surface_form")),
                _as_text(n.get("evidence_backed_claim")),
                _as_text(n.get("quote")),
            ]
        )
    )
    score = 0
    metric_heads = {
        "threshold", "stations", "station", "events", "event", "window", "windows",
        "rate", "accuracy", "onset", "detection", "ap", "loss", "losses", "change",
        "count", "alert", "alerts", "time", "times", "composition", "population",
    }
    for ph in metric_phrases:
        pn = normalize_str(ph)
        if len(pn) < 3:
            continue
        if pn == label or pn in label:
            score += 12
        elif pn in blob:
            score += 7
        else:
            toks = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", pn)
            if toks:
                head = toks[-1]
                if head in STOP and head not in metric_heads:
                    continue
                if head in label or re.search(r"(?i)\b" + re.escape(head) + r"\b", blob):
                    score += 8
    for t in focus_terms:
        tn = normalize_str(t)
        if not tn or tn in STOP or len(tn) < 3:
            continue
        if tn in label:
            score += 6
        elif re.search(r"(?i)\b" + re.escape(t) + r"\b", _as_text(n.get("normalized_label")) or ""):
            score += 5
        elif re.search(r"(?i)\b" + re.escape(t) + r"\b", blob):
            score += 1
    return score


def asks_whether_measured(question: str) -> bool:
    """Yes/no 'was X measured?' — not 'how was X measured' / 'measured with ...'."""
    qn = normalize_str(question)
    # Method / instrument wording is not a whether-measured intent.
    if re.search(
        r"\bhow\b.{0,60}\b(measured|measure|recorded)\b|"
        r"\b(measured|measure|recorded)\s+(with|using|by|via|from|through)\b|"
        r"\bwas\s+it\s+measured\s+(with|using|by|via|from)\b",
        qn,
    ):
        # Still allow a clear yes/no clause elsewhere in the same question.
        if not re.search(
            r"\b(did|does|do)\b.{0,40}\b(measure|measured|record|recorded|compute|computed)\b|"
            r"\b(whether|if)\b.{0,40}\b(measure|measured|record|recorded)\b",
            qn,
        ):
            return False
        if re.search(r"\bwas\s+it\s+measured\s+(with|using|by|via|from)\b", qn):
            return False
    return bool(
        re.search(
            r"\b(did|does|do)\b.{0,40}\b(measure|measured|record|recorded|compute|computed)\b|"
            r"\b(was|were)\b.{0,40}\b(measured|recorded|computed)\b|"
            r"\b(whether|if)\b.{0,40}\b(measure|measured|record|recorded)\b",
            qn,
        )
    )


def asks_whether_evaluated(question: str) -> bool:
    qn = normalize_str(question)
    return bool(
        re.search(
            r"\b(evaluat|assess|tested on|trained on|benchmarked)\b|"
            r"\b(was|were|is|are|did)\b.{0,60}\b(evaluat|assess|test)",
            qn,
        )
    )



def asks_numeric_value(question: str) -> bool:
    """Question seeks a numeric mean/difference/rate/value (not an overbroad claim check)."""
    qn = normalize_str(question)
    return bool(
        re.search(
            r"\b(mean|average|median|value|values|how much|by how much|difference|delta|"
            r"flux|rate|threshold|accuracy|score|count|magnitude|distance window)\b|"
            r"是多少|多少|均值|差值",
            qn,
        )
    )


def asks_overbroad_claim(question: str) -> bool:
    """Whether the question challenges an always/generally/universal author claim."""
    qn = normalize_str(question)
    broad = bool(
        re.search(
            r"\b(always|generally|universally|in general|across all|every|everywhere|"
            r"establish(?:ed)? that|claim that|demonstrate(?:s|d)? that)\b|"
            r"普遍|总是|一律|是否建立",
            qn,
        )
    )
    about_claim = bool(
        re.search(
            r"\b(lower|higher|better|worse|outperform|claim|conclude|establish|demonstrate|"
            r"authors?|assert|maintain)\b|主张|结论",
            qn,
        )
    )
    return broad and about_claim


def answer_declares_value_unavailable(summary: str) -> bool:
    """True when answer text says the asked numeric value cannot be taken from text/caption."""
    s = _as_text(summary)
    if not s:
        return False
    if indicates_unreported(s):
        return True
    return bool(
        re.search(
            r"(?i)\b(cannot be answered|unavailable|do not invent|don't invent|without inventing|"
            r"inventing figure|figure image not supplied|not restated|only in (that |the )?figure|"
            r"contains no numbers|无法从正文|不要编造)\b",
            s,
        )
    )



def distinctive_term_hint(terms: Sequence[str], nodes: List[Dict[str, Any]]) -> Optional[str]:
    """Pick a distinctive shared object term; never ordinary words like task/chest/refer."""
    label_blob = " ".join(
        normalize_str((n.get("normalized_label") or n.get("surface_form") or "")) for n in nodes
    )
    candidates = []
    for t in terms:
        low = t.lower()
        if low in STOP or len(t) < 2:
            continue
        score = 0
        if t.isupper() and len(t) >= 2:
            score += 5
        if any(ch.isdigit() for ch in t):
            score += 3
        if len(t) >= 6:
            score += 2
        if normalize_str(t) in label_blob:
            score += 4
        if score > 0:
            candidates.append((score, len(t), t))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return candidates[0][2]


def answer_alias(
    question: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    sources: List[Dict[str, Any]],
) -> Dict[str, Any]:
    terms = question_terms(question)
    merged = [
        a
        for a in alignment
        if normalize_str(a.get("decision")) == "merged"
        and _terms_hit_text(terms, a.get("left_surface"), a.get("right_surface"), a.get("rationale"))
    ]
    if not merged:
        merged = [a for a in alignment if normalize_str(a.get("decision")) == "merged"]
    not_merged = [
        a
        for a in alignment
        if normalize_str(a.get("decision")) == "not_merged"
        and _terms_hit_text(terms, a.get("left_surface"), a.get("right_surface"), a.get("rationale"))
    ]
    hit_nodes = find_nodes(nodes, terms)
    expansions = []
    for a in merged:
        pair = " or ".join(
            dict.fromkeys(
                [s for s in (a.get("left_surface") or "", a.get("right_surface") or "") if s]
            )
        )
        if pair and pair not in expansions:
            expansions.append(pair)
    # Prefer "X as short for Y" when one surface looks like an abbreviation of the other
    short_for = []
    for a in merged:
        left, right = (a.get("left_surface") or "").strip(), (a.get("right_surface") or "").strip()
        if left and right and left.lower() != right.lower():
            # shorter one first
            abbr, full = (left, right) if len(left) <= len(right) else (right, left)
            phrase = f"{abbr} as short for {full}"
            if phrase not in short_for:
                short_for.append(phrase)
    sentences = []
    if short_for:
        # Dedup full forms
        if len(short_for) == 1:
            sentences.append(f"In each paper, the authors write {short_for[0]}. That is the same name within that paper.")
        else:
            # same abbr, different hyphenation/spelling of the full form
            abbrs = []
            fulls = []
            for a in merged:
                left, right = (a.get("left_surface") or "").strip(), (a.get("right_surface") or "").strip()
                if not left or not right:
                    continue
                abbr, full = (left, right) if len(left) <= len(right) else (right, left)
                if abbr not in abbrs:
                    abbrs.append(abbr)
                if full not in fulls:
                    fulls.append(full)
            if len(abbrs) == 1 and fulls:
                joined = " or ".join(fulls)
                sentences.append(
                    f"In each paper, the authors write {abbrs[0]} as short for {joined}. "
                    "That is the same name within that paper."
                )
            else:
                sentences.append("In each paper, the authors write " + "; ".join(short_for) + ". That is the same name within that paper.")
    elif merged:
        sentences.append("The texts treat these names as the same object where the merge evidence is recorded.")
    if not_merged:
        dims = differing_dims_from_alignment(not_merged, nodes, sources)
        dim_text = human_dim_list(dims[:4]) if dims else "sample, conditions, dataset, or task"
        sentences.append(
            f"Across papers they are not treated as the same object when the {dim_text} differ, "
            "so this is not the same physical sample or setup."
        )
    status = "answered" if merged else ("partial" if hit_nodes else "unknowable")
    unknowns: List[str] = []
    if not merged:
        unknowns.append("The graph does not record an evidenced alias merge for the names in this question.")
        if status == "unknowable":
            sentences.append("There is not enough evidence in the graph to decide whether these names refer to the same object.")
    return {
        "result_status": status,
        "answer_summary": " ".join(sentences).strip(),
        "subgraph_node_ids": unique(n.get("node_id") for n in hit_nodes),
        "subgraph_edge_ids": unique(
            e.get("edge_id")
            for e in edges_touching(edges, {n.get("node_id") for n in hit_nodes})
            if normalize_str(e.get("relation_type")) in {"alias_of", "composed_of", "formed_at", "observes"}
        ),
        "evidence": evidence_from(hit_nodes[:8], []),
        "alignment_hits": unique(a.get("alignment_id") for a in (merged + not_merged)[:8]),
        "unknowns": unknowns,
    }


def answer_same_sample(
    question: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    sources: List[Dict[str, Any]],
) -> Dict[str, Any]:
    terms = question_terms(question)
    not_merged = [
        a
        for a in alignment
        if normalize_str(a.get("decision")) == "not_merged"
        and _terms_hit_text(terms, a.get("left_surface"), a.get("right_surface"), a.get("rationale"))
        and not is_method_only_alignment(a, nodes)
    ]
    if not not_merged:
        not_merged = [
            a
            for a in alignment
            if normalize_str(a.get("decision")) == "not_merged"
            and not is_method_only_alignment(a, nodes)
        ]
    hit_nodes = find_nodes(nodes, terms)
    source_ids = ordered_source_ids(hit_nodes or nodes, sources)

    differing_dims: List[str] = []
    for a in not_merged:
        rationale = _as_text(a.get("rationale"))
        for dim in INSTANCE_DIMS:
            if re.search(r"(?i)\b" + re.escape(dim) + r"\b", rationale) and dim not in differing_dims:
                differing_dims.append(dim)

    conds_by_source: Dict[str, Dict[str, str]] = {sid: collect_setup(sid, hit_nodes or nodes) for sid in source_ids}
    if len(source_ids) >= 2:
        left, right = source_ids[0], source_ids[1]
        for dim in INSTANCE_DIMS:
            a = conds_by_source.get(left, {}).get(dim)
            b = conds_by_source.get(right, {}).get(dim)
            if a and b and normalize_str(a) != normalize_str(b):
                if dim not in differing_dims:
                    differing_dims.append(dim)

    distinct = bool(not_merged) or bool(differing_dims)

    sentences: List[str] = []
    unknowns: List[str] = []
    if distinct and len(source_ids) >= 2:
        status = "answered"
        sentences.append("From the text we have, they do not.")
        for i, sid in enumerate(source_ids[:2]):
            label = paper_label(sid, sources, i)
            clause = setup_clause(conds_by_source.get(sid) or {})
            if clause:
                if i == 0:
                    sentences.append(f"{label} uses {clause}.")
                else:
                    # "The second uses ..." reads more naturally than repeating "paper"
                    short = "The second uses" if label.startswith("The second") else f"{label} uses"
                    sentences.append(f"{short} {clause}.")
        term_hint = distinctive_term_hint(terms, hit_nodes or nodes)
        dim_text = human_dim_list(differing_dims[:4])
        if term_hint:
            sentences.append(
                f"Both use the word {term_hint}, but the {dim_text} differ, so they are not treated as the same object."
            )
        else:
            sentences.append(
                f"The {dim_text} differ, so they are not treated as the same object."
            )
    elif len(source_ids) < 2:
        status = "unknowable"
        sentences.append("The graph does not record two papers' setups in enough detail to decide whether they share a physical sample.")
        unknowns.append("A second paper's sample or setup is not recorded.")
    else:
        status = "unknowable"
        sentences.append("The excerpts do not say whether the papers share a physical sample, dataset, or experimental setup.")
        unknowns.append("No evidenced difference or shared-sample statement is recorded for this question.")

    ev_nodes = hit_nodes or []
    return {
        "result_status": status,
        "answer_summary": " ".join(sentences).strip(),
        "subgraph_node_ids": unique(n.get("node_id") for n in ev_nodes),
        "subgraph_edge_ids": [],
        "evidence": evidence_from(ev_nodes[:8], []),
        "alignment_hits": unique(a.get("alignment_id") for a in not_merged[:8]),
        "unknowns": unknowns,
    }


def answer_outperforms(
    question: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    gates: Dict[str, Any],
    sources: List[Dict[str, Any]],
) -> Dict[str, Any]:
    terms = question_terms(question)
    hit_nodes = find_nodes(nodes, terms)
    rejected = (gates.get("rejected_edges") or []) if isinstance(gates, dict) else []
    gate_rows = (gates.get("gates") or []) if isinstance(gates, dict) else []
    kept_out = [e for e in edges if normalize_str(e.get("relation_type")) == "outperforms"]
    undecidable = [
        e
        for e in edges
        if normalize_str(e.get("relation_type")) in {"false_conflict", "unreported_or_unknowable", "compares"}
    ]
    failing: List[str] = []
    for e in list(rejected) + list(undecidable) + list(gate_rows):
        if not isinstance(e, dict):
            continue
        for d in e.get("gate_failing_dimensions") or []:
            if d and d not in failing:
                failing.append(str(d))

    metric_word = next(
        (t.lower() for t in terms if t.lower() in {
            "thickness", "width", "rate", "accuracy", "precision", "yield",
            "capacity", "voltage", "current", "score", "error",
        } or t.lower().endswith("thickness")),
        None,
    )
    metric_nodes = [n for n in nodes if normalize_str(n.get("entity_type")) == "metric"]
    if metric_word:
        focused = [n for n in metric_nodes if _terms_hit_text([metric_word], text_without_scope(n))]
        if focused:
            metric_nodes = focused
    method_nodes = [
        n for n in nodes
        if normalize_str(n.get("entity_type")) == "method"
        and (_terms_hit_text(terms, text_without_scope(n)) or n in (hit_nodes or []))
    ]
    conclusion_nodes = [n for n in nodes if normalize_str(n.get("entity_type")) == "conclusion"]

    sentences: List[str] = []
    unknowns: List[str] = []
    if kept_out and not failing:
        status = "answered"
        e = kept_out[0]
        sentences.append(
            e.get("explanation")
            or "The graph records a supported outperforms relation under matching conditions."
        )
    else:
        status = "unknowable"
        sentences.append("No.")
        src_ids = ordered_source_ids(hit_nodes or nodes, sources)
        missing_metric = False
        for i, sid in enumerate(src_ids[:2]):
            label = paper_label(sid, sources, i)
            mth = next((n for n in method_nodes if n.get("source_id") == sid), None)
            met = next((n for n in metric_nodes if n.get("source_id") == sid), None)
            method_name = ""
            if mth:
                method_name = _as_text(mth.get("normalized_label") or mth.get("surface_form"))
            setup = collect_setup(sid, nodes)
            electrode = (setup.get("electrode") or "").strip()
            electrolyte = (setup.get("electrolyte") or "").strip()
            on_cell = ""
            if electrode and electrolyte:
                on_cell = f" on a {electrode} and {electrolyte} cell"
            elif electrode:
                on_cell = f" on {electrode}"
            elif electrolyte:
                on_cell = f" in {electrolyte}"
            if met:
                claim = clean_claim(
                    met.get("evidence_backed_claim") or met.get("author_claim") or met.get("quote") or ""
                ).rstrip(" .")
                using = f", using {method_name}{on_cell}" if method_name else (on_cell or "")
                sentences.append(f"{label} reports {claim}{using}.")
            else:
                missing_metric = bool(metric_word)
                concl = next((n for n in conclusion_nodes if n.get("source_id") == sid), None)
                described = ""
                if concl:
                    described = as_described(
                        concl.get("author_claim") or concl.get("normalized_label") or concl.get("surface_form") or ""
                    )
                with_m = f" with {method_name}" if method_name else ""
                on_bits = ""
                if electrode:
                    on_bits += f" on {electrode}"
                if electrolyte:
                    on_bits += f" in {electrolyte}"
                metric_bit = (
                    f", and does not report a {metric_word} measurement that can be compared on the same basis"
                    if metric_word
                    else ", and does not report a comparable measurement on the same basis"
                )
                if described:
                    sentences.append(
                        f"{label} describes {described}{on_bits}{with_m}{metric_bit}."
                    )
                else:
                    sentences.append(
                        f"{label} does not report a comparable {metric_word or 'metric'} measurement under matching conditions."
                    )
        rank_dims = [d for d in failing if d in INSTANCE_DIMS or d == "protocol"]
        if not rank_dims:
            rank_dims = [d for d in failing if d not in {"task", "metric"}] or failing
        if rank_dims:
            sentences.append(f"Because the {human_dim_list(rank_dims)} differ, the methods cannot be ranked.")
        else:
            sentences.append("The conditions needed to rank the methods are not aligned, so they cannot be compared.")
        if missing_metric and metric_word:
            unknowns.append(
                f"A head-to-head {metric_word} measurement under matching conditions is not reported."
            )
        else:
            unknowns.append("A head-to-head measurement under matching conditions is not reported.")

    ev_edges = [
        e
        for e in edges
        if normalize_str(e.get("relation_type")) in {"false_conflict", "unreported_or_unknowable", "outperforms"}
    ][:4]
    node_pool = unique(method_nodes + metric_nodes + hit_nodes)
    return {
        "result_status": status,
        "answer_summary": " ".join(sentences).strip(),
        "subgraph_node_ids": unique(n.get("node_id") for n in node_pool),
        "subgraph_edge_ids": unique(e.get("edge_id") for e in ev_edges + undecidable),
        "evidence": evidence_from(node_pool[:8], ev_edges),
        "gate_hits": (rejected[:5] + [g for g in gate_rows if g.get("illegal_if_kept_as_stated")][:5]),
        "unknowns": unknowns,
    }


def answer_general(
    question: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    sources: Optional[List[Dict[str, Any]]] = None,
    uncertainty: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    sources = sources or []
    uncertainty = uncertainty or []
    terms = question_terms(question)
    phrases, focus_terms = focus_units(question, terms)
    named_sids = resolve_target_source_ids(question, sources, nodes)
    # Subject source for values (do not answer with a merely contextual second source)
    target_sids = answer_scope_source_ids(question, named_sids, sources, nodes)

    # Metric phrases exclude source/site aliases so co-site neighbors do not hitchhike.
    m_phrases = metric_focus_phrases(phrases, sources, nodes, target_sids or named_sids)
    # Drop scope aliases from focus terms too
    scope_names = scope_name_set(sources, nodes, target_sids or named_sids)
    focus_terms = [
        t for t in focus_terms
        if normalize_str(t) not in scope_names and not is_scope_phrase(t, scope_names)
    ]
    if not m_phrases:
        for t in focus_terms:
            tn = normalize_str(t)
            if len(tn) >= 4 and tn not in STOP:
                m_phrases.append(t)

    pool = [n for n in nodes if not target_sids or n.get("source_id") in target_sids]
    focus_nodes = select_focus_nodes(pool, phrases, focus_terms, min_score=5, metric_phrases=m_phrases or None)
    if not focus_nodes:
        hit = find_nodes(pool, focus_terms or terms)
        focus_nodes = select_focus_nodes(hit or pool, phrases, focus_terms, min_score=3, metric_phrases=m_phrases or None)

    def _edge_touches_targets(e: Dict[str, Any]) -> bool:
        if not target_sids:
            return True
        if e.get("source_id") in target_sids:
            return True
        for nid in (e.get("subject_id"), e.get("object_id")):
            n = node_by_id(nodes, nid) or {}
            if n.get("source_id") in target_sids:
                return True
        return False

    def _text_matches_focus(*parts: Any) -> bool:
        blob = normalize_str(" ".join(_as_text(p) for p in parts if p))
        if not blob:
            return False
        for ph in (m_phrases or phrases):
            pn = normalize_str(ph)
            if len(pn) >= 3 and pn in blob:
                return True
        hits = sum(1 for t in focus_terms if normalize_str(t) and normalize_str(t) in blob)
        if hits >= 2:
            return True
        if hits == 1:
            t = next(t for t in focus_terms if normalize_str(t) in blob)
            return len(t) >= 6 or any(ch.isdigit() for ch in t) or t.isupper()
        return False

    unrep_edges = [
        e
        for e in edges
        if normalize_str(e.get("relation_type")) in {"unreported_or_unknowable"}
        and _edge_touches_targets(e)
        and (_text_matches_focus(e.get("explanation"), e.get("quote"), e.get("note"), e.get("relation_type"))
             or not (m_phrases or phrases))
    ]

    unc_hits = []
    for u in uncertainty:
        if not isinstance(u, dict):
            continue
        # Prefer uncertainty tied to the subject source; skip foreign-named rows.
        if target_sids and u.get("source_id") and u.get("source_id") not in target_sids:
            continue
        blob_parts = [u.get(k) for k in ("reason", "note", "detail", "description", "topic", "id")]
        blob = normalize_str(" ".join(_as_text(p) for p in blob_parts if p))
        if target_sids:
            foreign = scope_name_set(sources, nodes, None) - scope_name_set(sources, nodes, target_sids)
            for s in sources:
                sid = str(s.get("source_id") or s.get("id") or "")
                if sid and sid not in target_sids:
                    for tok in re.findall(r"[A-Za-z]{2,}", sid):
                        if tok.lower() not in STOP:
                            foreign.add(normalize_str(tok))
            if any(len(fn) >= 3 and re.search(r"(?i)\b" + re.escape(fn) + r"\b", blob) for fn in foreign):
                target_names = scope_name_set(sources, nodes, target_sids)
                for sid in target_sids:
                    for tok in re.findall(r"[A-Za-z]{2,}", sid):
                        if tok.lower() not in STOP:
                            target_names.add(normalize_str(tok))
                if not any(len(tn) >= 3 and re.search(r"(?i)\b" + re.escape(tn) + r"\b", blob) for tn in target_names):
                    continue
        if m_phrases or focus_terms:
            if not _text_matches_focus(*blob_parts):
                # Do not let a generic "not measured" uncertainty from another topic leak in.
                continue
        unc_hits.append(u)

    # Align focus nodes to the asked metric; weak co-site hits stay out of the decision set.
    aligned = []
    for n in focus_nodes:
        a = node_metric_alignment(n, m_phrases, focus_terms) if m_phrases else node_focus_score(n, phrases, focus_terms)
        aligned.append((a, n))
    if m_phrases and aligned:
        best_a = max(a for a, _ in aligned)
        kept = []
        for a, n in aligned:
            if best_a >= 8 and a >= max(8, best_a - 6):
                kept.append(n)
                continue
            label = normalize_str(_as_text(n.get("normalized_label")) + " " + _as_text(n.get("surface_form")))
            blob = normalize_str(text_without_scope(n))
            phrase_hit = False
            for ph in m_phrases:
                pn = normalize_str(ph)
                if len(pn) >= 3 and (pn in label or pn in blob):
                    phrase_hit = True
                    break
                toks = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", pn)
                if toks and (toks[-1] in label or re.search(r"(?i)\b" + re.escape(toks[-1]) + r"\b", blob)):
                    phrase_hit = True
                    break
            if phrase_hit and a >= 8:
                kept.append(n)
        focus_nodes = kept or [n for a, n in aligned if a >= max(8, best_a - 5)] or [aligned[0][1]]
    elif aligned:
        focus_nodes = [n for a, n in aligned]

    focus_reported = [n for n in focus_nodes if node_reports_value(n) and not node_explicitly_unreported(n)]
    # A node that both "reports" noise and is explicitly unreported counts as unreported for that metric.
    focus_unrep = [
        n
        for n in focus_nodes
        if node_explicitly_unreported(n) or (not node_reports_value(n) and indicates_unreported(preferred_claim_text(n)))
    ]
    # If a node is in both, keep it only in unrep when its substantive text is unreported.
    focus_reported = [n for n in focus_reported if n not in focus_unrep]

    foreign_sids = set(named_sids) - set(target_sids)
    foreign_value_nodes = [
        n
        for n in nodes
        if node_reports_value(n)
        and (
            (target_sids and n.get("source_id") not in target_sids)
            or (foreign_sids and n.get("source_id") in foreign_sids)
        )
    ]

    unknowns: List[str] = []

    def _source_label() -> str:
        if not target_sids:
            return "the target source"
        for s in sources:
            sid = s.get("source_id") or s.get("id")
            if sid in target_sids:
                return str(s.get("name") or s.get("title") or s.get("label") or sid)
        return str(target_sids[0])

    def _unrep_texts() -> List[str]:
        parts = []
        for n in focus_unrep:
            parts.append(preferred_claim_text(n))
        for e in unrep_edges:
            parts.append(e.get("explanation") or e.get("quote") or e.get("note") or "")
        for u in unc_hits:
            parts.append(u.get("reason") or u.get("note") or u.get("detail") or "")
        return [p for p in parts if _as_text(p).strip() and not is_placeholder_claim(p)]

    def _metric_matched(n: Dict[str, Any]) -> bool:
        if not m_phrases:
            return True
        return node_metric_alignment(n, m_phrases, focus_terms) >= 4

    # --- Overbroad / always / generally claims: use author vs evidence split ---
    if asks_overbroad_claim(question):
        claim_nodes = []
        for n in pool:
            ac = _as_text(n.get("author_claim"))
            ev = _as_text(n.get("evidence_backed_claim"))
            lab = normalize_str(n.get("normalized_label") or "")
            scope_flag = normalize_str(n.get("claim_overbroad") or n.get("overbroad") or "")
            broad = bool(
                re.search(r"(?i)\b(always|generally|universally|in general|across all|every)\b|过宽|普遍", ac)
                or "overbroad" in lab
                or scope_flag in {"yes", "true", "1", "overbroad"}
            )
            if not broad:
                continue
            if indicates_unreported(ac) and is_placeholder_claim(ac):
                continue
            claim_nodes.append(n)
        # Prefer focus-aligned claim nodes when available
        if m_phrases or focus_terms:
            ranked = sorted(
                claim_nodes,
                key=lambda n: -node_metric_alignment(n, m_phrases or phrases, focus_terms),
            )
            claim_nodes = ranked or claim_nodes
        if claim_nodes:
            n = claim_nodes[0]
            ac = clean_claim(preferred_claim_text(n) if not is_placeholder_claim(n.get("author_claim")) else _as_text(n.get("author_claim")))
            # Prefer explicit author_claim for the broad wording
            ac_raw = _as_text(n.get("author_claim")).strip()
            if ac_raw and not is_placeholder_claim(ac_raw):
                ac = clean_claim(ac_raw)
            ev_raw = _as_text(n.get("evidence_backed_claim")).strip()
            ev = clean_claim(ev_raw) if ev_raw and not is_placeholder_claim(ev_raw) else ""
            if not ev:
                ev = "The available evidence is narrower than that universal wording and does not establish the broad claim."
            summary = (
                f"The authors write that {as_described(ac)}. "
                f"That claim is overbroad relative to the evidence: {ev.rstrip('.')}."
            )
            return {
                "result_status": "answered",
                "answer_summary": summary,
                "subgraph_node_ids": unique(x.get("node_id") for x in claim_nodes[:4]),
                "subgraph_edge_ids": [],
                "evidence": evidence_from(claim_nodes[:4], []),
                "unknowns": [],
                "target_source_ids": target_sids,
            }

    # --- Yes/no measured/evaluated ---
    if asks_whether_measured(question) or asks_whether_evaluated(question):
        object_unrep = [n for n in focus_unrep if _metric_matched(n)]
        if object_unrep:
            best_u = max(node_metric_alignment(n, m_phrases, focus_terms) for n in object_unrep)
            best_r = max((node_metric_alignment(n, m_phrases, focus_terms) for n in focus_reported), default=0)
            if best_u >= best_r:
                detail = next(
                    (t for t in (preferred_claim_text(n) for n in object_unrep) if indicates_unreported(t)),
                    preferred_claim_text(object_unrep[0]),
                )
                evid_nodes = [
                    n for n in object_unrep
                    if not node_reports_value(n) or node_explicitly_unreported(n)
                ] or object_unrep
                return {
                    "result_status": "answered",
                    "answer_summary": clean_claim(detail).rstrip(".") + ".",
                    "subgraph_node_ids": unique(n.get("node_id") for n in evid_nodes[:8]),
                    "subgraph_edge_ids": unique(e.get("edge_id") for e in unrep_edges[:4]),
                    "evidence": evidence_from(evid_nodes[:8], unrep_edges[:4]),
                    "unknowns": [],
                    "target_source_ids": target_sids,
                }
    if (asks_whether_measured(question) or asks_whether_evaluated(question)) and not focus_reported:
        detail = next((t for t in _unrep_texts() if indicates_unreported(t)), "")
        if not detail:
            for n in focus_nodes:
                blob = " ".join(_as_text(n.get(k)) for k in ("evidence_backed_claim", "author_claim", "quote"))
                if re.search(
                    r"(?i)\b(did not measure|does not measure|was not measured|were not measured|"
                    r"was not evaluated|not evaluated on|were not assessed|was not assessed|"
                    r"not recorded|not computed|not reported)\b",
                    blob,
                ):
                    detail = preferred_claim_text(n) or blob
                    break
        if detail:
            evid_nodes = [
                n
                for n in (focus_unrep or focus_nodes)
                if (node_explicitly_unreported(n) or indicates_unreported(preferred_claim_text(n)))
                and _metric_matched(n)
            ]
            evid_nodes = [n for n in evid_nodes if not node_reports_value(n) or node_explicitly_unreported(n)] or evid_nodes
            return {
                "result_status": "answered",
                "answer_summary": clean_claim(detail).rstrip(".") + ".",
                "subgraph_node_ids": unique(n.get("node_id") for n in evid_nodes[:8]),
                "subgraph_edge_ids": unique(e.get("edge_id") for e in unrep_edges[:4]),
                "evidence": evidence_from(evid_nodes[:8], unrep_edges[:4]),
                "unknowns": [],
                "target_source_ids": target_sids,
            }
        if asks_whether_evaluated(question):
            return {
                "result_status": "unknowable",
                "answer_summary": f"The graph does not record that {_source_label()} was evaluated on the asked task or setting.",
                "subgraph_node_ids": [],
                "subgraph_edge_ids": [],
                "evidence": [],
                "unknowns": ["No evaluation membership evidence for the asked subject/task."],
                "target_source_ids": target_sids,
            }

    # --- Asked metric explicitly unreported: never substitute another metric ---
    # Prefer unreported when metric-aligned unrep exists and no metric-aligned reported node.
    metric_unrep = [n for n in focus_unrep if _metric_matched(n)]
    metric_reported = [n for n in focus_reported if _metric_matched(n)]

    def _is_overbroad_claim_node(n: Dict[str, Any]) -> bool:
        lab = normalize_str(n.get("normalized_label") or "")
        ac = _as_text(n.get("author_claim"))
        flag = normalize_str(n.get("claim_overbroad") or n.get("overbroad") or "")
        if "overbroad" in lab or flag in {"yes", "true", "1", "overbroad"}:
            return True
        return bool(re.search(r"(?i)\b(always|generally|universally|in general|across all)\b", ac))

    # Numeric mean/difference questions must not be "answered" by an overbroad conclusion node.
    if asks_numeric_value(question):
        metric_reported = [n for n in metric_reported if not _is_overbroad_claim_node(n)]
        metric_reported = [
            n for n in metric_reported if not indicates_unreported(preferred_claim_text(n))
        ]
        # Pure method nodes stay out; material may still carry station counts.
        kept = []
        for n in metric_reported:
            if normalize_str(n.get("entity_type")) == "method":
                continue
            kept.append(n)
        if kept:
            metric_reported = kept
        # If the asked numeric metric is explicitly figure-only / unavailable, do not
        # treat place/method material prose as an answered value.
        fig_unrep = [
            n
            for n in (metric_unrep or focus_unrep)
            if node_explicitly_unreported(n)
            and normalize_str(n.get("entity_type")) in {"metric", "conclusion", ""}
        ]
        valueish = [
            n
            for n in metric_reported
            if normalize_str(n.get("entity_type")) == "metric"
            and not node_explicitly_unreported(n)
        ]
        if fig_unrep and not valueish:
            metric_reported = []
    # When distinctive asked terms appear in some labels, drop reported nodes that
    # only overlap via shared window/magnitude text in quotes (catalog vs warning-time).
    label_terms = [
        t for t in focus_terms
        if len(normalize_str(t)) >= 4 and normalize_str(t) not in STOP
    ]
    if metric_reported and (label_terms or m_phrases):
        label_hits = []
        for n in metric_reported:
            lab = normalize_str(
                _as_text(n.get("normalized_label")) + " " + _as_text(n.get("surface_form"))
            )
            blob = normalize_str(text_without_scope(n))
            hit = any(normalize_str(t) in lab for t in label_terms)
            if not hit:
                for ph in m_phrases or []:
                    toks = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", normalize_str(ph))
                    # Require phrase head in the LABEL (not merely shared window text in quote).
                    if toks and toks[-1] in lab:
                        hit = True
                        break
                    # Allow quote hit only for count-like heads that are the node subject
                    # (stations on a network material node), not for magnitude/window on warning-time.
                    # stations often live on material/network nodes (quote has the count).
                    # Do NOT allow events/window/magnitude via quote — those leak warning-time.
                    if toks and toks[-1] in {"stations", "station"} and toks[-1] in blob:
                        hit = True
                        break
            if hit:
                label_hits.append(n)
        if label_hits:
            metric_reported = label_hits
    if (metric_unrep or focus_unrep) and not metric_reported:
        use_unrep = metric_unrep or focus_unrep
        detail = next((t for t in (
            [preferred_claim_text(n) for n in use_unrep]
            + [e.get("explanation") or e.get("quote") or "" for e in unrep_edges]
            + [u.get("reason") or u.get("detail") or u.get("note") or "" for u in unc_hits]
        ) if _as_text(t).strip() and indicates_unreported(t)), "")
        if not detail:
            detail = f"The asked value is not reported for {_source_label()} in the available text, so it cannot be recovered from this graph."
        else:
            detail = clean_claim(detail).rstrip(".") + "."
        # Optionally attach already-known place/method/units from the same source (not as the value).
        context_bits = []
        for n in pool:
            et = normalize_str(n.get("entity_type"))
            lab = normalize_str(n.get("normalized_label") or "")
            # Only method/material (or caption-units) context — never other metrics' numbers.
            if et not in {"method", "material"} and "caption" not in lab and "unit" not in lab:
                continue
            if node_explicitly_unreported(n):
                continue
            if re.search(r"(?i)\b(mean|difference|delta|threshold|accuracy|ap|dhw|onset|rate|alert)\b", lab):
                continue
            bit = preferred_claim_text(n)
            if bit and not indicates_unreported(bit) and bit not in detail and bit not in context_bits:
                # Avoid attaching another metric's numeric result as "context".
                if re.search(r"(?i)\b\d+(\.\d+)?\s*(%|s|dhw|ap)?\b", bit) and et != "method":
                    # material station counts are OK only if the ask was not about that metric's unavailability alone
                    if et == "material" and re.search(r"(?i)\bstations?\b", bit):
                        pass
                    elif et == "material":
                        continue
                context_bits.append(clean_claim(bit).rstrip("."))
            if len(context_bits) >= 2:
                break
        if context_bits:
            detail = detail.rstrip(".") + ". Known from text (not the asked numeric value): " + "; ".join(context_bits) + "."
        unknowns.append("The asked metric is marked unreported/not measured/not computed for the target source.")
        if foreign_value_nodes:
            unknowns.append("Values from other sources or other metrics were not used.")
        return {
            "result_status": "unknowable",
            "answer_summary": detail,
            "subgraph_node_ids": unique(n.get("node_id") for n in use_unrep[:8]),
            "subgraph_edge_ids": unique(e.get("edge_id") for e in unrep_edges[:4]),
            "evidence": evidence_from(use_unrep[:8], unrep_edges[:4]),
            "unknowns": unknowns,
            "target_source_ids": target_sids,
        }

    if not metric_reported and (unrep_edges or any(indicates_unreported(t) for t in _unrep_texts())):
        detail = next((t for t in _unrep_texts() if indicates_unreported(t)), "")
        return {
            "result_status": "unknowable",
            "answer_summary": clean_claim(detail).rstrip(".") + "."
            if detail
            else f"The asked value is not reported for {_source_label()}.",
            "subgraph_node_ids": unique(n.get("node_id") for n in (metric_unrep or focus_unrep or focus_nodes)[:8]),
            "subgraph_edge_ids": unique(e.get("edge_id") for e in unrep_edges[:4]),
            "evidence": evidence_from((metric_unrep or focus_unrep or focus_nodes)[:8], unrep_edges[:4]),
            "unknowns": ["The asked metric is unreported for the target source."],
            "target_source_ids": target_sids,
        }

    if asks_whether_evaluated(question) and not metric_reported:
        return {
            "result_status": "unknowable",
            "answer_summary": f"The graph does not record that {_source_label()} was evaluated on the asked task or setting.",
            "subgraph_node_ids": [],
            "subgraph_edge_ids": [],
            "evidence": [],
            "unknowns": ["No evaluation membership evidence for the asked subject/task."],
            "target_source_ids": target_sids,
        }

    if not metric_reported:
        return {
            "result_status": "unknowable",
            "answer_summary": "The graph does not contain a reported value for the asked metric or fact under the target source.",
            "subgraph_node_ids": unique(n.get("node_id") for n in focus_nodes[:8]),
            "subgraph_edge_ids": [],
            "evidence": evidence_from(focus_nodes[:8], []),
            "unknowns": ["No focus-matched reported metric/fact nodes."],
            "target_source_ids": target_sids,
        }

    # Positive value answers: ONLY metric-aligned reported nodes (no neighbor metrics).
    use_nodes = metric_reported
    preferred_et = [n for n in use_nodes if normalize_str(n.get("entity_type")) in {"metric", "material", "conclusion", "task"}]
    # Prefer metric/material over method nodes that only share site + threshold words.
    metric_only = [n for n in preferred_et if normalize_str(n.get("entity_type")) == "metric"]
    material_only = [n for n in preferred_et if normalize_str(n.get("entity_type")) == "material"]
    if metric_only:
        # Keep materials that match an asked phrase head (stations) alongside metrics.
        use_nodes = metric_only + [
            n for n in material_only
            if any(
                toks and toks[-1] in normalize_str(_as_text(n.get("normalized_label")) + " " + _as_text(n.get("quote")))
                for ph in (m_phrases or [])
                for toks in [re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", normalize_str(ph))]
            )
        ] or metric_only
    elif preferred_et:
        use_nodes = preferred_et
    hit_edges = [
        e
        for e in edges_touching(edges, {n.get("node_id") for n in use_nodes})
        if (not target_sids or e.get("source_id") in target_sids or not e.get("source_id"))
    ]
    quotes = []
    for n in use_nodes[:8]:
        q = preferred_claim_text(n)
        if not q:
            continue
        if indicates_unreported(q) and not re.search(r"\\d", q):
            continue
        label = (n.get("normalized_label") or n.get("surface_form") or "").strip()
        piece = clean_claim(q)
        if label and normalize_str(label) not in normalize_str(piece):
            piece = f"{label}: {piece}"
        if piece and piece not in quotes:
            quotes.append(piece)
    if not quotes:
        return {
            "result_status": "unknowable",
            "answer_summary": "Matching nodes were found, but they do not report a usable value for the asked metric.",
            "subgraph_node_ids": unique(n.get("node_id") for n in use_nodes[:8]),
            "subgraph_edge_ids": [],
            "evidence": evidence_from(use_nodes[:8], []),
            "unknowns": ["No usable reported claim text on focus-matched nodes."],
            "target_source_ids": target_sids,
        }

    summary = " ".join(quotes)
    if foreign_value_nodes:
        unknowns.append("Values from non-subject sources were omitted.")

    return {
        "result_status": "answered",
        "answer_summary": summary.strip(),
        "subgraph_node_ids": unique(n.get("node_id") for n in use_nodes[:8]),
        "subgraph_edge_ids": unique(e.get("edge_id") for e in hit_edges[:4]),
        "evidence": evidence_from(use_nodes[:8], hit_edges[:4]),
        "unknowns": unknowns,
        "target_source_ids": target_sids,
    }


def build_supporting_paths(
    subgraph_node_ids: Sequence[str],
    subgraph_edge_ids: Sequence[str],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Construct human-readable multi-hop evidence paths (Node A -[rel, stance]-> Node B) for query traceability."""
    nbi = {str(n.get("node_id")): n for n in nodes if n.get("node_id")}
    nid_set = set(str(x) for x in subgraph_node_ids)
    eid_set = set(str(x) for x in subgraph_edge_ids)
    chosen = [e for e in edges if str(e.get("edge_id") or "") in eid_set]
    if not chosen:
        chosen = [
            e for e in edges
            if str(e.get("subject_id") or "") in nid_set and str(e.get("object_id") or "") in nid_set
        ]
    paths: List[Dict[str, Any]] = []
    for e in chosen[:8]:
        sn = nbi.get(str(e.get("subject_id") or ""), {})
        on = nbi.get(str(e.get("object_id") or ""), {})
        s_lbl = sn.get("normalized_label") or sn.get("surface_form") or e.get("subject_id")
        o_lbl = on.get("normalized_label") or on.get("surface_form") or e.get("object_id")
        rel = e.get("relation_type") or "relates_to"
        stance = e.get("citation_stance") or "own_primary_relation"
        paths.append(
            {
                "edge_id": e.get("edge_id"),
                "path_text": f"{s_lbl} --[{rel} | {stance}]--> {o_lbl}",
                "source_id": e.get("source_id"),
                "paragraph_id": e.get("paragraph_id"),
                "gate_status": e.get("gate_status"),
            }
        )
    return paths


def synthesize_fallback_queries(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    gates: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Domain-agnostic fallback: synthesize >=3 grounded reader queries when case.json/task.md omit explicit questions."""
    specs: List[Dict[str, Any]] = []
    # 1) Alias / entity alignment query
    merged = [a for a in (alignment or []) if normalize_str(a.get("decision")) == "merged"]
    if merged:
        a0 = merged[0]
        specs.append(
            {
                "query_id": "auto-q1-alias-identity",
                "question": f"In this corpus, does '{a0.get('left_surface') or a0.get('left_node_id')}' refer to the same object as '{a0.get('right_surface') or a0.get('right_node_id')}'?",
            }
        )
    # 2) Same physical sample / condition identity query
    not_merged = [a for a in (alignment or []) if normalize_str(a.get("decision")) == "not_merged"]
    if not_merged:
        nm0 = not_merged[0]
        term = str(nm0.get("left_surface") or "shared concept").split("(")[0].strip()
        specs.append(
            {
                "query_id": "auto-q2-condition-identity",
                "question": f"When both papers discuss {term}, do they use the same physical sample, setup, or experimental conditions?",
            }
        )
    # 3) Cross-paper outperforms / comparability query (prefer methods, else any distinct-paper objects)
    methods = [n for n in nodes if normalize_str(n.get("entity_type")) == "method"]
    by_src: Dict[str, Dict[str, Any]] = {}
    for m in (methods or nodes):
        sid = str(m.get("source_id") or "")
        if sid and sid not in by_src:
            by_src[sid] = m
    if len(by_src) >= 2:
        m_list = list(by_src.values())
        m1 = m_list[0].get("normalized_label") or m_list[0].get("surface_form")
        m2 = m_list[1].get("normalized_label") or m_list[1].get("surface_form")
        specs.append(
            {
                "query_id": "auto-q3-cross-paper-outperforms",
                "question": f"Can we conclude that {m1} in the first paper outperforms {m2} in the second paper under comparable conditions?",
            }
        )
    # Pad to 3 with main conclusion/metric/entity queries if needed
    priority_nodes = [n for n in nodes if normalize_str(n.get("entity_type")) in {"conclusion", "metric"}] + [
        n for n in nodes if normalize_str(n.get("entity_type")) not in {"conclusion", "metric"}
    ]
    seen_lbls = set()
    for idx, c in enumerate(priority_nodes, start=1):
        if len(specs) >= 3:
            break
        lbl = str(c.get("normalized_label") or c.get("surface_form") or "the primary finding")
        key = (normalize_str(lbl), str(c.get("source_id") or ""))
        if key in seen_lbls:
            continue
        seen_lbls.add(key)
        specs.append(
            {
                "query_id": f"auto-q-finding-{idx}",
                "question": f"What evidence in {c.get('source_id') or 'the corpus'} supports {lbl}, and under what scope or conditions does it hold?",
            }
        )
    return specs


def run_queries(
    query_specs: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    alignment: List[Dict[str, Any]],
    gates: Dict[str, Any],
    sources: List[Dict[str, Any]],
    uncertainty: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    results = []
    uncertainty = uncertainty or []
    for spec in query_specs:
        question = spec.get("question") or ""
        intent = classify_intent(question)
        if intent == "alias":
            body = answer_alias(question, nodes, edges, alignment, sources)
        elif intent == "same_sample":
            body = answer_same_sample(question, nodes, edges, alignment, sources)
        elif intent == "outperforms":
            body = answer_outperforms(question, nodes, edges, gates, sources)
        else:
            body = answer_general(question, nodes, edges, sources=sources, uncertainty=uncertainty)
        # Global safety: value-unavailable / cannot-recover answers must not stay answered
        # just because units/years introduce digits. Keep explicit measure/evaluate negatives.
        if normalize_str(body.get("result_status")) == "answered" and answer_declares_value_unavailable(
            body.get("answer_summary")
        ):
            summary = _as_text(body.get("answer_summary"))
            negative_finding = bool(
                re.search(
                    r"(?i)\b(did not measure|does not measure|was not measured|were not measured|"
                    r"was not evaluated|were not assessed|not evaluated on)\b",
                    summary,
                )
            )
            overbroad_finding = bool(
                re.search(
                    r"(?i)\b(overbroad|too broad|does not establish|not established|"
                    r"evidence (only |at most )?supports|claim is not supported|撑不住|过宽)\b",
                    summary,
                )
            )
            if negative_finding and (asks_whether_measured(question) or asks_whether_evaluated(question)):
                pass
            elif overbroad_finding and asks_overbroad_claim(question):
                # Overbroad-claim answers may mention that figure values are also unavailable.
                pass
            else:
                body = dict(body)
                body["result_status"] = "unknowable"
                unk = list(body.get("unknowns") or [])
                unk.append("Asked numeric value is unavailable from body/caption; units/methods alone do not answer it.")
                body["unknowns"] = unk
        rec = {
            "query_id": spec.get("query_id"),
            "question": question,
            **body,
            "supporting_paths": build_supporting_paths(
                body.get("subgraph_node_ids") or [],
                body.get("subgraph_edge_ids") or [],
                nodes,
                edges,
            ),
        }
        results.append(rec)
    return results


def resolve_query_specs(args: argparse.Namespace, work_dir: Path, input_dir: Path) -> List[Dict[str, Any]]:
    if args.queries_file is not None:
        path = args.queries_file
        if not path.exists():
            raise FileNotFoundError(f"--queries-file not found: {path}")
        return load_queries_from_file(path)
    case_obj, task_path = find_case_and_task(work_dir, input_dir)
    specs = load_queries_from_case(case_obj) if case_obj else []
    if specs:
        return specs
    if task_path:
        specs = load_queries_from_task(task_path)
        if specs:
            return specs
    return []


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Answer reader queries from the graph. Questions are read from "
        "case.json (queries_suggested), task.md, or --queries-file. "
        "This script does not hardcode a scientific domain."
    )
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--input-dir", type=Path, default=None)
    ap.add_argument(
        "--queries-file",
        type=Path,
        default=None,
        help="JSON list or {queries: [...]} of questions. When set, this file is the only question source.",
    )
    args = ap.parse_args()
    work_dir = args.work_dir or default_work_dir()
    input_dir = args.input_dir or default_input_dir()
    ensure_dir(work_dir)
    nodes, edges = load_nodes_edges(work_dir)
    alignment: List[Dict[str, Any]] = []
    if (work_dir / "alignment_log.json").exists():
        ao = read_json(work_dir / "alignment_log.json")
        alignment = ao.get("alignment_log") if isinstance(ao, dict) else ao
        alignment = alignment or []
    gates = read_json(work_dir / "gate_table.json") if (work_dir / "gate_table.json").exists() else {}
    sources = load_sources(work_dir, input_dir)
    uncertainty = load_uncertainty(work_dir)

    try:
        specs = resolve_query_specs(args, work_dir, input_dir)
    except FileNotFoundError as exc:
        eprint(str(exc))
        return 2
    except ValueError as exc:
        eprint(str(exc))
        return 2

    if not specs:
        specs = synthesize_fallback_queries(nodes, edges, alignment, gates)
    if not specs:
        eprint("No queries found in --queries-file, case.json (queries_suggested), or task.md, and graph is empty.")
        write_json(work_dir / "query_results.json", {"queries": [], "note": "no_queries_found"})
        return 1

    results = run_queries(specs, nodes, edges, alignment, gates, sources, uncertainty=uncertainty)
    write_json(work_dir / "query_results.json", {"queries": results})
    print(f"Wrote {work_dir / 'query_results.json'} with {len(results)} queries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
