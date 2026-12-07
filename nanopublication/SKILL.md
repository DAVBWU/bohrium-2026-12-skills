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

Method / 方法: 条件化可核验断言 + 九项质量检查 + 原文回查 + W3C 四图与阅读视图导出.

Break every conclusion in the paper into atomic, independently verifiable assertions that retain experimental conditions, sample sizes, statistical cautions, and negations. Bind each assertion to its shortest verbatim evidence snippet, exact paragraph locator, and source metadata. Separate `author_claim` from `evidence_backed_claim`, then run `scripts/run_checks.py` once to evaluate all 9 quality checks, verify provenance (`char_span`, `method_anchors`, `trust_tier`), group near-duplicates, build `argument_graph` and `conflict_clusters`, assemble `/app/output/result.json`, and export `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, and `nanopubs.csv`.

## Runtime paths & budget

- Skill root: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- Input: `/input/` (`NANOPUB_INPUT_DIR`) | Work: `/app/work` (`NANOPUB_WORK_DIR`) | Output: `/app/output` (`NANOPUB_OUTPUT_DIR`)
- Python 3 stdlib only (`python3 -B`), offline. Budget: **64** requests, **900s**, **16,384** tokens/response.
- **Keep extraction focused on core fields**: write ONLY the core fields shown below; scripts automatically compute `content_hash`, `epistemic_profile`, `discourse_role`, `assertion_paradigm`, `trust_tier`, `provenance_detail`, `argument_graph`, `conflict_clusters`, and all 5 exports.

## Hard rules

1. Run `discover_input.py` and read `case.json`, `task.md`, and **all** corpus files (never assume content from titles or labels).
2. Preserve exact authoritative `source_document_id` (or `source_id`) and native `paragraph_id` (JATS `<p id>`, `<table-wrap id>`, `<fig id>`, or `paragraph_map.json`).
3. **One nanopub = one independently verifiable finding.** Split compound sentences (and/but/whereas/therefore) into separate nanopubs. Cover Results, Methods, Limitations, Abstract, and Discussion thoroughly — do not stop after a few findings.
4. Retain conditions, sample sizes, statistical non-survival (`did not survive FDR`, `p = 0.27`), negations, and narrow boundaries (`in vitro`, `pilot`, `single-center`) inside each assertion.
5. Always fill both `author_claim` (author's wording) and `evidence_backed_claim` (what the cited evidence actually supports), plus `claim_scope` and `claim_overbroad` (`{value: yes|no|unknowable, reason}`).
6. Separate `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `evidence_type` (`direct_evidence` | `inferred`), and `confidence` (`reported` | `inferred` | `unreported` | `insufficient`). Never label `inferred` as `reported`.
7. Choose `relation_type` from `vocab/relation_types.yaml` (35 domain-agnostic predicates covering empirical, theoretical, methodological, and humanities scholarship, or `unknown`).
8. Keep `minimal_evidence` short and verbatim (`<= 350` chars, single finding only) from the cited paragraph. Never invent unreadable PDF/figure/table values — mark `unreported`/`insufficient` and log anomalies.
9. Retain all flagged nanopubs and near-duplicate members; never silently drop them.
10. Cover all top-level keys declared in `output_contract` (write custom keys to `/app/work/contract_fields.json` and pass `--extra-fields`).

## Procedure (Agent)

### Step 1 — Discover inputs, segment paragraphs, write early stub

```bash
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-export
```

Read `/app/work/input_manifest.json`, `case.json`, `task.md`, and `/app/work/paragraph_map.json`.

**PDFs:** If a PDF emits `pdf_needs_parse`, extract text using environment `pdf-text`, `pdf-render` (for figures/tables), or `ocr` (if scanned), save to `/app/work/<doc_id>.txt`, and ingest via:
```bash
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --work-dir /app/work --ingest-text <doc_id> /app/work/<doc_id>.txt
```
If extraction still fails, record `pdf_parse_failed` or `chart_unreadable` in `run_status.anomalies`, set `status="partial"`, write `human_handoff`, and emit `result.json`.

### Step 2 — Extract atomic nanopublications (shard by section for long papers)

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

*(Optional shortcut: for compact reading notes `{claim, evidence, source_document_id, paragraph_id}`, pass `--notes /app/work/reading_notes.json` to `run_checks.py`.)*

### Step 3 — Run full verification, dedup, argument graph, assembly, and exports in one call

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success --reason "completed_conditional_verifiable_assertions"
```

*(Pass `--extra-fields /app/work/contract_fields.json` if `case.json` requires custom top-level keys.)*

Review `/app/work/provenance_verification.json`, `/app/work/nanopubs_quality_checked.json`, and `/app/work/validation_report.json`:
- Fix any `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, `compound_not_split`, or `evidence_not_minimal` issue, then re-run `run_checks.py` once.

### Step 4 — Final check

- [ ] `validation_report.ok == true` (0 errors) and all `output_contract` keys covered
- [ ] All major Results, Methods, Limitations, and Discussion findings extracted atomically with verbatim `minimal_evidence`
- [ ] `author_claim` vs `evidence_backed_claim` separated; 9 `quality_flags`, `dedup_groups`, `argument_graph`, `conflict_clusters`, `sources`, and `uncertainty` populated
- [ ] `/app/output/result.json`, `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, and `nanopubs.csv` written

## Anomaly codes (`run_status.anomalies`)

`pdf_no_text_layer`, `pdf_parse_failed`, `source_inaccessible`, `chart_unreadable`, `cross_figure_evidence`, `assertion_unsupported`, `claim_evidence_conflict`, `field_missing`, `material_irrelevant`.
