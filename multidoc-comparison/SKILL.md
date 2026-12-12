---
name: two-level-alignment-conditional-consensus
description: >
  Compare and synthesize 2+ research papers using a pre-extraction
  Cross-Document Alignment Radar, automated in-corpus Citation-Fidelity &
  Telephone-Game Hedge-Decay Audit, XML table/formula fidelity with
  auto-hydrated page/modality provenance, ultra-compact Paper Card extraction,
  corpus-grounded acronym & unit comparability gates, Bron-Kerbosch maximal
  comparable cliques with matched-condition magnitude contradiction detection,
  Leave-One-Out (LOO) sensitivity & small-study skew diagnostics,
  counterfactual harmonization barriers, Mermaid topology, an actionable
  4-priority Experimental Resolution Blueprint, and conditional consensus
  (true_agreement, false_conflict, true_contradiction, citation_distortion,
  unreported_or_unknowable). Use when building a comparison matrix with exact
  source_document_id and paragraph_id, checking comparability before any
  pooling, auditing cross-paper citation fidelity, or generating reusable
  cross-document evidence cards. Do not use for single-paper summaries or
  side-by-side abstracts without gates.
---

# Two-Level Alignment + Conditional Consensus (Multidoc 5.0)

**First action:** Read `/input/comparison-workorder.json` and/or `/input/case.json` (`output_contract`) and `/input/task.md` verbatim. Record every required output filename, top-level JSON key, authoritative `source_document_id`, extra comparability dimension, and comparison question so no contract key is left `null` or empty.

## Fast 4-Step Workflow

### Step 1 — Discover contract, segment corpus, and inspect Alignment Radar

```bash
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-render
```

*(Scripts automatically load the merged `case.json` + `comparison-workorder.json` from `/app/work/merged_workorder.json`; pass `--workorder <path>` only if overriding.)*

Inspect **only** the compact reader files (never dump raw `/app/work/paragraph_map.json`):
1. `/app/work/contract_checklist.json` (required keys, `case_id`, questions, extra gate dimensions)
2. `/app/work/alignment_radar.md` (`<= 6 KB` pre-extraction map: learned corpus acronyms, early cross-paper unit/condition divergences, automated in-corpus **Citation-Fidelity Radar** pairing `citing §pid -> cited §pid`, workorder question-to-paragraph map, and per-paper `QUANT`/`NULL/NEG`/`LIMIT`/`COND/METH` cues!)
3. `/app/work/doc_index.json` (authoritative `source_document_id`, parse anomalies, and `hygiene_alerts` for duplicate paper versions or off-topic outliers)
4. Clean per-paper text in `/app/work/indexed_docs/<doc_id>.txt` (each paragraph prefixed with `[§<paragraph_id>]`)

- **Corpus hygiene alerts (`doc_index.json`):** If `same_study_multi_version` flags a preprint + journal pair of the same study, keep the canonical version (`--anomaly duplicate_paper_version:<old>=><new>`) so one study is never double-counted as `true_agreement`. If `potential_off_topic_document` appears, exclude truly irrelevant papers (`--anomaly off_topic_document_excluded:<doc_id>`).
- **PDFs (`pdf_needs_runtime_parse` / `pdf_low_text_density_possible_scan`):** Run environment `pdf-text` / `pdf-render` / `ocr`, save to `/app/work/<doc_id>.txt`, and ingest via `segment_paragraphs.py --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt` (automatically refreshes `alignment_radar.md` and `indexed_docs/`).
- **Fewer than 2 relevant documents:** Set `--status refused` (or `unknowable`), state why in `--reason`, write `result.json`, and stop.

### Step 2 — Extract Level-1 common-field shards per paper (Ultra-Compact Paper Card preferred)

Using `field_dictionary.yaml` and `/app/work/alignment_radar.md`, read each `/app/work/indexed_docs/<doc_id>.txt` (JATS XML tables are already formatted as pipe-delimited Markdown rows with `<sup>`/`<sub>` preserved) and write **one compact Paper Card JSON per paper** into `/app/work/extractions/<source_document_id>.json`:

```json
{
  "source_document_id": "<exact authoritative id>",
  "fields": {
    "object.object_name": ["photocatalytic_dye_removal", "<pid>", "<short verbatim quote>"],
    "data.sample_size": [120, "<pid>", "<short verbatim quote>"],
    "condition.protocol": {"v": "UV 365nm, 60 min", "key": "uv365|60min", "pid": "<pid>", "q": "<quote>"},
    "metric.metric_value": {"v": 95, "u": "%", "pid": "<pid>", "q": "<quote>", "def": "exact operationalization"},
    "conclusion.conclusion_direction": ["positive", "<pid>", "<quote>"],
    "author_claim": ["<claim as stated>", "<pid>", "<quote>"],
    "evidence_backed_claim": ["<bounded claim>", "<pid>", "<quote>"],
    "claim_scope": ["<boundary conditions>", "<pid>", "<quote>"],
    "claim_overbroad": {"v": "no", "pid": "<pid>", "q": "<quote>", "reason": "scope matches tested data"}
  }
}
```

*(Shorthand `[value, pid, quote]` auto-sets `confidence="reported"` or `"unreported"` when `value` is `null`; pass 4th item `"inferred"` or a dict `{"v","u","pid","q","key","def","conf"}` when needed. For multi-arm papers, add `"arms": [{"arm_id": "armA", "fields": {...}}]`. Legacy full `{"cells": [...]}` shards remain 100% supported. `assemble_result.py` automatically hydrates real PDF `page`, `section`, and `evidence_modality` from `paragraph_map.json` — never fabricate PDF page numbers.)*

Extraction rules:
- Cover all 7 field groups (`object`, `data`, `method`, `condition`, `metric`, `conclusion`, `limitation`), plus `author_claim`, `evidence_backed_claim`, `claim_scope`, and `claim_overbroad` (`yes` | `no` | `unknowable` + `reason`). Pay special attention to `NULL/NEG` and `LIMIT` cues in `alignment_radar.md` so non-significant findings and boundary limits are never dropped.
- Include short normalized `comparable_key` (or `condition.protocol_key` / `data.sample_population_key`) for `protocol`, `sample_population`, `material`, `pollutant`, `budget`, `dataset_version`, and all workorder `extra_gate_dimensions`. *(Corpus-defined acronyms such as `Methylene blue (MB)` <-> `MB` and convertible SI/concentration/time/temperature units such as `0.1 g/L` <-> `100 mg/L` are also auto-aligned transparently by `comparability_gate.py`.)*
- **Arm discipline:** Keep `arm_id="default"` unless the comparison questions explicitly separate multiple experimental arms/metrics within one paper (`<= 3` named arms per paper). When named arms are used, reference `doc_id#arm_id` in `conditional_consensus[].document_ids` while keeping base `doc_id` in `evidence[].source_document_id`.
- Never tag converted or calculated numbers as `reported` — mark them `inferred`.

### Step 3 — Draft question-scoped conditional consensus & custom contract fields

1. Write `/app/work/consensus_draft.json` (`{"conditional_consensus": [...]}`) covering **every** question in `contract_checklist.json`, checking all **Citation-Fidelity Radar** alerts in `alignment_radar.md`:

| Class | Meaning |
|---|---|
| `true_agreement` | Required gates pass AND `>= 2` docs align |
| `false_conflict` | Surface disagreement BUT required gates fail / unreported |
| `true_contradiction` | Required gates pass AND `>= 2` docs conflict (never on failed or `both_unreported` required dims) |
| `citation_distortion` | Later paper skews/overstates earlier paper (must cite locators in **both** papers; check `alignment_radar.md`!) |
| `unreported_or_unknowable` | Insufficient evidence; explicitly state what is missing |

Required fields per entry: `question_id`, `classification`, `gate_status`, `required_gate_dimensions`, `document_ids` (`>= 2` distinct base docs for cross-doc classes; use `doc_id#arm_id` if paper uses named arms), `author_claim_layer`, `evidence_backed_layer`, `explanation`, and `evidence[{source_document_id, paragraph_id, quote_or_locator}]`.

2. If `contract_checklist.json` lists custom top-level keys in `output_contract`, write grounded values directly into `/app/work/contract_fields.json`. `assemble_result.py` loads it automatically and refreshes semantic aliases (`matrix`, `comparison_table`, `method_matrix`, `gates`, `comparable_subsets`, `conflicts`, `consensus`, `evidence_cards`, `answers`, `summary`, `answer`, `conclusion`, `evidence`, `sampling_audit`, `status`, `verification`, `uncertainties`, `exports`).

### Step 4 — Run single-pass verification, assembly & report rendering (repair once only if needed)

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --consensus /app/work/consensus_draft.json \
  --extra-fields /app/work/contract_fields.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "Concise summary derived strictly from verified matrix, comparable cliques, counterfactual barriers, citation audit, and conditional consensus."
```

*(Omit `--extra-fields` if unneeded; pass `--case-id <id>` if only `task.md` exists; add `--anomaly code:detail` and `--human-handoff "..."` whenever corpus anomalies or blocked parses occur; add `--synthesis /app/work/proposed_pools.json` to test candidate numeric pooling.)*

Inspect stdout (`ok`, `blocking_reasons`, `repair_hints`) and `verification` / `run_status.case_status` in `/app/output/result.json`. If `repair_hints` or `unfilled_contract_keys` reports a real hard error (such as `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, illegal pooling, or consensus gate mismatch), fix only those specific items and re-run `run_checks.py` **once**. Do not waste turns looping on non-blocking warnings (`numeric_in_other_same_doc_paragraph`, figure locators, or unindexed PDFs).

## Validation

`/app/output/result.json` embeds a 7-check `verification` ledger (also rendered at the top of `/app/output/comparison_report.md`):
1. **`contract_coverage`**: All `output_contract` keys populated (`empty_or_null_keys == []`).
2. **`multi_document_matrix_schema`**: `>= 2` distinct base documents, 0 matrix schema errors.
3. **`provenance_and_quote_grounding`**: Native `paragraph_id` & quotes verified against `paragraph_map.json`, 0 hard provenance errors.
4. **`numeric_grounding`**: All `confidence == "reported"` numerics verified against cited paragraphs (including scientific notation, APA decimals, and p-value inequality bounds like `p < 0.01` vs `p = 0.003`).
5. **`comparability_gates_and_no_illegal_pooling`**: Pairwise gates (with corpus acronym & physical-unit equivalence), Bron–Kerbosch `comparable_subsets` with automatic matched-condition **magnitude contradiction detection** and **LOO sensitivity + small-study skew**, counterfactual harmonization barriers, Mermaid comparability topology, 5-class `conflict_taxonomy`, `epistemic_calibration` (intra-paper overclaim + cross-paper hedge decay), and 4-priority `replication_blueprint` computed; `anti_pooling_violations == 0`.
6. **`question_scoped_consensus_legality`**: All workorder questions covered; `true_agreement` / `true_contradiction` pass every `required_gate_dimensions`; `citation_distortion` cites both papers (cross-checked with `citation_fidelity_audit`); 0 hard consensus errors.
7. **`claim_audit_and_report_exports`**: Over-broad claims collected in `claim_overbroad_audit`, uncertainties & `sampling_audit` declared, real PDF `page`/`section`/`evidence_modality` hydrated, and `result.json`, `comparison_report.md`, `evidence_cards.md`, `comparison_matrix.csv` written.

## Failure modes

| Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run once; if absent from corpus, log gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Fewer than 2 relevant documents | Refuse comparison (`--status refused` or `unknowable`), explain in `--reason`, write `result.json`. |
| Off-topic / irrelevant paper in corpus | Exclude it from cross-doc claims, pass `--anomaly off_topic_document_excluded:<doc_id>`, and explain exclusion in `synthesis_notes`. |
| Duplicate versions of same paper (preprint vs journal) | Deduplicate to canonical version (`--anomaly duplicate_paper_version:<old>=><new>`) so one study is never double-counted as `true_agreement`. |
| Unreadable / scanned PDF (`pdf_needs_runtime_parse`) | Run `pdf-text`/`pdf-render`/`ocr` + `--ingest-text`; if still unreadable, mark unread cells `unreported`, pass `--status partial --anomaly pdf_parse_failed:<doc_id> --human-handoff "..."`. |
| Missing JSON workorder (only `task.md`) | Pass `--case-id <id_from_task_md>` and answer every question/key in `task.md`. |
| Different dyes, datasets, budgets, or protocols | Keep failed gates; classify as `false_conflict` (never `true_contradiction` and never pool/rank). |
| `both_unreported` on a required gate dimension | Classify as `unreported_or_unknowable` or remove genuinely irrelevant dimensions from `required_gate_dimensions`. |
| Single-paper over-broad claim (`claim_overbroad=yes`) | Record `author_claim` + `evidence_backed_claim`; let `assemble_result.py` collect into `claim_overbroad_audit`. |
| `citation_distortion` flagged by Alignment Radar | Verify both citing paragraph (`§pid_B`) and original cited paragraph (`§pid_A`), then cite both in `conditional_consensus[].evidence`. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` · **Input**: `/input/` (`MULTIDOC_INPUT_DIR`) · **Work**: `/app/work` (`MULTIDOC_WORK_DIR`) · **Output**: `/app/output` (`MULTIDOC_OUTPUT_DIR`)
- **Budget**: **64** requests · **900s** · **16,384** tokens/response · **Python 3 stdlib only** (`python3 -B`), offline.
- **Incremental paper addition:** When adding new papers to an existing `/app/output/result.json` without re-extracting prior papers, run `scripts/incremental_update.py --existing-result /app/output/result.json --add-extractions <new_shard.json> --work-dir /app/work --output-dir /app/output`.
- Start from `/app/work/alignment_radar.md` + `/app/work/indexed_docs/<doc_id>.txt`, shard per-paper extractions in `/app/work/extractions/`, and execute `scripts/run_checks.py` in a single pass.
