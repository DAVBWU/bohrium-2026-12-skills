# Multi-Document Comparison & Conditional Consensus Report — `EXAMPLE-SYN-SOC-001`

- **Method**: `two-level-alignment-conditional-consensus`
- **Run Status**: `success` (parse=`ok`, case=`complete`) — example_reproducible_multidoc_5_0
- **Example Tag**: `EXAMPLE_ONLY_transfer_social`
- **Deterministic Provenance Verification**: ID verified `49/49` cells (`100.0%`), Quote grounded `49/49`, Reported numerics grounded `3/3`

## 0. Automated Verification Ledger (`6/7` passed)

| Check | Status | Evidence / Count |
| :--- | :---: | :--- |
| `contract_coverage` | `pass` | Populated 9/9 output_contract keys |
| `multi_document_matrix_schema` | `pass` | documents=3, matrix_cells=49, matrix_errors=0 |
| `provenance_and_quote_grounding` | `pass` | id_verified=49/49, quote_grounded=49/49 (rate=1.0), hard_errors=0 |
| `numeric_grounding` | `pass` | Reported numerics verified against cited paragraphs: 3/3 |
| `comparability_gates_and_no_illegal_pooling` | `warn` | active_gate_rows=18, conflict_attributions=3, anti_pooling_violations=1 |
| `question_scoped_consensus_legality` | `pass` | consensus_entries=3, consensus_hard_errors=0 |
| `claim_audit_and_report_exports` | `pass` | claim_overbroad_audit=0, uncertainty=4 |

## 1. Synthesis Summary (Derived Strictly From Tables & Gates)

Cross-study education tutoring synthesis derived strictly from verified matrix, comparability gates, magnitude divergence & counterfactual barriers, epistemic calibration, replication blueprint, and conditional consensus.

## 2. Level-1 Common-Field Comparison Matrix

| Field | `EXAMPLE_survey_S1` | `EXAMPLE_survey_S2` | `EXAMPLE_survey_S3` |
| :--- | :--- | :--- | :--- |
| `object.object_name` | education_tutoring_outcome `[§EXAMPLE_survey_S1:p006]` | education_tutoring_outcome `[§EXAMPLE_survey_S2:p006]` | education_tutoring_outcome `[§EXAMPLE_survey_S3:p006]` |
| `data.sample_population` | grade-8 students `[§EXAMPLE_survey_S1:p008]` | grade-11 students suburban network `[§EXAMPLE_survey_S2:p008]` | grade-8 students `[§EXAMPLE_survey_S3:p008]` |
| `data.sample_size` | 180 tutored / 175 control `[§EXAMPLE_survey_S1:p008]` | 90 / 90 `[§EXAMPLE_survey_S2:p008]` | 160 / 158 `[§EXAMPLE_survey_S3:p008]` |
| `data.dataset_version` | — *(unreported)* `[§EXAMPLE_survey_S1:p008]` | — *(unreported)* `[§EXAMPLE_survey_S2:p006]` | — *(unreported)* `[§EXAMPLE_survey_S3:p008]` |
| `method.method_name` | remote_weekly_tutoring `[§EXAMPLE_survey_S1:p008]` | in_person_weekend_bootcamp `[§EXAMPLE_survey_S2:p008]` | remote_weekly_tutoring `[§EXAMPLE_survey_S3:p008]` |
| `condition.protocol` | remote weekly 45min video; TA per 20 students; one term `[§EXAMPLE_survey_S1:p008]` | in-person weekend 6h x 4 Saturdays; commercial vendor `[§EXAMPLE_survey_S2:p008]` | remote weekly tutoring, 45-minute video, one TA per 20 students, one term `[§EXAMPLE_survey_S3:p008]` |
| `condition.budget` | one TA per 20 students `[§EXAMPLE_survey_S1:p008]` | contracted commercial vendor `[§EXAMPLE_survey_S2:p008]` | one TA per 20 students `[§EXAMPLE_survey_S3:p008]` |
| `metric.metric_name` | standardized_math_score `[§EXAMPLE_survey_S1:p008]` | year_end_GPA `[§EXAMPLE_survey_S2:p008]` | standardized_math_score `[§EXAMPLE_survey_S3:p008]` |
| `metric.metric_value` | 78 points_0_100 `[§EXAMPLE_survey_S1:p010]` | 3.4 GPA_0_4 `[§EXAMPLE_survey_S2:p010]` | 72 points_0_100 `[§EXAMPLE_survey_S3:p010]` |
| `metric.unit` | points_0_100 `[§EXAMPLE_survey_S1:p008]` | GPA_0_4 `[§EXAMPLE_survey_S2:p008]` | points_0_100 `[§EXAMPLE_survey_S3:p008]` |
| `conclusion.conclusion_direction` | positive `[§EXAMPLE_survey_S1:p010]` | positive `[§EXAMPLE_survey_S2:p010]` | positive `[§EXAMPLE_survey_S3:p010]` |
| `author_claim` | remote weekly tutoring improves grade-8 math scores in District D `[§EXAMPLE_survey_S1:p012]` | In-person bootcamps are associated with higher GPA in this grade-11 sample `[§EXAMPLE_survey_S2:p012]` | Remote weekly tutoring again shows a positive grade-8 math direction `[§EXAMPLE_survey_S3:p012]` |
| `evidence_backed_claim` | tutored 78 vs control 71 on 0-100 math in grade-8 District D `[§EXAMPLE_survey_S1:p010]` | GPA 3.4 vs 3.1 in grade-11 bootcamp study `[§EXAMPLE_survey_S2:p010]` | tutored 72 vs control 70; magnitude conflicts with prior 78 vs 71 under matched… `[§EXAMPLE_survey_S3:p010]` |
| `claim_overbroad` | no `[§EXAMPLE_survey_S1:p012]` | no `[§EXAMPLE_survey_S2:p012]` | no `[§EXAMPLE_survey_S3:p012]` |
| `citation.restatement_of_EXAMPLE_survey_S1` | — | — | earlier District D study proved tutoring nearly doubles math mastery within two… `[§EXAMPLE_survey_S3:p012]` |
| `data.sample_population_key` | grade-8 `[§EXAMPLE_survey_S1:p008]` | grade-11_suburban_network `[§EXAMPLE_survey_S2:p008]` | grade-8 `[§EXAMPLE_survey_S3:p008]` |
| `condition.protocol_key` | remote_weekly\|45min_video\|TA_per_20\|one_term `[§EXAMPLE_survey_S1:p008]` | inperson_weekend\|6h_x_4sat\|commercial_vendor `[§EXAMPLE_survey_S2:p008]` | remote_weekly\|45min_video\|TA_per_20\|one_term `[§EXAMPLE_survey_S3:p008]` |

## 3. Level-2 Comparability Gates & Conflict Attribution

### Pairwise Conflict Attribution Summary

| Document Pair | Full-Scan Status | Incompatible Dimensions | One-Sided Unreported | Pooling Forbidden Reason |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE_survey_S1` vs `EXAMPLE_survey_S2` | ❌ not_comparable | `metric`, `units`, `budget`, `sample_population`, `protocol` | — | incompatible dimensions: metric, units, budget, sample_population, protocol |
| `EXAMPLE_survey_S2` vs `EXAMPLE_survey_S3` | ❌ not_comparable | `metric`, `units`, `budget`, `sample_population`, `protocol` | — | incompatible dimensions: metric, units, budget, sample_population, protocol |
| `EXAMPLE_survey_S1` vs `EXAMPLE_survey_S3` | ✅ comparable | — | — | Comparable on active dims |

### Dimension-Level Gate Details (Active Dimensions)

| Pair | Dimension | Status | Compare Keys / Values | Unit Conversion / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `budget` | ❌ not_comparable | EXAMPLE_survey_S1: `one TA per 20 students` vs EXAMPLE_survey_S2: `contracted commercial vendor` | Gate 'budget' failed: 'one TA per 20 students' vs 'contracted commercial vendor'. |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `budget` | ❌ not_comparable | EXAMPLE_survey_S2: `contracted commercial vendor` vs EXAMPLE_survey_S3: `one TA per 20 students` | Gate 'budget' failed: 'contracted commercial vendor' vs 'one TA per 20 students'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `metric` | ❌ not_comparable | EXAMPLE_survey_S1: `standardized_math_score` vs EXAMPLE_survey_S2: `year_end_GPA` | Gate 'metric' failed: 'standardized_math_score' vs 'year_end_GPA'. |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `metric` | ❌ not_comparable | EXAMPLE_survey_S2: `year_end_GPA` vs EXAMPLE_survey_S3: `standardized_math_score` | Gate 'metric' failed: 'year_end_GPA' vs 'standardized_math_score'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `protocol` | ❌ not_comparable | EXAMPLE_survey_S1: `remote_weekly\|45min_video\|TA_per_20\|…` vs EXAMPLE_survey_S2: `inperson_weekend\|6h_x_4sat\|commercial…` | Gate 'protocol' failed: 'remote_weekly\|45min_video\|TA_per_20\|one_term' vs 'inperson_weekend\|6h_x_4sat\|co… |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `protocol` | ❌ not_comparable | EXAMPLE_survey_S2: `inperson_weekend\|6h_x_4sat\|commercial…` vs EXAMPLE_survey_S3: `remote_weekly\|45min_video\|TA_per_20\|…` | Gate 'protocol' failed: 'inperson_weekend\|6h_x_4sat\|commercial_vendor' vs 'remote_weekly\|45min_video\|TA_p… |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `sample_population` | ❌ not_comparable | EXAMPLE_survey_S1: `grade-8` vs EXAMPLE_survey_S2: `grade-11_suburban_network` | Gate 'sample_population' failed: 'grade-8' vs 'grade-11_suburban_network'. |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `sample_population` | ❌ not_comparable | EXAMPLE_survey_S2: `grade-11_suburban_network` vs EXAMPLE_survey_S3: `grade-8` | Gate 'sample_population' failed: 'grade-11_suburban_network' vs 'grade-8'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `units` | ❌ not_comparable | EXAMPLE_survey_S1: `78.0` vs EXAMPLE_survey_S2: `3.4` | Units not convertible: 'points_0_100' vs 'GPA_0_4'. |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `units` | ❌ not_comparable | EXAMPLE_survey_S2: `3.4` vs EXAMPLE_survey_S3: `72.0` | Units not convertible: 'GPA_0_4' vs 'points_0_100'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `budget` | ✅ comparable | EXAMPLE_survey_S1: `one TA per 20 students` vs EXAMPLE_survey_S3: `one TA per 20 students` | Values match for 'budget'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `metric` | ✅ comparable | EXAMPLE_survey_S1: `standardized_math_score` vs EXAMPLE_survey_S3: `standardized_math_score` | Values match for 'metric'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `protocol` | ✅ comparable | EXAMPLE_survey_S1: `remote_weekly\|45min_video\|TA_per_20\|…` vs EXAMPLE_survey_S3: `remote_weekly\|45min_video\|TA_per_20\|…` | comparable_key match for 'protocol' despite different narrative wording. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `sample_population` | ✅ comparable | EXAMPLE_survey_S1: `grade-8` vs EXAMPLE_survey_S3: `grade-8` | comparable_key match for 'sample_population' despite different narrative wording. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S2` | `task` | ✅ comparable | EXAMPLE_survey_S1: `education_tutoring_outcome` vs EXAMPLE_survey_S2: `education_tutoring_outcome` | Values match for 'task'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `task` | ✅ comparable | EXAMPLE_survey_S1: `education_tutoring_outcome` vs EXAMPLE_survey_S3: `education_tutoring_outcome` | Values match for 'task'. |
| `EXAMPLE_survey_S2 vs EXAMPLE_survey_S3` | `task` | ✅ comparable | EXAMPLE_survey_S2: `education_tutoring_outcome` vs EXAMPLE_survey_S3: `education_tutoring_outcome` | Values match for 'task'. |
| `EXAMPLE_survey_S1 vs EXAMPLE_survey_S3` | `units` | ✅ comparable | EXAMPLE_survey_S1: `78.0` vs EXAMPLE_survey_S3: `72.0` | Units match canonically ('points_0_100' == 'points_0_100'). |

### Comparable Subsets (Maximal Cliques), Topology & Counterfactual Harmonization Barriers

```mermaid
flowchart LR
  subgraph SG_subset_01["subset_01 (matched/contradicted)"]
    E_EXAMPLE_survey_S1["EXAMPLE_survey_S1"]
    E_EXAMPLE_survey_S3["EXAMPLE_survey_S3"]
  end
  E_EXAMPLE_survey_S2["EXAMPLE_survey_S2"]
  E_EXAMPLE_survey_S1 x--x|"TRUE CONTRADICTION"| E_EXAMPLE_survey_S3
  E_EXAMPLE_survey_S1 -.->|"confounded: metric,units"| E_EXAMPLE_survey_S2
  E_EXAMPLE_survey_S3 -.->|"confounded: metric,units"| E_EXAMPLE_survey_S2
```

| Subset | Members | Matched Dimensions | Direction Concordance | Within-Subset Numeric Summary | Excluded & Counterfactual Barrier |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `subset_01` | `EXAMPLE_survey_S1`, `EXAMPLE_survey_S3` | `budget`, `metric`, `protocol`, `sample_population`, `task`, `units` | 🔴 `unanimous_positive` | suppressed (true_contradiction_do_not_pool_or_average; Δ=6.0 points_0_100 (1.083×)) | `EXAMPLE_survey_S2` ([irreducible_experimental_divergence] metric:not_comparable, units:not_comparable, budget:not_comp… |
| `subset_02` | `EXAMPLE_survey_S1`, `EXAMPLE_survey_S2`, `EXAMPLE_survey_S3` | `task` | unanimous_positive | suppressed (qualitative_scope_only_active_condition_gates_failed) | — |

### Conflict Root-Cause Taxonomy

| Pair | Root-Cause Class | Uniquely Attributable | Recommended Verification Action |
| :--- | :--- | :---: | :--- |
| `EXAMPLE_survey_S1` vs `EXAMPLE_survey_S2` | `multi_factor_confounded` | no | 5 design dimensions differ simultaneously (metric, units, budget, sample_population, protocol); outcome disagreement is… |
| `EXAMPLE_survey_S1` vs `EXAMPLE_survey_S3` | `matched_condition_true_contradiction` | no | Declared required conditions match, yet outcomes contradict; investigate unmeasured confounders (e.g., protocol impleme… |
| `EXAMPLE_survey_S2` vs `EXAMPLE_survey_S3` | `multi_factor_confounded` | no | 5 design dimensions differ simultaneously (metric, units, budget, sample_population, protocol); outcome disagreement is… |

## 4. Conditional Consensus & Cross-Document Evidence Cards

### `SQ1_math_score_same_protocol` — 🔴 TRUE CONTRADICTION (Matched Conditions)

- **Documents**: `EXAMPLE_survey_S1`, `EXAMPLE_survey_S3`
- **Question-Scoped Gate Status**: `comparable` (required: `task, metric, units, protocol, budget`)
- **Explanation**: S1 reports a tutored mean of 78 and S3 reports 72 on the same remote grade-8 math comparison. Class: `true_contradiction`.
- **Traceable Evidence**:
  - `EXAMPLE_survey_S1` `[§EXAMPLE_survey_S1:p010]`: "78"
  - `EXAMPLE_survey_S3` `[§EXAMPLE_survey_S3:p010]`: "72"
  - `EXAMPLE_survey_S3` `[§EXAMPLE_survey_S3:p008]`: "Protocol labels match"

### `SQ2_cross_metric_rank` — 🟠 FALSE CONFLICT (Incomparable Conditions)

- **Documents**: `EXAMPLE_survey_S1`, `EXAMPLE_survey_S2`
- **Question-Scoped Gate Status**: `not_comparable` (required: `metric, units, sample_population, protocol`)
- **Explanation**: 78 math points and a 3.4 GPA are both numbers, but they are not comparable: `metric`, `units`, `sample_population`, and `protocol` differ. Class: `false_conflict`. Do not rank or average them.
- **Traceable Evidence**:
  - `EXAMPLE_survey_S1` `[§EXAMPLE_survey_S1:p010]`: "78"
  - `EXAMPLE_survey_S2` `[§EXAMPLE_survey_S2:p010]`: "3.4"
  - `EXAMPLE_survey_S2` `[§EXAMPLE_survey_S2:p008]`: "0–4.0 scale"

### `SQ3_citation` — 🟣 CITATION DISTORTION

- **Documents**: `EXAMPLE_survey_S1`, `EXAMPLE_survey_S3`
- **Question-Scoped Gate Status**: `comparable` (required: `task`)
- **Explanation**: S3 says S1 nearly doubles mastery in two weeks. S1 actually reports end-of-term scores of 78 versus 71. Class: `citation_distortion`.
- **Traceable Evidence**:
  - `EXAMPLE_survey_S3` `[§EXAMPLE_survey_S3:p012]`: "nearly doubles math mastery within two weeks"
  - `EXAMPLE_survey_S1` `[§EXAMPLE_survey_S1:p010]`: "78 ... 71"

## 5. Epistemic Claim-Evidence Calibration & Hedge-Decay Audit (Self-Inflated: `0`, Hedge-Decay Links: `1`)

| Entity | Author Claim Level | Evidence-Backed Level | Self-Inflation ΔL | Calibrated |
| :--- | :--- | :--- | :---: | :---: |
| `EXAMPLE_survey_S1` (`§EXAMPLE_survey_S1:p012`) | `L2_conditional_empirical` | `L2_conditional_empirical` | `+0` | yes |
| `EXAMPLE_survey_S2` (`§EXAMPLE_survey_S2:p012`) | `L2_conditional_empirical` | `L2_conditional_empirical` | `+0` | yes |
| `EXAMPLE_survey_S3` (`§EXAMPLE_survey_S3:p012`) | `L2_conditional_empirical` | `L2_conditional_empirical` | `+0` | yes |

| Citation Link | Cited Original Level | Citing Text Level | Telephone-Game ΔL | Hedge Decay |
| :--- | :--- | :--- | :---: | :---: |
| `EXAMPLE_survey_S3` `§EXAMPLE_survey_S3:p012` → `EXAMPLE_survey_S1` `§EXAMPLE_survey_S1:p010` | `L2_conditional_empirical` | `L2_conditional_empirical` | `+0` | 🔴 yes |

## 6. Actionable Experimental Replication & Resolution Blueprint

| Priority | Action Type | Target Studies | Hold Constant | Target Factor / Gap | Recommended Protocol |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P1_critical` | `resolve_matched_condition_contradiction` | `EXAMPLE_survey_S1`, `EXAMPLE_survey_S3` | `budget`, `metric`, `protocol`, `sample_population` | `unmeasured_confounders`, `calibration_and_controls` | Replicate while holding budget, metric, protocol, sample_population, task constant and explicitly auditing measurement/… |

## 7. Stratified Spot-Check Sampling Audit (`7` High-Risk & Stratified Cells)

| Stratum | Document | Paragraph | Ref | Recorded Value | Char Span | Source Snippet |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `true_contradiction` | `EXAMPLE_survey_S1` | `§EXAMPLE_survey_S1:p010` | `SQ1_math_score_same_protocol` | true_contradiction | `[26, 28]` | 78 (SD 9). Control mea |
| `true_contradiction` | `EXAMPLE_survey_S3` | `§EXAMPLE_survey_S3:p010` | `SQ1_math_score_same_protocol` | true_contradiction | `[15, 17]` | 72 (SD 8); control mea |
| `citation_distortion` | `EXAMPLE_survey_S3` | `§EXAMPLE_survey_S3:p012` | `SQ3_citation` | citation_distortion | `[239, 283]` | nearly doubles math mastery within two weeks—an overstatement re |
| `citation_distortion` | `EXAMPLE_survey_S1` | `§EXAMPLE_survey_S1:p010` | `SQ3_citation` | citation_distortion | — | 78 ... 71 |
| `stratified_reported_numeric` | `EXAMPLE_survey_S1` | `§EXAMPLE_survey_S1:p010` | `metric.metric_value` | 78 | `[0, 28]` | Tutored mean math score = 78 (SD 9). Control mea |
| `stratified_reported_numeric` | `EXAMPLE_survey_S2` | `§EXAMPLE_survey_S2:p010` | `metric.metric_value` | 3.4 | `[0, 23]` | Bootcamp GPA mean = 3.4; comparison mean = |
| `stratified_reported_numeric` | `EXAMPLE_survey_S3` | `§EXAMPLE_survey_S3:p010` | `metric.metric_value` | 72 | `[0, 17]` | Tutored mean = 72 (SD 8); control mea |

## 8. Uncertainties, Anomalies & Human Handoff

- **`unreported_matrix_field`** (`EXAMPLE_survey_S1`, `data.dataset_version`, `§EXAMPLE_survey_S1:p008`): Field 'data.dataset_version' is unreported in EXAMPLE_survey_S1.
- **`unreported_matrix_field`** (`EXAMPLE_survey_S2`, `data.dataset_version`, `§EXAMPLE_survey_S2:p006`): Field 'data.dataset_version' is unreported in EXAMPLE_survey_S2.
- **`unreported_matrix_field`** (`EXAMPLE_survey_S3`, `data.dataset_version`, `§EXAMPLE_survey_S3:p008`): Field 'data.dataset_version' is unreported in EXAMPLE_survey_S3.
- **`unresolved_true_contradiction`** (`EXAMPLE_survey_S1` vs `EXAMPLE_survey_S3`, `SQ1_math_score_same_protocol`): Matched-condition contradiction on SQ1_math_score_same_protocol; root causal factor remains unresolved from declared conditions alone.
- **`anti_pooling_violations`**: count=1
