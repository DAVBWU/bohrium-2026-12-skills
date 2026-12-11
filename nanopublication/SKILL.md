---
name: conditional-verifiable-assertions-quality-checks
description: >
  Extract atomic Nanopublications (Conditional Verifiable Assertions) from
  scientific papers with pre-extraction candidate mining, minimal-sufficiency
  evidence proofs [S/O/#/~], W3C Trusty-URI cryptographic hashes, paragraph-level
  provenance verification, controlled 35-predicate relation vocabulary, nine
  deterministic quality checks, Abstract-vs-Results overclaim auditing,
  argumentation graph, and W3C 4-graph JSON-LD / TriG / Markdown / Obsidian /
  CSV export. Use for Nanopublication generation, assertion decomposition,
  evidence alignment, provenance auditing, and structured export. Do not use
  for multi-document consensus pooling or single-field abstract summaries.
---

# Conditional Verifiable Assertions + Quality Checks (Nanopublication 3.0)

**First action before any extraction:** Read `/input/case.json` (`output_contract`), `/input/task.md`, and any manifest/corpus index verbatim. List every required output filename, exact top-level JSON key in `output_contract`, and authoritative `source_document_id` so no contract field is left `null` or empty.

Method / 方法: 合同先行 + 候选断言与复合句预挖掘 + 条件化可核验原子断言 + 最小充分证据四槽证明与自动裁剪 + 九项零冗余质量核查 + 摘要-正文夸大对照 + W3C Trusty-URI 加密哈希防篡改与四图导出.

## Workflow

### Step 1 — Discover contract, segment paragraphs, extract metadata, and write early stub

```bash
mkdir -p /app/work /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --partial --reason "initialized_after_discovery" \
  --output-dir /app/output --work-dir /app/work --no-export
```

Inspect `/app/work/contract_checklist.json`, `/app/work/claim_candidates.md`, `/app/work/corpus_outline.md`, `/app/work/document_sources.json`, and `/input/task.md`:
- Record `case_id`, every key in `output_contract_details`, `authoritative_source_ids`, and whether any PDF reported `pdf_needs_parse` / `pdf_no_text_layer`. Also check `/app/work/document_sources.json`; if `paper`, `authors`, `year`, or `identifier` is still `"unreported"`, supply a complete top-level `"source"` object in `/app/work/nanopubs_draft.json` (or per-item `"source"`).
- Scan `/app/work/claim_candidates.md` first — it pre-indexes high-yield sentences tagged `QUANT`, `NULL/NEG` (negative/null findings that models often miss), `LIMIT` (method/scope boundaries), `CITE`, and `[SPLIT]` (multi-clause sentences requiring decomposition). Then use `/app/work/corpus_outline.md` and read clean full paper text from `/app/work/indexed_docs/<doc_id>.txt` (each paragraph prefixed with `[§<paragraph_id>]`; never dump raw `/app/work/paragraph_map.json`).
- If a PDF reports `pdf_needs_parse`, extract text via environment `pdf-text`, `pdf-render` (for figures/tables), or `ocr` (if scanned), save to `/app/work/<doc_id>.txt`, and ingest with `segment_paragraphs.py --work-dir /app/work --ingest-text <doc_id> /app/work/<doc_id>.txt` (this regenerates `claim_candidates.md` and `indexed_docs/` automatically).

### Step 2 — Extract atomic nanopublications

Read every supplied paper thoroughly (Results, Methods, Limitations, Abstract, Discussion), checking off key `QUANT`, `NULL/NEG`, `LIMIT`, and `[SPLIT]` items from `/app/work/claim_candidates.md`. **One nanopub = one independently verifiable finding.** Split compound sentences (`and`, `but`, `whereas`, `therefore`) into separate nanopubs; keep exact experimental conditions, sample sizes, statistical non-survival (`did not survive FDR`, `p = 0.27`), negations, and narrow boundaries (`in vitro`, `pilot`, `single-center`).

Write atomic nanopubs to `/app/work/nanopubs_draft.json` (or for long papers, shard 10–15 items per file under `/app/work/nanopubs/sec01.json`, `sec02.json`, ... to stay well within the 16k token cap). Authoring `author_claim`, `evidence_backed_claim`, `claim_overbroad`, `confidence_rationale`, and `source` explicitly ensures calibrated, paper-grounded quality (while `run_checks.py` automatically computes `locator.page`, `relation_direction`, `epistemic_profile`, `discourse_role`, `assertion_paradigm`, `sufficiency_proof`, `trusty_uri`, and active-only `quality_flags` without dead-weight boilerplate):

```json
{
  "source": {
    "paper": "<exact paper title>",
    "authors": "<authors>",
    "year": "<year>",
    "version": "<journal/preprint version or unreported>",
    "identifier": "<DOI/PMID/arXiv or unreported>"
  },
  "nanopubs": [
    {
      "nanopub_id": "<case_id>:np001",
      "author_claim": "<author wording, preserving hedges/negations>",
      "evidence_backed_claim": "<strictly what minimal_evidence supports>",
      "claim_scope": "<population/sample, method, metric, boundary>",
      "claim_overbroad": { "value": "no", "reason": "<why author wording fits or exceeds cited evidence>" },
      "subject": "<concise subject entity/intervention>",
      "relation_type": "<one of the 35 controlled predicates below>",
      "object": "<concise object outcome/metric>",
      "minimal_evidence": "<verbatim excerpt <= 350 chars copied from paragraph_id>",
      "source_document_id": "<exact authoritative doc id>",
      "paragraph_id": "<exact native/JATS/PDF paragraph_id from [§...]>",
      "statement_type": "own_finding",
      "evidence_type": "direct_evidence",
      "confidence": "reported",
      "confidence_rationale": "<specific statistical/experimental justification grounded in cited paragraph>"
    }
  ]
}
```

Additional fields whenever relevant:
- Per-item `source` (required when a corpus contains multiple papers so each item binds its exact paper metadata).
- `figure_or_table`, `formula_or_equation`, `page`, `links` (`[{"target_nanopub_id": "...", "link_type": "supported_by|contradicts|limits"}]`), `premise`, `interpretive_frame`.

**Controlled 35-predicate `relation_type` list** (pick directly; common verb synonyms like `reduces`/`enhances`/`shows` are also auto-canonicalized while preserving `raw_relation_type`):
- Empirical & directional: `increases`, `decreases`, `causes`, `caused_by`, `improves`, `inhibits`, `activates`, `outperforms`, `underperforms`, `treats`, `predicts`, `depends_on`
- Association & comparison: `associated_with`, `correlates_with`, `compares`, `contrasts_with`
- Reporting, measurement & provenance: `reports`, `reported_by`, `measures`, `measured_by`, `cites`, `supports`, `supported_by`, `contradicts`, `derived_from`
- Structural: `contains`, `part_of`, `has_part`, `located_in`
- Theoretical, methodological & humanities: `argues_for`, `critiques`, `proposes_framework`, `reinterprets`, `demonstrates_limitation_of`
- Fallback only: `unknown`

Extraction rules:
- Distinguish `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `evidence_type` (`direct_evidence` | `inferred`), and `confidence` (`reported` | `inferred` | `unreported` | `insufficient`). Never label `inferred` as `reported`.
- Copy `minimal_evidence` verbatim from the cited `paragraph_id` (`<= 350` chars, single claim only). If a reported cohort size (`n=...`) appears in Methods rather than Results, still cite the Results paragraph (`verify_provenance.py` checks same-document Methods paragraphs automatically and attaches `method_anchors`).
- Retain all flagged nanopubs and near-duplicate members; never silently drop them.
- *(Alternative shortcut: for compact reading notes `{claim, evidence, source_document_id, paragraph_id}`, pass `--notes /app/work/reading_notes.json` to `run_checks.py`.)*

### Step 3 — Populate task-specific `output_contract` fields

Inspect `output_contract_details` in `/app/work/contract_checklist.json`.
- Always write grounded, evidence-cited values for **task-specific keys** (such as `answer`, `conclusion`, `synthesis`, `comparison_table`, or domain-specific fields asked by `/input/case.json` or `/input/task.md`) into `/app/work/contract_fields.json`.
- Structural container keys (`nanopublications`, `assertions`, `claims`, `evidence`, `quality_checks`, `dedup`, `graph`, `conflicts`, `summary`, `status`, `verification`, `uncertainties`, `exports`) are automatically populated by `assemble_result.py` (which also falls back to evidence-grounded claims for `answer`/`conclusion`/`synthesis` if omitted, so no contract key is ever left `null`).

### Step 4 — Run full deterministic normalization, verification, graph, assembly, and 5 exports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs_draft.json \
  --case /input/case.json \
  --extra-fields /app/work/contract_fields.json \
  --work-dir /app/work --output-dir /app/output \
  --status success --reason "completed_conditional_verifiable_assertions"
```

*(Pass `--nanopubs /app/work/nanopubs` when sharding into multiple files; omit `--extra-fields` if `/app/work/contract_fields.json` is not needed; pass `--case-id <id>` if only `task.md` exists without `case.json`; for unreadable charts, missing supplements, or scanned PDFs, write structured anomalies to `/app/work/anomalies.json` and pass `--anomalies-json /app/work/anomalies.json --status partial` or `--status unknowable`.)*

### Step 5 — Inspect verification ledger, sufficiency proof, and repair once if needed

Inspect `verification`, `sufficiency_summary`, `abstract_vs_results_audit`, `trusty_uri_integrity`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json`, plus stdout `errors_preview` / `warnings_preview` from `validate_result.py` and `/app/work/provenance_verification.json`. Fix any `unfilled_contract_keys`, `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, `compound_not_split`, `missing_slots`, or schema error, then re-run `run_checks.py` once.

## Validation

Every final `/app/output/result.json` embeds a top-level `verification` ledger (also rendered at the top of `/app/output/nanopub_report.md`) checking 7 deterministic criteria:

1. **`contract_coverage`**: 100% of `case.json` `output_contract` required keys are present and non-empty (`empty_or_null_keys == []`); `run_status.case_status` is `"complete"` only when contract coverage passes.
2. **`atomic_assertions_and_schema`**: Every nanopub is atomic (`<= 1200` chars per claim/evidence), uses controlled `vocab/relation_types.yaml`, passes all 9 deterministic quality checks (`quality_check.py`, storing only active hits + `quality_checks_passed`), and has 0 `inferred_as_reported` errors.
3. **`provenance_and_evidence_grounding`**: Every nanopub binds exact `source_document_id`, native `paragraph_id`, verbatim `minimal_evidence` (`char_span` verified against `paragraph_map.json`, with bloated quotes `> 350` chars auto-sliced by `evidence_prover.py`), 4-slot `sufficiency_proof` `[S/O/#/~]`, `method_anchors`, and `trust_tier`.
4. **`numeric_grounding`**: Numeric values (including scientific notation) in `confidence == "reported"` nanopubs match numbers in the cited paragraph (or same-document non-References fallback warning).
5. **`claim_vs_evidence_separation`**: Both `author_claim` and `evidence_backed_claim` are populated; `claim_overbroad`, `hedge_or_context_lost`, `scope_shrinkage_audit`, and cross-section `abstract_vs_results_audit` are audited explicitly.
6. **`source_metadata_and_dedup_audit`**: Real paper title, authors, year, version, identifier recorded in `sources` (zero all-`"unreported"` phantom records); near-duplicates grouped in `dedup_groups`; `argument_graph` (with `orphan_inferences`) and `conflict_clusters` built.
7. **`w3c_exports_and_uncertainty`**: `/app/output/result.json`, W3C Trusty-URI `nanopubs.jsonld` (`http://purl.org/np/RA...` verified post-export by `trusty_uri.py` and `validate_result.py`), `nanopubs.trig`, `nanopub_report.md` (with `sampling_audit`, scope-shrinkage & Abstract-vs-Results tables, and assertion cards), `nanopub_obsidian.md`, and `nanopubs.csv` written with explicit `uncertainty` boundaries.

## Failure modes

| Symptom / Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run `run_checks.py`; if unavailable from corpus, record explicit gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Scanned PDF with no text layer (`pdf_no_text_layer` / `pdf_parse_failed`) | Run environment `ocr` / `pdf-render` and `--ingest-text`; if unreadable, `assemble_result.py` automatically surfaces `parse_status="partial"`, keep `status="partial"` and clear `human_handoff`. |
| Unreadable figure/table or missing supplement (`chart_unreadable` / `cross_figure_evidence`) | Do NOT invent numbers; set `confidence="unreported"` or `"insufficient"`, record anomaly in `/app/work/anomalies.json` (`--anomalies-json` + `--status partial`), and state what is missing in `confidence_rationale` and `uncertainty`. |
| Missing `case.json` (only `task.md` present) | Pass `--case-id <id_from_task_md>` to `run_checks.py` and satisfy all requirements in `task.md`. |
| Overbroad author wording vs narrow evidence (`claim_overbroad=yes`) | Preserve author text in `author_claim`, restrict `evidence_backed_claim` to actual data, set `claim_overbroad.value="yes"` with reason. |
| Hedging / statistical non-survival / negation (`did not survive FDR`, `p = 0.27`) | Keep exact hedge/negation inside both `author_claim` and `evidence_backed_claim`; never strip caveats into unqualified causal claims. |
| Near-duplicate assertions across Abstract and Results | Keep all assertions with distinct locators; let `dedup_merge.py` link them in `dedup_groups` without deleting members. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- **Paths**: Input `/input/` (`NANOPUB_INPUT_DIR`) · Work `/app/work` (`NANOPUB_WORK_DIR`) · Output `/app/output` (`NANOPUB_OUTPUT_DIR`)
- **Execution budget**: **64** model requests · **900** seconds · **16,384** tokens/response (including reasoning) · **Python 3 stdlib only** (`python3 -B`), offline.
- Anomaly codes (`run_status.anomalies`): `pdf_no_text_layer`, `pdf_parse_failed`, `source_inaccessible`, `chart_unreadable`, `cross_figure_evidence`, `assertion_unsupported`, `claim_evidence_conflict`, `field_missing`, `material_irrelevant`.
