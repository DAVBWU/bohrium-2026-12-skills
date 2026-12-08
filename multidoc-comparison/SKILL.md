---
name: two-level-alignment-conditional-consensus
description: >
  Compare and synthesize 2+ research papers using shared field definitions,
  comparability gates, provenance/numeric grounding checks, and conditional
  consensus (true_agreement, false_conflict, true_contradiction,
  citation_distortion, unreported_or_unknowable). Use when building a
  comparison matrix with exact source_document_id and paragraph_id, checking
  task/metric/units/material/pollutant/budget/protocol/sample_population/dataset_version
  (plus workorder dimensions) before any pooling, separating author claims from
  evidence-backed claims, or checking citation accuracy across papers. Do not
  use for single-paper summaries or side-by-side abstracts without gates.
---

# Two-Level Alignment + Conditional Consensus

**First action before any extraction:** Read `/input/comparison-workorder.json` (or `/input/case.json`) `output_contract` and `/input/task.md` verbatim. Record every required output filename, exact top-level JSON key in `output_contract`, authoritative `source_document_id`, extra comparability dimensions, and every comparison question so no contract field is ever left `null` or empty.

Method / 方法: 合同先行 + 两级对齐（共同字段矩阵 + 可比性门禁）+ 确定性原文核验 + 条件化共识与七项核验账本.

## Workflow

### Step 1 — Discover contract, authoritative IDs, segment paragraphs, and write early stub

```bash
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --workorder /input/comparison-workorder.json \
  --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-render
```

*(Pass the actual workorder/case path from `input_manifest.json` if different.)*

Inspect `/app/work/contract_checklist.json`, `/app/work/input_manifest.json`, `/input/task.md`, and `/app/work/paragraph_map.json`:
- Record `case_id`, all `output_contract_details` keys, `authoritative_source_ids`, `comparison_questions`, `extra_gate_dimensions`, and `has_pdf`.
- **PDFs:** If a PDF reports `pdf_needs_runtime_parse`, run environment `pdf-text` / `pdf-render` / `ocr` on the real file, save text to `/app/work/<doc_id>.txt`, and ingest via `segment_paragraphs.py --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt`.
- **Fewer than 2 corpus documents:** Set `run_status.status="refused"` (or `"unknowable"`), explain why in `reason`, write `result.json`, and stop.

### Step 2 — Extract Level-1 common-field shards per paper

Using `field_dictionary.yaml`, read every supplied paper and write one JSON shard per paper into `/app/work/extractions/<source_document_id>.json`:

```json
{
  "source_document_id": "<exact authoritative id>",
  "cells": [
    {
      "arm_id": "default",
      "field_path": "metric.metric_value",
      "value": 95,
      "unit": "%",
      "definition_or_operationalization": "exact definition from paper",
      "paragraph_id": "<exact native paragraph_id from paragraph_map.json>",
      "quote_or_locator": "<short verbatim quote from that paragraph>",
      "confidence": "reported"
    }
  ]
}
```

Extraction rules:
- Cover `object`, `data`, `method`, `condition`, `metric`, `conclusion`, `limitation`, plus `author_claim`, `evidence_backed_claim`, `claim_scope`, and `claim_overbroad` (`yes` | `no` | `unknowable` + `reason`).
- Include short normalized `comparable_key` (or `condition.protocol_key` / `data.sample_population_key`) for `protocol`, `sample_population`, `material`, `pollutant`, `budget`, `dataset_version`, and all `extra_gate_dimensions`.
- Use distinct `arm_id` values when one paper reports multiple experimental arms, datasets, or metrics so cells do not overwrite each other.
- Never tag converted or calculated numbers as `reported` — mark them `inferred`.

Checkpoint extractions and run comparability gates + provenance diagnostics:

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --workorder /input/comparison-workorder.json \
  --work-dir /app/work --output-dir /app/output \
  --status partial --reason "level1_extractions_and_gates_done"
```

Review `/app/work/provenance_verification.json` and `/app/work/comparability_gates.json`. `verify_provenance.py` emits non-blocking diagnostics: fix any `cross_document_paragraph_mismatch` or `reported_numeric_not_in_paragraph` once, inspect `conflict_attributions` and `unit_conversion`, and do not waste turns looping on non-blocking warnings for unindexed PDFs or figure/table locators.

### Step 3 — Draft question-scoped conditional consensus & custom contract fields

1. Write `/app/work/consensus_draft.json` (`{"conditional_consensus": [...]}`) covering **every** question in `contract_checklist.json` / `workorder.comparison_questions`:

| Class | Meaning |
|---|---|
| `true_agreement` | Required gates pass AND `>= 2` docs align |
| `false_conflict` | Surface disagreement BUT required gates fail / unreported |
| `true_contradiction` | Required gates pass AND `>= 2` docs conflict (never on failed or `both_unreported` required dims) |
| `citation_distortion` | Later paper skews/overstates earlier paper (must cite locators in **both** papers) |
| `unreported_or_unknowable` | Insufficient evidence; explicitly state what is missing |

Each entry needs: `question_id`, `classification`, `gate_status`, `required_gate_dimensions`, `document_ids` (`>= 2` distinct base docs for cross-doc classes), `author_claim_layer`, `evidence_backed_layer`, `explanation`, and `evidence[{source_document_id, paragraph_id, quote_or_locator}]`.

2. If `contract_checklist.json` lists custom top-level keys in `output_contract`, write grounded values to `/app/work/contract_fields.json`. `assemble_result.py` automatically loads `/app/work/contract_fields.json` and mirrors common alias keys (`matrix`, `comparison_table`, `gates`, `conflicts`, `consensus`, `answers`, `summary`, `evidence`, `status`, `verification`, `uncertainties`, `exports`).

### Step 4 — Verify, assemble final `result.json`, and render Markdown + CSV reports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --workorder /input/comparison-workorder.json \
  --consensus /app/work/consensus_draft.json \
  --extra-fields /app/work/contract_fields.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "Concise summary derived strictly from verified matrix, gates, and conditional consensus."
```

*(Omit `--extra-fields` if unnecessary; pass `--case-id <id>` if only `task.md` exists without a JSON workorder; add `--synthesis /app/work/proposed_pools.json` if testing candidate aggregations against anti-pooling rules.)*

### Step 5 — Inspect verification ledger and fix any failing check once

Check `verification`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json` plus `/app/work/consensus_validation.json`. If `run_checks.py` returns non-zero (consensus legality or matrix schema error) or `unfilled_contract_keys` is non-empty, fix only the flagged items and re-run `run_checks.py` once.

## Validation

Every final `/app/output/result.json` embeds a top-level `verification` ledger (also rendered at the top of `/app/output/comparison_report.md`) auditing 7 deterministic checks:

1. **`contract_coverage`**: 100% of `output_contract` required keys are present and non-empty (`empty_or_null_keys == []`); `run_status.case_status` is `"complete"` only when contract coverage, matrix schema, and consensus legality all pass.
2. **`multi_document_matrix_schema`**: `>= 2` distinct documents present in `sources` and `comparison_matrix`, with 0 schema errors (`missing_field`, `bad_confidence`, `inferred_as_reported`).
3. **`provenance_and_quote_grounding`**: Exact `source_document_id`, native `paragraph_id`, and verbatim `quote_or_locator` verified against `paragraph_map.json` with 0 cross-paper misattributions.
4. **`numeric_grounding`**: Reported numeric values in `confidence == "reported"` cells match numbers in their cited paragraphs.
5. **`comparability_gates_and_no_illegal_pooling`**: Pairwise comparability gates computed across `task`, `metric`, `units`, `material`, `pollutant`, `budget`, `sample_population`, `protocol`, `dataset_version` (+ workorder dimensions), all `not_comparable`/`unreported`/`both_unreported` rows retained, and `anti_pooling_violations == 0`.
6. **`question_scoped_consensus_legality`**: All workorder questions covered; `true_agreement` / `true_contradiction` pass all `required_gate_dimensions` (blocked by `both_unreported`); `citation_distortion` cites locators in both papers; 0 hard consensus validation errors.
7. **`claim_audit_and_report_exports`**: Over-broad author claims separated into `claim_overbroad_audit`, uncertainties declared, and `/app/output/result.json`, `/app/output/comparison_report.md`, and `/app/output/comparison_matrix.csv` written.

## Failure modes

| Symptom / Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run `run_checks.py`; if unavailable from corpus, state explicit gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Fewer than 2 corpus documents | Refuse single-paper comparison (`status="refused"` or `"unknowable"`), explain clearly, write `result.json`. |
| PDF cannot be auto-extracted (`pdf_needs_runtime_parse`) | Run environment `pdf-text`/`pdf-render`/`ocr` and `--ingest-text`; if still unreadable, log `pdf_parse_failed`/`chart_unreadable`, mark unread cells `unreported`, set `parse_status="partial"`, `status="partial"`, and `human_handoff`. |
| Missing JSON workorder (only `task.md` present) | Pass `--case-id <id_from_task_md>` to `run_checks.py` and satisfy all questions/keys in `task.md`. |
| Surface disagreement across different dyes/datasets/budgets/protocols | Keep failed gates intact; classify as `false_conflict` (never `true_contradiction` and never average/pool/rank across failed gates). |
| `both_unreported` on a required gate dimension | Do NOT elevate to `true_contradiction` or `true_agreement`; classify as `unreported_or_unknowable` or narrow `required_gate_dimensions` only if truly irrelevant. |
| Author claim overstates empirical scope (`claim_overbroad=yes`) | Record both `author_claim` and `evidence_backed_claim`; let `assemble_result.py` collect into `claim_overbroad_audit` rather than conflating with consensus classes. |
| `citation_distortion` citing only the later paper | Locate and cite the exact original paragraph in the cited earlier paper so dual-document locators are present. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- **Paths**: Input `/input/` (`MULTIDOC_INPUT_DIR`) · Work `/app/work` (`MULTIDOC_WORK_DIR`) · Output `/app/output` (`MULTIDOC_OUTPUT_DIR`)
- **Execution budget**: **64** model requests · **900** seconds · **16,384** tokens/response (including reasoning) · **Python 3 stdlib only** (`python3 -B`), offline.
- Write the early partial `result.json` stub in Step 1, shard 5–10 paper sets by one file per paper under `/app/work/extractions/`, and run `scripts/run_checks.py` to execute gates, provenance, consensus validation, assembly, and rendering in one call.
