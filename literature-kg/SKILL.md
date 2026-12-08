---
name: conditional-claim-nodes-gated-relations
description: >
  Build a verifiable literature knowledge graph from scientific papers using
  conditional claim nodes, multimodal text/table/figure/formula provenance,
  alias/homonym disambiguation, comparability-gated relations with citation
  stance, incremental updates, natural-language graph querying with multi-hop
  evidence paths, and multi-view export (JSON, GraphML, JSON-LD, Markdown
  report, Obsidian+Zotero). Do not use for ungrounded entity dumps or treating
  name co-occurrence as proven relations.
---

# Conditional Claim Nodes + Comparability-Gated Relations

**First action before any extraction:** Read `/input/case.json` (`output_contract`), `/input/task.md`, and `/input/corpus-manifest.json` verbatim. Record every required output filename, exact top-level JSON key in `output_contract`, authoritative `source_id`, and required query/question so no contract field is ever left `null` or empty.

Method / 方法: 合同先行 + 条件化主张节点 + 多模态原文溯源 + 实体消歧与防误合 + 可比性门禁关系边 + 多跳图谱查询与八项自动核验.

## Workflow

### Step 1 — Discover contract, authoritative sources, and multimodal paragraphs (write early stub)

```bash
mkdir -p /app/work/nodes /app/work/edges /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --input-dir /input --partial --reason "initialized_after_discovery" \
  --work-dir /app/work --output-dir /app/output --no-export
```

Inspect `/app/work/contract_checklist.json`, `/app/work/input_manifest.json`, `/input/task.md`, and `/app/work/paragraph_map.json`:
- Note `case_id`, every key in `output_contract_details`, all `authoritative_source_ids`, `has_pdf`, and all suggested/required queries.
- Root DOI, title, and authors in `case.json` belong to the **primary** paper ONLY; never apply them to secondary nodes.
- When `has_pdf == false` (JATS/JSON corpus without PDF pages), set `page: "unreported"` on all nodes and edges — never fabricate page 1.
- If a PDF reports `pdf_needs_parse`, extract text with environment `pdf-text` / `pdf-render` / `ocr` into `/app/work/<source_id>.txt` and run `segment_paragraphs.py --work-dir /app/work --ingest-text <source_id> /app/work/<source_id>.txt`.

### Step 2 — Extract conditional claim nodes, gated edges, and cross-paper alignments

Read every corpus document thoroughly (`primary-material.json`, `secondary-material.json`, `material.json`, `secondary-publisher.xml`, and any PDFs). Write structured drafts into `/app/work/`:

1. **`/app/work/nodes_draft.json`** (`{"nodes": [...]}` — or shard into `/app/work/nodes/*.json`):
   - Cover all core entity types (`vocab/entity_types.yaml`: `researcher`, `material`, `method`, `task`, `metric`, `conclusion`, `dataset_or_corpus`, `concept_or_theory`) across **every** paper in the corpus.
   - Required fields per node: `node_id`, `entity_type`, `surface_form`, `normalized_label`, `claim_scope` (explicit sample/electrode/electrolyte/protocol/dataset/metric conditions), `author_claim`, `evidence_backed_claim`, `statement_type` (`own_finding` | `citation_of_others` | `speculation`), `source_id`, `paragraph_id` (exact native/JATS ID), `page` (`"unreported"` if no PDF), short verbatim `quote`, and `confidence` (`reported` | `inferred` | `unreported`).
   - `resolve_entities.py` automatically hydrates per-paper `source_metadata` strictly from `corpus-manifest.json` by exact `source_id`, normalizes aliases, and computes `epistemic_profile` and `content_hash`.
2. **`/app/work/edges_draft.json`** (`{"edges": [...]}` — or shard into `/app/work/edges/*.json`):
   - Only assert relations directly supported by text, table, figure caption, or formula evidence — co-occurrence is never an edge.
   - Use controlled predicates from `vocab/relation_types.yaml` (`uses`, `compares`, `outperforms`, `supports`, `contradicts`, `true_contradiction`, `measures`, `observes`, `extends_method`, `critiques`, `cites`, `reports`, etc.).
   - Mark cross-paper `outperforms`, `true_contradiction`, or `compares` candidates with `needs_gate: true` and explicit `applicable_conditions` so `comparability_gate.py` checks comparability and moves illegal comparisons into `rejected_edges`.
3. **`/app/work/alignment_log.json`** (`{"alignment_log": [...]}`):
   - Merge aliases (`decision: "merged"`) ONLY with dual evidence locators under compatible conditions (typically within-paper full-form ↔ abbreviation or explicitly matched objects).
   - Log cross-paper same-term candidates with differing physical samples, electrodes, electrolytes, datasets, protocols, or eras (`>= 5` years) as `decision: "not_merged"` (never force-merge generic terms across papers).

### Step 3 — Author grounded reader queries and explicit `output_contract` fields

1. **`/app/work/query_results.json`** (`{"queries": [...]}`):
   - Answer **at least 3** substantive queries (covering every question in `case.json` / `task.md`, cross-paper evidence lookup, alias/distinction verification, and at least one explicit `result_status: "unknowable"` query where conditions fail or underlying figures/supplements are absent).
   - Each query entry: `query_id`, `question`, `result_status` (`answered` | `partially_answered` | `unknowable`), concise plain-language `answer_summary`, `subgraph_node_ids`, `subgraph_edge_ids`, `evidence[{source_id, paragraph_id, quote}]`, and `unknowns`.
   - `run_checks.py` preserves Agent-authored queries, attaches multi-hop `supporting_paths`, and supplements up to `>= 3` queries if fewer were drafted.
2. **`/app/work/contract_fields.json`** (whenever `contract_checklist.json` lists custom keys beyond standard KG keys):
   - Populate every custom top-level key required by `case.json`'s `output_contract` with verified, grounded values (never leave required keys `null` or empty). `assemble_result.py` automatically loads `/app/work/contract_fields.json` and also mirrors common alias keys (`entities`, `relations`, `graph`, `query_results`, `alignments`, `evidence`, `summary`, `status`, `verification`, `uncertainties`).

### Step 4 — Run full deterministic pipeline, verification ledger, and exports in one call

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json \
  --extra-fields /app/work/contract_fields.json \
  --status success --reason "graph_built_verified_and_exported"
```

*(Omit `--extra-fields` if `/app/work/contract_fields.json` was not needed; pass `--case-id <id>` if only `task.md` exists without `case.json`; pass `--notes /app/work/reading_notes.json` for compact note expansion, or run `scripts/incremental_update.py` for ID-preserving incremental updates.)*

### Step 5 — Inspect verification ledger and fix any failing check once

Check `verification`, `run_status.case_status`, and `output_contract_passthrough` in `/app/output/result.json` (plus `/app/work/graph_validation.json` and `/app/work/result_validation.json`). Fix any failing item (`unfilled_contract_keys`, `dangling_subject`/`dangling_object`, `primary_metadata_on_secondary`, `cooccurrence_as_direct_edge`, `forced_cross_paper_merge_with_condition_mismatch`, `cross_document_paragraph_mismatch`, or `reported_numeric_not_in_paragraph`), then re-run `run_checks.py` once.

## Validation

Every final `/app/output/result.json` emits a top-level `verification` ledger (also rendered at the top of `/app/output/kg_report.md`) auditing 8 deterministic checks:

1. **`contract_coverage`**: 100% of `case.json` `output_contract` required keys are present and non-empty (`empty_or_null_keys == []`); `run_status.case_status` is set to `"complete"` only when contract coverage and graph validation both pass.
2. **`provenance_locators`**: Every substantive node and edge has exact `source_id`, native/JATS `paragraph_id`, and verbatim `quote` (`missing_provenance == 0`).
3. **`quote_grounding`**: Quotes are verified against `paragraph_map.json` with exact `char_span` offsets and `evidence_modality` (`text`, `table`, `figure_caption`, `formula`).
4. **`numeric_grounding`**: Reported numeric values in `confidence == "reported"` nodes/edges match numbers in the cited paragraph (never fabricate numbers from unread pixels or supplements).
5. **`primary_secondary_metadata_isolation`**: Root/primary DOI, title, and authors never leak onto secondary nodes (`primary_metadata_on_secondary == 0`).
6. **`no_invented_pdf_pages`**: When no PDF exists (`has_pdf == false`), 0 nodes or edges invent PDF page numbers (`page == "unreported"`).
7. **`comparability_gate_and_alignment_legality`**: 0 co-occurrence edges, 0 dangling endpoints, 0 gate-illegal `outperforms`/`true_contradiction` in kept `edges` (moved to `rejected_edges`), and 0 forced cross-paper merges across mismatched setups/eras.
8. **`reader_query_coverage_and_uncertainty`**: `>= 3` answered queries with multi-hop `supporting_paths` and explicit `uncertainty` / `unknowable` boundary declarations, plus valid exports (`result.json`, `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, `kg_obsidian.md`).

## Failure modes

| Symptom / Edge Case | Required Action |
|---|---|
| `output_contract` key still in `empty_or_null_keys` | Fill exact key in `/app/work/contract_fields.json` and re-run `run_checks.py`; if truly unavailable from corpus, state explicit `missing_information` reason and set `case_status="incomplete"`/`"blocked"` rather than fake `"complete"`. |
| Scanned PDF with no text layer (`pdf_parse_failed`) | Run environment `ocr`/`pdf-render` and `--ingest-text`; if still unreadable, log `pdf_parse_failed` in `run_status.anomalies`, set `parse_status="partial"`, `status="partial"`, and `human_handoff`. |
| Missing `case.json` (only `task.md` present) | Pass `--case-id <id_from_task_md>` to `run_checks.py` and follow every output requirement in `task.md`. |
| Same generic term across papers with different setups/eras | Keep distinct nodes and log `decision: "not_merged"` in `alignment_log.json` with differing dimensions and dual locators. |
| Cross-paper `outperforms` / `true_contradiction` with incompatible conditions | Set `needs_gate: true` so `comparability_gate.py` moves it to `rejected_edges` and records the gate failure in `uncertainty`. |
| Underlying figure pixels, supplements, or clinical raw data absent | Do not infer missing numbers; mark query `result_status: "unknowable"` and log the gap in `unknowns` and `uncertainty`. |
| Secondary node missing DOI/authors | Do NOT copy primary metadata from `case.json`; let `resolve_entities.py` hydrate strictly from `corpus-manifest.json` by exact `source_id`, or set `"unreported"`. |
| Only one document or duplicate formats of the same paper | Do not claim cross-paper evidence; document single-source limitation in `uncertainty`. |

## Runtime paths & budget

- **Skill root**: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- **Paths**: Input `/input/` (`KG_INPUT_DIR`) · Work `/app/work` (`KG_WORK_DIR`) · Output `/app/output` (`KG_OUTPUT_DIR`)
- **Execution budget**: **64** model requests · **900** seconds · **16,384** tokens/response (including reasoning) · **Python 3 stdlib only** (`python3 -B`), offline.
- Save the early partial stub in Step 1, keep extraction focused on core fields (scripts compute `epistemic_profile`, `citation_stance`, `trust_tier`, `char_span`, `conflict_clusters`, `verification`, and all 5 exports), and reserve turns for accurate reading and query answers.
