---
name: conditional-claim-nodes-gated-relations
description: >
  Build a verifiable literature knowledge graph from scientific papers using
  conditional claim nodes, multimodal text/table/figure/formula provenance,
  alias/homonym disambiguation, comparability-gated relations with citation
  stance, ID-preserving incremental updates, multi-hop BFS graph querying,
  and multi-view export (JSON, GraphML, JSON-LD, Markdown audit report,
  Obsidian+Zotero). Do not use for ungrounded entity dumps or treating name
  co-occurrence as proven relations.
---

# Conditional Claim Nodes + Comparability-Gated Relations

**First action before any extraction:** Read `/input/case.json` (`output_contract`), `/input/task.md`, and `/input/corpus-manifest.json` verbatim. Record every required output filename, exact top-level JSON key in `output_contract`, authoritative `source_id`, and every reader question so no contract field is ever left `null` or empty.

Method / 方法: 合同先行 + 条件化主张节点 + 多模态与 XML 公式核对 + 实体消歧与防误合 + 可比性门禁关系边 + 保号增量更新 + 多跳查询与八项自动核验.

## Workflow

### Step 1 — Discover contract, segment multimodal corpus, generate reading outline & early stub

```bash
mkdir -p /app/work /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --input-dir /input --partial --reason "initialized_after_discovery" \
  --work-dir /app/work --output-dir /app/output --no-export
```

Inspect `/app/work/contract_checklist.json`, `/app/work/corpus_outline.md`, `/app/work/xml_crosscheck.json` (if XML exists), and `/input/task.md`:
- Scan `corpus_outline.md` first to locate every paper's DOI/title/authors, every section, table, figure caption, and XML formula/subscript flag; then read the full paragraph text in `/app/work/paragraph_map.json` or material JSON for all substantive sections (do not rely solely on truncated outline previews!).
- Root DOI, title, and authors in `case.json` belong to the **primary** paper ONLY; never copy them onto secondary nodes.
- When `has_pdf == false` (JATS/JSON corpus without PDF pages), set `page: "unreported"` on all nodes and edges — never fabricate page 1. When `has_pdf == true`, preserve real 1-indexed PDF page numbers (auto-hydrated from `paragraph_map.json` when omitted).
- If a PDF reports `pdf_parse_failed` / `pdf_needs_parse`, extract text via environment `pdf-text` / `pdf-render` / `ocr` into `/app/work/<source_id>.txt` and run `segment_paragraphs.py --work-dir /app/work --ingest-text <source_id> /app/work/<source_id>.txt` (automatically updates `corpus_outline.md` and clears resolved PDF anomalies).

### Step 2 — Extract conditional claim nodes, gated edges, and cross-paper alignments

Read every supplied paper thoroughly (including tables, figure captions, XML formula/subscript cross-checks, and Discussion/Limitations). Write into `/app/work/`:

1. **`/app/work/nodes_draft.json`** (`{"nodes": [...]}`):
   - Cover all core entity types (`vocab/entity_types.yaml`: `researcher`, `material`, `method`, `task`, `metric`, `conclusion`, `dataset_or_corpus`, `concept_or_theory`) across **every** paper in the corpus.
   - Distinguish `statement_type`: extract not only `own_finding`, but also key `citation_of_others` (prior-work baselines/claims cited by authors) and `speculation` (hypotheses/limitations), plus multimodal `table` / `figure_caption` / `formula` nodes where reported.
   - Required fields per node: `node_id`, `entity_type`, `surface_form`, `normalized_label`, `claim_scope` (explicit sample/electrode/electrolyte/protocol/dataset/metric conditions), `author_claim`, `evidence_backed_claim`, `statement_type`, `source_id`, `paragraph_id` (exact native/JATS ID), `page` (`"unreported"` if no PDF), short verbatim `quote`, and `confidence` (`reported` | `inferred` | `unreported`).
   - Do **not** repeat boilerplate `source_metadata` on every node — `resolve_entities.py` automatically hydrates each node's `source_metadata` strictly from `corpus-manifest.json` by exact `source_id`, hydrates real PDF `page` and default edge `direction`, collapses verified same-paper alias duplicates, and computes `epistemic_profile` and `content_hash`.
   - Never put literal `"unreported"` as a node or edge `quote` — cite the nearest relevant verbatim sentence or title/header snippet instead.
   - Never infer unprovided figure pixels, supplementary files, or raw clinical/experimental measurements; log within-source tensions explicitly via `contradicts` edges and `/app/work/uncertainty.json`.
2. **`/app/work/edges_draft.json`** (`{"edges": [...]}`):
   - Assert only relations directly backed by text, table, caption, or formula evidence — co-occurrence is never an edge.
   - Use core controlled predicates from `vocab/relation_types.yaml`: `uses`, `compares`, `outperforms`, `supports`, `contradicts`, `true_contradiction`, `restates_or_replicates`, `special_case`, `false_conflict`, `citation_distortion`, `unreported_or_unknowable`, `measures`, `observes`, `reports`, `composed_of`, `formed_at`, `evaluated_on`, `extends_method`, `proposes_framework`, `critiques`, `refutes`, `background_cites`, `demonstrates_limitation_of`, `concept_evolves_from`, `supersedes`, `alias_of`.
   - Mark cross-paper `outperforms`, `true_contradiction`, or `compares` candidates with `needs_gate: true` and explicit `applicable_conditions` (`{"left": {...}, "right": {...}}`) so `comparability_gate.py` verifies comparability and moves illegal comparisons to `rejected_edges`.
3. **`/app/work/alignment_log.json`** (`{"alignment_log": [...]}`):
   - Merge aliases (`decision: "merged"`) ONLY with dual evidence locators under compatible conditions (typically within-paper full-form ↔ abbreviation).
   - Log cross-paper same-term candidates with differing physical samples, electrodes, electrolytes, datasets, protocols, or eras (`>= 5` years) as `decision: "not_merged"` with clear rationale.

Compact draft format reference (minimum required fields):
```json
// nodes_draft.json -> {"nodes": [{"node_id":"n1","entity_type":"method","surface_form":"...","normalized_label":"...","claim_scope":{"protocol":"..."},"author_claim":"...","evidence_backed_claim":"...","statement_type":"own_finding","source_id":"<sid>","paragraph_id":"<pid>","quote":"<verbatim>","confidence":"reported"}]}
// edges_draft.json -> {"edges": [{"edge_id":"e1","subject_id":"n1","object_id":"n2","relation_type":"measures","evidence_strength":"direct_evidence","source_id":"<sid>","paragraph_id":"<pid>","quote":"<verbatim>","confidence":"reported"}]}
// alignment_log.json -> {"alignment_log": [{"alignment_id":"a1","decision":"not_merged","left_node_id":"n1","right_node_id":"n2","left_surface":"...","right_surface":"...","rationale":"...","evidence_locators":[{"source_id":"<sid>","paragraph_id":"<pid>","quote":"..."}]}]}
```

*(For large 3+ paper sets, you may write per-paper shards into `/app/work/nodes/*.json` and `/app/work/edges/*.json`, or pass compact `--notes /app/work/reading_notes.json` to `run_checks.py`. When updating an existing graph with new papers, `incremental_update.py` automatically logs preserved base IDs vs added secondary-paper IDs, alignments, and conflicts in `incremental_update_log`.)*

### Step 3 — Author grounded reader queries and explicit `output_contract` fields

1. **`/app/work/query_results.json`** (`{"queries": [...]}`):
   - Answer **at least 3** substantive queries (covering every question in `case.json` / `task.md`, alias/distinction verification, cross-paper evidence comparison, and at least one explicit `result_status: "unknowable"` boundary query where conditions fail or raw pixels/supplements are absent; see reusable patterns in `templates/query_templates.json`).
   - Each query entry: `query_id`, `question`, `result_status` (`answered` | `partial` | `unknowable`), plain-language `answer_summary`, `subgraph_node_ids`, `subgraph_edge_ids`, `evidence[{source_id, paragraph_id, quote}]`, and `unknowns`.
   - `run_checks.py` validates your `subgraph_node_ids`/`subgraph_edge_ids`, attaches genuine multi-hop BFS `supporting_paths`, and supplements up to `>= 3` queries if fewer were drafted.
2. **`/app/work/contract_fields.json`** (whenever `contract_checklist.json` lists custom top-level keys):
   - Populate every custom key required by `case.json`'s `output_contract` with verified, grounded values. `assemble_result.py` automatically loads `/app/work/contract_fields.json` and mirrors common alias keys (`entities`, `relations`, `graph`, `query_results`, `alignments`, `evidence`, `summary`, `status`, `verification`, `uncertainties`).

### Step 4 — Run full deterministic pipeline, verification ledger, incremental log, and exports

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json \
  --extra-fields /app/work/contract_fields.json \
  --status success --reason "graph_built_verified_and_exported"
```

*(Omit `--extra-fields` if `/app/work/contract_fields.json` was not needed; pass `--case-id <id>` if only `task.md` exists without `case.json`.)*

### Step 5 — Inspect verification ledger and fix any failing check once

Check `verification`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json` (plus `/app/work/graph_validation.json`, `/app/work/provenance_verification.json`, and `/app/work/result_validation.json`). Fix any failing item (`unfilled_contract_keys`, `dangling_subject`/`dangling_object`, `primary_metadata_on_secondary`, `cooccurrence_as_direct_edge`, `forced_cross_paper_merge_with_condition_mismatch`, `cross_document_paragraph_mismatch`, or `reported_numeric_not_in_paragraph`), then re-run `run_checks.py` once.

## Validation

Every final `/app/output/result.json` emits a top-level `verification` ledger (also rendered at the top of `/app/output/kg_report.md`) auditing 8 deterministic checks:

1. **`contract_coverage`**: 100% of `case.json` `output_contract` required keys are present and non-empty (`empty_or_null_keys == []`); `run_status.case_status` is `"complete"` only when contract coverage, graph validation, and provenance all pass.
2. **`provenance_locators`**: Every substantive node and edge has exact `source_id`, native/JATS `paragraph_id`, and verbatim `quote` (`missing_provenance == 0`).
3. **`quote_grounding`**: Quotes are verified against `paragraph_map.json` with exact `char_span` offsets and `evidence_modality` (`text`, `table`, `figure_caption`, `formula`).
4. **`numeric_grounding`**: Reported numeric values in `confidence == "reported"` nodes match numbers in the cited document/paragraph (never infer numbers from unread pixels or supplements).
5. **`primary_secondary_metadata_isolation`**: Root/primary DOI, title, and authors never leak onto secondary nodes (`primary_metadata_on_secondary == 0`).
6. **`no_invented_pdf_pages`**: When `has_pdf == false`, 0 nodes or edges invent PDF page numbers (`page == "unreported"`); when `has_pdf == true`, real 1-indexed page numbers are retained.
7. **`comparability_gate_and_alignment_legality`**: 0 co-occurrence edges, 0 dangling endpoints, 0 gate-illegal `outperforms`/`true_contradiction` in kept `edges` (moved to `rejected_edges`), 0 forced cross-paper merges across mismatched setups/eras, and ID-preserving `incremental_update_log` emitted on multi-paper runs.
8. **`reader_query_coverage_and_uncertainty`**: `>= 3` answered queries with genuine multi-hop BFS `supporting_paths` and explicit `uncertainty` / `unknowable` boundary declarations, plus valid exports (`result.json`, `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, `kg_obsidian.md`).

## Failure modes

| Symptom / Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run `run_checks.py`; if truly unavailable from corpus, state explicit gap in `uncertainty` and keep `case_status="incomplete"`/`"blocked"`. |
| Scanned PDF with no text layer (`pdf_parse_failed`) | Run environment `ocr`/`pdf-render` and `--ingest-text`; if still unreadable, log `pdf_parse_failed`, set `parse_status="partial"`, `status="partial"`, and `human_handoff`. |
| Linearized formulas/subscripts in JSON vs `secondary-publisher.xml` | Check `/app/work/xml_crosscheck.json` and `corpus_outline.md` to verify exact chemical formulas, exponents, and subscripts against original XML markup. |
| Missing `case.json` (only `task.md` present) | Pass `--case-id <id_from_task_md>` to `run_checks.py` and follow every output requirement in `task.md`. |
| Same generic term across papers with different setups/eras | Keep distinct nodes and log `decision: "not_merged"` in `alignment_log.json` with differing dimensions and dual locators. |
| Cross-paper `outperforms` / `true_contradiction` with incompatible conditions | Set `needs_gate: true` so `comparability_gate.py` moves it to `rejected_edges` and records the gate failure in `uncertainty` & `conflict_clusters`. |
| Underlying figure pixels, supplements, or clinical raw data absent | Do not infer missing numbers; mark query `result_status: "unknowable"` and record data-availability limit in `unknowns` and `uncertainty`. |
| Within-source tension or incomplete reporting (`源内冲突`) | Preserve both conflicting claims with distinct locators inside the same `source_id` and link via `contradicts` / `uncertainty` without smoothing over. |
| Only one document or duplicate formats of the same paper | Do not claim cross-paper evidence; document single-source limitation in `uncertainty`. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- **Paths**: Input `/input/` (`KG_INPUT_DIR`) · Work `/app/work` (`KG_WORK_DIR`) · Output `/app/output` (`KG_OUTPUT_DIR`)
- **Execution budget**: **64** model requests · **900** seconds · **16,384** tokens/response (including reasoning) · **Python 3 stdlib only** (`python3 -B`), offline.
- Start from `corpus_outline.md` + `contract_checklist.json`, keep node/edge drafts lean (scripts compute `source_metadata`, `epistemic_profile`, `citation_stance`, `trust_tier`, `char_span`, `conflict_clusters`, `incremental_update_log`, `verification`, and all 5 exports), and reserve turns for high-recall reading and precise query answers.
