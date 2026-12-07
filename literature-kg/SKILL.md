---
name: conditional-claim-nodes-gated-relations
description: >
  Build a verifiable literature knowledge graph from scientific papers using
  conditional claim nodes, multimodal text/table/figure/formula provenance,
  deterministic entity resolution and temporal concept-drift auditing,
  comparability-gated relations with citation stance, retraction-aware
  incremental updates, natural-language graph querying with multi-hop evidence
  paths, and multi-view exports (JSON, attribute-rich GraphML, W3C JSON-LD,
  anti-hairball Markdown report, and Obsidian+Zotero note). Do not use for
  ungrounded entity dumps or treating name co-occurrence as proven relations.
---

# Conditional Claim Nodes + Comparability-Gated Relations

Method / 方法: 条件化主张节点 + 多模态溯源 + 实体消歧与概念漂移审计 + 可比性门禁关系边 + 增量更新与多视图导出.

Extract research entities and claim-bearing conclusions anchored to exact paper paragraphs, tables, figure captions, and formulas. Separate `author_claim` from `evidence_backed_claim`, guard entity merges against differing physical instances and temporal concept drift, gate cross-paper `outperforms` / `true_contradiction` edges on condition comparability, track `citation_stance` and retraction propagation, answer reader queries with multi-hop evidence paths, and export `result.json` alongside machine-standard and human-readable views.

## Runtime paths & budget

| Role | Official path | Local override (dev) |
|------|---------------|----------------------|
| Skill root | `/skills/weekly-skill` | directory containing this `SKILL.md` |
| Input | `/input/` | `KG_INPUT_DIR` |
| Work | `/app/work` | `KG_WORK_DIR` |
| Output | `/app/output` (`result.json`, `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, `kg_obsidian.md`) | `KG_OUTPUT_DIR` |

- Scripts use **Python 3 stdlib only** (`python3 -B`), offline, with no external dependencies.
- Budget: **64** model requests, **900** seconds, **16,384** tokens/response (including reasoning).
- Write a partial `result.json` early. For large corpora, shard drafts into `/app/work/nodes/*.json` and `/app/work/edges/*.json` (or write compact reading notes and pass `--notes`) and run `scripts/run_checks.py` to execute the full verification, query, and export pipeline in one call.

## Files in this Skill

- `field_dictionary.yaml` — node/edge/alignment/query schema (hybrid core spine + `custom_attributes`, `citation_stance`, `epistemic_profile`, `provenance_detail`, `trust_tier`)
- `vocab/entity_types.yaml` — 8 controlled entity types (`researcher`, `material`, `method`, `task`, `metric`, `conclusion`, `dataset_or_corpus`, `concept_or_theory`) and 4 `node_paradigms`
- `vocab/relation_types.yaml` — 26 controlled relation predicates (including citation-stance and theoretical/methodological predicates), `citation_stance_values`, and `open_to_core_aliases`
- `rules/alignment_and_gates.yaml` — alias merging, `different_physical_instance` / `temporal_concept_drift` guards, comparability dimensions, and retraction propagation rules
- `schemas/output_schema.json` & `templates/result_template.json` — extensible result schema and scaffold
- `scripts/discover_input.py` — enumerates `/input/`, reads `case.json` + `corpus-manifest.json`, extracts primary metadata, `output_contract` keys, and offline PDF tools
- `scripts/segment_paragraphs.py` — indexes `primary-material.json`, `secondary-material.json`, `material.json`, JATS XML (`<p>`, `<table-wrap>`, `<fig>`, `<disp-formula>`), Markdown/text, and PDFs (`--ingest-text`) with `modality` tags
- `scripts/assist_authoring.py` — low-friction helper expanding compact reading notes (`--notes`) into full conditional KG nodes and edges
- `scripts/resolve_entities.py` — mines inline abbreviations (`Full (ABBR)`), normalizes OpenIE predicates onto the controlled spine (`raw_relation_label` preserved), infers `citation_stance`, and flags unlogged aliases, physical-instance mismatches, and temporal concept drift
- `scripts/comparability_gate.py` — evaluates cross-paper comparability gates (node-level scope precedence, chemical formula spacing and SI unit normalization), separating kept edges from `rejected_edges`
- `scripts/verify_provenance.py` — verifies `(source_id, paragraph_id)` ownership, quote grounding, exact `char_span`, `evidence_modality`, reported numerics, and 3-level `trust_tier`
- `scripts/validate_graph.py` — validates provenance, duplicate IDs, self-loops, primary metadata isolation, co-occurrence rejection, forced-merge blocking, and gate legality
- `scripts/incremental_update.py` — ID-preserving incremental graph merge (`--base-graph` + `--delta-nodes`/`--delta-edges`), retraction propagation along dependent edges, and evidence-weighted `conflict_clusters`
- `scripts/query_graph.py` — domain-agnostic natural-language reader query engine with multi-hop `supporting_paths` and automatic fallback query synthesis when a case provides no explicit questions
- `scripts/export_graph.py` — exports `graph_export.json`, attribute-rich GraphML 1.0 (`graph_export.graphml`), W3C `graph_export.jsonld`, anti-hairball `kg_report.md`, and Obsidian+Zotero `kg_obsidian.md`
- `scripts/assemble_result.py` — schema-safe `output_contract` assembly (`--case`, `--extra-fields`), auto-sources from `corpus-manifest.json`, idempotent anomaly handling, and export trigger
- `scripts/validate_result.py` — validates `result.json`, duplicate IDs, provenance status, JSON-LD, and GraphML exports
- `scripts/run_checks.py` — single-command pipeline runner
- `scripts/self_test.py` — automated regression tests

## Hard rules

1. Run `discover_input.py` before assuming filenames. Read `case.json`, `task.md`, `corpus-manifest.json`, `material.json`, `primary-material.json`, `secondary-material.json`, `secondary-publisher.xml`, and any provided PDFs.
2. Root DOI, title, and authors in `case.json` belong to the **primary** paper only; never copy them onto secondary nodes.
3. Preserve native/JATS `paragraph_id`, `<table-wrap id>`, `<fig id>`, and `<disp-formula id>`. When no PDF page numbers exist, set `page="unreported"` on every node and edge — never invent page 1.
4. Keep every substantive node grounded with `source_id`, `paragraph_id`, short verbatim `quote`, `claim_scope`, `author_claim` vs `evidence_backed_claim`, and `confidence`. Never invent unread table/figure/supplement values.
5. Merge aliases only with dual evidence locators under compatible conditions. When two papers share a generic term (`SEI`, `Attention`, `Agent`) across different samples, setups, protocols, or eras (`>= 5` years), keep them separate and record `not_merged` (`different_physical_instance` or `temporal_concept_drift`).
6. Co-occurrence in a sentence or paragraph is never an edge. Mark `citation_stance` on cross-paper links so background citations, baseline uses, extensions, critiques, and refutations stay distinct.
7. Cross-paper `outperforms` and `true_contradiction` candidates must pass `comparability_gate.py`. On gate failure, reject them into `rejected_edges` and record `false_conflict` or `unreported_or_unknowable` while preserving both papers' values.
8. Run at least 3 real reader queries via `query_graph.py` with evidence subgraphs, multi-hop `supporting_paths`, and explicit `unknowable` reporting when evidence is insufficient.
9. Cover all keys declared in `output_contract` (pass `--extra-fields /app/work/contract_fields.json` for custom keys).

## Procedure (Agent)

### Step 1 — Discover inputs, segment multimodal paragraphs, write initial stub

```bash
mkdir -p /app/work/nodes /app/work/edges /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --input-dir /input \
  --partial --reason "initialized_after_discovery" \
  --work-dir /app/work --output-dir /app/output --no-export
```

Read `/app/work/input_manifest.json` and `task.md`. Check `case_id`, `authoritative_documents`, `output_contract_keys`, and any `pdf_parse_failed` anomalies. For scanned PDFs, extract text via runtime `pdf-text` / `pdf-render` / `ocr` into `/app/work/<source_id>.txt` and run:

```bash
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_id> /app/work/<source_id>.txt
```

### Step 2 — Extract conditional claim nodes, edges, and alignments (or write compact `--notes`)

**Option A — Full extraction:** Write `/app/work/nodes_draft.json` (or sharded `/app/work/nodes/*.json`), `/app/work/edges_draft.json` (or `/app/work/edges/*.json`), and `/app/work/alignment_log.json` following `field_dictionary.yaml`, `vocab/entity_types.yaml`, and `vocab/relation_types.yaml`.

**Option B — Low-friction reading notes:** Write compact notes to `/app/work/reading_notes.json` (`{case_id, sources, notes: [...], relations: [...]}`) and pass `--notes /app/work/reading_notes.json` to `run_checks.py`.

**Incremental update mode (adding new papers to an existing KG):**

```bash
python3 -B /skills/weekly-skill/scripts/incremental_update.py \
  --base-graph /path/to/existing_result.json \
  --delta-nodes /app/work/delta_nodes.json \
  --delta-edges /app/work/delta_edges.json \
  --work-dir /app/work
```

### Step 3 — Run full verification, gating, query, export, and validation pipeline

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json \
  --status success --reason "graph_built_with_queries"
```

*(Pass `--notes`, `--queries-file`, `--extra-fields`, or `--retracted-source <source_id>` when applicable.)*

Inspect `/app/work/provenance_verification.json`, `/app/work/graph_validation.json`, `/app/work/gate_table.json`, and `/app/work/result_validation.json`:
- Fix any `unknown_paragraph_id`, `cross_document_paragraph_mismatch`, `reported_numeric_not_in_paragraph`, `primary_metadata_on_secondary`, or `forced_cross_paper_merge_with_condition_mismatch` error, then re-run `run_checks.py` once.

### Step 4 — Final check

- [ ] `case_id` populated and all `output_contract` keys covered
- [ ] `provenance_verification.ok == true` (`char_span`, `evidence_modality`, `trust_tier` populated)
- [ ] `graph_validation.ok == true` and `result_validation.ok == true`
- [ ] Same generic term across differing setups or eras logged as `not_merged` (never silently collapsed)
- [ ] Gate-illegal `outperforms` / `true_contradiction` moved to `rejected_edges`
- [ ] At least 3 reader queries answered with `supporting_paths` and honest `unknowable` flags
- [ ] `/app/output/result.json`, `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, and `kg_obsidian.md` written
