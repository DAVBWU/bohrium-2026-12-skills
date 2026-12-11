#!/usr/bin/env python3
"""Run nine reproducible quality checks on each nanopub; write flags + summary.

Checks: overbroad, insufficient_evidence, wrong_relation, subject_mixup,
missing_source, compound_not_split, evidence_not_minimal,
claim_evidence_conflict, hedge_or_context_lost.

Agent may pre-fill quality_flags; this script ALWAYS re-evaluates independently
and overwrites quality_flags with script results (preserving order of codes).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common import (
    CHECK_CODES,
    EVIDENCE_VERB_TO_GROUP,
    POLARITY_GROUPS,
    UNIVERSAL_BOOSTERS,
    claim_overbroad_reason,
    claim_overbroad_value,
    compute_nanopub_hash,
    default_work_dir,
    detect_hedges,
    emptyish,
    ensure_dir,
    evidence_polarities,
    extract_epistemic_profile,
    find_overbroad_universal_booster,
    has_nonsignificant_p_value,
    infer_assertion_paradigm,
    infer_discourse_role,
    load_nanopubs_any,
    load_pipeline_config,
    load_relation_vocab,
    looks_compound,
    normalize_str,
    read_json,
    tokenize,
    write_json,
)


def flag(code: str, hit: bool, reason: str) -> Dict[str, Any]:
    return {"code": code, "hit": bool(hit), "reason": reason}


def get_locator(np: Dict[str, Any]) -> Dict[str, Any]:
    loc = np.get("locator") or {}
    if not isinstance(loc, dict):
        return {}
    return loc


def get_source(np: Dict[str, Any]) -> Dict[str, Any]:
    src = np.get("source") or {}
    if not isinstance(src, dict):
        return {}
    return src


# --- Independent (label-free) heuristics for overbroad / insufficient_evidence ---

# Evidence/backed explicitly says the needed measurement/data is missing.
ABSENCE_OF_MEASUREMENT = re.compile(
    r"(?:"
    r"\bnot\s+(?:collected|measured|tested|recorded|assessed|obtained|available|enrolled|recruited|included|reported)\b|"
    r"\b(?:were|was)\s+not\s+(?:enrolled|recruited|included|reported|tested|measured)\b|"
    r"\bno\s+(?:patients?|participants?|subjects?)\s+(?:were\s+)?(?:enrolled|recruited|included)\b|"
    r"\bno\s+[^.?]{0,40}\b(?:were|was)\s+reported\b|"
    r"\bno\s+[^.?]{0,80}\b(?:data|measurements?|recordings?|assays?)\b[^.?]{0,40}\b(?:were|was)\s+collected\b|"
    r"\b(?:data|measurements?|recordings?)\s+(?:are|were|is|was)\s+absent\b|"
    r"\babsent\s+from\s+this\s+(?:report|study|paper|fragment|work)\b|"
    r"\buntested\b|"
    r"\bnot\s+directly\s+tested\b|"
    r"\bneither\s+claim\s+is\s+directly\s+tested\b|"
    r"\bwithout\s+[^.?]{0,40}\b(?:neural|eeg|meg|fmri|assay|measurement)\b|"
    r"\bno\s+(?:eeg|meg|fmri)\b"
    r")",
    re.I,
)

# Author extrapolates beyond the measured setting (domain-agnostic cues).
EXTRAPOLATION_CUE = re.compile(
    r"(?:"
    r"\b(?:classroom|classrooms|in\s+the\s+wild|real[\s-]world|field\s+setting|everyday|naturalistic)\b|"
    r"\b(?:scale[\s-]?up|industrial|clinical\s+practice|at\s+scale)\b|"
    r"\b(?:future|forthcoming|eventually|one\s+day)\b|"
    r"\bmay\s+further\b|"
    r"\bfurther\s+reduce\b|"
    r"\bwill\s+further\b"
    r")",
    re.I,
)

# Causal / mechanism wording in the author claim (text-level; does not need relation_type).
CAUSAL_CLAIM = re.compile(
    r"(?:"
    r"\bis\s+caused\s+by\b|"
    r"\bcaused\s+by\b|"
    r"\bcauses\b|"
    r"\bcause\s+of\b|"
    r"\bdue\s+to\b|"
    r"\bdriven\s+by\b|"
    r"\battributable\s+to\b|"
    r"\bresults?\s+from\b|"
    r"\bmechanism\b"
    r")",
    re.I,
)

# Absolute outcome verbs that overclaim relative to partial evidence.
ABSOLUTE_OUTCOME = re.compile(
    r"\b(?:eliminates?|eliminate|completely\s+removes?|fully\s+removes?|abolishes?|eradicates?)\b",
    re.I,
)

# Label-free overclaim cues. Must fire even when evidence_backed_claim copies author_claim
# and claim_overbroad/confidence were pre-filled as no/reported.
OVERCLAIM_CUE = re.compile(
    r"(?:"
    r"\bcures?\b|"
    r"\bcompletely\s+heals?\b|"
    r"\beradicat(?:e|es|ed|ing|ion)\b|"
    r"\bcurative\b|"
    r"\brevolutionar(?:y|ies)\b|"
    r"\bbreakthroughs?\b|"
    r"(?<!prior\s)(?<!existing\s)(?<!previous\s)(?<!current\s)\bSOTA\b|"
    r"(?<!prior\s)(?<!existing\s)(?<!previous\s)(?<!current\s)\bstate(?:\s+|-)of(?:\s+|-)the(?:\s+|-)art\b|"
    r"\bworldwide\b|"
    r"\bglobally\b|"
    r"\bglobal\s+(?:standard|replacement|replace|adoption|use|practice)\b|"
    r"\breplace(?:s|d|ment)?\b.{0,80}\b(?:standard(?:s)?(?:\s+of\s+care)?|existing)\b|"
    r"\breplace\s+existing\b"
    r")",
    re.I,
)

CLAIM_LIMITER = re.compile(
    r"\b(?:n\s*=\s*\d+|in\s+this\s+(?:study|sample|cohort|trial|experiment)|"
    r"in\s+our\s+(?:study|sample|cohort|trial)|under\s+this\s+protocol|"
    r"among\s+the\s+\d+)\b",
    re.I,
)

MEASURED_RESULT = re.compile(
    r"(?:"
    r"\bn\s*=\s*\d+|"
    r"\b(?:p|t|f|d)\s*[=<>]|"
    r"\b(?:mean|median|sd|se)\b|"
    r"\d+(?:\.\d+)?\s*(?:%|(?:ms|hz|mm|mg|mmhg|g/dl|mmol/l|points?|fold)\b)|"
    r"\b\d+(?:\.\d+)?\s*percent\b"
    r")",
    re.I,
)


def check_overbroad(np: Dict[str, Any]) -> Dict[str, Any]:
    author = str(np.get("author_claim") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    scope = str(np.get("claim_scope") or "")
    evidence = str(np.get("minimal_evidence") or "")
    et = normalize_str(np.get("evidence_type"))
    rel = normalize_str(np.get("relation_type"))
    cov = claim_overbroad_value(np.get("claim_overbroad"))
    reasons: List[str] = []
    evid_blob = " ".join([evidence, backed, scope])

    # Prefill is optional supplement only.
    if cov == "yes":
        reasons.append(
            "claim_overbroad=yes"
            + (f": {claim_overbroad_reason(np.get('claim_overbroad'))}" if claim_overbroad_reason(np.get("claim_overbroad")) else "")
        )

    booster = (
        find_overbroad_universal_booster(author)
        or ABSOLUTE_OUTCOME.search(author)
        or OVERCLAIM_CUE.search(author)
    )
    scoped_evidence = bool(
        re.search(
            r"\b(n\s*=\s*\d+|sample|cohort|under|only|limited|in\s+this\s+study|subset|condition|laboratory|protocol)\b",
            evid_blob,
            re.I,
        )
    )
    # Unqualified curative / global / SOTA / replace-standard wording is overbroad
    # even when evidence_backed_claim copies the author_claim and prefill says no.
    if booster and not CLAIM_LIMITER.search(author):
        reasons.append(
            f"author_claim uses overbroad wording '{booster.group(0)}' without a limiting condition in the claim"
        )
    if booster and scoped_evidence:
        reasons.append(
            f"author_claim booster/absolute wording '{booster.group(0)}' vs scoped evidence/claim_scope"
        )
    if booster and find_overbroad_universal_booster(author) and backed and not find_overbroad_universal_booster(backed) and not ABSOLUTE_OUTCOME.search(backed) and not OVERCLAIM_CUE.search(backed):
        # Independent of claim_overbroad: universal in author, not in backed.
        if "universal booster in author_claim absent from evidence_backed_claim" not in ";".join(reasons):
            reasons.append("universal booster in author_claim absent from evidence_backed_claim")
    if booster and ABSENCE_OF_MEASUREMENT.search(evid_blob):
        reasons.append(
            "author_claim uses overbroad/curative/global wording while evidence/backed states the population was not enrolled or the outcome was not tested/reported"
        )

    # Extrapolation to an unmeasured setting + evidence says data absent/untested.
    if EXTRAPOLATION_CUE.search(author) and ABSENCE_OF_MEASUREMENT.search(evid_blob):
        reasons.append(
            "author_claim extrapolates beyond measured setting while evidence/backed states the needed data are absent/untested"
        )

    # Causal wording in author (or relation_type=causes) but evidence only reports missing measurements / association.
    causal_text = bool(CAUSAL_CLAIM.search(author)) or rel == "causes"
    if causal_text and ABSENCE_OF_MEASUREMENT.search(evid_blob):
        reasons.append(
            "author_claim asserts a cause/mechanism while evidence states the corresponding measurements were not collected/tested"
        )
    elif rel == "causes" and (
        et == "inferred"
        or re.search(r"\b(associat|correlat|link)\w*\b", evidence, re.I)
    ):
        reasons.append("relation_type=causes but evidence looks associational/inferred")

    # Deduplicate while preserving order
    dedup: List[str] = []
    for r in reasons:
        if r not in dedup:
            dedup.append(r)
    reasons = dedup

    hit = len(reasons) > 0
    if not hit:
        return flag("overbroad", False, "author_claim scope appears consistent with evidence_backed_claim/scope")
    return flag("overbroad", True, "; ".join(reasons))


def check_insufficient_evidence(np: Dict[str, Any]) -> Dict[str, Any]:
    conf = normalize_str(np.get("confidence"))
    evidence = str(np.get("minimal_evidence") or "").strip()
    et = normalize_str(np.get("evidence_type"))
    st = normalize_str(np.get("statement_type"))
    status = normalize_str(np.get("evidence_status"))
    author = str(np.get("author_claim") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    rel = normalize_str(np.get("relation_type"))
    reasons: List[str] = []
    evid_blob = " ".join([evidence, backed])

    # Prefill supplements only.
    if conf in {"insufficient", "unreported"}:
        reasons.append(f"confidence={conf}")
    if status == "insufficient":
        reasons.append("evidence_status=insufficient")
    if emptyish(evidence) or len(re.sub(r"\s+", "", evidence)) < 8:
        if st in {"own_finding", "speculation", ""} or not st:
            reasons.append("minimal_evidence empty/too short")
    if et == "inferred" and conf == "reported":
        reasons.append("evidence_type=inferred but confidence=reported (inferred presented as reported)")

    # Label-free: evidence/backed explicitly says measurements/data are missing.
    absence_hit = ABSENCE_OF_MEASUREMENT.search(evid_blob)
    if absence_hit:
        # Only flag insufficient when the author claim still asserts a positive finding / extrapolation / cause,
        # not when the nanopub itself is merely reporting the absence as the claim.
        author_asserts_beyond_absence = bool(
            CAUSAL_CLAIM.search(author)
            or EXTRAPOLATION_CUE.search(author)
            or UNIVERSAL_BOOSTERS.search(author)
            or ABSOLUTE_OUTCOME.search(author)
            or OVERCLAIM_CUE.search(author)
            or rel == "causes"
            or re.search(
                r"\b(?:increas|decreas|improv|reduc|eliminat|remov|penalty|effect|caused|cause)\w*\b",
                author,
                re.I,
            )
        )
        # Avoid hitting pure negative-report nanopubs whose author_claim is itself about absence.
        author_is_absence_report = bool(
            ABSENCE_OF_MEASUREMENT.search(author)
            or re.search(r"\bno\s+external\b|\bnot\s+provided\b|\bunreported\b", author, re.I)
        )
        if author_asserts_beyond_absence and not author_is_absence_report:
            reasons.append(
                f"evidence/backed states measurement/data absence ('{absence_hit.group(0).strip()}') so the author_claim is not supported"
            )

    # Label-free: causal/mechanism claim vs evidence that only denies having measured it.
    if (CAUSAL_CLAIM.search(author) or rel == "causes") and ABSENCE_OF_MEASUREMENT.search(evid_blob):
        msg = "author_claim asserts cause/mechanism but evidence only reports that relevant measures were not collected/tested"
        if msg not in reasons and not any("measurement/data absence" in r for r in reasons):
            reasons.append(msg)

    # Copied worldwide/cure/SOTA wording is not support unless a measured result is present.
    # Limit this path to OVERCLAIM_CUE so scoped qualitative counter-evidence (e.g. a remaining cost)
    # is not called "no measured result" just because the quote has no digits.
    if OVERCLAIM_CUE.search(author):
        if not ABSENCE_OF_MEASUREMENT.search(evid_blob):
            no_measurement = emptyish(evidence) or not MEASURED_RESULT.search(evidence)
            if no_measurement:
                reasons.append(
                    "author_claim is curative, global, or otherwise overreaching, but evidence does not report a measured result"
                )

    # Weak entailment proxy (unchanged intent).
    if evidence and backed and not emptyish(evidence):
        bt = tokenize(backed)
        etoks = tokenize(evidence)
        if bt and etoks and len(bt & etoks) == 0 and conf not in {"insufficient", "unreported"}:
            # Skip if absence phrasing already explains the gap
            if not ABSENCE_OF_MEASUREMENT.search(evid_blob):
                reasons.append("no token overlap between minimal_evidence and evidence_backed_claim")

    dedup: List[str] = []
    for r in reasons:
        if r not in dedup:
            dedup.append(r)
    reasons = dedup

    hit = len(reasons) > 0
    if not hit:
        return flag(
            "insufficient_evidence",
            False,
            "minimal_evidence present and does not state that required measurements are missing",
        )
    return flag("insufficient_evidence", True, "; ".join(reasons))


def evidence_polarity(text: str) -> Optional[str]:
    for cre, group in EVIDENCE_VERB_TO_GROUP:
        if cre.search(text or ""):
            return group
    return None


def relation_polarity(rel: str) -> Optional[str]:
    r = normalize_str(rel)
    for g, members in POLARITY_GROUPS.items():
        if r in members:
            return g
    return None


def check_wrong_relation(np: Dict[str, Any], vocab_ids: Set[str], defaults: Dict[str, str]) -> Dict[str, Any]:
    rel = str(np.get("relation_type") or "").strip()
    direction = normalize_str(np.get("relation_direction"))
    evidence = str(np.get("minimal_evidence") or "")
    author = str(np.get("author_claim") or "")
    st = normalize_str(np.get("statement_type"))
    reasons: List[str] = []

    rel_l = normalize_str(rel)
    if not rel_l:
        reasons.append("relation_type missing")
    elif vocab_ids and rel_l not in {normalize_str(x) for x in vocab_ids}:
        reasons.append(f"relation_type '{rel}' not in controlled vocabulary")
    elif rel_l == "unknown" and st == "own_finding":
        # Clear predicate in evidence?
        if evidence_polarity(evidence) or evidence_polarity(author):
            reasons.append("relation_type=unknown but evidence/author_claim has a clear predicate")

    # Evaluate ALL evidence polarities (avoid false clash on mixed baseline/outcome wording like 'elevated X, drug decreased Y')
    ev_pols = evidence_polarities(evidence) if not emptyish(evidence) else evidence_polarities(author)
    rp = relation_polarity(rel)
    if rp and ev_pols:
        if rp in {"up", "down"} and not ({"up", "down"} <= ev_pols):
            opp = "down" if rp == "up" else "up"
            if opp in ev_pols and rp not in ev_pols:
                reasons.append(f"polarity clash: evidence suggests {opp} but relation_type maps to {rp}")
        elif rp == "cause" and "assoc" in ev_pols and "cause" not in ev_pols:
            reasons.append("evidence looks associational but relation_type is causal")
        elif rp == "assoc" and "cause" in ev_pols and "assoc" not in ev_pols:
            reasons.append("evidence looks causal but relation_type is associational")

    if rel_l in defaults:
        expected = normalize_str(defaults.get(rel))
        # Allow bidirectional/undirected flexibility
        if (
            direction
            and expected
            and direction not in {expected, "unknown", "bidirectional", "undirected"}
            and expected not in {"bidirectional", "undirected", "unknown"}
            and direction == "object_to_subject"
            and expected == "subject_to_object"
        ):
            # object_to_subject may be valid if using inverse type; flag for review when same type kept
            reasons.append(
                f"relation_direction={direction} conflicts with default {expected} for '{rel}' without inverse type"
            )

    hit = len(reasons) > 0
    if not hit:
        return flag("wrong_relation", False, "relation_type/direction consistent with vocab and evidence verbs")
    return flag("wrong_relation", True, "; ".join(reasons))



COMPETING_ENTITY = re.compile(
    r"(?:"
    r"\b(?:compound|drug|agent|protein|gene|vaccine)\s+[A-Za-z0-9+-]+\b|"
    r"\b[A-Z][A-Za-z]+(?:[–-][A-Z][A-Za-z]+)+\s+(?:bilinguals?|monolinguals?|controls?|patients?|participants?|adults?|children|readers?)\b|"
    r"\b[A-Z][A-Za-z]+\s+(?:monolingual|bilingual)\s+(?:controls?|speakers?|participants?|adults?|readers?|patients?)\b|"
    r"\b[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?\s+(?:patients?|participants?|controls?|bilinguals?|monolinguals?)\b"
    r")"
)


def _content_tokens(text: str) -> Set[str]:
    stop = {"the", "a", "an", "of", "in", "for", "and", "or", "to", "vs", "versus"}
    return {tok for tok in tokenize(text) if tok not in stop and len(tok) >= 2}



GENERIC_SUBJECT_TOKS = {
    "clause", "clauses", "sample", "group", "subgroup", "patients", "patient",
    "participants", "participant", "controls", "control", "adults", "adult",
    "children", "child", "study", "effect", "time", "cost", "difference",
    "region", "readers", "reader", "subjects", "subject", "cohort",
}


def subject_attested(subject: str, text: str) -> bool:
    """True when the recorded subject is actually present, not merely a generic shared noun."""
    if not subject or not text:
        return False
    blob = normalize_str(text)
    if normalize_str(subject) and normalize_str(subject) in blob:
        return True
    toks = _content_tokens(subject)
    distinctive = {t for t in toks if t not in GENERIC_SUBJECT_TOKS and len(t) >= 2}
    check = distinctive or toks
    if not check:
        return False
    return all(tok in blob for tok in check)


_GENERIC_SENTENCE_INITIAL_MODIFIERS = {
    "older", "younger", "treated", "untreated", "control", "all", "most", "many",
    "these", "those", "some", "few", "both", "other", "among", "male", "female",
    "adult", "healthy", "eligible", "enrolled", "included", "evaluated", "remaining",
    "overall", "subgroup", "subgroups", "each", "every", "such", "several", "additional",
}


def competing_subject_phrases(subject: str, text: str) -> List[str]:
    """Named agents/populations in text that are not aliases of the recorded subject."""
    if not text:
        return []
    sub_toks = _content_tokens(subject)
    found: List[str] = []
    seen = set()
    for m in COMPETING_ENTITY.finditer(text):
        phrase = " ".join(m.group(0).split())
        first_word = phrase.split()[0].lower() if phrase.split() else ""
        if first_word in _GENERIC_SENTENCE_INITIAL_MODIFIERS:
            continue
        key = normalize_str(phrase)
        if not key or key in seen:
            continue
        phr_toks = _content_tokens(phrase)
        if not sub_toks or not phr_toks:
            continue
        if phr_toks <= sub_toks or sub_toks <= phr_toks:
            continue
        union = sub_toks | phr_toks
        overlap = len(sub_toks & phr_toks) / len(union) if union else 0.0
        if overlap >= 0.5:
            continue
        seen.add(key)
        found.append(phrase)
    return found



# Contrasting care/experimental settings. Flag only when the recorded subject
# carries one member of a pair and the evidence/backed text carries the other
# without also attesting the subject's own setting.
SETTING_CONTRAST_PAIRS = (
    ("inpatient", "outpatient"),
    ("in-patient", "out-patient"),
    ("hospitalized", "ambulatory"),
    ("in vitro", "in vivo"),
    ("in vitro", "clinical patients"),
    ("in vitro", "human patients"),
    ("ex vivo", "in vivo"),
    ("preoperative", "postoperative"),
    ("pre-operative", "post-operative"),
)


def _flex_setting_re(term: str) -> str:
    """Word-boundary pattern that allows a hyphen in in-/out-/pre-/post-/ex- compounds and an optional plural s."""
    parts = [p for p in re.split(r"[\s-]+", normalize_str(term)) if p]
    if not parts:
        return r"$^"
    if len(parts) == 1:
        w = parts[0]
        for pref in ("in", "out", "pre", "post", "ex"):
            if w.startswith(pref) and len(w) > len(pref) + 2:
                return rf"\b{pref}-?{re.escape(w[len(pref):])}s?\b"
        return rf"\b{re.escape(w)}s?\b"
    return rf"\b{r'[\s-]*'.join(re.escape(p) for p in parts)}s?\b"


# Local negation immediately before a setting word: "not inpatient",
# "not an inpatient", "non-inpatient" / "non inpatient". Do NOT treat
# distant "no ... association between inpatient ..." as setting negation.
_SETTING_NEGATION_PREFIX = re.compile(
    r"(?:^|(?<=[^a-z0-9]))(?:not(?:\s+an?)?|non)[\s-]*$",
    re.I,
)


def _is_locally_negated_setting(blob: str, start: int) -> bool:
    """True when the setting match at start is locally negated by not / not a|an / non-."""
    if start <= 0:
        return False
    return _SETTING_NEGATION_PREFIX.search(blob[:start]) is not None


def _has_setting(term: str, text: str, *, ignore_negated: bool = True) -> bool:
    """True if term appears as a care/experimental setting. Negated mentions
    (not / not a|an / non-) do not count as the setting being attested."""
    if not term or not text:
        return False
    blob = normalize_str(text)
    pat = _flex_setting_re(term)
    for m in re.finditer(pat, blob):
        if ignore_negated and _is_locally_negated_setting(blob, m.start()):
            continue
        return True
    return False


def setting_contrast(subject: str, text: str):
    """Return (subject_setting, evidence_setting) when they are antonyms and the subject's setting is absent from text.

    A negated mention of the subject's setting (e.g. 'not inpatient', 'non-inpatient')
    does not count as attesting that setting, so contrast can still fire.
    """
    if not subject or not text:
        return None
    for a, b in SETTING_CONTRAST_PAIRS:
        if _has_setting(a, subject) and _has_setting(b, text) and not _has_setting(a, text):
            return a, b
        if _has_setting(b, subject) and _has_setting(a, text) and not _has_setting(b, text):
            return b, a
    return None


def check_subject_mixup(np: Dict[str, Any]) -> Dict[str, Any]:
    subject = str(np.get("subject") or "").strip()
    evidence = str(np.get("minimal_evidence") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    author = str(np.get("author_claim") or "")
    st = normalize_str(np.get("statement_type"))
    reasons: List[str] = []

    if emptyish(subject):
        reasons.append("subject empty")
    else:
        stoks = tokenize(subject)
        # Use evidence + evidence_backed_claim, NOT author_claim (author may carry the wrong subject).
        pool_text = evidence + " " + backed
        pool = tokenize(pool_text)
        sub_l = normalize_str(subject)
        blob = normalize_str(pool_text)
        # Do not flag only because the short evidence quote omits the subject string.
        # If the recorded subject (or its distinctive tokens) is already in evidence/backed,
        # a later population mention is context, not a swapped subject.
        # Flag only when the recorded subject is absent AND a different named
        # agent or population is what the evidence actually reports.
        if stoks and not emptyish(evidence):
            contrast = setting_contrast(subject, pool_text) or setting_contrast(author, evidence)
            if contrast:
                reasons.append(
                    f"subject setting '{contrast[0]}' conflicts with evidence setting '{contrast[1]}'"
                )
            elif not subject_attested(subject, pool_text):
                rivals = competing_subject_phrases(subject, pool_text)
                if rivals:
                    reasons.append(
                        f"subject '{subject}' conflicts with evidence entity '{rivals[0]}'"
                    )

    if st == "own_finding" and re.search(r"\b(according\s+to|previously\s+reported|et\s+al\.?)\b", author, re.I):
        reasons.append("own_finding text looks like citation_of_others (attribution mixup risk)")

    hit = len(reasons) > 0
    if not hit:
        return flag("subject_mixup", False, "subject appears consistent with evidence/evidence_backed_claim")
    return flag("subject_mixup", True, "; ".join(reasons))


def check_missing_source(np: Dict[str, Any]) -> Dict[str, Any]:
    loc = get_locator(np)
    src = get_source(np)
    reasons: List[str] = []
    if emptyish(loc.get("source_document_id")):
        reasons.append("locator.source_document_id missing")
    if emptyish(loc.get("paragraph_id")):
        reasons.append("locator.paragraph_id missing")
    paper = src.get("paper")
    ident = src.get("identifier")
    if emptyish(paper) and emptyish(ident):
        reasons.append("source.paper and source.identifier both missing/unreported")
    # If everything unreported
    fields = [src.get("authors"), src.get("year"), src.get("version"), src.get("identifier"), src.get("paper")]
    if fields and all(emptyish(x) for x in fields):
        if "source.paper and source.identifier both missing/unreported" not in ";".join(reasons):
            reasons.append("all source metadata fields empty/unreported")

    hit = len(reasons) > 0
    if not hit:
        return flag("missing_source", False, "locator and source metadata present or explicitly partially filled")
    return flag("missing_source", True, "; ".join(reasons))


def check_compound_not_split(np: Dict[str, Any]) -> Dict[str, Any]:
    author = str(np.get("author_claim") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    split_status = normalize_str(np.get("split_status"))
    reasons: List[str] = []
    if split_status == "compound":
        reasons.append("split_status=compound")
    if looks_compound(author):
        reasons.append("author_claim appears to join multiple independently verifiable findings")
    elif looks_compound(backed):
        reasons.append("evidence_backed_claim appears to join multiple independently verifiable findings")

    hit = len(reasons) > 0
    if not hit:
        return flag("compound_not_split", False, "assertion appears atomic (single verifiable finding)")
    return flag("compound_not_split", True, "; ".join(reasons))



def check_evidence_not_minimal(np: Dict[str, Any]) -> Dict[str, Any]:
    """Flag evidence that is too long or packs a second unrelated finding."""
    evidence = str(np.get("minimal_evidence") or "").strip()
    author = str(np.get("author_claim") or "")
    reasons: List[str] = []
    if not evidence or emptyish(evidence):
        return flag("evidence_not_minimal", False, "no evidence text to judge minimality")

    n_chars = len(evidence)
    n_words = len(re.findall(r"\S+", evidence))
    cfg = load_pipeline_config()
    # Long Discussion-style dumps (thresholds from config/pipeline_config.yaml).
    if n_chars > cfg["minimal_evidence_max_chars"] or n_words > cfg["minimal_evidence_max_words"]:
        reasons.append(f"minimal_evidence too long ({n_chars} chars / {n_words} words) for a minimal snippet")

    # Extra finding: compound evidence AND contains a second effect-size style number
    # not present in author_claim (ignore tiny ints / dfs / p tails).
    evid_nums = set(re.findall(r"\d+(?:\.\d+)?", evidence))
    author_nums = set(re.findall(r"\d+(?:\.\d+)?", author))
    def distinctive(nums):
        out=set()
        for n in nums:
            try:
                v=float(n)
            except ValueError:
                continue
            if v >= 5:  # keep 86, 0.31-like via separate; dfs like 47 still >=5 — require also unitish nearby later
                out.add(n)
        return out
    extra = distinctive(evid_nums) - distinctive(author_nums)
    # Two-arm contrasts often list both cell means; allow if author already states the delta/main number.
    if looks_compound(evidence) and n_words > 55 and len(extra) >= 2:
        reasons.append(
            "minimal_evidence joins another independently verifiable numeric finding not required by author_claim"
        )

    hit = len(reasons) > 0
    if not hit:
        return flag("evidence_not_minimal", False, "minimal_evidence length and content look minimal")
    return flag("evidence_not_minimal", True, "; ".join(reasons))


_NS_POS = re.compile(
    r"\b(?:not\s+significant|non[- ]significant|n\.?\s*s\.?|did\s+not\s+reliably|no\s+reliable|failed\s+to\s+reach)\b",
    re.I,
)
_CLAIM_EFFECT_POS = re.compile(
    r"(?<!\bnot\s)(?<!\bno\s)\b(?:reliably|significantly|clearly)\s+(?:change|changed|increased|decreased|improved|reduced|affect(?:ed|s)?)\b|"
    r"\b(?:robust|clear)\s+effect\b|"
    r"\bsignificant(?:ly)?\s+(?:change|increased|decreased|effect)\b",
    re.I,
)
_AUTHOR_NEGATED_EFFECT = re.compile(
    r"\b(?:did\s+not|does\s+not|do\s+not|no)\s+(?:reliably|significantly|clearly)?\s*(?:change|changed|increas\w*|decreas\w*|improv\w*|reduc\w*|affect\w*)",
    re.I,
)



_DOSE_UNIT = r"(?:mM|mmol(?:/L)?|µM|uM|μM|nM|pM|mg(?:/kg)?|µg(?:/kg)?|ug(?:/kg)?|μg(?:/kg)?|ng/m[lL]|mg/L)"
_DOSE_RE = re.compile(r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>" + _DOSE_UNIT + r")", re.I)
# "0.5 and 1 mM" / "0.25, 0.5 and 1 mM" — unit appears once at the end of the list
_DOSE_LIST_RE = re.compile(
    r"(?P<vals>\d+(?:\.\d+)?(?:\s*(?:,|and)\s*\d+(?:\.\d+)?)*)\s*(?P<unit>" + _DOSE_UNIT + r")",
    re.I,
)
_ONLY_SIG_RE = re.compile(
    r"\bonly\b(?P<span>.{0,120}?)(?:\b(?:were|was)\b\s+)?(?:statistically\s+)?(?:significant(?:ly)?|effective|active|restored|increased|decreased|improved)|"
    r"(?:statistically\s+)?(?:significant(?:ly)?|restoration|restored|effective|active).{0,100}?\bonly\s+(?:at|with|for|in)?\s*(?P<span2>.{0,80}?" + _DOSE_UNIT + r")",
    re.I,
)
_SIG_DOSE_CLAUSE = re.compile(
    r"(?P<span>.{0,100}?" + _DOSE_UNIT + r".{0,40}?)(?:\b(?:were|was)\b\s+)(?:statistically\s+)?significant",
    re.I,
)
_NS_NEAR_DOSE = re.compile(
    r"(?P<pre>\d+(?:\.\d+)?\s*" + _DOSE_UNIT + r")\s+(?:was\s+|were\s+)?(?:not\s+significant|non[- ]significant|did\s+not|no\s+significant|failed)|"
    r"(?:not\s+significant|no\s+(?:significant\s+)?(?:effect|restoration|increase|decrease)|did\s+not\s+(?:significantly\s+)?(?:restore|increase|decrease|affect|improve)).{0,50}?(?P<post>\d+(?:\.\d+)?\s*" + _DOSE_UNIT + r")",
    re.I,
)
_NOT_AT_DOSE = re.compile(
    r"\b(?:but\s+)?(?:not|except)\s+(?:at|with|for)?\s*(?P<span>.{0,40}?" + _DOSE_UNIT + r")",
    re.I,
)
_WAS_NOT_DOSE = re.compile(
    r"(?P<pre>\d+(?:\.\d+)?(?:\s*(?:,|and)\s*\d+(?:\.\d+)?)*)\s*(?P<unit>" + _DOSE_UNIT + r")\s+(?:was|were|is|are|did)\s+not\b",
    re.I,
)
_CLAIM_DOSE_EFFECT = re.compile(
    r"(?<!\bnot\s)(?<!\bno\s)\b(?:significant(?:ly)?|reliably|restored|restores|restore|increased|increases|decreased|improved|reduced|effective)\b",
    re.I,
)


def _norm_unit(unit: str) -> str:
    u = unit.lower().replace("μ", "u").replace("µ", "u")
    if u in {"mmol/l", "mmol"}:
        return "mm"
    return u


def _dose_keys(text: str):
    out = set()
    if not text:
        return out
    for m in _DOSE_RE.finditer(text):
        try:
            val = round(float(m.group("val")), 6)
        except ValueError:
            continue
        out.add((val, _norm_unit(m.group("unit"))))
    for m in _DOSE_LIST_RE.finditer(text):
        unit = _norm_unit(m.group("unit"))
        for raw in re.findall(r"\d+(?:\.\d+)?", m.group("vals")):
            try:
                out.add((round(float(raw), 6), unit))
            except ValueError:
                continue
    return out


def _only_significant_doses(text: str):
    keys = set()
    if not text:
        return keys
    for m in _ONLY_SIG_RE.finditer(text):
        keys |= _dose_keys(m.group("span") or "")
        keys |= _dose_keys(m.group("span2") or "")
    return keys


def _nonsignificant_doses(text: str):
    keys = set()
    if not text:
        return keys
    for m in _NS_NEAR_DOSE.finditer(text):
        chunk = m.group("pre") or m.group("post") or ""
        keys |= _dose_keys(chunk)
    for m in _NOT_AT_DOSE.finditer(text):
        keys |= _dose_keys(m.group("span") or "")
    for m in _WAS_NOT_DOSE.finditer(text):
        unit = _norm_unit(m.group("unit"))
        for raw in re.findall(r"\d+(?:\.\d+)?", m.group("pre") or ""):
            try:
                keys.add((round(float(raw), 6), unit))
            except ValueError:
                continue
        keys |= _dose_keys((m.group("pre") or "") + " " + (m.group("unit") or ""))
    return keys


def _stated_significant_doses(text: str):
    keys = set()
    if not text:
        return keys
    keys |= _only_significant_doses(text)
    for m in _SIG_DOSE_CLAUSE.finditer(text):
        keys |= _dose_keys(m.group("span") or "")
    return keys


def check_claim_evidence_conflict(np: Dict[str, Any]) -> Dict[str, Any]:
    """Author claim conflicts with evidence content (not relation_type mapping)."""
    author = str(np.get("author_claim") or "")
    evidence = str(np.get("minimal_evidence") or "")
    reasons: List[str] = []
    if not author or emptyish(evidence):
        return flag("claim_evidence_conflict", False, "insufficient text to judge claim–evidence conflict")

    ap_set = evidence_polarities(author) & {"up", "down"}
    ep_set = evidence_polarities(evidence) & {"up", "down"}
    # Only flag polarity clash when BOTH author and evidence have unambiguous opposite polarity (not mixed up+down)
    if len(ap_set) == 1 and len(ep_set) == 1 and ap_set != ep_set and not _AUTHOR_NEGATED_EFFECT.search(author):
        ap = next(iter(ap_set))
        ep = next(iter(ep_set))
        reasons.append(
            f"author_claim polarity suggests {ap} but minimal_evidence polarity suggests {ep}"
        )

    # Positive/reliable-effect claim vs non-significant evidence (only if evidence has no significant p <= 0.05 alongside p > 0.05)
    ns_p = has_nonsignificant_p_value(evidence)
    has_sig_p = bool(
        re.search(
            r"\bp\s*(?:<|<=|≤|=)\s*(?:0?\.0(?:[0-4]\d*|50*\b)|\d+(?:\.\d+)?\s*(?:[eE]\s*-\s*\d+|[x×*]\s*10(?:\s*\^?\s*-\s*\d+|[⁻][⁰¹²³⁴⁵⁶⁷⁸⁹]+)))",
            evidence,
            re.I,
        )
    )
    if _CLAIM_EFFECT_POS.search(author) and not _AUTHOR_NEGATED_EFFECT.search(author) and (_NS_POS.search(evidence) or (ns_p and not has_sig_p)):
        reasons.append(
            "author_claim asserts a reliable/significant change but minimal_evidence reports a non-significant result"
            + (f" ({ns_p})" if ns_p else "")
        )

    # Negation mismatch: author asserts increase/present effect; evidence says "did not" + same verb family
    if re.search(r"\b(?:did\s+not|does\s+not|no\s+evidence\s+that)\b.{0,40}\b(?:change|increas|decreas|improv|reduc)\w*", evidence, re.I):
        if _CLAIM_EFFECT_POS.search(author) and not _AUTHOR_NEGATED_EFFECT.search(author):
            reasons.append("author_claim asserts an effect that minimal_evidence negates")

    # Dose/concentration claimed significant at D, but evidence attributes significance only to other doses,
    # reports D as non-significant, or explicitly reports a completely different dose in the same unit.
    evid_blob = evidence + " " + str(np.get("evidence_backed_claim") or "")
    author_doses = _dose_keys(author)
    # Strip comparator clauses ("compared with atorvastatin 20 mg") when extracting active-arm doses from evidence
    evid_no_comp = re.sub(
        r"\b(?:compared\s+with|compared\s+to|versus|vs\.?|relative\s+to|against)\s+[^,;.)]{0,45}?\d+(?:\.\d+)?\s*" + _DOSE_UNIT,
        " ",
        evidence,
        flags=re.I,
    )
    evid_doses_only = _dose_keys(evid_no_comp)
    if author_doses and not _AUTHOR_NEGATED_EFFECT.search(author):
        only_sig = _only_significant_doses(evid_blob)
        ns_keys = _nonsignificant_doses(evid_blob)
        if _CLAIM_DOSE_EFFECT.search(author) and only_sig and not (author_doses & only_sig):
            reasons.append(
                "author_claim attributes a significant/effective result to a dose that minimal_evidence does not list as significant"
            )
        elif _CLAIM_DOSE_EFFECT.search(author) and (author_doses & ns_keys):
            reasons.append(
                "author_claim attributes a significant/effective result to a dose that minimal_evidence reports as non-significant"
            )
        elif evid_doses_only:
            shared_units = {u for _, u in author_doses} & {u for _, u in evid_doses_only}
            for u in sorted(shared_units):
                a_vals = {v for v, uu in author_doses if uu == u}
                e_vals = {v for v, uu in evid_doses_only if uu == u}
                if a_vals and e_vals and not (a_vals & e_vals):
                    reasons.append(
                        f"author_claim cites dose {sorted(a_vals)} {u} which conflicts with {sorted(e_vals)} {u} in minimal_evidence"
                    )
                    break

    hit = len(reasons) > 0
    if not hit:
        return flag("claim_evidence_conflict", False, "author_claim and minimal_evidence do not show a clear content conflict")
    return flag("claim_evidence_conflict", True, "; ".join(reasons))


def check_hedge_or_context_lost(np: Dict[str, Any]) -> Dict[str, Any]:
    """Detect when cautious hedging, statistical non-survival, or scope limiters in evidence are stripped from the assertion."""
    author = str(np.get("author_claim") or "")
    backed = str(np.get("evidence_backed_claim") or "")
    evidence = str(np.get("minimal_evidence") or "")
    scope = str(np.get("claim_scope") or "")
    if not author or emptyish(evidence):
        return flag("hedge_or_context_lost", False, "no evidence snippet to compare hedging/context retention")

    evid_hedges = detect_hedges(evidence)
    claim_hedges = detect_hedges(author + " " + backed)
    reasons: List[str] = []

    # 1) Statistical caution (e.g., did not survive FDR / marginal / trend) in evidence dropped from strong positive claim
    evid_stat_caution = [h["phrase"] for h in evid_hedges if h["category"] == "statistical_caution"]
    if evid_stat_caution and not any(h["category"] == "statistical_caution" for h in claim_hedges):
        if not re.search(r"\b(?:did\s+not|not\s+significant|non[- ]significant|failed\s+to|uncorrected|fdr|marginal|tentative|exploratory)\b", author + " " + backed, re.I):
            reasons.append(
                f"evidence carries statistical caution ({evid_stat_caution[0]!r}) that was stripped from the assertion"
            )

    # 2) Explicit narrow-setting qualifier (match root stems so 'pilot cohort' satisfies 'pilot study' and 'exploratory' satisfies 'exploratory analysis')
    narrow_checks = [
        (re.compile(r"\bin\s+vitro\b", re.I), re.compile(r"\bin\s+vitro\b", re.I), "in vitro"),
        (re.compile(r"\bpilot\s+(?:study|trial|cohort)\b", re.I), re.compile(r"\bpilot\b", re.I), "pilot"),
        (re.compile(r"\bsingle[- ](?:center|lab|campus)\b", re.I), re.compile(r"\bsingle[- ](?:center|lab|campus)\b", re.I), "single-center/lab"),
        (re.compile(r"\bexploratory\s+(?:analysis|study|subgroup)\b", re.I), re.compile(r"\bexploratory\b", re.I), "exploratory"),
    ]
    claim_and_scope = author + " " + backed + " " + scope
    for ev_re, keep_re, label in narrow_checks:
        if ev_re.search(evidence) and not keep_re.search(claim_and_scope):
            reasons.append(f"narrow boundary qualifier ({label!r}) in evidence is absent from assertion and claim_scope")

    # 3) Explicit tentative modal/preliminary hedge in evidence stripped completely from strong positive claim
    if not claim_hedges and not re.search(r"\b(?:did\s+not|does\s+not|no\s+|not\s+|preliminar|tentative|may\b|might\b|could\b|suggest|potential|possib|speculat|inferred)", author + " " + backed, re.I):
        m_tent = re.search(r"\b(preliminary\s+(?:findings?|results?|data|evidence)|may\s+(?:suggest|indicate|reduce|increase|inhibit|improve|be\s+associated)|might\s+(?:suggest|indicate|reduce|increase|inhibit|improve))\b", evidence, re.I)
        if m_tent and normalize_str(np.get("evidence_type")) != "inferred" and normalize_str(np.get("confidence")) != "inferred":
            reasons.append(f"cautious epistemic hedge ({m_tent.group(1)!r}) in evidence was stripped into an unqualified assertion")

    if not reasons:
        return flag("hedge_or_context_lost", False, "hedging and key context qualifiers are preserved")
    return flag("hedge_or_context_lost", True, "; ".join(reasons))


def evaluate_nanopub(np: Dict[str, Any], vocab: Dict[str, Any]) -> List[Dict[str, Any]]:
    ids: Set[str] = set(vocab.get("ids") or [])
    defaults: Dict[str, str] = dict(vocab.get("defaults") or {})
    return [
        check_overbroad(np),
        check_insufficient_evidence(np),
        check_wrong_relation(np, ids, defaults),
        check_subject_mixup(np),
        check_missing_source(np),
        check_compound_not_split(np),
        check_evidence_not_minimal(np),
        check_claim_evidence_conflict(np),
        check_hedge_or_context_lost(np),
    ]


def summarize(nanopubs: List[Dict[str, Any]]) -> Dict[str, Any]:
    flag_counts = {c: 0 for c in CHECK_CODES}
    n_hits = 0
    for np in nanopubs:
        hits = [f for f in (np.get("quality_flags") or []) if f.get("hit")]
        if hits:
            n_hits += 1
        for f in hits:
            code = f.get("code")
            if code in flag_counts:
                flag_counts[code] += 1
    return {
        "n_nanopubs": len(nanopubs),
        "n_with_quality_hits": n_hits,
        "flag_counts": flag_counts,
    }


def load_nanopubs(path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    return load_nanopubs_any(path)


def main() -> int:
    ap = argparse.ArgumentParser(description="Quality-check nanopubs")
    ap.add_argument(
        "--nanopubs",
        type=Path,
        required=True,
        help="JSON file with nanopubs list or {nanopubs: [...]}",
    )
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument(
        "--out-name",
        default="nanopubs_quality_checked.json",
        help="Output filename under work dir",
    )
    args = ap.parse_args()
    ensure_dir(args.work_dir)

    nanopubs, wrapper = load_nanopubs(args.nanopubs)
    vocab = load_relation_vocab()
    checked: List[Dict[str, Any]] = []
    for np in nanopubs:
        if not isinstance(np, dict):
            continue
        item = dict(np)
        item["content_hash"] = compute_nanopub_hash(item)
        item["discourse_role"] = infer_discourse_role(item)
        item["assertion_paradigm"] = infer_assertion_paradigm(item)
        if not isinstance(item.get("epistemic_profile"), dict):
            item["epistemic_profile"] = extract_epistemic_profile(
                str(item.get("author_claim") or ""),
                str(item.get("minimal_evidence") or ""),
            )
        all_flags = evaluate_nanopub(item, vocab)
        # Keep ONLY active hits (hit=True) in quality_flags to eliminate 9x false-flag boilerplate per nanopub!
        hit_flags = [f for f in all_flags if isinstance(f, dict) and f.get("hit")]
        item["quality_flags"] = hit_flags
        item["quality_checks_passed"] = f"{len(all_flags) - len(hit_flags)}/{len(all_flags)}"
        checked.append(item)

    summary = summarize(checked)
    out_obj = {
        "nanopubs": checked,
        "quality_summary": summary,
        "checker": "scripts/quality_check.py",
        "check_codes": CHECK_CODES,
    }
    # Preserve non-nanopub keys from wrapper (except ones we set)
    if wrapper:
        for k, v in wrapper.items():
            if k in {"nanopubs", "quality_summary", "assertions", "records", "items"}:
                continue
            if k not in out_obj:
                out_obj[k] = v

    out_path = args.work_dir / args.out_name
    write_json(out_path, out_obj)
    print(json.dumps({"wrote": str(out_path), "quality_summary": summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
