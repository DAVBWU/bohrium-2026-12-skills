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

**First action:** Read `/input/comparison-workorder.json` and/or `/input/case.json` (`output_contract`) and `/input/task.md` verbatim. Record every required output filename, top-level JSON key, authoritative `source_document_id`, extra comparability dimension, and comparison question so no contract key is left `null` or empty.

## Workflow

### Step 1 — Discover contract, segment paragraphs, and write early stub

```bash
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-render
```

*(Scripts automatically load the merged `case.json` + `comparison-workorder.json` from `/app/work/merged_workorder.json`; pass `--workorder <path>` only if overriding.)*

Inspect **only** the compact reader files (never print or dump raw `/app/work/paragraph_map.json`):
1. `/app/work/contract_checklist.json` (required keys, `case_id`, questions, extra gate dimensions)
2. `/app/work/doc_index.json` (authoritative `source_document_id`, paragraph counts, parse anomalies, and automatic `hygiene_alerts` for duplicate paper versions or potential off-topic outliers)
3. `/input/task.md` (if present)
4. Per-paper clean indexed text in `/app/work/indexed_docs/<doc_id>.txt` (each paragraph prefixed with `[§<paragraph_id>]`, with section/page metadata outside brackets)

- **Corpus hygiene alerts (`doc_index.json`):** If `same_study_multi_version` flags a preprint + journal pair of the same study, keep the recommended canonical version (pass `--anomaly duplicate_paper_version:<old>=><new>`) so the same study is never double-counted as `true_agreement`. If `potential_off_topic_document` appears, inspect and exclude truly irrelevant papers (`--anomaly off_topic_document_excluded:<doc_id>`).

- **PDFs (`pdf_needs_runtime_parse` / `pdf_low_text_density_possible_scan`):** Run environment `pdf-text` / `pdf-render` / `ocr` on the PDF, save to `/app/work/<doc_id>.txt`, and ingest via `segment_paragraphs.py --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt`.
- **Fewer than 2 relevant corpus documents:** Set `--status refused` (or `unknowable`), state why in `--reason`, write `result.json`, and stop.

### Step 2 — Extract Level-1 common-field shards per paper

Using `field_dictionary.yaml`, read each `/app/work/indexed_docs/<doc_id>.txt` and write one JSON shard per paper into `/app/work/extractions/<source_document_id>.json`:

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
      "paragraph_id": "<exact native paragraph_id from [§...]>",
      "quote_or_locator": "<short verbatim quote from that paragraph>",
      "confidence": "reported"
    }
  ]
}
```

Extraction rules:
- Cover `object`, `data`, `method`, `condition`, `metric`, `conclusion`, `limitation`, plus `author_claim`, `evidence_backed_claim`, `claim_scope`, and `claim_overbroad` (`yes` | `no` | `unknowable` + `reason`).
- Include short normalized `comparable_key` (or `condition.protocol_key` / `data.sample_population_key`) for `protocol`, `sample_population`, `material`, `pollutant`, `budget`, `dataset_version`, and all workorder `extra_gate_dimensions`.
- **Arm discipline:** Keep `arm_id="default"` unless the comparison questions explicitly separate multiple experimental arms/metrics within one paper (limit to `<= 3` named arms per paper so pairwise gates stay compact). When named arms are used, reference `doc_id#arm_id` in `conditional_consensus[].document_ids`, while keeping base `doc_id` in `evidence[].source_document_id`.
- Never tag converted or calculated numbers as `reported` — mark them `inferred`.

Run Level-1 checkpoint (gates + provenance diagnostics):

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --work-dir /app/work --output-dir /app/output \
  --status partial --reason "level1_extractions_and_gates_done"
```

Inspect `/app/work/provenance_verification.json`, `/app/work/gates_summary.json`, and `/app/work/subset_synthesis.json` (never dump raw `/app/work/comparability_gates.json`). Use `comparable_subsets` (maximal comparable cliques + unit-aligned within-subset summaries + exclusion witnesses) and `conflict_taxonomy` (`unit_scale_artifact`, `single_reporting_gap`, `single_factor_design_divergence`, `multi_factor_confounded`, `matched_condition_true_contradiction`) to inform Step 3. Fix any `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, or `direction_strength_audit` caveat once; do not loop on non-blocking warnings for same-document Methods fallback (`numeric_in_other_same_doc_paragraph`), figure/table locators, or unindexed PDFs.

### Step 3 — Draft question-scoped conditional consensus & custom contract fields

1. Write `/app/work/consensus_draft.json` (`{"conditional_consensus": [...]}`) covering **every** question in `contract_checklist.json`:

| Class | Meaning |
|---|---|
| `true_agreement` | Required gates pass AND `>= 2` docs align |
| `false_conflict` | Surface disagreement BUT required gates fail / unreported |
| `true_contradiction` | Required gates pass AND `>= 2` docs conflict (never on failed or `both_unreported` required dims) |
| `citation_distortion` | Later paper skews/overstates earlier paper (must cite locators in **both** papers) |
| `unreported_or_unknowable` | Insufficient evidence; explicitly state what is missing |

Required fields per entry: `question_id`, `classification`, `gate_status`, `required_gate_dimensions`, `document_ids` (`>= 2` distinct base docs for cross-doc classes; use `doc_id#arm_id` if paper uses named arms), `author_claim_layer`, `evidence_backed_layer`, `explanation`, and `evidence[{source_document_id, paragraph_id, quote_or_locator}]`.

2. If `contract_checklist.json` lists custom top-level keys in `output_contract`, write grounded values to `/app/work/contract_fields.json`. `assemble_result.py` loads `/app/work/contract_fields.json` automatically and refreshes semantic aliases (`matrix`, `comparison_table`, `method_matrix`, `gates`, `comparable_subsets`, `conflicts`, `consensus`, `evidence_cards`, `answers`, `summary`, `answer`, `conclusion`, `evidence`, `sampling_audit`, `status`, `verification`, `uncertainties`, `exports`).

### Step 4 — Verify, assemble final `result.json`, and render reports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --consensus /app/work/consensus_draft.json \
  --extra-fields /app/work/contract_fields.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "Concise summary derived strictly from verified matrix, gates, and conditional consensus."
```

*(Omit `--extra-fields` if unneeded; pass `--case-id <id>` if only `task.md` exists; add `--anomaly code:detail` and `--human-handoff "..."` whenever corpus anomalies or blocked parses occur; add `--synthesis /app/work/proposed_pools.json` to test candidate numeric pooling against anti-pooling rules.)*

### Step 5 — Inspect verification ledger and fix any failing check once

Check `verification`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json` plus `/app/work/consensus_validation.json`. If `run_checks.py` exits non-zero or `unfilled_contract_keys` is non-empty, fix only the flagged items and re-run `run_checks.py` once.

## Validation

`/app/output/result.json` embeds a 7-check `verification` ledger (also rendered at the top of `/app/output/comparison_report.md`):
1. **`contract_coverage`**: All `output_contract` keys populated (`empty_or_null_keys == []`).
2. **`multi_document_matrix_schema`**: `>= 2` distinct base documents, 0 matrix schema errors.
3. **`provenance_and_quote_grounding`**: Native `paragraph_id` & quotes verified against `paragraph_map.json`, 0 hard provenance errors.
4. **`numeric_grounding`**: All `confidence == "reported"` numerics verified against cited paragraphs (including scientific notation & APA decimals).
5. **`comparability_gates_and_no_illegal_pooling`**: Pairwise gates + `conflict_attributions` computed across default + workorder dimensions; `anti_pooling_violations == 0`.
6. **`question_scoped_consensus_legality`**: All workorder questions covered; `true_agreement` / `true_contradiction` pass every `required_gate_dimensions`; `citation_distortion` cites both papers; 0 hard consensus errors.
7. **`claim_audit_and_report_exports`**: Over-broad claims collected in `claim_overbroad_audit`, uncertainties declared, and `result.json`, `comparison_report.md`, `comparison_matrix.csv` written.

## Failure modes

| Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run; if absent from corpus, log gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Fewer than 2 relevant documents | Refuse comparison (`--status refused` or `unknowable`), explain in `--reason`, write `result.json`. |
| Off-topic / irrelevant paper in corpus | Exclude it from cross-doc claims, pass `--anomaly off_topic_document_excluded:<doc_id>`, and explain exclusion in `synthesis_notes`. |
| Duplicate versions of same paper (preprint vs journal) | Deduplicate to the latest / peer-reviewed version so one study is never double-counted as `true_agreement`; pass `--anomaly duplicate_paper_version:<old>=><new>`. |
| Unreadable / scanned PDF (`pdf_needs_runtime_parse`) | Run `pdf-text`/`pdf-render`/`ocr` + `--ingest-text`; if still unreadable, mark unread cells `unreported`, pass `--status partial --anomaly pdf_parse_failed:<doc_id> --human-handoff "..."`. |
| Missing JSON workorder (only `task.md`) | Pass `--case-id <id_from_task_md>` and answer every question/key in `task.md`. |
| Different dyes, datasets, budgets, or protocols | Keep failed gates; classify as `false_conflict` (never `true_contradiction` and never pool/rank). |
| `both_unreported` on a required gate dimension | Classify as `unreported_or_unknowable` or remove genuinely irrelevant dimensions from `required_gate_dimensions`. |
| Single-paper over-broad claim (`claim_overbroad=yes`) | Record `author_claim` + `evidence_backed_claim`; let `assemble_result.py` collect into `claim_overbroad_audit`. |
| `citation_distortion` citing only the later paper | Locate and cite the exact original paragraph in the earlier paper so dual-document evidence exists. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` · **Input**: `/input/` (`MULTIDOC_INPUT_DIR`) · **Work**: `/app/work` (`MULTIDOC_WORK_DIR`) · **Output**: `/app/output` (`MULTIDOC_OUTPUT_DIR`)
- **Budget**: **64** requests · **900s** · **16,384** tokens/response · **Python 3 stdlib only** (`python3 -B`), offline.
- **Incremental paper addition:** When adding new papers to an existing `/app/output/result.json` without re-extracting prior papers, run `scripts/incremental_update.py --existing-result /app/output/result.json --add-extractions <new_shard.json> --work-dir /app/work --output-dir /app/output`.
- Read `/app/work/indexed_docs/<doc_id>.txt` instead of raw `paragraph_map.json`; shard 5–10 papers as one file per paper in `/app/work/extractions/`; run `scripts/run_checks.py` for single-command gates, maximal comparable cliques, conflict taxonomy, provenance/direction verification, stratified sampling audit, assembly, and report rendering.
