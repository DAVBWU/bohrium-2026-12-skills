---
case_id: EXAMPLE-nanopub-002
tags:
  - nanopublication
  - literature-note
tier1_verified: 4
tier2_scoped: 2
tier3_flagged: 10
---

# Literature Note & Nanopublications — EXAMPLE-nanopub-002

## Argumentation Overview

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

## Tier 1 — Verified Direct Evidence (4)

> [!success] EXAMPLE-nanopub-002:np001 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → go-past time at critical verb region (+86 ms vs subject-relative)
> **Evidence-Backed Claim**: In 48 Mandarin–English bilinguals in a laboratory silent-reading task, object-relative clauses produced a +86 ms go-past cost at the critical verb region relative to subject-relative clauses (p = .001).
> **Scope**: Mandarin–English bilingual adults; n=48; laboratory gaze-contingent silent reading; critical verb region; subject- vs object-relative English clauses
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006`): "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."

> [!success] EXAMPLE-nanopub-002:np002 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → regression-out probability 0.31 (vs 0.18)
> **Evidence-Backed Claim**: Regression-out probability from the critical verb region increased from 0.18 (subject-relative) to 0.31 (object-relative), Δ = 0.13 (z = 2.88, p = .004).
> **Scope**: same laboratory silent-reading sample (n=48); critical verb region
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006`): "Regression-out probability from that region increased from 0.18 (subject-relative) to 0.31 (object-relative), Δ = 0.13 (z = 2.88, p = .004)."

> [!success] EXAMPLE-nanopub-002:np003 · `empirical_finding` · `negated`
> **Concept Link**: [[audio preview of clause type]] — `associated_with` → object-relative go-past penalty
> **Evidence-Backed Claim**: The clause-type × preview interaction on go-past time was not significant (F(1,47) = 1.24, p = .27).
> **Scope**: n=48; 1500 ms audio preview block; go-past penalty
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`): "The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`

> [!success] EXAMPLE-nanopub-002:np014 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → go-past time at critical verb region (+86 ms vs subject-relative)
> **Evidence-Backed Claim**: Abstract reports an 86 ms object-relative go-past increase (p < .01) in the laboratory silent-reading task.
> **Scope**: laboratory silent-reading task; critical region; subject- vs object-relative clauses; Abstract wording
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004`): "In the laboratory silent-reading task, object-relative clauses increased go-past time in the critical region by 86 ms relative to subject-relative clauses (p < .01)."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`

## Tier 2 — Scoped, Prior, or Inferred Claims (2)

> [!info] EXAMPLE-nanopub-002:np004 · `empirical_finding` · `tentative`
> **Concept Link**: [[object-relative clauses]] — `increases` → spillover total reading time cost 24 ms (not FDR-surviving)
> **Evidence-Backed Claim**: Spillover total reading time showed a 24 ms object-relative cost that did not survive FDR correction.
> **Scope**: spillover regions; FDR-corrected analyses
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`): "Total reading time on spillover regions showed a numerically smaller object-relative cost (24 ms) that did not survive FDR correction."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`

> [!info] EXAMPLE-nanopub-002:np006 · `prior_claim` · `strong`
> **Concept Link**: [[Park et al. Korean–English bilingual sample]] — `cites` → object-relative penalty 62 ms
> **Evidence-Backed Claim**: This paper cites Park et al. as reporting a 62 ms object-relative penalty in Korean–English bilinguals; the present study does not re-analyze those data.
> **Scope**: citation only; Korean–English bilinguals; similar eye-tracking design
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`): "Park et al. reported a 62 ms object-relative penalty in Korean–English bilinguals with a closely matched eye-tracking design (citation only; not re-analyzed here)."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`

## Tier 3 — Flagged Assertions Requiring Review (10)

> [!warning] EXAMPLE-nanopub-002:np005 · `empirical_finding` · `strong`
> **Concept Link**: [[dual-language experience]] — `decreases` → relative-clause processing difficulty for every bilingual reader
> **Evidence-Backed Claim**: A reliable object-relative go-past cost remained in Mandarin–English adults tested in one campus laboratory; universal elimination across all bilingual readers is not supported.
> **Scope**: present sample: Mandarin–English adults; single laboratory silent-reading task
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`): "The authors state that dual-language experience completely removes relative-clause difficulty for all bilingual readers; however, the present sample includes only Mandarin–English adults in one campus laboratory, and a reliable object-relative cost remained."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `overbroad`

> [!warning] EXAMPLE-nanopub-002:np007 · `limitation` · `tentative`
> **Concept Link**: [[continuous natural reading in classrooms]] — `decreases` → object-relative processing penalty
> **Evidence-Backed Claim**: Classroom eye-tracking data are absent from this report, so further reduction under classroom reading is untested.
> **Scope**: speculation; classroom setting not measured
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`): "Continuous natural reading in classrooms may further reduce the penalty, but classroom eye-tracking data are absent from this report."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `overbroad`, `insufficient_evidence`

> [!warning] EXAMPLE-nanopub-002:np008 · `inference` · `strong`
> **Concept Link**: theta-band synchronization failure in left inferior frontal cortex — `causes` → object-relative clause processing penalty
> **Evidence-Backed Claim**: No EEG, MEG, or fMRI measures were collected; a cortical theta-synchronization cause is not established by the reported evidence.
> **Scope**: neural mechanism; no neural recording in this study
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p009`): "No EEG, MEG, or fMRI data were collected in this study."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `overbroad`, `insufficient_evidence`

> [!warning] EXAMPLE-nanopub-002:np009 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → go-past +86 ms and regression-out 0.31
> **Evidence-Backed Claim**: Object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol.
> **Scope**: laboratory protocol; critical region; two outcomes joined
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p012`): "Taken together, object-relative clauses increased go-past time by 86 ms and raised regression-out probability to 0.31 in the critical region under the laboratory protocol."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `compound_not_split`

> [!warning] EXAMPLE-nanopub-002:np010 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `decreases` → go-past time
> **Evidence-Backed Claim**: Object-relative clauses increase go-past time for Mandarin–English bilinguals under laboratory silent reading.
> **Scope**: laboratory silent reading; Mandarin–English bilinguals
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`): "Object-relative clauses therefore increase go-past time and regression-out rate for Mandarin–English bilinguals under laboratory silent reading."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `wrong_relation`

> [!warning] EXAMPLE-nanopub-002:np011 · `empirical_finding` · `strong`
> **Concept Link**: [[Spanish monolingual controls]] — `increases` → object-relative go-past penalty +86 ms
> **Evidence-Backed Claim**: The +86 ms go-past contrast is reported for Mandarin–English bilinguals in the laboratory silent-reading task.
> **Scope**: critical verb region; laboratory silent reading
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p006`): "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
> **Quality Flags**: `subject_mixup`

> [!warning] EXAMPLE-nanopub-002:np012 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → go-past time (+86 ms)
> **Evidence-Backed Claim**: Mean go-past time differed by +86 ms between object-relative and subject-relative clauses at the critical verb region.
> **Scope**: laboratory silent reading; critical verb region
> **Evidence** (`` §``): "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49)."
> **Quality Flags**: `missing_source`

> [!warning] EXAMPLE-nanopub-002:np013 · `inference` · `strong`
> **Concept Link**: [[dual-language experience / left IFG theta failure]] — `causes` → relative-clause processing difficulty
> **Evidence-Backed Claim**: Neither universal elimination across all bilingual readers nor a left-IFG theta cause is established by the reported eye-tracking sample without neural measures.
> **Scope**: Abstract interpretive claims; neural measures absent; sample limited
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p004`): "We suggest that dual-language experience eliminates relative-clause processing difficulty for every bilingual reader and that the penalty is caused by theta-band synchronization failure in left inferior frontal cortex, although neither claim is directly teste…"
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `overbroad`, `insufficient_evidence`

> [!warning] EXAMPLE-nanopub-002:np015 · `empirical_finding` · `strong`
> **Concept Link**: [[audio preview of clause type]] — `associated_with` → object-relative go-past effect
> **Evidence-Backed Claim**: The clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27).
> **Scope**: preview block; go-past penalty; n=48
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p007`): "the clause-type × preview interaction was not significant (F(1,47) = 1.24, p = .27)."
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `claim_evidence_conflict`

> [!warning] EXAMPLE-nanopub-002:np016 · `empirical_finding` · `strong`
> **Concept Link**: [[object-relative clauses]] — `increases` → go-past time at critical verb region
> **Evidence-Backed Claim**: Go-past time increased for object-relative clauses at the critical verb region under the laboratory protocol.
> **Scope**: laboratory silent reading; critical verb region
> **Evidence** (`EXAMPLE_paper_synth_01` §`EXAMPLE_paper_synth_01:p011`): "Mean go-past time on the relative-clause verb region was 412 ms (SD 55) for subject-relative clauses and 498 ms (SD 61) for object-relative clauses, a +86 ms difference (paired t(47) = 3.41, p = .001, Cohen’s d = 0.49). Regression-out probability from the sam…"
> **Methods Anchors**: `EXAMPLE_paper_synth_01:p006`
> **Quality Flags**: `evidence_not_minimal`, `hedge_or_context_lost`

## Zotero Import Metadata

### BibTeX

```bibtex
@article{Example_2025_1,
  title = {EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading},
  author = {L. Example and M. Proxy and N. Sample},
  year = {2025},
  doi = {10.0000/EXAMPLE.nanopub.eye.0002},
}

@article{unreported_unreported_2,
  title = {unreported},
  author = {unreported},
  year = {unreported},
}
```

### CSL-JSON

```json
[
  {
    "id": "Example_2025_1",
    "type": "article-journal",
    "title": "EXAMPLE: Eye-movement costs of object-relative clauses in Mandarin–English bilingual L2 reading",
    "author": [
      {
        "literal": "L. Example"
      },
      {
        "literal": "M. Proxy"
      },
      {
        "literal": "N. Sample"
      }
    ],
    "issued": {
      "date-parts": [
        [
          2025
        ]
      ]
    },
    "DOI": "10.0000/EXAMPLE.nanopub.eye.0002"
  },
  {
    "id": "unreported_unreported_2",
    "type": "article-journal",
    "title": "unreported",
    "author": [
      {
        "literal": "unreported"
      }
    ]
  }
]
```
