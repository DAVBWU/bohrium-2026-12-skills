# Multi-Document Scientific Comparison & Conditional Consensus Skill

**Skill Name:** `two-level-alignment-conditional-consensus`  
**Runtime:** Python 3 standard library only, 100% offline, domain-agnostic.

## Overview

Comparing 2–10 research papers reliably requires separating **comparable evidence** from **incomparable experimental conditions**. This Skill structures multi-paper reading into an auditable workflow combining:

1. **Two-Level Alignment & Deterministic Comparability Gates (`comparability_gate.py`)**  
   Aligns every paper onto a shared field schema (`field_dictionary.yaml`) with exact `(source_document_id, paragraph_id)` provenance and multi-arm (`arm_id`) isolation, then checks comparability across 9 default dimensions (`task`, `metric`, `units`, `material`, `pollutant`, `budget`, `sample_population`, `protocol`, `dataset_version`) plus any workorder-declared dimensions. Compatible SI, temperature, and compute-budget units are converted deterministically with converted values tagged `confidence="inferred"`.
2. **Comparable Clique Partitioning & Within-Subset Safe Quantitative Synthesis (`comparable_subsets.py`)**  
   Rather than forcing an all-or-nothing pooling choice, builds a comparability graph and enumerates maximal comparable cliques via Bron–Kerbosch. Computes unit-aligned descriptive ranges (`min`, `median`, `max`, direction concordance) **only** inside gate-passing cliques, reports minimal-cut exclusion witnesses for non-member papers, and lists cross-clique bridge dimensions where pooling remains forbidden.
3. **Offline Corpus Hygiene Gate (`corpus_hygiene.py`)**  
   Automatically flags multi-version duplicates (e.g., arXiv preprint vs. peer-reviewed journal version via 5-gram containment, DOI, title, and numeric signatures) and off-topic outliers (TF-IDF cosine separation) in `doc_index.json`, and blocks `validate_consensus.py` from double-counting two versions of the same study as independent `true_agreement`.
4. **5-Class Conflict Root-Cause Taxonomy, Direction Calibration & Stratified Spot-Check Audit (`comparable_subsets.py`, `verify_provenance.py`, `incremental_update.py`)**  
   Classifies discordant pairs into actionable root causes (`unit_scale_artifact`, `single_reporting_gap`, `single_factor_design_divergence`, `multi_factor_confounded`, `matched_condition_true_contradiction`, plus `multi_reporting_gap` / `comparable_aligned`), audits `conclusion_direction` against statistical non-significance caveats (`p >= 0.05`, `did not survive FDR`, `in vitro`), exports a 15-item stratified spot-check pack with exact `char_span` offsets, and supports adding new papers via `incremental_update.py` without re-extracting prior papers.

## Quickstart & Verification

```bash
# Run 14-test regression suite
python3 -B scripts/self_test.py

# Run 8-scenario offline 3-way synthetic ablation benchmark
python3 -B scripts/eval_benchmark.py
```

## Directory Layout

- `SKILL.md` — Agent runtime workflow, validation ledger, and failure-mode contract.
- `field_dictionary.yaml` & `gate_and_consensus_rules.yaml` — Reusable domain-agnostic field definitions and gate/consensus rules.
- `schemas/output_schema.json` & `templates/result_template.json` — Extensible output JSON schema and template.
- `scripts/` — Zero-dependency offline Python pipeline (`discover_input.py`, `segment_paragraphs.py`, `corpus_hygiene.py`, `comparability_gate.py`, `comparable_subsets.py`, `verify_provenance.py`, `validate_consensus.py`, `assemble_result.py`, `render_report.py`, `run_checks.py`, `incremental_update.py`, `self_test.py`, `eval_benchmark.py`).
- `examples/` & `examples/transfer_social/` — Two complete synthetic end-to-end examples (materials photocatalysis and social/education intervention transfer).
- `benchmark/synthetic_multidoc_suite.json` — Offline synthetic regression and ablation suite (not official competition tests).

## Scope & Limitations

- Designed for comparing **2+ papers** under shared questions; not for single-paper summaries.
- Runs strictly offline without external web search or OCR binaries; scanned PDFs or embedded figure values rely on runtime `pdf-text` / `pdf-render` / `ocr` tools ingested via `--ingest-text`, with unreadable cells explicitly marked `unreported` and flagged in `run_status.human_handoff`.
