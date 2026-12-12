# Multi-Document Scientific Comparison & Conditional Consensus Skill (Multidoc 5.0)

**Skill Name:** `two-level-alignment-conditional-consensus` (`v5.0.0`)  
**Runtime:** Python 3 standard library only, 100% offline, domain-agnostic.

## Overview

Comparing 2–10 research papers reliably requires surfacing alignment signals **before** extraction and enforcing strict comparability, sensitivity, and epistemic calibration **after** extraction. Multidoc 5.0 structures multi-paper synthesis into a fast 4-step auditable workflow:

1. **Multimodal XML Fidelity, Pre-Extraction Alignment Radar & Citation-Fidelity Audit (`segment_paragraphs.py`, `corpus_radar.py`)**  
   Preserves JATS XML `<table-wrap>` as pipe-delimited Markdown rows, scientific `<sup>`/`<sub>` notation (`10^-4`, `TiO2`), and `<disp-formula>` blocks; tracks headings across `.md`/`.txt`/`.pdf` to exclude bibliography noise; emits a strictly `<= 6 KB` UTF-8 `/app/work/alignment_radar.md` with per-paper `QUANT`/`NULL/NEG`/`LIMIT`/`COND/METH` cues, unambiguous corpus acronyms, question evidence maps, and an automated **In-Corpus Citation-Fidelity Audit** (`citation_fidelity_audit`).
2. **Ultra-Compact Paper Card Extraction & Dimension-Scoped Acronym/Unit Gates (`common.py`, `comparability_gate.py`)**  
   Supports compact per-paper cards (`fields: {fp: [value, pid, quote]}` + `arms[]`) alongside full cell lists, saving ~55–60% extraction output tokens. Evaluates 9 default + workorder dimensions with dimension-scoped scientific aliases, corpus acronyms, and Unicode physical-unit conversions (`0.1 g/L` ↔ `100 mg/L`, `100 μg/L` ↔ `0.1 mg/L`, `25 °C` ↔ `298.15 K`) while strictly honoring explicit `comparable_key`.
3. **Comparable Cliques, Magnitude Contradiction Detection, LOO Sensitivity & Small-Study Skew (`comparable_subsets.py`)**  
   Enumerates maximal comparable cliques via Bron–Kerbosch (arm-isolated), automatically blocks accidental pooling on **matched-condition magnitude contradictions** (e.g., `95%` vs `41%` even when both report positive direction), and inside valid `k >= 3` cliques computes deterministic **IQR**, **CV%**, **Leave-One-Out (LOO) median shifts**, and **sample-size-weighted small-study skew**.
4. **Epistemic Calibration (Telephone-Game Hedge Decay), Counterfactual Barriers, Mermaid Topology & 4-Priority Resolution Blueprint (`comparable_subsets.py`, `render_report.py`, `assemble_result.py`)**  
   Scores intra-paper overclaiming and cross-paper **Telephone-Game Hedge Decay** on a 4-level epistemic scale (`L0`–`L3`), classifies excluded-study counterfactual barriers, renders syntax-safe Mermaid topology, generates a 4-priority **Experimental Replication & Resolution Blueprint** (`replication_blueprint`), hydrates real PDF `page`/`section`/`evidence_modality`, and exports **4 deliverables**: `result.json`, `comparison_report.md`, standalone `evidence_cards.md`, and `comparison_matrix.csv`.

## Quickstart & Verification

```bash
# Run 18-test regression suite
python3 -B scripts/self_test.py

# Run 8-scenario offline 3-way synthetic ablation + 7 live Multidoc 4.0/5.0 probes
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
