---
name: conditional-verifiable-assertions-quality-checks
description: >
  Extract atomic Nanopublications (Conditional Verifiable Assertions) from
  scientific papers with minimal evidence binding, paragraph-level provenance
  verification, controlled relation vocabulary, eight deterministic quality
  checks, near-duplicate grouping, and W3C 4-graph JSON-LD / TriG export. Use
  for Nanopublication generation, assertion decomposition, evidence alignment,
  provenance auditing, and structured export. Do not use for multi-document
  consensus pooling or single-field abstract summaries.
---

# Conditional Verifiable Assertions + Quality Checks

Method / 方法: 条件化可核验断言 + 质量检查 + W3C 四图导出.

Break paper conclusions into atomic assertions that retain experimental conditions and scope. Bind each assertion to its shortest sufficient evidence snippet, exact paragraph locator, and source metadata. Separate `author_claim` from `evidence_backed_claim`, run scripted quality checks, provenance verification, and near-duplicate grouping, then export `result.json` alongside W3C JSON-LD (`nanopubs.jsonld`), RDF TriG (`nanopubs.trig`), Markdown (`nanopub_report.md`), and CSV (`nanopubs.csv`).

## Runtime paths & budget

| Role | Official path | Local override (dev) |
|------|---------------|----------------------|
| Skill root | `/skills/weekly-skill` | directory containing this `SKILL.md` |
| Input | `/input/` | `NANOPUB_INPUT_DIR` |
| Work | `/app/work` | `NANOPUB_WORK_DIR` |
| Output | `/app/output` (`result.json`, `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopubs.csv`) | `NANOPUB_OUTPUT_DIR` |

- Scripts use **Python 3 stdlib only** (`python3 -B`), offline, with no external dependencies.
- Execution budget: **64** model requests, **900** seconds, **16,384** tokens/response (including reasoning).
- Write a partial `result.json` early. For long papers (20+ assertions), split drafts into per-section JSON shards under `/app/work/nanopubs/` and run `scripts/run_checks.py` to execute all checks and exports in one call.

## Files in this Skill

- `field_dictionary.yaml` — nanopub field definitions and claim-layer schema
- `vocab/relation_types.yaml` — controlled relation vocabulary with default directions and inverses
- `rules/quality_checks.yaml` — eight quality-check rules (`overbroad`, `insufficient_evidence`, `wrong_relation`, `subject_mixup`, `missing_source`, `compound_not_split`, `evidence_not_minimal`, `claim_evidence_conflict`)
- `rules/dedup_merge.yaml` — near-duplicate grouping rules (all members retained)
- `schemas/output_schema.json` — extensible result schema (`additionalProperties: true`)
- `templates/result_template.json` — empty result scaffold
- `scripts/discover_input.py` — enumerates `/input/`, reads authoritative `source_document_id`s, `output_contract` keys, and available offline PDF tools
- `scripts/segment_paragraphs.py` — parses JATS XML (`<p id>`, `<table-wrap id>`, `<fig id>`), nested/multi-doc JSON, Markdown/text, and PDFs (`--ingest-text`) while preserving native IDs
- `scripts/quality_check.py` — independent text-level quality checks (numeric p-value parsing, dose conflicts, setting contrast, compound splitting) and SHA-256 `content_hash`
- `scripts/verify_provenance.py` — verifies `(source_document_id, paragraph_id)` ownership, `minimal_evidence` grounding, and reported numerics against `paragraph_map.json`
- `scripts/dedup_merge.py` — groups near-duplicates with polarity guards and marks `primary` vs `duplicate_merged`
- `scripts/assemble_result.py` — schema-safe `output_contract` assembly (`--extra-fields`), idempotent merge, automatic export trigger
- `scripts/export_nanopub.py` — exports W3C 4-graph `nanopubs.jsonld`, RDF 1.1 `nanopubs.trig`, `nanopub_report.md`, and `nanopubs.csv`
- `scripts/validate_result.py` — validates `result.json`, vocabulary membership, duplicate IDs, and `nanopubs.jsonld`
- `scripts/run_checks.py` — runs quality check, provenance verification, dedup, assembly, export, and validation in one command
- `scripts/self_test.py` — automated regression tests
- `USAGE.md` — bilingual operator guide
- `SUBMISSION.md` — submission summary
- `examples/` — synthetic worked example and 20-assertion reference sample

## Hard rules

1. Run `discover_input.py` before assuming filenames. Read `case.json`, `task.md`, and actual corpus bytes.
2. Preserve exact authoritative `source_document_id` from `case.json` / manifest and exact native `paragraph_id` from JATS XML or structured JSON.
3. One nanopub = one independently verifiable finding. Never place a whole abstract or multi-finding conclusion into one assertion field.
4. Keep experimental conditions, negations, and qualifiers inside each atomic assertion.
5. Always fill both `author_claim` and `evidence_backed_claim`, plus `claim_scope` and `claim_overbroad` (`{value: yes|no|unknowable, reason}`).
6. Distinguish `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `evidence_type` (`direct_evidence` | `inferred`), and `confidence` (`reported` | `inferred` | `unreported` | `insufficient`). Never label `inferred` evidence as `reported`.
7. Choose `relation_type` from `vocab/relation_types.yaml` (or `unknown`).
8. Ground every `locator.source_document_id`, `locator.paragraph_id`, `minimal_evidence`, and reported number in `paragraph_map.json`; resolve all errors reported by `verify_provenance.py`.
9. Retain flagged nanopubs and near-duplicate members; never silently drop them.
10. Cover all keys declared in `output_contract`. When custom top-level keys are required by `case.json`, write their values to `/app/work/contract_fields.json` and pass `--extra-fields`.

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

### Step 2 — Extract atomic nanopublications

Using `field_dictionary.yaml` and `vocab/relation_types.yaml`, write atomic nanopubs to `/app/work/nanopubs/sec01.json`, `sec02.json`, ... (or a single `/app/work/nanopubs_draft.json` for short papers):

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

If `case_summary.output_contract_keys` specifies custom top-level keys, write them to `/app/work/contract_fields.json`.

### Step 3 — Run checks, provenance audit, dedup, assembly, and W3C export

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"
```

*(Pass `--extra-fields /app/work/contract_fields.json` when custom contract keys exist.)*

Inspect `/app/work/provenance_verification.json`, `/app/work/nanopubs_quality_checked.json`, and `/app/work/validation_report.json`:
- Fix any `unknown_paragraph_id`, `cross_document_paragraph_mismatch`, or `reported_numeric_not_in_paragraph` error.
- Split any genuine `compound_not_split` assertion into separate atomic nanopubs, trim `evidence_not_minimal` excerpts, and re-run `run_checks.py` once.

### Step 4 — Final check

- [ ] `case_id` populated and all `output_contract` keys covered
- [ ] `provenance_verification.ok == true`
- [ ] `validation_report.ok == true` (0 errors, valid `nanopubs.jsonld`)
- [ ] Compound claims split; conditions and scope retained
- [ ] `author_claim` vs `evidence_backed_claim` separated; `quality_flags` populated by script
- [ ] `dedup_groups`, `sources`, and `uncertainty` populated
- [ ] `/app/output/result.json`, `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, and `nanopubs.csv` written

## Anomaly codes (`run_status.anomalies`)

`pdf_no_text_layer`, `pdf_parse_failed`, `source_inaccessible`, `chart_unreadable`, `cross_figure_evidence`, `assertion_unsupported`, `claim_evidence_conflict`, `field_missing`, `material_irrelevant`.
