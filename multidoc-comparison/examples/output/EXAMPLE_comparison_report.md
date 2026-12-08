# Multi-Document Comparison & Conditional Consensus Report — `EXAMPLE-SYN-DYE-001`

- **Method**: `two-level-alignment-conditional-consensus`
- **Run Status**: `success` (parse=`ok`, case=`complete`) — bundled_example_verified
- **Example Tag**: `EXAMPLE_ONLY_synthetic_development`
- **Deterministic Provenance Verification**: ID verified `88/88` cells (`100.0%`), Quote grounded `88/88`, Reported numerics grounded `3/3`

## 0. Automated Verification Ledger (`6/7` passed)

| Check | Status | Evidence / Count |
| :--- | :---: | :--- |
| `contract_coverage` | `pass` | Populated 9/9 output_contract keys |
| `multi_document_matrix_schema` | `pass` | documents=3, matrix_cells=88, matrix_errors=0 |
| `provenance_and_quote_grounding` | `pass` | id_verified=88/88, quote_grounded=88/88 (rate=1.0) |
| `numeric_grounding` | `pass` | Reported numerics verified against cited paragraphs: 3/3 |
| `comparability_gates_and_no_illegal_pooling` | `warn` | gate_rows=33, conflict_attributions=3, anti_pooling_violations=1 |
| `question_scoped_consensus_legality` | `pass` | consensus_entries=4, consensus_hard_errors=0 |
| `claim_audit_and_report_exports` | `pass` | claim_overbroad_audit=1, uncertainty=9 |

## 1. Synthesis Summary (Derived Strictly From Tables & Gates)

Derived strictly from verified comparison matrix, comparability gates, and conditional consensus.

## 2. Level-1 Common-Field Comparison Matrix

| Field | `EXAMPLE_paper_A` | `EXAMPLE_paper_B` | `EXAMPLE_paper_C` |
| :--- | :--- | :--- | :--- |
| `object.object_name` | photocatalytic_dye_removal `[§EXAMPLE_paper_A:p006]` | photocatalytic_dye_removal `[§EXAMPLE_paper_B:p006]` | photocatalytic_dye_removal `[§EXAMPLE_paper_C:p006]` |
| `object.object_scope` | RhB under UV batch TiO2 only `[§EXAMPLE_paper_A:p006]` | MB under visible-light batch TiO2 only `[§EXAMPLE_paper_B:p006]` | RhB under UV batch TiO2 matched-label revisit `[§EXAMPLE_paper_C:p006]` |
| `data.data_source` | lab_batch_self_collected `[§EXAMPLE_paper_A:p013]` | lab_batch_self_collected `[§EXAMPLE_paper_B:p013]` | lab_batch_self_collected `[§EXAMPLE_paper_C:p013]` |
| `data.dataset_version` | — *(unreported)* `[§EXAMPLE_paper_A:p021]` | lab batch MB-vis-2024 `[§EXAMPLE_paper_B:p021]` | — *(unreported)* `[§EXAMPLE_paper_C:p022]` |
| `data.sample_size` | 3 replicate runs `[§EXAMPLE_paper_A:p013]` | 3 replicate runs `[§EXAMPLE_paper_B:p013]` | 3 replicate runs `[§EXAMPLE_paper_C:p013]` |
| `data.sample_population` | aqueous RhB at C0=10 mg/L in 250 mL batch `[§EXAMPLE_paper_A:p011]` | aqueous MB at C0=10 mg/L in 250 mL batch `[§EXAMPLE_paper_B:p011]` | aqueous RhB at C0=10 mg/L in 250 mL batch `[§EXAMPLE_paper_C:p011]` |
| `data.split_protocol` | not_applicable_experimental_lab *(inferred)* `[§EXAMPLE_paper_A:p013]` | not_applicable_experimental_lab *(inferred)* `[§EXAMPLE_paper_B:p013]` | not_applicable_experimental_lab *(inferred)* `[§EXAMPLE_paper_C:p013]` |
| `method.method_name` | UV-TiO2 photocatalysis `[§EXAMPLE_paper_A:p006]` | visible-light-TiO2 photocatalysis `[§EXAMPLE_paper_B:p006]` | UV-TiO2 photocatalysis `[§EXAMPLE_paper_C:p006]` |
| `method.method_settings` | 0.5 g/L TiO2; UV ~365 nm at 1.2 mW/cm2; 250 mL batch; 60 min `[§EXAMPLE_paper_A:p013]` | 0.5 g/L TiO2; visible 400-700 nm at 15 mW/cm2 with UV cutoff; 250 mL; 60 min `[§EXAMPLE_paper_B:p013]` | 0.5 g/L TiO2; UV ~365 nm at 1.2 mW/cm2; 250 mL; 60 min `[§EXAMPLE_paper_C:p013]` |
| `method.baseline_models` | ["dark+TiO2", "UV-only"] `[§EXAMPLE_paper_A:p015]` | ["dark+TiO2", "visible-light-only"] `[§EXAMPLE_paper_B:p015]` | ["dark+TiO2", "UV-only"] `[§EXAMPLE_paper_C:p015]` |
| `condition.material` | anatase_TiO2 `[§EXAMPLE_paper_A:p011]` | anatase_TiO2 `[§EXAMPLE_paper_B:p011]` | anatase_TiO2 `[§EXAMPLE_paper_C:p011]` |
| `condition.pollutant` | Rhodamine B `[§EXAMPLE_paper_A:p011]` | Methylene Blue `[§EXAMPLE_paper_B:p011]` | Rhodamine B `[§EXAMPLE_paper_C:p011]` |
| `condition.dye` | Rhodamine B (RhB) `[§EXAMPLE_paper_A:p011]` | Methylene Blue (MB) `[§EXAMPLE_paper_B:p011]` | Rhodamine B (RhB) `[§EXAMPLE_paper_C:p011]` |
| `condition.budget` | laboratory-scale batch `[§EXAMPLE_paper_A:p013]` | laboratory-scale batch `[§EXAMPLE_paper_B:p013]` | laboratory-scale batch `[§EXAMPLE_paper_C:p013]` |
| `condition.protocol` | UV batch quartz 250 mL; 365 nm; 1.2 mW/cm2; 60 min sampling `[§EXAMPLE_paper_A:p013]` | visible LED batch 250 mL; 400-700 nm; 15 mW/cm2; UV cutoff; 60 min `[§EXAMPLE_paper_B:p013]` | 250 mL quartz batch; UV ~365 nm at 1.2 mW/cm2; 60 min endpoint; lab-scale batch `[§EXAMPLE_paper_C:p013]` |
| `condition.reading_endpoint` | — *(unreported)* `[§EXAMPLE_paper_A:p017]` | — *(unreported)* `[§EXAMPLE_paper_B:p021]` | — *(unreported)* `[§EXAMPLE_paper_C:p022]` |
| `metric.metric_name` | removal_efficiency `[§EXAMPLE_paper_A:p013]` | removal_efficiency `[§EXAMPLE_paper_B:p013]` | removal_efficiency `[§EXAMPLE_paper_C:p013]` |
| `metric.metric_value` | 95 % `[§EXAMPLE_paper_A:p017]` | 62 % `[§EXAMPLE_paper_B:p017]` | 41 % `[§EXAMPLE_paper_C:p017]` |
| `metric.unit` | % `[§EXAMPLE_paper_A:p013]` | % `[§EXAMPLE_paper_B:p013]` | % `[§EXAMPLE_paper_C:p013]` |
| `metric.operationalization` | η=(C0−Ct)/C0 at t=60 min; C0=10 mg/L `[§EXAMPLE_paper_A:p013]` | η=(C0−Ct)/C0 at t=60 min; C0=10 mg/L `[§EXAMPLE_paper_B:p013]` | η=(C0−Ct)/C0 at t=60 min; C0=10 mg/L `[§EXAMPLE_paper_C:p013]` |
| `conclusion.main_conclusion` | RhB removal 95% at 60 min under UV-TiO2, far above controls `[§EXAMPLE_paper_A:p023]` | MB removal 62% at 60 min under visible TiO2; beats dark control `[§EXAMPLE_paper_B:p023]` | RhB removal 41% at 60 min under matched UV-TiO2 labels; conflicts with prior 95% `[§EXAMPLE_paper_C:p024]` |
| `conclusion.conclusion_direction` | positive `[§EXAMPLE_paper_A:p017]` | positive `[§EXAMPLE_paper_B:p017]` | positive `[§EXAMPLE_paper_C:p017]` |
| `limitation.limitations` | ["RhB only", "no visible light", "no TOC", "no continuous flow", "fixed intensi… `[§EXAMPLE_paper_A:p021]` | ["MB only", "no UV", "no TOC", "no continuous flow"] `[§EXAMPLE_paper_B:p021]` | ["single lab", "no TOC", "no intensity sweep", "divergence causes not isolated"] `[§EXAMPLE_paper_C:p022]` |
| `author_claim` | These results demonstrate that TiO2 photocatalysis offers universal excellence … `[§EXAMPLE_paper_A:p019]` | Visible-light TiO2 photocatalysis provides a clear positive effect on MB remova… `[§EXAMPLE_paper_B:p019]` | Under our matched UV–TiO2–RhB batch protocol, 60-minute removal was only 41%, i… `[§EXAMPLE_paper_C:p019]` |
| `evidence_backed_claim` | Under RhB+UV+batch TiO2 at stated settings, 60 min removal was 95% vs ≤7% contr… `[§EXAMPLE_paper_A:p017]` | For MB+visible LED+0.5 g/L TiO2+60 min, removal 62% vs 5% dark `[§EXAMPLE_paper_B:p017]` | This dataset's triplicate mean is 41% at 60 min; causal reasons for divergence … `[§EXAMPLE_paper_C:p019]` |
| `claim_scope` | RhB; UV ~365 nm 1.2 mW/cm2; 0.5 g/L anatase TiO2; 250 mL batch; 60 min `[§EXAMPLE_paper_A:p019]` | MB; visible LED 400-700 nm 15 mW/cm2; UV cutoff; 0.5 g/L TiO2; 250 mL; 60 min `[§EXAMPLE_paper_B:p019]` | RhB; UV ~365 nm 1.2 mW/cm2; 0.5 g/L TiO2; 250 mL batch; 60 min; this lab campai… `[§EXAMPLE_paper_C:p019]` |
| `claim_overbroad` | yes `[§EXAMPLE_paper_A:p019]` | no `[§EXAMPLE_paper_B:p019]` | no `[§EXAMPLE_paper_C:p019]` |
| `citation.restatement_of_EXAMPLE_paper_A` | — | — | nearly complete mineralization of RhB within 10 minutes under UV–TiO2 `[§EXAMPLE_paper_C:p020]` |
| `data.sample_population_key` | aqueous_RhB\|C0=10mg/L\|250mL `[§EXAMPLE_paper_A:p011]` | aqueous_MB\|C0=10mg/L\|250mL `[§EXAMPLE_paper_B:p011]` | aqueous_RhB\|C0=10mg/L\|250mL `[§EXAMPLE_paper_C:p011]` |
| `condition.protocol_key` | uv_batch\|365nm\|1.2mWcm2\|250mL\|60min\|0.5gL_TiO2 `[§EXAMPLE_paper_A:p013]` | visible_LED\|400-700nm\|15mWcm2\|UVcutoff\|250mL\|60min\|0.5gL_TiO2 `[§EXAMPLE_paper_B:p013]` | uv_batch\|365nm\|1.2mWcm2\|250mL\|60min\|0.5gL_TiO2 `[§EXAMPLE_paper_C:p013]` |

## 3. Level-2 Comparability Gates & Conflict Attribution

### Pairwise Conflict Attribution Summary

| Document Pair | Full-Scan Status | Incompatible Dimensions | One-Sided Unreported | Pooling Forbidden Reason |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE_paper_A` vs `EXAMPLE_paper_B` | ❌ not_comparable | `pollutant`, `sample_population`, `protocol`, `dye` | `dataset_version` | incompatible dimensions: pollutant, sample_population, protocol, dye; one-sided unreported dimensio… |
| `EXAMPLE_paper_A` vs `EXAMPLE_paper_C` | ✅ comparable | — | — | Comparable on active dims |
| `EXAMPLE_paper_B` vs `EXAMPLE_paper_C` | ❌ not_comparable | `pollutant`, `sample_population`, `protocol`, `dye` | `dataset_version` | incompatible dimensions: pollutant, sample_population, protocol, dye; one-sided unreported dimensio… |

### Dimension-Level Gate Details (Active Dimensions)

| Pair | Dimension | Status | Compare Keys / Values | Unit Conversion / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `task` | ✅ comparable | EXAMPLE_paper_A: `photocatalytic_dye_removal` vs EXAMPLE_paper_B: `photocatalytic_dye_removal` | Values match for 'task'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `metric` | ✅ comparable | EXAMPLE_paper_A: `removal_efficiency` vs EXAMPLE_paper_B: `removal_efficiency` | Values match for 'metric'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `units` | ✅ comparable | EXAMPLE_paper_A: `95.0` vs EXAMPLE_paper_B: `62.0` | Units match canonically ('%' == '%'). |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `material` | ✅ comparable | EXAMPLE_paper_A: `anatase_TiO2` vs EXAMPLE_paper_B: `anatase_TiO2` | Values match for 'material'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `pollutant` | ❌ not_comparable | EXAMPLE_paper_A: `Rhodamine B` vs EXAMPLE_paper_B: `Methylene Blue` | Gate 'pollutant' failed: 'Rhodamine B' vs 'Methylene Blue'. Do not pool or rank across this pair on this dime… |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `budget` | ✅ comparable | EXAMPLE_paper_A: `laboratory-scale batch` vs EXAMPLE_paper_B: `laboratory-scale batch` | Values match for 'budget'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `sample_population` | ❌ not_comparable | EXAMPLE_paper_A: `aqueous_RhB\|C0=10mg/L\|250mL` vs EXAMPLE_paper_B: `aqueous_MB\|C0=10mg/L\|250mL` | Gate 'sample_population' failed: 'aqueous_RhB\|C0=10mg/L\|250mL' vs 'aqueous_MB\|C0=10mg/L\|250mL'. Do not po… |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `protocol` | ❌ not_comparable | EXAMPLE_paper_A: `uv_batch\|365nm\|1.2mWcm2\|250mL\|60min…` vs EXAMPLE_paper_B: `visible_LED\|400-700nm\|15mWcm2\|UVcuto…` | Gate 'protocol' failed: 'uv_batch\|365nm\|1.2mWcm2\|250mL\|60min\|0.5gL_TiO2' vs 'visible_LED\|400-700nm\|15m… |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `dataset_version` | ⚠️ unreported | EXAMPLE_paper_A: `—` vs EXAMPLE_paper_B: `lab batch MB-vis-2024` | Dimension 'dataset_version' is unreported on one side only; cannot confirm comparability. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_B` | `dye` | ❌ not_comparable | EXAMPLE_paper_A: `Rhodamine B (RhB)` vs EXAMPLE_paper_B: `Methylene Blue (MB)` | Gate 'dye' failed: 'Rhodamine B (RhB)' vs 'Methylene Blue (MB)'. Do not pool or rank across this pair on this… |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `task` | ✅ comparable | EXAMPLE_paper_A: `photocatalytic_dye_removal` vs EXAMPLE_paper_C: `photocatalytic_dye_removal` | Values match for 'task'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `metric` | ✅ comparable | EXAMPLE_paper_A: `removal_efficiency` vs EXAMPLE_paper_C: `removal_efficiency` | Values match for 'metric'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `units` | ✅ comparable | EXAMPLE_paper_A: `95.0` vs EXAMPLE_paper_C: `41.0` | Units match canonically ('%' == '%'). |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `material` | ✅ comparable | EXAMPLE_paper_A: `anatase_TiO2` vs EXAMPLE_paper_C: `anatase_TiO2` | Values match for 'material'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `pollutant` | ✅ comparable | EXAMPLE_paper_A: `Rhodamine B` vs EXAMPLE_paper_C: `Rhodamine B` | Values match for 'pollutant'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `budget` | ✅ comparable | EXAMPLE_paper_A: `laboratory-scale batch` vs EXAMPLE_paper_C: `laboratory-scale batch` | Values match for 'budget'. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `sample_population` | ✅ comparable | EXAMPLE_paper_A: `aqueous_RhB\|C0=10mg/L\|250mL` vs EXAMPLE_paper_C: `aqueous_RhB\|C0=10mg/L\|250mL` | comparable_key match for 'sample_population' despite different narrative wording. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `protocol` | ✅ comparable | EXAMPLE_paper_A: `uv_batch\|365nm\|1.2mWcm2\|250mL\|60min…` vs EXAMPLE_paper_C: `uv_batch\|365nm\|1.2mWcm2\|250mL\|60min…` | comparable_key match for 'protocol' despite different narrative wording. |
| `EXAMPLE_paper_A vs EXAMPLE_paper_C` | `dye` | ✅ comparable | EXAMPLE_paper_A: `Rhodamine B (RhB)` vs EXAMPLE_paper_C: `Rhodamine B (RhB)` | Values match for 'dye'. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `task` | ✅ comparable | EXAMPLE_paper_B: `photocatalytic_dye_removal` vs EXAMPLE_paper_C: `photocatalytic_dye_removal` | Values match for 'task'. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `metric` | ✅ comparable | EXAMPLE_paper_B: `removal_efficiency` vs EXAMPLE_paper_C: `removal_efficiency` | Values match for 'metric'. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `units` | ✅ comparable | EXAMPLE_paper_B: `62.0` vs EXAMPLE_paper_C: `41.0` | Units match canonically ('%' == '%'). |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `material` | ✅ comparable | EXAMPLE_paper_B: `anatase_TiO2` vs EXAMPLE_paper_C: `anatase_TiO2` | Values match for 'material'. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `pollutant` | ❌ not_comparable | EXAMPLE_paper_B: `Methylene Blue` vs EXAMPLE_paper_C: `Rhodamine B` | Gate 'pollutant' failed: 'Methylene Blue' vs 'Rhodamine B'. Do not pool or rank across this pair on this dime… |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `budget` | ✅ comparable | EXAMPLE_paper_B: `laboratory-scale batch` vs EXAMPLE_paper_C: `laboratory-scale batch` | Values match for 'budget'. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `sample_population` | ❌ not_comparable | EXAMPLE_paper_B: `aqueous_MB\|C0=10mg/L\|250mL` vs EXAMPLE_paper_C: `aqueous_RhB\|C0=10mg/L\|250mL` | Gate 'sample_population' failed: 'aqueous_MB\|C0=10mg/L\|250mL' vs 'aqueous_RhB\|C0=10mg/L\|250mL'. Do not po… |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `protocol` | ❌ not_comparable | EXAMPLE_paper_B: `visible_LED\|400-700nm\|15mWcm2\|UVcuto…` vs EXAMPLE_paper_C: `uv_batch\|365nm\|1.2mWcm2\|250mL\|60min…` | Gate 'protocol' failed: 'visible_LED\|400-700nm\|15mWcm2\|UVcutoff\|250mL\|60min\|0.5gL_TiO2' vs 'uv_batch\|3… |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `dataset_version` | ⚠️ unreported | EXAMPLE_paper_B: `lab batch MB-vis-2024` vs EXAMPLE_paper_C: `—` | Dimension 'dataset_version' is unreported on one side only; cannot confirm comparability. |
| `EXAMPLE_paper_B vs EXAMPLE_paper_C` | `dye` | ❌ not_comparable | EXAMPLE_paper_B: `Methylene Blue (MB)` vs EXAMPLE_paper_C: `Rhodamine B (RhB)` | Gate 'dye' failed: 'Methylene Blue (MB)' vs 'Rhodamine B (RhB)'. Do not pool or rank across this pair on this… |

## 4. Conditional Consensus & Cross-Document Evidence Cards

### `Q1_removal_efficiency_same_condition` — 🔴 TRUE CONTRADICTION (Matched Conditions)

- **Documents**: `EXAMPLE_paper_A`, `EXAMPLE_paper_C`
- **Question-Scoped Gate Status**: `comparable` (required: `task, metric, units, material, pollutant, dye, budget, protocol, sample_population`)
- **Author Claim Layer**: disagree_on_magnitude (excellent 95% vs only 41%)
- **Evidence-Backed Layer**: disagree: reported means 95% vs 41% under matched required gates
- **Explanation**: A reports 95% and C reports 41% for the same 60-minute removal metric under matched conditions. Class: `true_contradiction`. Do not average these two means. A did not report TOC; that does not change this comparison.
- **Traceable Evidence**:
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p017]`: "mean removal efficiency at 60 minutes was 95%"
  - `EXAMPLE_paper_C` `[§EXAMPLE_paper_C:p017]`: "Mean RhB removal at 60 minutes under UV + TiO2 was 41%"
  - `EXAMPLE_paper_C` `[§EXAMPLE_paper_C:p013]`: "Declared protocol keys match the UV–RhB batch settings of the prior 95% report"

### `Q2_cross_dye_raw_percent` — 🟠 FALSE CONFLICT (Incomparable Conditions)

- **Documents**: `EXAMPLE_paper_A`, `EXAMPLE_paper_B`
- **Question-Scoped Gate Status**: `not_comparable` (required: `task, metric, units, dye, protocol, pollutant`)
- **Author Claim Layer**: surface_numeric_gap_95_vs_62
- **Evidence-Backed Layer**: not_rankable_across_failed_dye_and_protocol_gates
- **Explanation**: 95% (RhB, UV) and 62% (MB, visible light) are both percentages, but they are not comparable: `dye` and `protocol` differ. Class: `false_conflict`. Do not rank or average them.
- **Traceable Evidence**:
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p017]`: "removal efficiency at 60 minutes was 95%"
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p011]`: "model pollutant was Rhodamine B (RhB)"
  - `EXAMPLE_paper_B` `[§EXAMPLE_paper_B:p017]`: "MB removal at 60 minutes ... was 62%"
  - `EXAMPLE_paper_B` `[§EXAMPLE_paper_B:p011]`: "pollutant was methylene blue (MB)"
  - `EXAMPLE_paper_B` `[§EXAMPLE_paper_B:p019]`: "those reports used another dye and UV lamps"

### `Q3_catalyst_positive_effect` — 🟢 TRUE AGREEMENT

- **Documents**: `EXAMPLE_paper_A`, `EXAMPLE_paper_B`, `EXAMPLE_paper_C`
- **Question-Scoped Gate Status**: `comparable` (required: `task, metric`)
- **Author Claim Layer**: agree_positive_effect_vs_dark
- **Evidence-Backed Layer**: agree: A 95%>6%, B 62%>5%, C 41%>5%
- **Subset Condition**: Compare only the sign of (catalyst + light) versus each paper's own dark control, not the raw percentages across papers.
- **Explanation**: All three papers beat their own dark controls. Class: `true_agreement`, but only for the direction of the effect. Do not average the raw percentages; those still fail `dye`/`protocol` gates (see Q2).
- **Traceable Evidence**:
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p017]`: "95% ... Dark control removal was 6%"
  - `EXAMPLE_paper_B` `[§EXAMPLE_paper_B:p017]`: "62% ... Dark control removal was 5%"
  - `EXAMPLE_paper_C` `[§EXAMPLE_paper_C:p017]`: "41% ... Dark control was 5%"

### `Q4_citation_of_A_by_C` — 🟣 CITATION DISTORTION

- **Documents**: `EXAMPLE_paper_A`, `EXAMPLE_paper_C`
- **Question-Scoped Gate Status**: `comparable` (required: `task`)
- **Author Claim Layer**: C_overstates_A
- **Evidence-Backed Layer**: A_supports_95pct_removal_at_60min_not_mineralization_in_10min
- **Explanation**: Paper C says earlier work showed nearly complete mineralization of RhB within 10 minutes. Paper A actually reports 95% removal at 60 minutes and did not measure TOC. Class: `citation_distortion`.
- **Traceable Evidence**:
  - `EXAMPLE_paper_C` `[§EXAMPLE_paper_C:p020]`: "nearly complete mineralization of RhB within 10 minutes under UV–TiO2"
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p017]`: "mean removal efficiency at 60 minutes was 95% ... TOC was not measured"
  - `EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p021]`: "mineralization endpoints (TOC) ... were not reported"

## 5. Author Claim Over-Broadness Audit (`claim_overbroad_audit`)

- **`audit_overbroad_EXAMPLE_paper_A_EXAMPLE_paper_A_p019`** (`EXAMPLE_paper_A` `[§EXAMPLE_paper_A:p019]`):
  - *Author claim*: These results demonstrate that TiO2 photocatalysis offers universal excellence for removing all organic dyes in wastewater
  - *Evidence-backed claim*: Under RhB+UV+batch TiO2 at stated settings, 60 min removal was 95% vs ≤7% controls; TOC not measured
  - *Reason*: Author claim exceeds reported evidence scope.

## 6. Uncertainties, Anomalies & Human Handoff

- **Uncertainty**: `{"type": "unreported_matrix_field", "source_document_id": "EXAMPLE_paper_A", "field_path": "data.dataset_version", "paragraph_id": "EXAMPLE_paper_A:p021", "detail": "Field 'data.dataset_version' is unreported in EXAMPLE…`
- **Uncertainty**: `{"type": "unreported_matrix_field", "source_document_id": "EXAMPLE_paper_A", "field_path": "condition.reading_endpoint", "paragraph_id": "EXAMPLE_paper_A:p017", "detail": "Field 'condition.reading_endpoint' is unreporte…`
- **Uncertainty**: `{"type": "unreported_matrix_field", "source_document_id": "EXAMPLE_paper_B", "field_path": "condition.reading_endpoint", "paragraph_id": "EXAMPLE_paper_B:p021", "detail": "Field 'condition.reading_endpoint' is unreporte…`
- **Uncertainty**: `{"type": "unreported_matrix_field", "source_document_id": "EXAMPLE_paper_C", "field_path": "data.dataset_version", "paragraph_id": "EXAMPLE_paper_C:p022", "detail": "Field 'data.dataset_version' is unreported in EXAMPLE…`
- **Uncertainty**: `{"type": "unreported_matrix_field", "source_document_id": "EXAMPLE_paper_C", "field_path": "condition.reading_endpoint", "paragraph_id": "EXAMPLE_paper_C:p022", "detail": "Field 'condition.reading_endpoint' is unreporte…`
- **Uncertainty**: `{"type": "unreported_gate_gap", "dimension": "dataset_version", "document_ids": ["EXAMPLE_paper_A", "EXAMPLE_paper_B"], "detail": "Dimension 'dataset_version' is unreported on one side only; cannot confirm comparability…`
- **Uncertainty**: `{"type": "unreported_gate_gap", "dimension": "dataset_version", "document_ids": ["EXAMPLE_paper_B", "EXAMPLE_paper_C"], "detail": "Dimension 'dataset_version' is unreported on one side only; cannot confirm comparability…`
- **Uncertainty**: `{"type": "unresolved_true_contradiction", "question_id": "Q1_removal_efficiency_same_condition", "document_ids": ["EXAMPLE_paper_A", "EXAMPLE_paper_C"], "detail": "Matched-condition contradiction on Q1_removal_efficienc…`
- **Uncertainty**: `{"type": "overbroad_claim_boundary", "audit_id": "audit_overbroad_EXAMPLE_paper_A_EXAMPLE_paper_A_p019", "source_document_id": "EXAMPLE_paper_A", "paragraph_id": "EXAMPLE_paper_A:p019", "detail": "Author claim exceeds r…`
- **Anomaly**: `{"type": "anti_pooling_violations", "count": 1, "items": [{"type": "illegal_pooling", "document_ids": ["EXAMPLE_paper_A", "EXAMPLE_paper_B"], "aggregation": "average", "failing_dimensions": ["pollutant:not_comparable", …`
