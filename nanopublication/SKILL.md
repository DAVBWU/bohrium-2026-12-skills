---
name: conditional-verifiable-assertions-quality-checks
description: >
  Extract atomic Nanopublications (Conditional Verifiable Assertions) from
  scientific and scholarly papers with epistemic hedging preservation,
  character-span and Methods-anchor provenance verification, paper argumentation
  graph reconstruction, conflict clustering, low-friction reading-note
  expansion, nine deterministic quality checks, near-duplicate grouping, and
  export to W3C 4-graph JSON-LD, RDF TriG, Markdown, Obsidian+Zotero, and CSV.
  Use for Nanopublication generation, assertion decomposition, evidence
  alignment, provenance auditing, and structured export across empirical,
  theoretical, methodological, and humanities papers. Do not use for
  multi-document consensus pooling or single-field abstract summaries.
---

# Conditional Verifiable Assertions + Quality Checks

Method / 方法: 条件化可核验断言 + 九项质量检查 + 论证骨架重构 + 细粒度溯源 + W3C/Obsidian 多格式导出.

Break paper conclusions into atomic assertions that retain experimental conditions, hedging, and statistical boundaries. Bind each assertion to its shortest sufficient evidence snippet, exact paragraph locator, character span, and same-document Methods anchors. Separate `author_claim` from `evidence_backed_claim`, run scripted quality checks, provenance verification, near-duplicate grouping, argumentation graph reconstruction, and conflict clustering, then export `result.json` alongside W3C JSON-LD (`nanopubs.jsonld`), RDF TriG (`nanopubs.trig`), tiered Markdown (`nanopub_report.md`), Obsidian + Zotero notes (`nanopub_obsidian.md`), and CSV (`nanopubs.csv`).

## Runtime paths & budget

| Role | Official path | Local override (dev) |
|------|---------------|----------------------|
| Skill root | `/skills/weekly-skill` | directory containing this `SKILL.md` |
| Input | `/input/` | `NANOPUB_INPUT_DIR` |
| Work | `/app/work` | `NANOPUB_WORK_DIR` |
| Output | `/app/output` (`result.json`, `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, `nanopubs.csv`) | `NANOPUB_OUTPUT_DIR` |

- Scripts use **Python 3 stdlib only** (`python3 -B`), offline, with no external dependencies.
- Execution budget: **64** model requests, **900** seconds, **16,384** tokens/response (including reasoning).
- Write a partial `result.json` early. For long papers (20+ assertions), split drafts into per-section JSON shards under `/app/work/nanopubs/` (or write compact notes and pass `--notes`) and run `scripts/run_checks.py` to execute all checks and exports in one call.

## Files in this Skill

- `field_dictionary.yaml` — nanopub fields (`epistemic_profile`, `discourse_role`, `assertion_paradigm`, `ontology_alignment`, `provenance_detail`, `trust_tier`) and result-level schema
- `vocab/relation_types.yaml` — 35 domain-agnostic relation types covering empirical, methodological, theoretical, and interpretive scholarship (`argues_for`, `critiques`, `proposes_framework`, `reinterprets`, `demonstrates_limitation_of`, `contrasts_with`, etc.)
- `rules/quality_checks.yaml` — nine quality-check rules (`overbroad`, `insufficient_evidence`, `wrong_relation`, `subject_mixup`, `missing_source`, `compound_not_split`, `evidence_not_minimal`, `claim_evidence_conflict`, `hedge_or_context_lost`)
- `rules/dedup_merge.yaml` — near-duplicate grouping rules (all members retained)
- `schemas/output_schema.json` — extensible result schema (`additionalProperties: true`)
- `templates/result_template.json` — empty result scaffold
- `scripts/discover_input.py` — enumerates `/input/`, reads authoritative `source_document_id`s, `output_contract` keys, and available offline PDF tools
- `scripts/segment_paragraphs.py` — parses JATS XML (`<p id>`, `<table-wrap id>`, `<fig id>`), nested/multi-doc JSON, Markdown/text, and PDFs (`--ingest-text`) while preserving native IDs
- `scripts/assist_authoring.py` — low-friction helper that expands compact reading notes (`{claim, evidence, source_document_id, paragraph_id}`) into schema-ready nanopubs, infers relation/discourse role/paradigm/epistemic profile, and records unmapped novel concepts honestly (`unmapped_novel_term`)
- `scripts/quality_check.py` — independent text-level evaluation of nine quality checks (including `hedge_or_context_lost`, numeric `p > 0.05` parsing, dose conflicts, setting contrast, compound splitting), `epistemic_profile`, and SHA-256 `content_hash`
- `scripts/verify_provenance.py` — verifies `(source_document_id, paragraph_id)` ownership, `minimal_evidence` grounding, and reported numerics against `paragraph_map.json`; computes `provenance_detail` (`char_span`, `section`, same-document `method_anchors`) and 3-level `trust_tier`
- `scripts/dedup_merge.py` — groups near-duplicates with polarity guards and marks `primary` vs `duplicate_merged`
- `scripts/build_argument_graph.py` — reconstructs the paper argumentation graph (`research_gap` → `hypothesis` → `method_design` → `empirical_finding` → `inference` → `limitation`), emits Mermaid `flowchart TD`, flags `orphan_inferences` / `unlinked_limitations`, and aggregates `conflict_clusters`
- `scripts/assemble_result.py` — schema-safe `output_contract` assembly (`--extra-fields`), injects `trust_tier`, `provenance_detail`, `argument_graph`, `conflict_clusters`, and triggers export
- `scripts/export_nanopub.py` — exports W3C 4-graph `nanopubs.jsonld`, RDF 1.1 `nanopubs.trig`, tiered `nanopub_report.md`, Obsidian + Zotero `nanopub_obsidian.md` (frontmatter, wikilinks, callouts, BibTeX, CSL-JSON), and `nanopubs.csv`
- `scripts/validate_result.py` — validates `result.json`, vocabulary membership, duplicate IDs, and `nanopubs.jsonld`
- `scripts/run_checks.py` — runs optional `assist_authoring`, quality check, provenance verification, dedup, argument graph, assembly, export, and validation in one command
- `scripts/self_test.py` — automated regression tests
- `USAGE.md` — bilingual operator guide
- `SUBMISSION.md` — submission summary
- `examples/` — synthetic worked example and 20-assertion reference sample

## Hard rules

1. Run `discover_input.py` before assuming filenames. Read `case.json`, `task.md`, and actual corpus bytes.
2. Preserve exact authoritative `source_document_id` from `case.json` / manifest and exact native `paragraph_id` from JATS XML or structured JSON.
3. One nanopub = one independently verifiable finding or argument unit. Never place a whole abstract or multi-finding conclusion into one assertion field.
4. Keep experimental conditions, statistical cautions (e.g., uncorrected / did not survive FDR), negations, and hedging inside each assertion.
5. Always fill both `author_claim` and `evidence_backed_claim`, plus `claim_scope` and `claim_overbroad` (`{value: yes|no|unknowable, reason}`).
6. Distinguish `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `evidence_type` (`direct_evidence` | `inferred`), and `confidence` (`reported` | `inferred` | `unreported` | `insufficient`). Never label `inferred` evidence as `reported`.
7. Choose `relation_type` from `vocab/relation_types.yaml` (or `unknown`). For theoretical, methodological, design, or humanities papers, set `assertion_paradigm` (`theoretical_proposition`, `methodological_claim`, `interpretive_argument`) and use predicates such as `argues_for`, `critiques`, `proposes_framework`, `reinterprets`, `demonstrates_limitation_of`, or `contrasts_with` rather than forcing empirical causality.
8. Never fabricate external ontology URIs for novel or interdisciplinary terms; mark them `unmapped_novel_term` in `ontology_alignment`.
9. Ground every `locator.source_document_id`, `locator.paragraph_id`, `minimal_evidence`, and reported number in `paragraph_map.json`; resolve all errors reported by `verify_provenance.py`.
10. Retain flagged nanopubs, conflict cluster members, and near-duplicate members; never silently drop them.
11. Cover all keys declared in `output_contract`. When custom top-level keys are required by `case.json`, write their values to `/app/work/contract_fields.json` and pass `--extra-fields`.

## Procedure (Agent)

### Step 1 — Discover inputs, segment paragraphs, write initial stub

```bash
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json \
  --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-export
```

*(Pass the actual case/workorder path from `/app/work/input_manifest.json` if different.)*

Read `/app/work/input_manifest.json` and `task.md`. Check `case_id`, `authoritative_documents`, `output_contract_keys`, and any `paragraph_map.json` anomalies.

**PDFs:** `segment_paragraphs.py` attempts local offline extraction when available. If a PDF emits `pdf_needs_parse`, extract real text using environment `pdf-text`, `pdf-render` (for layout/tables/figures), or `ocr` (if scanned), save to `/app/work/<doc_id>.txt`, and ingest:

```bash
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt
```

If reading still fails, log `pdf_parse_failed` or `chart_unreadable` in `run_status.anomalies`, set `status="partial"` (or `unknowable`), write `human_handoff`, and emit `result.json`.

### Step 2 — Extract atomic nanopublications (full schema OR compact notes)

**Option A — Full extraction (recommended for benchmark precision):**  
Write atomic nanopubs to `/app/work/nanopubs/sec01.json`, `sec02.json`, ... (or `/app/work/nanopubs_draft.json`) following `field_dictionary.yaml` and `vocab/relation_types.yaml`. You may optionally include `discourse_role`, `assertion_paradigm`, `premise`, `interpretive_frame`, `ontology_alignment`, and explicit `links` (`[{"target_nanopub_id": "...", "link_type": "supports|limits|contradicts", "reason": "..."}]`); if omitted, scripts infer `discourse_role`, `assertion_paradigm`, and `epistemic_profile` deterministically.

```json
{
  "nanopubs": [
    {
      "nanopub_id": "<case_id>:np001",
      "author_claim": "...",
      "evidence_backed_claim": "...",
      "claim_scope": "...",
      "claim_overbroad": { "value": "no", "reason": "..." },
      "statement_type": "own_finding",
      "discourse_role": "empirical_finding",
      "assertion_paradigm": "empirical_triple",
      "subject": "...",
      "object": "...",
      "relation_type": "increases",
      "relation_direction": "subject_to_object",
      "minimal_evidence": "<short verbatim excerpt from cited paragraph>",
      "evidence_type": "direct_evidence",
      "locator": {
        "source_document_id": "<exact id>",
        "paragraph_id": "<exact id>",
        "page": "unreported",
        "figure_or_table": "unreported",
        "formula_or_equation": "unreported"
      },
      "source": {
        "paper": "...",
        "authors": "...",
        "year": "...",
        "version": "...",
        "identifier": "..."
      },
      "confidence": "reported",
      "confidence_rationale": "...",
      "quality_flags": []
    }
  ]
}
```

**Option B — Low-friction reading notes (`--notes`):**  
Write compact notes to `/app/work/reading_notes.json` with shared `source` metadata and minimal entries `{claim, evidence, source_document_id, paragraph_id, scope}` (plus optional `discourse_role`, `links`, `relation_type`). Pass `--notes /app/work/reading_notes.json` to `run_checks.py` so `assist_authoring.py` expands them into full nanopubs before auditing.

If `case_summary.output_contract_keys` specifies custom top-level keys, write them to `/app/work/contract_fields.json`.

### Step 3 — Run checks, provenance audit, dedup, argument graph, assembly, and export

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"
```

*(Use `--notes /app/work/reading_notes.json` instead of `--nanopubs` for Option B; pass `--extra-fields /app/work/contract_fields.json` when custom contract keys exist.)*

Inspect `/app/work/provenance_verification.json`, `/app/work/nanopubs_quality_checked.json`, `/app/work/argument_graph.json`, and `/app/work/validation_report.json`:
- Fix any `unknown_paragraph_id`, `cross_document_paragraph_mismatch`, or `reported_numeric_not_in_paragraph` error.
- Review any `hedge_or_context_lost` or `orphan_inferences` hit; restore stripped qualifiers or link supporting findings.
- Split any genuine `compound_not_split` assertion into separate atomic nanopubs, trim `evidence_not_minimal` excerpts, and re-run `run_checks.py` once.

### Step 4 — Final check

- [ ] `case_id` populated and all `output_contract` keys covered
- [ ] `provenance_verification.ok == true` (`char_span`, `method_anchors`, and `trust_tier` populated)
- [ ] `validation_report.ok == true` (0 errors, valid `nanopubs.jsonld`)
- [ ] Compound claims split; conditions, hedges, and statistical cautions retained
- [ ] `author_claim` vs `evidence_backed_claim` separated; 9 `quality_flags` populated by script
- [ ] `argument_graph`, `conflict_clusters`, `trust_tier_summary`, `dedup_groups`, `sources`, and `uncertainty` populated
- [ ] `/app/output/result.json`, `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, and `nanopubs.csv` written

## Anomaly codes (`run_status.anomalies`)

`pdf_no_text_layer`, `pdf_parse_failed`, `source_inaccessible`, `chart_unreadable`, `cross_figure_evidence`, `assertion_unsupported`, `claim_evidence_conflict`, `field_missing`, `material_irrelevant`.
