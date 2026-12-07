# Worked Example (Development Sample)

Two independent CC-BY operando SEI imaging papers (`EXAMPLE-paper-primary` and `EXAMPLE-paper-secondary`) demonstrating multimodal JATS XML/JSON indexing, entity resolution (`merged` within-paper aliases vs `not_merged` across differing electrodes/electrolytes), comparability-gated relations (rejecting an illegal cross-paper `outperforms` edge), provenance verification with `char_span`, natural-language reader queries with multi-hop `supporting_paths`, and 5-format export.

## Included files

- `input/` — `case.json`, `corpus-manifest.json`, `material.json`, `primary-material.json`, `secondary-material.json`, `queries.json`, `task.md` (JATS XML `<p>`/`<table-wrap>`/`<fig>`/`<disp-formula>` ingestion is tested in `scripts/self_test.py`)
- `draft/` — `EXAMPLE_nodes_draft.json`, `EXAMPLE_edges_draft.json`, `EXAMPLE_alignment_log.json`, `EXAMPLE_illegal_cooccurrence_edge.json`
- `output/` — regenerated `EXAMPLE_result.json`, `EXAMPLE_graph_export_graphml.txt`, `EXAMPLE_graph_export_jsonld.json`, `EXAMPLE_kg_report.md`, `EXAMPLE_kg_obsidian.md` (runtime exports write `.graphml` and `.jsonld` directly under `/app/output/`)

## Reproduce locally

From the Skill root:

```bash
python3 -B scripts/self_test.py
```
