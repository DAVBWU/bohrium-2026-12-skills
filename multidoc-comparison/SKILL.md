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

Method / 方法: 两级对齐 + 确定性核验 + 条件化共识.

Follow four concrete steps:
1. **Extract per paper**: Fill the same fields for each paper (with `arm_id` if a paper has multiple metrics or experimental arms) into per-paper JSON shards under `/app/work/extractions/`.
2. **Run comparability gates**: Check unit conversions, normalized keys, pairwise conflict attributions, and anti-pooling rules deterministically.
3. **Verify provenance & consensus**: Check every `source_document_id`, `paragraph_id`, quote, and reported number against `paragraph_map.json`, then validate question-scoped consensus (`true_agreement`, `false_conflict`, `true_contradiction`, `citation_distortion`, `unreported_or_unknowable`).
4. **Assemble & render**: Write `/app/output/result.json` covering all `output_contract` fields, plus readable `/app/output/comparison_report.md` and `/app/output/comparison_matrix.csv`.

## Runtime paths & budget

| Role | Official path | Local override (dev) |
|------|---------------|----------------------|
| Skill root | `/skills/weekly-skill` | directory containing this `SKILL.md` |
| Input | `/input/` | `MULTIDOC_INPUT_DIR` |
| Work | `/app/work` | `MULTIDOC_WORK_DIR` |
| Output | `/app/output` (`result.json`, `comparison_report.md`, `comparison_matrix.csv`) | `MULTIDOC_OUTPUT_DIR` |

- Scripts use **Python 3 stdlib only** (`python3 -B`), no network, no external packages.
- Budget: **64** model requests, **900** seconds, **16,384** tokens/response (incl. reasoning).
- Write an honest partial `result.json` early. Extract one paper per shard on 5–10 paper sets, and use `scripts/run_checks.py` to run all checks and assembly in one command.

## Files in this Skill

- `field_dictionary.yaml` — shared field definitions, `arm_id`, claim fields, normalized keys
- `gate_and_consensus_rules.yaml` — default gates, unit rules, consensus classes, illegality checks
- `schemas/output_schema.json` — extensible result schema (`additionalProperties: true`)
- `templates/result_template.json` — empty result scaffold
- `scripts/discover_input.py` — scans `/input/`, reads authoritative `source_document_id`s, questions, `output_contract` keys, and local PDF tools
- `scripts/segment_paragraphs.py` — parses JATS XML (`<p id>`), nested/multi-doc JSON, Markdown/Text, and PDFs (`--ingest-text`) while preserving native IDs
- `scripts/comparability_gate.py` — multi-arm gates, unit conversion, domain-agnostic `protocol_key` synthesis, `conflict_attributions`, anti-pooling check
- `scripts/verify_provenance.py` — verifies IDs, cross-paper ownership, quotes, and reported numbers against `paragraph_map.json`
- `scripts/validate_consensus.py` — checks question-scoped gates, `both_unreported` blocking, `>= 2` docs, dual-doc `citation_distortion`, and workorder question coverage
- `scripts/assemble_result.py` — schema-safe `output_contract` assembly (`--extra-fields`), idempotent `--merge-existing`, auto-derives `uncertainty`, triggers report/CSV rendering
- `scripts/render_report.py` — writes `comparison_report.md` and `comparison_matrix.csv` from `result.json`
- `scripts/run_checks.py` — runs gates + provenance + consensus + assemble + render in one command
- `scripts/self_test.py` — local regression test suite
- `USAGE.md` — bilingual operator guide
- `examples/` — **EXAMPLE ONLY** synthetic cases (materials + social science)

## Hard rules

1. **Discover first**: Run `discover_input.py` before assuming filenames. Prefer `comparison-workorder.json`; also accept `case.json` + `task.md`. Use the exact `source_document_id` from the workorder/manifest.
2. **Read real files & keep native IDs**: Never infer values from filenames or labels. Preserve native JATS XML / JSON `paragraph_id` verbatim; only use generated IDs when none exist.
3. **Ground every cell & citation**: Every cell and evidence item needs exact `source_document_id`, `paragraph_id`, `quote_or_locator`, and honest `confidence` (`reported` | `inferred` | `unreported`). Never tag converted or calculated numbers as `reported` — `verify_provenance.py` flags missing numbers.
4. **Separate multiple arms/metrics**: When one paper reports multiple experimental arms, datasets, or metrics, set distinct `arm_id` values so cells do not overwrite each other.
5. **Gate before pooling**: Run comparability gates on `task`, `metric`, `units`, `material`, `pollutant`, `budget`, `sample_population`, `protocol`, `dataset_version`, plus all dimensions named by the workorder. Never hardcode a single domain.
6. **No illegal pooling**: Keep all `not_comparable`, `unreported`, and `both_unreported` rows. Never average, pool, or rank across failed gates.
7. **Question-scoped consensus**: List `required_gate_dimensions` for each question and involve `>= 2` distinct documents. `true_agreement` / `true_contradiction` require `comparable` or `comparable_in_subset` on all `required_gate_dimensions` (`both_unreported` on a required dimension blocks elevation). `citation_distortion` must cite locators in **both** papers.
8. **Separate author claims from evidence**: Extract `author_claim`, `evidence_backed_claim`, `claim_scope`, and `claim_overbroad` (`yes` | `no` | `unknowable` + `reason`). Over-broad claims go into `claim_overbroad_audit`, not the five consensus classes.
9. **Cover `output_contract`**: Check `workorder_summary.output_contract_keys`. If the workorder specifies custom top-level keys, write them to `/app/work/contract_fields.json` and pass `--extra-fields`. Never invent official contract field names or silently leave required fields `null`.
10. **Honest failure**: A single-paper summary does not satisfy this task. Never invent missing measurements, PDF text, or benchmark scores.

## Procedure (Agent)

### Step 1 — Discover inputs, segment paragraphs, write early stub

```bash
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --workorder /input/comparison-workorder.json \
  --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-render
```

*(Pass the actual workorder path from `input_manifest.json` if different.)*

Read `/app/work/input_manifest.json` and `task.md` (if present). Note `case_id`, `authoritative_documents`, `comparison_questions`, `output_contract_keys`, `extra_gate_dimensions`, and any `paragraph_map.json` anomalies.

**PDFs:** If a PDF reports `pdf_needs_runtime_parse`, run the environment's `pdf-text` / `pdf-render` / `ocr` tool on the actual file, save text to `/app/work/<doc_id>.txt`, and ingest it:

```bash
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt
```

If reading still fails, log `pdf_parse_failed` or `chart_unreadable` in `run_status.anomalies`, mark unread cells `unreported`, set `human_handoff`, and still emit a partial `result.json`.

**Fewer than 2 corpus documents:** Set `run_status.status=refused` (or `unknowable`), explain why, write `result.json`, and stop.

### Step 2 — Extract per-paper shards (Level-1 alignment)

Using `field_dictionary.yaml`, write one file per paper to `/app/work/extractions/<source_document_id>.json`:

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
      "paragraph_id": "<exact paragraph_id from paragraph_map.json>",
      "quote_or_locator": "<short verbatim quote from that paragraph>",
      "confidence": "reported"
    }
  ]
}
```

Cover `object`, `data`, `method`, `condition`, `metric`, `conclusion`, `limitation`, plus `author_claim`, `evidence_backed_claim`, `claim_scope`, and `claim_overbroad`. Include short normalized `comparable_key` (or `condition.protocol_key` / `data.sample_population_key`) for `protocol` and `sample_population`.

Checkpoint extractions and inspect gates + provenance:

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --workorder /input/comparison-workorder.json \
  --work-dir /app/work --output-dir /app/output \
  --status partial --reason "level1_extractions_and_gates_done"
```

Read `/app/work/provenance_verification.json` and `/app/work/comparability_gates.json`. `verify_provenance.py` emits non-blocking diagnostics: fix any `cross_document_paragraph_mismatch` or `reported_numeric_not_in_paragraph` once, and review `conflict_attributions` and `unit_conversion`. Do not waste turns looping on non-blocking warnings for unindexed PDFs or figure/table locators.

### Step 3 — Draft conditional consensus & custom contract fields

Write `/app/work/consensus_draft.json` (`{"conditional_consensus": [...]}`) covering every question in `workorder.comparison_questions`:

| Class | Meaning |
|-------|---------|
| `true_agreement` | Required gates pass AND `>= 2` docs align |
| `false_conflict` | Surface disagreement BUT required gates fail / unreported |
| `true_contradiction` | Required gates pass AND `>= 2` docs conflict (never on failed or `both_unreported` required dims) |
| `citation_distortion` | Later paper skews/overstates earlier paper (must cite locators in **both** papers) |
| `unreported_or_unknowable` | Insufficient evidence; state what is missing |

Each entry needs: `question_id`, `classification`, `gate_status`, `required_gate_dimensions`, `document_ids`, `author_claim_layer`, `evidence_backed_layer`, `explanation`, and `evidence[{source_document_id, paragraph_id, quote_or_locator}]`.

If the workorder defines custom `output_contract` fields, write them to `/app/work/contract_fields.json`.

### Step 4 — Verify, assemble final `result.json`, and render reports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --workorder /input/comparison-workorder.json \
  --consensus /app/work/consensus_draft.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "Concise summary derived only from matrix, gates, and consensus"
```

*(Add `--extra-fields /app/work/contract_fields.json` if needed, `--case-id <id>` if only `task.md` exists without a JSON workorder, and `--synthesis /app/work/proposed_pools.json` if checking candidate aggregations.)*

If `run_checks.py` returns non-zero (consensus legality or matrix schema error), fix only the flagged entries and re-run once.

### Step 5 — Final check before finish

- [ ] `case_id` exact and all `output_contract` keys populated
- [ ] `provenance_verification.ok == true` (no bad IDs, cross-paper mix-ups, or missing reported numbers)
- [ ] `anti_pooling_violations` empty; no averages/ranks across failed gates
- [ ] `consensus_validation.ok == true` (all workorder questions covered, dual locators on `citation_distortion`)
- [ ] `claim_overbroad_audit` populated for any `claim_overbroad=yes` cells
- [ ] `/app/output/result.json`, `/app/output/comparison_report.md`, and `/app/output/comparison_matrix.csv` written

## Run status values

| status | When |
|--------|------|
| `success` | Required fields extracted, checks passed, contract covered |
| `partial` | Some docs/fields unreadable or incomplete; limits and `human_handoff` stated |
| `unknowable` | Evidence insufficient to decide key questions |
| `refused` | Fewer than 2 corpus documents or prohibited fabrication requested |

## Language

Skill body and canonical JSON field names: **English** primary. Critical rules may be bilingual.
Operator guide `USAGE.md`: Chinese + English.
