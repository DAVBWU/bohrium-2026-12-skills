# Nanopublication Extraction & Audit Report — `EXAMPLE-nanopub-002`

- **Run Status**: `success` — regenerated_example_outputs_v4
- **Assertions**: `16` total | Tier 1 Verified: `4` | Tier 2 Scoped/Inferred: `2` | Tier 3 Flagged: `10`
- **Provenance Grounding**: ID verified `15/15` (`100.0%`), evidence grounded `14/15`, reported numerics verified `8/8`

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
  N6__nanopub_002_np006 -.->|contextualizes| N15__nanopub_002_np015
  N7__nanopub_002_np007 -.->|limits| N3__nanopub_002_np003
  N7__nanopub_002_np007 -.->|limits| N5__nanopub_002_np005
  N7__nanopub_002_np007 -.->|limits| N8__nanopub_002_np008
  N7__nanopub_002_np007 -.->|limits| N11__nanopub_002_np011
  N7__nanopub_002_np007 -.->|limits| N13__nanopub_002_np013
  N1__nanopub_002_np001 -.->|contradicts| N10__nanopub_002_np010
  N3__nanopub_002_np003 -.->|contradicts| N15__nanopub_002_np015
  N4__nanopub_002_np004 -.->|contradicts| N10__nanopub_002_np010
```

- **Orphan Inferences (no supporting empirical finding linked)**: `EXAMPLE-nanopub-002:np008`, `EXAMPLE-nanopub-002:np013`

## 2. Conflict Clusters

| Cluster | Type | Members & Scopes | Summary |
| :--- | :--- | :--- | :--- |
| `conflict-001` | `scope_or_condition_divergence` | `EXAMPLE-nanopub-002:np001` (own_finding, scope: Mandarin–English bilingual adults; n=48; lab…) vs `EXAMPLE-nanopub-002:np010` (own_finding, scope: laboratory silent reading; Mandarin–English …) | Contrasting claims on bilinguals, clauses, english, go-past (scope_or_condition_divergenc… |
| `conflict-002` | `scope_or_condition_divergence` | `EXAMPLE-nanopub-002:np003` (own_finding, scope: n=48; 1500 ms audio preview block; go-past p…) vs `EXAMPLE-nanopub-002:np015` (own_finding, scope: preview block; go-past penalty; n=48) | Contrasting claims on audio, clause, clause-type, go-past (scope_or_condition_divergence). |
| `conflict-003` | `scope_or_condition_divergence` | `EXAMPLE-nanopub-002:np004` (own_finding, scope: spillover regions; FDR-corrected analyses) vs `EXAMPLE-nanopub-002:np010` (own_finding, scope: laboratory silent reading; Mandarin–English …) | Contrasting claims on clauses, object-relative, reading, time (scope_or_condition_diverge… |
| `conflict-004` | `internal_claim_evidence_conflict` | `EXAMPLE-nanopub-002:np015` (own_finding, scope: preview block; go-past penalty; n=48) | Author claim conflicts with its own cited minimal_evidence (polarity, significance, or do… |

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

## 5. Atomic Nanopublications (Tiered Overview)

| ID | Tier | Role / Paradigm | Modality | Triple | Locator & Methods Anchor | Quality Hits |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-nanopub-002:np001` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region (+… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` [258:477] | clean |
| `EXAMPLE-nanopub-002:np002` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → regression-out probability 0.31 (vs 0.1… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` [478:618] | clean |
| `EXAMPLE-nanopub-002:np003` | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `negated` | audio preview of clause type → `associated_with` → object-relative go-past penalty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [204:288] (Methods: EXAMPLE_paper_synth_01:p006) | clean |
| `EXAMPLE-nanopub-002:np004` | Tier 2 (Scoped / Inferred) | `empirical_finding` / `empirical_triple` | `tentative` | object-relative clauses → `increases` → spillover total reading time cost 24 ms… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [289:423] (Methods: EXAMPLE_paper_synth_01:p006) | clean |
| `EXAMPLE-nanopub-002:np005` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | dual-language experience → `decreases` → relative-clause processing difficulty f… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` [145:403] (Methods: EXAMPLE_paper_synth_01:p006) | `overbroad` |
| `EXAMPLE-nanopub-002:np006` | Tier 2 (Scoped / Inferred) | `prior_claim` / `empirical_triple` | `strong` | Park et al. Korean–English bi… → `cites` → object-relative penalty 62 ms | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` [404:567] (Methods: EXAMPLE_paper_synth_01:p006) | clean |
| `EXAMPLE-nanopub-002:np007` | Tier 3 (Flagged Review) | `limitation` / `theoretical_proposition` | `tentative` | continuous natural reading in… → `decreases` → object-relative processing penalty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` [568:701] (Methods: EXAMPLE_paper_synth_01:p006) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np008` | Tier 3 (Flagged Review) | `inference` / `empirical_triple` | `strong` | theta-band synchronization fa… → `causes` → object-relative clause processing penal… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p009` [0:55] (Methods: EXAMPLE_paper_synth_01:p006) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np009` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past +86 ms and regression-out 0.31 | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p012` [0:171] (Methods: EXAMPLE_paper_synth_01:p006) | `compound_not_split` |
| `EXAMPLE-nanopub-002:np010` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `decreases` → go-past time | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` [0:144] (Methods: EXAMPLE_paper_synth_01:p006) | `wrong_relation` |
| `EXAMPLE-nanopub-002:np011` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | Spanish monolingual controls → `increases` → object-relative go-past penalty +86 ms | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006` [258:477] | `subject_mixup` |
| `EXAMPLE-nanopub-002:np012` *(dup of `EXAMPLE-nanopub-002:np001`)* | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time (+86 ms) | `` §`` | `missing_source` |
| `EXAMPLE-nanopub-002:np013` | Tier 3 (Flagged Review) | `inference` / `theoretical_proposition` | `strong` | dual-language experience / le… → `causes` → relative-clause processing difficulty | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [634:921] (Methods: EXAMPLE_paper_synth_01:p006) | `overbroad`, `insufficient_evidence` |
| `EXAMPLE-nanopub-002:np014` *(dup of `EXAMPLE-nanopub-002:np001`)* | Tier 1 (Verified Direct) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region (+… | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004` [148:313] (Methods: EXAMPLE_paper_synth_01:p006) | clean |
| `EXAMPLE-nanopub-002:np015` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | audio preview of clause type → `associated_with` → object-relative go-past effect | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007` [204:288] (Methods: EXAMPLE_paper_synth_01:p006) | `claim_evidence_conflict` |
| `EXAMPLE-nanopub-002:np016` | Tier 3 (Flagged Review) | `empirical_finding` / `empirical_triple` | `strong` | object-relative clauses → `increases` → go-past time at critical verb region | `EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011` (Methods: EXAMPLE_paper_synth_01:p006) | `evidence_not_minimal`, `hedge_or_context_lost` |

## 6. Flagged Assertions (Review Queue)

### `EXAMPLE-nanopub-002:np005` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Dual-language experience eliminates relative-clause processing difficulty for every bilingual reader.
- **Evidence-backed claim**: A reliable object-relative go-past cost remained in Mandarin–English adults tested in one campus laboratory; universal elimination across all bilingual readers is not supported.
- **Scope**: present sample: Mandarin–English adults; single laboratory silent-reading task
- **Minimal evidence**: "The authors state that dual-language experience completely removes relative-clause difficulty for all bilingual readers; however, the present sample includes only Mandarin–English adults in one campus laboratory, and a reliable object-relative cost remained."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `overbroad`**: claim_overbroad=yes: Author claim uses 'eliminates' and 'every bilingual reader' while Results still show an object-relative cost in one bilingual group.; author_claim uses overbroad wording 'every' without a limiting c…

### `EXAMPLE-nanopub-002:np007` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Continuous natural reading in classrooms may further reduce the penalty.
- **Evidence-backed claim**: Classroom eye-tracking data are absent from this report, so further reduction under classroom reading is untested.
- **Scope**: speculation; classroom setting not measured
- **Minimal evidence**: "Continuous natural reading in classrooms may further reduce the penalty, but classroom eye-tracking data are absent from this report."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `overbroad`**: claim_overbroad=yes: Projects a further reduction to classroom reading without classroom measurements.; author_claim extrapolates beyond measured setting while evidence/backed states the needed data are absent/untested
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('data are absent') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np008` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p009`)
- **Author claim**: The object-relative penalty is caused by theta-band synchronization failure in left inferior frontal cortex.
- **Evidence-backed claim**: No EEG, MEG, or fMRI measures were collected; a cortical theta-synchronization cause is not established by the reported evidence.
- **Scope**: neural mechanism; no neural recording in this study
- **Minimal evidence**: "No EEG, MEG, or fMRI data were collected in this study."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `overbroad`**: author_claim asserts a cause/mechanism while evidence states the corresponding measurements were not collected/tested
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('No EEG, MEG, or fMRI data were collected') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np009` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p012`)
- **Author claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region.
- **Evidence-backed claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol.
- **Scope**: laboratory protocol; critical region; two outcomes joined
- **Minimal evidence**: "Taken together, object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `compound_not_split`**: split_status=compound; author_claim appears to join multiple independently verifiable findings

### `EXAMPLE-nanopub-002:np010` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Evidence-backed claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
- **Scope**: laboratory silent reading; Mandarin–English bilinguals
- **Minimal evidence**: "Object-relative clauses therefore increase go-past time and regression-out rate for Mandarin–English bilinguals under laboratory silent reading."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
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
- **Minimal evidence**: "We suggest that dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and that the penalty is caused by theta-band synchronization failure in left inferior frontal cortex, although neither claim is directly teste…"
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `overbroad`**: claim_overbroad=yes: Joins a universal bilingual claim with an unmeasured neural cause.; author_claim uses overbroad wording 'every' without a limiting condition in the claim; author_claim booster/absolute wording 'ever…
- **Flag `insufficient_evidence`**: confidence=insufficient; evidence/backed states measurement/data absence ('neither claim is directly tested') so the author_claim is not supported

### `EXAMPLE-nanopub-002:np015` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`)
- **Author claim**: Audio preview reliably changed the object-relative go-past effect.
- **Evidence-backed claim**: The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27).
- **Scope**: preview block; go-past penalty; n=48
- **Minimal evidence**: "the clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `claim_evidence_conflict`**: author_claim asserts a reliable/significant change but minimal_evidence reports a non-significant result (p = 0.27)

### `EXAMPLE-nanopub-002:np016` (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`)
- **Author claim**: Object-relative clauses increased go-past time at the critical verb region.
- **Evidence-backed claim**: Go-past time increased for object-relative clauses at the critical verb region under the laboratory protocol.
- **Scope**: laboratory silent reading; critical verb region
- **Minimal evidence**: "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49). Regression-out probability from the sam…"
- **Methods anchors**: `EXAMPLE_paper_synth_01:p006`: Forty-eight Mandarin–English bilinguals (mean age 22.4 years; mean L2 LexTALE 7…
- **Flag `evidence_not_minimal`**: minimal_evidence too long (615 chars / 101 words) for a minimal snippet; minimal_evidence joins another independently verifiable numeric finding not required by author_claim
- **Flag `hedge_or_context_lost`**: evidence carries statistical caution ('did not survive FDR') that was stripped from the assertion
