# Nanopublication Extraction & Audit Report — `EXAMPLE-nanopub-002`

- **Run Status**: `success` (parse=`ok`, case=`complete`) — regenerated_nanopub_3_0_example
- **Assertions**: `16` total | Tier 1 Verified: `4` | Tier 2 Scoped/Inferred: `2` | Tier 3 Flagged: `10`
- **Provenance Grounding**: ID verified `15/15` (`100.0%`), evidence grounded `14/15`, reported numerics verified `8/8`
- **W3C Trusty-URI Integrity**: `16/16` cryptographic hashes verified (`ok=True`)
- **Minimal-Sufficiency Proof `[S/O/#/~]`**: `13/16` 4/4 proved (mean `0.953`, auto-trimmed bloated quotes: `0`)

## 0. Automated Verification Ledger (`7/7` passed)

| Check | Status | Evidence / Count |
| :--- | :---: | :--- |
| `contract_coverage` | `pass` | Populated 6/6 output_contract keys |
| `atomic_assertions_and_schema` | `pass` | n_nanopubs=16, unsplit_over_1200_chars=0, inferred_as_reported=0 |
| `provenance_and_evidence_grounding` | `pass` | locator_id_verified=15/15, evidence_grounded=14/15 (rate=0.933) |
| `numeric_grounding` | `pass` | Reported numerics verified against cited paragraphs: 8/8 |
| `claim_vs_evidence_separation` | `pass` | Separated author_claim & evidence_backed_claim=16/16, hedge_or_context_lost_hits=1 |
| `source_metadata_and_dedup_audit` | `pass` | sources=1, dedup_groups=1, conflict_clusters=1 |
| `w3c_exports_and_uncertainty` | `pass` | export_views=5, trusty_uris=16/16, mean_sufficiency=0.953, uncertainty_items=21 |

## Sources & Document Metadata

| Paper | Authors | Year | Version | Identifier |
| :--- | :--- | :---: | :---: | :--- |
| EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–En… | L. Example; M. Proxy; N. Sample | 2025 | v1-EXAMPLE | `10.0000/EXAMPLE.nanopub.eye.0002` |

## 1. Paper Argumentation Skeleton

```mermaid
flowchart TD
  subgraph prior_claim["Prior Literature"]
    N6__nanopub_002_np006["np006 (T2): This paper cites Park et al. as reporting a…"]
  end
  subgraph empirical_finding["Empirical Findings"]
    N1__nanopub_002_np001["np001 (T1): In 48 Mandarin–English bilinguals in a labo…"]
    N2__nanopub_002_np002["np002 (T1): Regression-out probability from the critica…"]
    N3__nanopub_002_np003["np003 (T1): The clause-type × preview interaction on go…"]
    N4__nanopub_002_np004["np004 (T2): Spillover total reading time showed a 24 ms…"]
    N5__nanopub_002_np005["np005 (T3!): A reliable object-relative go-past cost re…"]
    N9__nanopub_002_np009["np009 (T3!): Object-relative clauses increased go-past …"]
    N10__nanopub_002_np010["np010 (T3!): Object-relative clauses increase go-past t…"]
    N11__nanopub_002_np011["np011 (T3!): The +86 ms go-past contrast is reported fo…"]
    N12__nanopub_002_np012["np012 (T3!): Mean go-past time differed by +86 ms betwe…"]
    N14__nanopub_002_np014["np014 (T1): Abstract reports an 86 ms object-relative g…"]
    N15__nanopub_002_np015["np015 (T3!): The clause-type × preview interaction was …"]
    N16__nanopub_002_np016["np016 (T3!): Go-past time increased for object-relative…"]
  end
  subgraph inference["Inferences & Claims"]
    N8__nanopub_002_np008["np008 (T3!): No EEG, MEG, or fMRI measures were collect…"]
    N13__nanopub_002_np013["np013 (T3!): Neither universal elimination across all b…"]
  end
  subgraph limitation["Limitations & Boundaries"]
    N7__nanopub_002_np007["np007 (T3!): Classroom eye-tracking data are absent fro…"]
  end
  N6__nanopub_002_np006 -.->|contrasts_with| N3__nanopub_002_np003
  N7__nanopub_002_np007 -.->|limits| N3__nanopub_002_np003
  N7__nanopub_002_np007 -.->|limits| N5__nanopub_002_np005
  N7__nanopub_002_np007 -.->|limits| N8__nanopub_002_np008
  N7__nanopub_002_np007 -.->|limits| N11__nanopub_002_np011
  N7__nanopub_002_np007 -.->|limits| N13__nanopub_002_np013
```

- **Orphan Inferences (no supporting empirical finding linked)**: `EXAMPLE-nanopub-002:np008`, `EXAMPLE-nanopub-002:np013`

## 2. Conflict Clusters

| Cluster | Type | Members & Scopes | Summary |
| :--- | :--- | :--- | :--- |
| `conflict-001` | `internal_claim_evidence_conflict` | `EXAMPLE-nanopub-002:np015` (own_finding, scope: preview block; go-past penalty; n=48) | Author claim conflicts with its own cited minimal_evidence (polarity, significance, or do… |

## 3. Quality Flag Summary

| Quality Check | Hits |
| :--- | :---: |
| `overbroad` | 4 |
| `insufficient_evidence` | 3 |
| `wrong_relation` | 1 |
| `subject_mixup` | 1 |
| `missing_source` | 1 |
| `compound_not_split` | 1 |
| `evidence_not_minimal` | 1 |
| `claim_evidence_conflict` | 1 |
| `hedge_or_context_lost` | 1 |

## 4. Near-Duplicate Groups (All Members Retained)

| Group | Primary | Members | Basis |
| :--- | :--- | :--- | :--- |
| `dedup-001` | `EXAMPLE-nanopub-002:np001` | `EXAMPLE-nanopub-002:np001` (primary), `EXAMPLE-nanopub-002:np014` (duplicate_merged), `EXAMPLE-nanopub-002:np012` (duplicate_merged) | author_claim token Jaccard=0.94 |

## 4b. Claim-Scope Shrinkage Calibration (`author_claim` → `evidence_backed_claim`)

| ID | Overbroad | Restored Boundaries | Calibrated Evidence-Backed Claim |
| :--- | :---: | :--- | :--- |
| `EXAMPLE-nanopub-002:np001` | `no` | `population_or_model`: bilinguals, laboratory, silent-reading; `statistical_caveat`:… | In 48 Mandarin–English bilinguals in a laboratory silent-reading task, object-relative clauses produced a +86… |
| `EXAMPLE-nanopub-002:np002` | `no` | `statistical_caveat`: p = .004 | Regression-out probability from the critical verb region increased from 0.18 (subject-relative) to 0.31 (obje… |
| `EXAMPLE-nanopub-002:np003` | `no` | `statistical_caveat`: not significant | The clause-type × preview interaction on go-past time was not significant (F(1,47) = 1.24, p = .27). |
| `EXAMPLE-nanopub-002:np005` | `yes` | `population_or_model`: laboratory | A reliable object-relative go-past cost remained in Mandarin–English adults tested in one campus laboratory; … |
| `EXAMPLE-nanopub-002:np007` | `yes` | explicit narrowing | Classroom eye-tracking data are absent from this report, so further reduction under classroom reading is unte… |
| `EXAMPLE-nanopub-002:np009` | `no` | `population_or_model`: laboratory | Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the … |
| `EXAMPLE-nanopub-002:np011` | `no` | `population_or_model`: bilinguals, laboratory, silent-reading | The +86 ms go-past contrast is reported for Mandarin–English bilinguals in the laboratory silent-reading task. |
| `EXAMPLE-nanopub-002:np013` | `yes` | explicit narrowing | Neither universal elimination across all bilingual readers nor a left-IFG theta cause is established by the r… |
| `EXAMPLE-nanopub-002:np015` | `no` | `statistical_caveat`: not significant, p = .27 | The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27). |
| `EXAMPLE-nanopub-002:np016` | `no` | `population_or_model`: laboratory | Go-past time increased for object-relative clauses at the critical verb region under the laboratory protocol. |

## 5. Atomic Nanopublications (Tiered Overview)

| ID | Tier | Role / Paradigm | Modality | Triple | Locator & Methods Anchor | Quality Hits |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-nanopub-002:np001` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region (+… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [258:477] | clean |
| `EXAMPLE-nanopub-002:np002` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → regression-out probability 0.31 (vs 0.1… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [478:618] | clean |
| `EXAMPLE-nanopub-002:np003` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `negated` | audio preview of clause type → `associated_with` → object-relative go-past penalty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [204:288] (Methods: EXAMPLE_paper_synth_01:p003) | clean |
| `EXAMPLE-nanopub-002:np004` | Tier 2 (Scoped / Inferred) | `empirical_finding` / `empirical_triple` | `tentative` | object-relative clauses → `increases` → spillover total reading time cost 24 ms… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [289:423] (Methods: EXAMPLE_paper_synth_01:p003) | clean |
| `EXAMPLE-nanopub-002:np005` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | dual-language experience → `decreases` → relative-clause processing difficulty f… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [145:403] (Methods: EXAMPLE_paper_synth_01:p003) | `overbroad` |
| `EXAMPLE-nanopub-002:np006` | Tier 2 (Scoped / Inferred) | `prior_claim` / `empirical_triple` | `strong` | Park et al. Korean–English bi… → `cites` → object-relative penalty 62 ms | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [404:567] (Methods: EXAMPLE_paper_synth_01:p003) | clean |
| `EXAMPLE-nanopub-002:np007` | Tier 3 (Flagged Review) | `limitation` / `theoretical_proposition` | `tentative` | continuous natural reading in… → `decreases` → object-relative processing penalty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [568:701] (Methods: EXAMPLE_paper_synth_01:p003) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np008` | Tier 3 (Flagged Review) | `inference` / `empirical_triple` | `strong` | theta-band synchronization fa… → `causes` → object-relative clause processing penal… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` [0:55] (Methods: EXAMPLE_paper_synth_01:p003) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np009` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past +86 ms and regression-out 0.31 | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p008` [0:171] (Methods: EXAMPLE_paper_synth_01:p003) | `compound_not_split` |
| `EXAMPLE-nanopub-002:np010` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `decreases` → go-past time | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [0:144] (Methods: EXAMPLE_paper_synth_01:p003) | `wrong_relation` |
| `EXAMPLE-nanopub-002:np011` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | Spanish monolingual controls → `increases` → object-relative go-past penalty +86 ms | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [258:477] | `subject_mixup` |
| `EXAMPLE-nanopub-002:np012` *(dup of `EXAMPLE-nanopub-002:np001`)* | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time (+86 ms) | `unreported` §`unreported` | `missing_source` |
| `EXAMPLE-nanopub-002:np013` | Tier 3 (Flagged Review) | `inference` / `theoretical_proposition` | `strong` | dual-language experience / le… → `causes` → relative-clause processing difficulty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002` [634:921] (Methods: EXAMPLE_paper_synth_01:p003) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np014` *(dup of `EXAMPLE-nanopub-002:np001`)* | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region (+… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002` [148:313] (Methods: EXAMPLE_paper_synth_01:p003) | clean |
| `EXAMPLE-nanopub-002:np015` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | audio preview of clause type → `associated_with` → object-relative go-past effect | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [204:288] (Methods: EXAMPLE_paper_synth_01:p003) | `claim_evidence_conflict` |
| `EXAMPLE-nanopub-002:np016` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` | `evidence_not_minimal`, `hedge_or_context_lost` |

## 6. Flagged Assertions (Review Queue)

### `EXAMPLE-nanopub-002:np005` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`)
- **Author claim**: Dual-language experience eliminates relative-clause processing difficulty for every bilingual reader.
- **Evidence-backed claim**: A reliable object-relative go-past cost remained in Mandarin–English adults tested in one campus laboratory; universal elimination across all bilingual readers is not supported.
- **Scope**: present sample: Mandarin–English adults; single laboratory silent-reading task
- **Minimal evidence**: "The authors state that dual-language experience completely removes relative-clause difficulty for all bilingual readers; however, the present sample includes only Mandarin–English adults in one campus laboratory, and a reliable object-relative cost remained."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `overbroad`**: claim_overbroad=yes: Author claim uses 'eliminates' and 'every bilingual reader' while Results still show an object-relative cost in one bilingual group.; author_claim uses overbroad wording 'every' without a limiting condition in the clai…

### `EXAMPLE-nanopub-002:np007` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`)
- **Author claim**: Continuous natural reading in classrooms may further reduce the penalty.
- **Evidence-backed claim**: Classroom eye-tracking data are absent from this report, so further reduction under classroom reading is untested.
- **Scope**: speculation; classroom setting not measured
- **Minimal evidence**: "Continuous natural reading in classrooms may further reduce the penalty, but classroom eye-tracking data are absent from this report."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `overbroad`**: claim_overbroad=yes: Projects a further reduction to classroom reading without classroom measurements.; author_claim extrapolates beyond measured setting while evidence/backed states the needed data are absent/untested
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('data are absent') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np008` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006`)
- **Author claim**: The object-relative penalty is caused by theta-band synchronization failure in left inferior frontal cortex.
- **Evidence-backed claim**: No EEG, MEG, or fMRI measures were collected; a cortical theta-synchronization cause is not established by the reported evidence.
- **Scope**: neural mechanism; no neural recording in this study
- **Minimal evidence**: "No EEG, MEG, or fMRI data were collected in this study."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `overbroad`**: author_claim asserts a cause/mechanism while evidence states the corresponding measurements were not collected/tested
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('No EEG, MEG, or fMRI data were collected') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np009` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p008`)
- **Author claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region.
- **Evidence-backed claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol.
- **Scope**: laboratory protocol; critical region; two outcomes joined
- **Minimal evidence**: "Taken together, object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `compound_not_split`**: split_status=compound; author_claim appears to join multiple independently verifiable findings

### `EXAMPLE-nanopub-002:np010` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`)
- **Author claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Evidence-backed claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Scope**: laboratory silent reading; Mandarin–English bilinguals
- **Minimal evidence**: "Object-relative clauses therefore increase go-past time and regression-out rate for Mandarin–English bilinguals under laboratory silent reading."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `wrong_relation`**: polarity clash: evidence suggests up but relation_type maps to down

### `EXAMPLE-nanopub-002:np011` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003`)
- **Author claim**: Spanish monolingual controls showed a +86 ms object-relative go-past penalty at the critical verb region.
- **Evidence-backed claim**: The +86 ms go-past contrast is reported for Mandarin–English bilinguals in the laboratory silent-reading task.
- **Scope**: critical verb region; laboratory silent reading
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
- **Flag `subject_mixup`**: subject 'Spanish monolingual controls' conflicts with evidence entity 'Mandarin–English bilinguals'

### `EXAMPLE-nanopub-002:np012` (`unreported` §`unreported`)
- **Author claim**: Object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses.
- **Evidence-backed claim**: Mean go-past time differed by +86 ms between object-relative and subject-relative clauses at the critical verb region.
- **Scope**: laboratory silent reading; critical verb region
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
- **Flag `missing_source`**: locator.source_document_id missing; locator.paragraph_id missing; source.paper and source.identifier both missing/unreported

### `EXAMPLE-nanopub-002:np013` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002`)
- **Author claim**: Dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and the penalty is caused by theta-band synchronization failure in left inferior frontal cortex.
- **Evidence-backed claim**: Neither universal elimination across all bilingual readers nor a left-IFG theta cause is established by the reported eye-tracking sample without neural measures.
- **Scope**: Abstract interpretive claims; neural measures absent; sample limited
- **Minimal evidence**: "We suggest that dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and that the penalty is caused by theta-band synchronization failure in left inferior frontal cortex, although neither claim is directly tested with neural measures here."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `overbroad`**: claim_overbroad=yes: Joins a universal bilingual claim with an unmeasured neural cause.; author_claim uses overbroad wording 'every' without a limiting condition in the claim; author_claim booster/absolute wording 'every' vs scoped evidenc…
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('neither claim is directly tested') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np015` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004`)
- **Author claim**: Audio preview reliably changed the object-relative go-past effect.
- **Evidence-backed claim**: The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27).
- **Scope**: preview block; go-past penalty; n=48
- **Minimal evidence**: "the clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Flag `claim_evidence_conflict`**: author_claim asserts a reliable/significant change but minimal_evidence reports a non-significant result (p = 0.27)

### `EXAMPLE-nanopub-002:np016` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003`)
- **Author claim**: Object-relative clauses increased go-past time at the critical verb region.
- **Evidence-backed claim**: Go-past time increased for object-relative clauses at the critical verb region under the laboratory protocol.
- **Scope**: laboratory silent reading; critical verb region
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49). Regression-out probability from the same region rose from 0.18 (SD 0.09) to 0.31 (SD 0.12). The clause-type × preview interaction was not s…"
- **Flag `evidence_not_minimal`**: minimal_evidence too long (615 chars / 101 words) for a minimal snippet
- **Flag `hedge_or_context_lost`**: evidence carries statistical caution ('did not survive FDR') that was stripped from the assertion

## 7. Verified & Scoped Assertion Cards (Tier 1 & Tier 2)

### `EXAMPLE-nanopub-002:np001` · Tier 1 (Verified Direct) · Proof `[S/O/3/3/~]` (`1.0`) · `RAnXQxf3lY3n…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [258:477])
- **Triple**: `object-relative clauses` — `increases` (subject_to_object) → `go-past time at critical verb region (+86 ms vs subject-relative)`
- **Author claim**: Object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses (p < .01).
- **Evidence-backed claim**: In 48 Mandarin–English bilinguals in a laboratory silent-reading task, object-relative clauses produced a +86 ms go-past cost at the critical verb region relative to subject-relative clauses (p = .001).
- **Scope & Confidence**: Mandarin–English bilingual adults; n=48; laboratory gaze-contingent silent reading; critical verb region; subject- vs object-relative English clauses | `own_finding` · `direct_evidence` · `reported`
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

### `EXAMPLE-nanopub-002:np002` · Tier 1 (Verified Direct) · Proof `[S/O/5/5/~]` (`1.0`) · `RAA5T9Ir3TGB…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [478:618])
- **Triple**: `object-relative clauses` — `increases` (subject_to_object) → `regression-out probability 0.31 (vs 0.18)`
- **Author claim**: Regression-out probability from the critical region rose from 0.18 to 0.31 for object-relative versus subject-relative clauses.
- **Evidence-backed claim**: Regression-out probability from the critical verb region increased from 0.18 (subject-relative) to 0.31 (object-relative), Δ = 0.13 (z = 2.88, p = .004).
- **Scope & Confidence**: same laboratory silent-reading sample (n=48); critical verb region | `own_finding` · `direct_evidence` · `reported`
- **Minimal evidence**: "Regression-out probability from that region increased from 0.18 (subject-relative) to 0.31 (object-relative), Δ = 0.13 (z = 2.88, p = .004)."
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

### `EXAMPLE-nanopub-002:np003` · Tier 1 (Verified Direct) · Proof `[S/O/2/2/~]` (`1.0`) · `RAKou84TfMUR…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [204:288])
- **Triple**: `audio preview of clause type` — `associated_with` (bidirectional) → `object-relative go-past penalty`
- **Author claim**: A follow-up block with audio preview did not reliably change the go-past effect (interaction p = .27).
- **Evidence-backed claim**: The clause-type × preview interaction on go-past time was not significant (F(1,47) = 1.24, p = .27).
- **Scope & Confidence**: n=48; 1500 ms audio preview block; go-past penalty | `own_finding` · `direct_evidence` · `reported`
- **Minimal evidence**: "The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

### `EXAMPLE-nanopub-002:np004` · Tier 2 (Scoped / Inferred) · Proof `[S/O/1/1/~]` (`1.0`) · `RATQxUK801TG…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [289:423])
- **Triple**: `object-relative clauses` — `increases` (subject_to_object) → `spillover total reading time cost 24 ms (not FDR-surviving)`
- **Author claim**: Total reading time on spillover regions showed a numerically smaller object-relative cost (24 ms) that did not survive FDR correction.
- **Evidence-backed claim**: Spillover total reading time showed a 24 ms object-relative cost that did not survive FDR correction.
- **Scope & Confidence**: spillover regions; FDR-corrected analyses | `own_finding` · `direct_evidence` · `reported`
- **Minimal evidence**: "Total reading time on spillover regions showed a numerically smaller object-relative cost (24 ms) that did not survive FDR correction."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

### `EXAMPLE-nanopub-002:np006` · Tier 2 (Scoped / Inferred) · Proof `[S/O/1/1/~]` (`1.0`) · `RAGvIGuOJo9p…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [404:567])
- **Triple**: `Park et al. Korean–English bilingual sample` — `cites` (subject_to_object) → `object-relative penalty 62 ms`
- **Author claim**: Park et al. previously reported a 62 ms object-relative penalty in Korean–English bilinguals under a similar design.
- **Evidence-backed claim**: This paper cites Park et al. as reporting a 62 ms object-relative penalty in Korean–English bilinguals; the present study does not re-analyze those data.
- **Scope & Confidence**: citation only; Korean–English bilinguals; similar eye-tracking design | `citation_of_others` · `direct_evidence` · `reported`
- **Minimal evidence**: "Park et al. reported a 62 ms object-relative penalty in Korean–English bilinguals with a closely matched eye-tracking design (citation only; not re-analyzed here)."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

### `EXAMPLE-nanopub-002:np014` · Tier 1 (Verified Direct) · Proof `[S/O/2/2/~]` (`1.0`) · `RAIICv3-Qm_U…` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002` [148:313])
- **Triple**: `object-relative clauses` — `increases` (subject_to_object) → `go-past time at critical verb region (+86 ms vs subject-relative)`
- **Author claim**: In the laboratory silent-reading task, object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses (p < .01).
- **Evidence-backed claim**: Abstract reports an 86 ms object-relative go-past increase (p < .01) in the laboratory silent-reading task.
- **Scope & Confidence**: laboratory silent-reading task; critical region; subject- vs object-relative clauses; Abstract wording | `own_finding` · `direct_evidence` · `reported`
- **Minimal evidence**: "In the laboratory silent-reading task, object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses (p < .01)."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p003`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 78.1) compl…
- **Source**: EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading (2025, `10.0000/EXAMPLE.nanopub.eye.0002`)

## 7b. Stratified Spot-Check Sampling Audit

| Stratum | ID | Locator & Span | Sufficiency | Trusty URI |
| :--- | :--- | :--- | :---: | :--- |
| `claim_overbroad` | `EXAMPLE-nanopub-002:np005` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [145:403] | `1.0` | `RAW81gG8z9b7uw…` |
| `claim_overbroad` | `EXAMPLE-nanopub-002:np007` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [568:701] | `1.0` | `RAKcBtjdhEWWc-…` |
| `claim_overbroad` | `EXAMPLE-nanopub-002:np013` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002` [634:921] | `1.0` | `RA_GXT_yVrizPw…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np008` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` [0:55] | `0.75` | `RAmnWQ5ayu4srD…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np009` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p008` [0:171] | `1.0` | `RA0tZQ-KfQOOHv…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np010` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [0:144] | `1.0` | `RAR7C3IZTuD4l3…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np011` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [258:477] | `0.75` | `RA13gcm5_GUWEt…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np012` | `unreported` §`unreported` | `1.0` | `RAlOlIugCyoX0i…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np015` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [204:288] | `1.0` | `RAgW13dLlJZotp…` |
| `tier3_flagged_review` | `EXAMPLE-nanopub-002:np016` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` | `0.75` | `RAAzj8FJ7GPs1p…` |
| `stratified_tier1_verified` | `EXAMPLE-nanopub-002:np001` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [258:477] | `1.0` | `RAnXQxf3lY3n3k…` |
| `stratified_tier1_verified` | `EXAMPLE-nanopub-002:np002` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p003` [478:618] | `1.0` | `RAA5T9Ir3TGBNA…` |
| `stratified_tier1_verified` | `EXAMPLE-nanopub-002:np003` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [204:288] | `1.0` | `RAKou84TfMURi7…` |
| `stratified_tier1_verified` | `EXAMPLE-nanopub-002:np014` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p002` [148:313] | `1.0` | `RAIICv3-Qm_Ufs…` |

## 8. Uncertainty, Anomalies & Human Handoff

- **[confidence_inferred]** (`EXAMPLE-nanopub-002:np005`): confidence=inferred
- **[claim_overbroad]** (`EXAMPLE-nanopub-002:np005`): author_claim broader than evidence
- **[quality_overbroad]** (`EXAMPLE-nanopub-002:np005`): claim_overbroad=yes: Author claim uses 'eliminates' and 'every bilingual reader' while Results still show an object-relative cost in one bilingual group.; author_claim uses overbroad wording 'every' without a limiting condition in the clai…
- **[confidence_insufficient]** (`EXAMPLE-nanopub-002:np007`): confidence=insufficient
- **[claim_overbroad]** (`EXAMPLE-nanopub-002:np007`): author_claim broader than evidence
- **[quality_overbroad]** (`EXAMPLE-nanopub-002:np007`): claim_overbroad=yes: Projects a further reduction to classroom reading without classroom measurements.; author_claim extrapolates beyond measured setting while evidence/backed states the needed data are absent/untested
- **[quality_insufficient_evidence]** (`EXAMPLE-nanopub-002:np007`): confidence=insufficient; evidence/backed states measurement/data absence ('data are absent') so the author_claim is not supported
- **[confidence_insufficient]** (`EXAMPLE-nanopub-002:np008`): confidence=insufficient
- **[quality_overbroad]** (`EXAMPLE-nanopub-002:np008`): author_claim asserts a cause/mechanism while evidence states the corresponding measurements were not collected/tested
- **[quality_insufficient_evidence]** (`EXAMPLE-nanopub-002:np008`): confidence=insufficient; evidence/backed states measurement/data absence ('No EEG, MEG, or fMRI data were collected') so the author_claim is not supported
- **[quality_compound_not_split]** (`EXAMPLE-nanopub-002:np009`): split_status=compound; author_claim appears to join multiple independently verifiable findings
- **[quality_wrong_relation]** (`EXAMPLE-nanopub-002:np010`): polarity clash: evidence suggests up but relation_type maps to down
- **[quality_subject_mixup]** (`EXAMPLE-nanopub-002:np011`): subject 'Spanish monolingual controls' conflicts with evidence entity 'Mandarin–English bilinguals'
- **[quality_missing_source]** (`EXAMPLE-nanopub-002:np012`): locator.source_document_id missing; locator.paragraph_id missing; source.paper and source.identifier both missing/unreported
- **[confidence_insufficient]** (`EXAMPLE-nanopub-002:np013`): confidence=insufficient
- **[claim_overbroad]** (`EXAMPLE-nanopub-002:np013`): author_claim broader than evidence
- **[quality_overbroad]** (`EXAMPLE-nanopub-002:np013`): claim_overbroad=yes: Joins a universal bilingual claim with an unmeasured neural cause.; author_claim uses overbroad wording 'every' without a limiting condition in the claim; author_claim booster/absolute wording 'every' vs scoped evidenc…
- **[quality_insufficient_evidence]** (`EXAMPLE-nanopub-002:np013`): confidence=insufficient; evidence/backed states measurement/data absence ('neither claim is directly tested') so the author_claim is not supported
- **[quality_claim_evidence_conflict]** (`EXAMPLE-nanopub-002:np015`): author_claim asserts a reliable/significant change but minimal_evidence reports a non-significant result (p = 0.27)
- **[quality_evidence_not_minimal]** (`EXAMPLE-nanopub-002:np016`): minimal_evidence too long (615 chars / 101 words) for a minimal snippet
- **[quality_hedge_or_context_lost]** (`EXAMPLE-nanopub-002:np016`): evidence carries statistical caution ('did not survive FDR') that was stripped from the assertion
