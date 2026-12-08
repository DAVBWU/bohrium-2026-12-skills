---
name: conditional-verifiable-assertions-quality-checks
description: >
  Extract atomic Nanopublications (Conditional Verifiable Assertions) from
  scientific papers with minimal evidence binding, paragraph-level provenance
  verification, controlled relation vocabulary, nine deterministic quality
  checks, near-duplicate grouping, paper argumentation graph, and W3C 4-graph
  JSON-LD / TriG / Markdown / Obsidian / CSV export. Use for Nanopublication
  generation, assertion decomposition, evidence alignment, provenance auditing,
  and structured export. Do not use for multi-document consensus pooling or
  single-field abstract summaries.
---

# Conditional Verifiable Assertions + Quality Checks

**First action before any extraction:** Read `/input/case.json` (`output_contract`), `/input/task.md`, and any manifest/corpus index verbatim. List every required output filename, exact top-level JSON key in `output_contract`, and authoritative `source_document_id` so no contract field is ever left `null` or empty.

Method / 方法: 合同先行 + 条件化可核验原子断言 + 九项质量检查 + 原文字符级回查 + 七项核验账本与 W3C 四图导出.

## Workflow

### Step 1 — Discover contract, segment paragraphs, and write early stub

```bash
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-export
```

Inspect `/app/work/contract_checklist.json`, `/app/work/input_manifest.json`, `/input/task.md`, and `/app/work/paragraph_map.json`:
- Record `case_id`, all `output_contract_details` keys, `authoritative_source_ids`, and `has_pdf`.
- If a PDF reports `pdf_needs_parse`, extract text via environment `pdf-text`, `pdf-render` (for figures/tables), or `ocr` (if scanned), save to `/app/work/<doc_id>.txt`, and ingest with `segment_paragraphs.py --work-dir /app/work --ingest-text <doc_id> /app/work/<doc_id>.txt`.

### Step 2 — Extract atomic nanopublications (shard by section for long papers)

Read every supplied paper thoroughly (Results, Methods, Limitations, Abstract, Discussion). **One nanopub = one independently verifiable finding.** Split compound sentences (`and`, `but`, `whereas`, `therefore`) into separate nanopubs and retain experimental conditions, sample sizes, statistical non-survival (`did not survive FDR`, `p = 0.27`), negations, and narrow boundaries (`in vitro`, `pilot`, `single-center`).

Write atomic nanopubs to `/app/work/nanopubs/sec01.json`, `sec02.json`, ... (10–15 items per shard to stay well within the 16k token cap) or `/app/work/nanopubs_draft.json`:

```json
{
  "nanopubs": [
    {
      "nanopub_id": "<case_id>:np001",
      "author_claim": "...",
      "evidence_backed_claim": "...",
      "claim_scope": "sample, method, metric, boundary",
      "claim_overbroad": { "value": "no", "reason": "..." },
      "statement_type": "own_finding",
      "subject": "...",
      "object": "...",
      "relation_type": "increases",
      "relation_direction": "subject_to_object",
      "minimal_evidence": "<short verbatim excerpt <= 350 chars from cited paragraph>",
      "evidence_type": "direct_evidence",
      "locator": {
        "source_document_id": "<exact authoritative id>",
        "paragraph_id": "<exact native/JATS id>",
        "page": "unreported",
        "figure_or_table": "unreported",
        "formula_or_equation": "unreported"
      },
      "source": {
        "paper": "...",
        "authors": "...",
        "year": "...",
        "version": "unreported",
        "identifier": "DOI/PMID/arXiv or unreported"
      },
      "confidence": "reported",
      "confidence_rationale": "...",
      "quality_flags": []
    }
  ]
}
```

Rules during extraction:
- Always fill both `author_claim` (author wording) and `evidence_backed_claim` (strictly what cited evidence supports).
- Distinguish `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `evidence_type` (`direct_evidence` | `inferred`), and `confidence` (`reported` | `inferred` | `unreported` | `insufficient`). Never label `inferred` as `reported`.
- Pick `relation_type` from `vocab/relation_types.yaml` (35 domain-agnostic predicates or `unknown`).
- Keep all flagged nanopubs and near-duplicate members; never silently drop them.
- *(Optional shortcut: for compact reading notes `{claim, evidence, source_document_id, paragraph_id}`, pass `--notes /app/work/reading_notes.json` to `run_checks.py`.)*

### Step 3 — Populate custom `output_contract` fields (if declared)

If `contract_checklist.json` lists custom top-level keys beyond standard nanopub fields, write grounded values to `/app/work/contract_fields.json`. `assemble_result.py` automatically loads `/app/work/contract_fields.json` and mirrors common alias keys (`nanopublications`, `assertions`, `claims`, `evidence`, `quality_checks`, `dedup`, `graph`, `conflicts`, `summary`, `status`, `verification`, `uncertainties`, `exports`).

### Step 4 — Run full deterministic verification, dedup, argument graph, assembly, and 5 exports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --extra-fields /app/work/contract_fields.json \
  --work-dir /app/work --output-dir /app/output \
  --status success --reason "completed_conditional_verifiable_assertions"
```

*(Omit `--extra-fields` if `/app/work/contract_fields.json` is unnecessary; pass `--case-id <id>` if only `task.md` exists without `case.json`.)*

### Step 5 — Inspect verification ledger and repair any failing check once

Inspect `verification`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json`, plus `/app/work/validation_report.json` and `/app/work/provenance_verification.json`. Fix any `unfilled_contract_keys`, `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, `compound_not_split`, `evidence_not_minimal`, or schema validation error, then re-run `run_checks.py` once.

## Validation

Every final `/app/output/result.json` embeds a top-level `verification` ledger (also rendered at the top of `/app/output/nanopub_report.md`) checking 7 deterministic criteria:

1. **`contract_coverage`**: 100% of `case.json` `output_contract` required keys are present and non-empty (`empty_or_null_keys == []`); `run_status.case_status` is `"complete"` only when contract coverage passes.
2. **`atomic_assertions_and_schema`**: Every nanopub is atomic (`<= 1200` chars per claim/evidence), uses controlled `vocab/relation_types.yaml`, passes all 9 deterministic quality checks (`quality_check.py`), and has 0 `inferred_as_reported` errors.
3. **`provenance_and_evidence_grounding`**: Every nanopub binds exact `source_document_id`, native `paragraph_id`, verbatim `minimal_evidence` (`char_span` verified against `paragraph_map.json`), `method_anchors`, and `trust_tier`.
4. **`numeric_grounding`**: Numeric values in `confidence == "reported"` nanopubs match numbers in the cited paragraph.
5. **`claim_vs_evidence_separation`**: Both `author_claim` and `evidence_backed_claim` are populated; `claim_overbroad` and `hedge_or_context_lost` are audited explicitly.
6. **`source_metadata_and_dedup_audit`**: Paper title, authors, year, version, identifier recorded in `sources`; near-duplicates grouped in `dedup_groups`; `argument_graph` (with `orphan_inferences`) and `conflict_clusters` built.
7. **`w3c_exports_and_uncertainty`**: `/app/output/result.json`, `nanopubs.jsonld` (W3C 4-graph validated), `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, and `nanopubs.csv` written with explicit `uncertainty` boundaries.

## Failure modes

| Symptom / Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run `run_checks.py`; if unavailable from corpus, record explicit gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Scanned PDF with no text layer (`pdf_no_text_layer` / `pdf_parse_failed`) | Run environment `ocr` / `pdf-render` and `--ingest-text`; if unreadable, log anomaly in `run_status.anomalies`, set `parse_status="partial"`, `status="partial"`, and clear `human_handoff`. |
| Unreadable figure/table or missing supplement (`chart_unreadable` / `cross_figure_evidence`) | Do NOT invent numbers; set `confidence="unreported"` or `"insufficient"`, state what is missing in `confidence_rationale` and `uncertainty`. |
| Missing `case.json` (only `task.md` present) | Pass `--case-id <id_from_task_md>` to `run_checks.py` and satisfy all requirements in `task.md`. |
| Overbroad author wording vs narrow evidence (`claim_overbroad=yes`) | Preserve author text in `author_claim`, restrict `evidence_backed_claim` to actual data, set `claim_overbroad.value="yes"` with reason. |
| Hedging / statistical non-survival / negation (`did not survive FDR`, `p = 0.27`) | Keep exact hedge/negation inside both `author_claim` and `evidence_backed_claim`; never strip caveats into unqualified causal claims. |
| Near-duplicate assertions across Abstract and Results | Keep all assertions with distinct locators; let `dedup_merge.py` link them in `dedup_groups` without deleting members. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- **Paths**: Input `/input/` (`NANOPUB_INPUT_DIR`) · Work `/app/work` (`NANOPUB_WORK_DIR`) · Output `/app/output` (`NANOPUB_OUTPUT_DIR`)
- **Execution budget**: **64** model requests · **900** seconds · **16,384** tokens/response (including reasoning) · **Python 3 stdlib only** (`python3 -B`), offline.
- Keep extraction focused on core fields — scripts automatically compute `content_hash`, `epistemic_profile`, `discourse_role`, `assertion_paradigm`, `trust_tier`, `provenance_detail`, `argument_graph`, `conflict_clusters`, `verification`, and all 5 exports.
- Anomaly codes (`run_status.anomalies`): `pdf_no_text_layer`, `pdf_parse_failed`, `source_inaccessible`, `chart_unreadable`, `cross_figure_evidence`, `assertion_unsupported`, `claim_evidence_conflict`, `field_missing`, `material_irrelevant`.
