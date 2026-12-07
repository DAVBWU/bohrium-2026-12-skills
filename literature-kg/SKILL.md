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

Method / 方法: 条件化主张节点 + 多模态溯源 + 实体消歧 + 可比性门禁关系边 + 查询与多视图导出.

Build a literature knowledge graph where every node is a conditional, evidence-backed research object anchored to exact paper paragraphs, tables, figure captions, or formulas, and every edge is a typed, directed relation with applicable conditions and evidence strength. Run `scripts/run_checks.py` once to audit entity resolution and OpenIE normalization, enforce cross-paper comparability gates, verify provenance (`char_span`, `evidence_modality`, `trust_tier`), validate graph legality, aggregate conflicts, answer/enrich reader queries, and export `/app/output/result.json` plus `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, and `kg_obsidian.md`.

## Runtime paths & budget

- Skill root: `/skills/weekly-skill` (local dev: directory containing this `SKILL.md`)
- Input: `/input/` (`KG_INPUT_DIR`) | Work: `/app/work` (`KG_WORK_DIR`) | Output: `/app/output` (`KG_OUTPUT_DIR`)
- Python 3 stdlib only (`python3 -B`), offline. Budget: **64** requests, **900s**, **16,384** tokens/response.
- **Keep extraction focused on core fields**: write core node/edge/alignment fields only; scripts automatically compute `citation_stance`, `epistemic_profile`, `provenance_detail`, `trust_tier`, `conflict_clusters`, and all 5 exports.

## Hard rules

1. Run `discover_input.py` and read `case.json`, `task.md`, `corpus-manifest.json`, `material.json`, `primary-material.json`, `secondary-material.json`, `secondary-publisher.xml`, and any PDFs.
2. Root DOI, title, and authors in `case.json` belong to the **primary** paper ONLY; never copy them onto secondary nodes.
3. Preserve exact `source_id` and native/JATS `paragraph_id` (`<p>`, `<table-wrap>`, `<fig>`, `<disp-formula>`). When no PDF pages exist, set `page="unreported"` on all nodes and edges — never invent page 1.
4. Every substantive node needs `entity_type` (`vocab/entity_types.yaml`: `researcher`, `material`, `method`, `task`, `metric`, `conclusion`, `dataset_or_corpus`, `concept_or_theory`), `surface_form`, `normalized_label`, `claim_scope`, `author_claim` vs `evidence_backed_claim`, `statement_type`, `source_id`, `paragraph_id`, short verbatim `quote`, `source_metadata`, and `confidence`. Never invent unread figure/table/supplement values.
5. Merge aliases ONLY with dual evidence locators under compatible conditions. Same generic term across papers with different samples, electrodes, electrolytes, datasets, protocols, or eras (`>= 5` years) MUST remain distinct nodes logged as `not_merged` with rationale.
6. Co-occurrence in a sentence or paragraph is never an edge. Use controlled predicates from `vocab/relation_types.yaml`; mark cross-paper `outperforms` / `true_contradiction` / `compares` candidates with `needs_gate: true` and `applicable_conditions` so `comparability_gate.py` enforces condition comparability and moves illegal candidates to `rejected_edges`.
7. Deliver at least **3** real reader queries (`queries`) grounded in graph nodes/edges with verbatim quotes, multi-hop `supporting_paths`, and explicit `result_status="unknowable"` whenever conditions fail or evidence is missing. Write clear, plain-language answers.
8. Cover all keys declared in `output_contract` (write custom keys to `/app/work/contract_fields.json` and pass `--extra-fields`).

## Procedure (Agent)

### Step 1 — Discover inputs, segment multimodal paragraphs, write early stub

```bash
mkdir -p /app/work/nodes /app/work/edges /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/assemble_result.py \
  --case /input/case.json --input-dir /input --partial --reason "initialized_after_discovery" \
  --work-dir /app/work --output-dir /app/output --no-export
```

Read `/app/work/input_manifest.json`, `case.json`, `task.md`, and `/app/work/paragraph_map.json`. For PDFs lacking extracted text, use runtime `pdf-text` / `pdf-render` / `ocr` and ingest via `segment_paragraphs.py --work-dir /app/work --ingest-text <source_id> /app/work/<source_id>.txt`.

### Step 2 — Extract conditional claim nodes, edges, alignments, and query answers

Write into `/app/work/`:
- `nodes_draft.json` (`{"nodes": [...]}` — or shard into `/app/work/nodes/*.json` for large corpora)
- `edges_draft.json` (`{"edges": [...]}` — or shard into `/app/work/edges/*.json`)
- `alignment_log.json` (`{"alignment_log": [...]}` recording both `merged` within-paper aliases and `not_merged` cross-paper distinctions)
- **Recommended for highest answer quality:** Write `/app/work/query_results.json` (`{"queries": [{"query_id", "question", "result_status", "answer_summary", "subgraph_node_ids", "subgraph_edge_ids", "evidence", "unknowns"}]}`) answering all questions in `case.json` / `task.md` directly from the papers and graph. (`run_checks.py` preserves Agent-authored queries and automatically adds `supporting_paths`; if omitted, `query_graph.py` answers automatically.)

*(Optional helpers: pass `--notes /app/work/reading_notes.json` for compact note expansion, or run `scripts/incremental_update.py --base-graph <prev.json> --delta-nodes <new.json> --delta-edges <new.json>` for ID-preserving incremental updates.)*

### Step 3 — Run full verification, gating, query enrichment, assembly, and exports in one call

```bash
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json \
  --status success --reason "graph_built_with_queries"
```

Review `/app/work/graph_validation.json`, `/app/work/gate_table.json`, `/app/work/provenance_verification.json`, and `/app/work/result_validation.json`. Fix any `dangling_subject`, `dangling_object`, `primary_metadata_on_secondary`, `cooccurrence_as_direct_edge`, or `forced_cross_paper_merge_with_condition_mismatch` error, then re-run `run_checks.py` once.

### Step 4 — Final check

- [ ] `graph_validation.ok == true` and `result_validation.ok == true` (0 errors)
- [ ] All `output_contract` keys populated; primary DOI/title/authors never copied onto secondary nodes
- [ ] Same generic term across differing setups/eras logged as `not_merged`; gate-illegal `outperforms`/`true_contradiction` in `rejected_edges`
- [ ] At least 3 reader queries answered with evidence, `supporting_paths`, and honest `unknowable` status where undecidable
- [ ] `/app/output/result.json`, `graph_export.json`, `graph_export.graphml`, `graph_export.jsonld`, `kg_report.md`, and `kg_obsidian.md` written
