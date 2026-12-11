# Multi-Document Scientific Comparison & Conditional Consensus Skill (Multidoc 4.0)

**Skill Name:** `two-level-alignment-conditional-consensus` (`v4.0.0`)  
**Runtime:** Python 3 standard library only, 100% offline, domain-agnostic.

## Overview

Comparing 2–10 research papers reliably requires surfacing alignment signals **before** extraction and enforcing strict comparability **after** extraction. Multidoc 4.0 structures multi-paper synthesis into a fast 4-step auditable workflow:

1. **Pre-Extraction Cross-Document Alignment Radar & Citation-Fidelity Audit (`corpus_radar.py`, `segment_paragraphs.py`)**  
   Immediately after segmentation, emits a compact `<= 6 KB` `/app/work/alignment_radar.md` surfacing per-paper `QUANT`/`NULL/NEG`/`LIMIT`/`COND/METH` cues, corpus-defined acronyms (`Methylene blue (MB)`), early unit/condition divergences, workorder question-to-paragraph maps, and an automated **In-Corpus Citation-Fidelity Audit** (`citation_fidelity_audit`) flagging `caveat_erasure`, `polarity_flip`, and `numeric_drift` with dual `(citing_pid -> cited_pid)` locators.
2. **Two-Level Alignment & Acronym/Unit Equivalence Gates (`comparability_gate.py`)**  
   Aligns papers onto a shared field schema (`field_dictionary.yaml`) with exact `(source_document_id, paragraph_id)` provenance and multi-arm (`arm_id`) isolation. Checks 9 default dimensions plus workorder dimensions with transparent corpus-acronym equivalence, conservative scientific aliases, and physical-unit normalization across numeric dimensions (`0.1 g/L` <-> `100 mg/L`, `%` <-> `fraction`, `1 h` <-> `60 min`).
3. **Comparable Cliques, Counterfactual Harmonization Barriers & Mermaid Topology (`comparable_subsets.py`, `render_report.py`)**  
   Enumerates maximal comparable cliques via Bron–Kerbosch, computes unit-aligned descriptive ranges (`min`, `median`, `max`) **only** inside gate-passing non-contradicted cliques, classifies every excluded study's **Counterfactual Harmonization Barrier** (`resolvable_by_unit_conversion`, `resolvable_by_author_reporting`, `irreducible_experimental_divergence`), and renders a syntax-safe Mermaid comparability graph (`flowchart LR`) in `comparison_report.md`.
4. **Corpus Hygiene, 5-Class Conflict Taxonomy, P-Bound Grounding & Incremental Updates (`corpus_hygiene.py`, `verify_provenance.py`, `validate_consensus.py`, `incremental_update.py`)**  
   Flags preprint/journal duplicates and TF-IDF off-topic outliers, blocks pseudo-agreement on duplicate versions, verifies scientific notation and p-value inequality bounds (`p < 0.01` vs `p = 0.003`), exports a stratified `sampling_audit` pack with `char_span`, and supports incremental paper addition without re-extracting prior papers.

## Quickstart & Verification

```bash
# Run 15-test regression suite
python3 -B scripts/self_test.py

# Run 8-scenario offline 3-way synthetic ablation + 4 live Multidoc 4.0 probes
python3 -B scripts/eval_benchmark.py
```

## Directory Layout

- `SKILL.md` — Fast 4-step Agent runtime workflow, validation ledger, and failure-mode contract.
- `field_dictionary.yaml` & `gate_and_consensus_rules.yaml` — Reusable domain-agnostic field definitions and gate/consensus rules.
- `schemas/output_schema.json` & `templates/result_template.json` — Extensible output JSON schema and template.
- `scripts/` — Zero-dependency offline Python pipeline (`discover_input.py`, `segment_paragraphs.py`, `corpus_hygiene.py`, `corpus_radar.py`, `comparability_gate.py`, `comparable_subsets.py`, `verify_provenance.py`, `validate_consensus.py`, `assemble_result.py`, `render_report.py`, `run_checks.py`, `incremental_update.py`, `self_test.py`, `eval_benchmark.py`).
- `examples/` & `examples/transfer_social/` — Two complete synthetic end-to-end examples (materials photocatalysis and social/education intervention transfer).
- `benchmark/synthetic_multidoc_suite.json` — Offline synthetic regression and ablation suite (not official competition tests).

## Scope & Limitations

- Designed for comparing **2+ papers** under shared questions; not for single-paper summaries.
- Runs strictly offline without external web search or OCR binaries; scanned PDFs or embedded figure values rely on runtime `pdf-text` / `pdf-render` / `ocr` tools ingested via `--ingest-text`, with unreadable cells explicitly marked `unreported` and flagged in `run_status.human_handoff`.
