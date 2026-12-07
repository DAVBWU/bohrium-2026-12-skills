# Nanopublication Extraction & Audit Report — `EXAMPLE-nanopub-002`

- **Run Status**: `success` — completed_conditional_verifiable_assertions
- **Assertions Extracted**: `16` (with quality flags: `10`)
- **Provenance Grounding**: ID verified `15/15` (`100.0%`), evidence grounded `14/15`, reported numerics verified `8/8`

## 1. Quality Flag Summary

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

## 2. Near-Duplicate Groups (All Members Retained)

| Group | Primary | Members | Basis |
| :--- | :--- | :--- | :--- |
| `dedup-001` | `EXAMPLE-nanopub-002:np001` | `EXAMPLE-nanopub-002:np001` (primary), `EXAMPLE-nanopub-002:np014` (duplicate_merged), `EXAMPLE-nanopub-002:np012` (duplicate_merged) | author_claim token Jaccard=0.94 |

## 3. Atomic Nanopublications

| ID | Type | Triple (`subject` → `relation` → `object`) | Confidence | Locator | Quality Hits |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-nanopub-002:np001` | `own_finding` | object-relative clauses → `increases` → go-past time at critical verb region (+86 ms… | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` | clean |
| `EXAMPLE-nanopub-002:np002` | `own_finding` | object-relative clauses → `increases` → regression-out probability 0.31 (vs 0.18) | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` | clean |
| `EXAMPLE-nanopub-002:np003` | `own_finding` | audio preview of clause type → `associated_with` → object-relative go-past penalty | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` | clean |
| `EXAMPLE-nanopub-002:np004` | `own_finding` | object-relative clauses → `increases` → spillover total reading time cost 24 ms (not… | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` | clean |
| `EXAMPLE-nanopub-002:np005` | `own_finding` | dual-language experience → `decreases` → relative-clause processing difficulty for ev… | `inferred` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` | `overbroad` |
| `EXAMPLE-nanopub-002:np006` | `citation_of_others` | Park et al. Korean–English bilingu… → `cites` → object-relative penalty 62 ms | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` | clean |
| `EXAMPLE-nanopub-002:np007` | `speculation` | continuous natural reading in clas… → `decreases` → object-relative processing penalty | `insufficient` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np008` | `own_finding` | theta-band synchronization failure… → `causes` → object-relative clause processing penalty | `insufficient` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p009` | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np009` | `own_finding` | object-relative clauses → `increases` → go-past +86 ms and regression-out 0.31 | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p012` | `compound_not_split` |
| `EXAMPLE-nanopub-002:np010` | `own_finding` | object-relative clauses → `decreases` → go-past time | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` | `wrong_relation` |
| `EXAMPLE-nanopub-002:np011` | `own_finding` | Spanish monolingual controls → `increases` → object-relative go-past penalty +86 ms | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` | `subject_mixup` |
| `EXAMPLE-nanopub-002:np012` *(dup of `EXAMPLE-nanopub-002:np001`)* | `own_finding` | object-relative clauses → `increases` → go-past time (+86 ms) | `reported` | `` §`` | `missing_source` |
| `EXAMPLE-nanopub-002:np013` | `speculation` | dual-language experience / left IF… → `causes` → relative-clause processing difficulty | `insufficient` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np014` *(dup of `EXAMPLE-nanopub-002:np001`)* | `own_finding` | object-relative clauses → `increases` → go-past time at critical verb region (+86 ms… | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` | clean |
| `EXAMPLE-nanopub-002:np015` | `own_finding` | audio preview of clause type → `associated_with` → object-relative go-past effect | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` | `claim_evidence_conflict` |
| `EXAMPLE-nanopub-002:np016` | `own_finding` | object-relative clauses → `increases` → go-past time at critical verb region | `reported` | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` | `evidence_not_minimal` |

## 4. Flagged Assertions (Review Queue)

### `EXAMPLE-nanopub-002:np005` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Dual-language experience eliminates relative-clause processing difficulty for every bilingual reader.
- **Evidence-backed claim**: A reliable object-relative go-past cost remained in Mandarin–English adults tested in one campus laboratory; universal elimination across all bilingual readers is not supported.
- **Scope**: present sample: Mandarin–English adults; single laboratory silent-reading task
- **Minimal evidence**: "The authors state that dual-language experience completely removes relative-clause difficulty for all bilingual readers; however, the present sample includes only Mandarin–English adults in one campus laboratory, and a reliable object-rela…"
- **Flag `overbroad`**: claim_overbroad=yes: Author claim uses 'eliminates' and 'every bilingual reader' while Results still show an object-relative cost in one bilingual group.; author_claim uses overbroad wording 'every' …

### `EXAMPLE-nanopub-002:np007` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Continuous natural reading in classrooms may further reduce the penalty.
- **Evidence-backed claim**: Classroom eye-tracking data are absent from this report, so further reduction under classroom reading is untested.
- **Scope**: speculation; classroom setting not measured
- **Minimal evidence**: "Continuous natural reading in classrooms may further reduce the penalty, but classroom eye-tracking data are absent from this report."
- **Flag `overbroad`**: claim_overbroad=yes: Projects a further reduction to classroom reading without classroom measurements.; author_claim extrapolates beyond measured setting while evidence/backed states the needed data …
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('data are absent') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np008` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p009`)
- **Author claim**: The object-relative penalty is caused by theta-band synchronization failure in left inferior frontal cortex.
- **Evidence-backed claim**: No EEG, MEG, or fMRI measures were collected; a cortical theta-synchronization cause is not established by the reported evidence.
- **Scope**: neural mechanism; no neural recording in this study
- **Minimal evidence**: "No EEG, MEG, or fMRI data were collected in this study."
- **Flag `overbroad`**: author_claim asserts a cause/mechanism while evidence states the corresponding measurements were not collected/tested
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('No EEG, MEG, or fMRI data were collected') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np009` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p012`)
- **Author claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region.
- **Evidence-backed claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol.
- **Scope**: laboratory protocol; critical region; two outcomes joined
- **Minimal evidence**: "Taken together, object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol."
- **Flag `compound_not_split`**: split_status=compound; author_claim appears to join multiple independently verifiable findings

### `EXAMPLE-nanopub-002:np010` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Evidence-backed claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Scope**: laboratory silent reading; Mandarin–English bilinguals
- **Minimal evidence**: "Object-relative clauses therefore increase go-past time and regression-out rate for Mandarin–English bilinguals under laboratory silent reading."
- **Flag `wrong_relation`**: polarity clash: evidence suggests up but relation_type maps to down

### `EXAMPLE-nanopub-002:np011` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006`)
- **Author claim**: Spanish monolingual controls showed a +86 ms object-relative go-past penalty at the critical verb region.
- **Evidence-backed claim**: The +86 ms go-past contrast is reported for Mandarin–English bilinguals in the laboratory silent-reading task.
- **Scope**: critical verb region; laboratory silent reading
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
- **Flag `subject_mixup`**: subject 'Spanish monolingual controls' conflicts with evidence entity 'Mandarin–English bilinguals'

### `EXAMPLE-nanopub-002:np012` (`` §``)
- **Author claim**: Object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses.
- **Evidence-backed claim**: Mean go-past time differed by +86 ms between object-relative and subject-relative clauses at the critical verb region.
- **Scope**: laboratory silent reading; critical verb region
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
- **Flag `missing_source`**: locator.source_document_id missing; locator.paragraph_id missing; source.paper and source.identifier both missing/unreported

### `EXAMPLE-nanopub-002:np013` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004`)
- **Author claim**: Dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and the penalty is caused by theta-band synchronization failure in left inferior frontal cortex.
- **Evidence-backed claim**: Neither universal elimination across all bilingual readers nor a left-IFG theta cause is established by the reported eye-tracking sample without neural measures.
- **Scope**: Abstract interpretive claims; neural measures absent; sample limited
- **Minimal evidence**: "We suggest that dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and that the penalty is caused by theta-band synchronization failure in left inferior frontal cortex, although neither cla…"
- **Flag `overbroad`**: claim_overbroad=yes: Joins a universal bilingual claim with an unmeasured neural cause.; author_claim uses overbroad wording 'every' without a limiting condition in the claim; author_claim booster/ab…
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('neither claim is directly tested') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np015` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`)
- **Author claim**: Audio preview reliably changed the object-relative go-past effect.
- **Evidence-backed claim**: The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27).
- **Scope**: preview block; go-past penalty; n=48
- **Minimal evidence**: "the clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
- **Flag `claim_evidence_conflict`**: author_claim asserts a reliable/significant change but minimal_evidence reports a non-significant result (p = 0.27)

### `EXAMPLE-nanopub-002:np016` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Object-relative clauses increased go-past time at the critical verb region.
- **Evidence-backed claim**: Go-past time increased for object-relative clauses at the critical verb region under the laboratory protocol.
- **Scope**: laboratory silent reading; critical verb region
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49). Regression-out prob…"
- **Flag `evidence_not_minimal`**: minimal_evidence too long (615 chars / 101 words) for a minimal snippet; minimal_evidence joins another independently verifiable numeric finding not required by author_claim
