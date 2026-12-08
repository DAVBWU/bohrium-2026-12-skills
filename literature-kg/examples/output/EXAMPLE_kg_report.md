# Literature Knowledge Graph Audit Report — `EXAMPLE-kg-sei-operando-001`

- **Run Status**: `success` (parse=`ok`, case=`complete`) — regenerated_worked_example_v4_pass2
- **Graph Size**: `18` nodes · `12` kept edges · `1` gate-rejected edges · `4` alignment records · `3` queries
- **Trust Tiers**: Tier 1 Verified `25` | Tier 2 Scoped/Inferred `5` | Tier 3 Flagged `0`
- **Provenance Grounding**: ID verified `30/30` (`100.0%`), quotes grounded `30`, reported numerics verified `2/2`

## 0. Automated Verification Ledger (`8/8` passed)

| Check | Status | Evidence / Count |
| :--- | :---: | :--- |
| `contract_coverage` | `pass` | Populated 11/11 output_contract keys |
| `provenance_locators` | `pass` | 18 nodes, 12 edges; missing_provenance_errors=0 |
| `quote_grounding` | `pass` | Verbatim/token quote grounding 30/30 (rate=1.0) |
| `numeric_grounding` | `pass` | Reported numerics verified against cited paragraphs: 2/2 |
| `primary_secondary_metadata_isolation` | `pass` | Distinct sources=2 (EXAMPLE-paper-primary, EXAMPLE-paper-secondary); primary_metadata_on_secondary_leaks=0 |
| `no_invented_pdf_pages` | `pass` | has_pdf=False; invented_non_pdf_page_entries=0 |
| `comparability_gate_and_alignment_legality` | `pass` | alignment_records=4, rejected_edges=1, legality_errors=0 |
| `reader_query_coverage_and_uncertainty` | `pass` | answered_queries=3 (with_paths=3), uncertainty_items=2 |

## 1. Corpus Sources & Metadata Isolation

| Source ID | Title | Authors | Year | DOI / Identifier | License |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `EXAMPLE-paper-primary` | Operando spectral imaging of the lithium ion battery's solid-ele… | Jared J. Lodico; Matthew Mecklenburg; Ho Leu… | 2023 | `10.1126/sciadv.adg5135` | CC-BY-4.0 |
| `EXAMPLE-paper-secondary` | Operando Electrochemical Liquid Cell Scanning Transmission Elect… | Walid Dachraoui; Robin Pauer; Corsin Battagl… | 2023 | `10.1021/acsnano.3c06879` | CC-BY-4.0 |

## 2. Paper-Scoped Knowledge Graph View

```mermaid
flowchart TD
  subgraph S1["EXAMPLE-paper-primary"]
    N17_ept_mosaic_model["(concept_or_theory|T2) prior mosaic SEI model"]
    N9_ic_heterogeneous["(conclusion|T1) SEI primarily inorganic Li compounds …"]
    N5_ectrolyte_liclo4["(material|T1) 1 M LiClO4 in EC:DMC electrolyte"]
    N4_l_graphite_anode["(material|T1) natural graphite anode (primary cell)"]
    N8_li_lih_dendrites["(material|T1) Li and LiH dendrites"]
    N2__p1_material_sei["(material|T1) solid-electrolyte interphase (SEI)"]
    N3_method_stem_eels["(method|T1) operando STEM-EELS"]
    N7_ic_sei_thickness["(metric|T1) SEI thickness (tens–hundreds nm)"]
    N18_n_eels_libraries["(conclusion|T2) expanded EELS fingerprint libraries o…"]
    N6_task_sei_imaging["(task|T1) operando SEI spectrum imaging"]
  end
  subgraph S2["EXAMPLE-paper-secondary"]
    N15_multistep_mosaic["(conclusion|T1) mosaic SEI forms via multistep nuclea…"]
    N13_lectrolyte_lipf6["(material|T1) 1 M LiPF6 in EC/EMC 3:7 electrolyte"]
    N12_ial_gc_electrode["(material|T1) glassy carbon working electrode"]
    N10__p2_material_sei["(material|T1) solid electrolyte interphase (SEI) on G…"]
    N11_ethod_ec_lc_stem["(method|T1) operando ec-LC-STEM"]
    N14__task_sei_growth["(task|T1) SEI nucleation and evolution imaging"]
    N16_archer_dachraoui["(researcher|T1) Walid Dachraoui"]
  end
  N6_task_sei_imaging -->|uses| N3_method_stem_eels
  N3_method_stem_eels -->|observes| N2__p1_material_sei
  N2__p1_material_sei -->|formed_at| N4_l_graphite_anode
  N3_method_stem_eels -->|measures| N7_ic_sei_thickness
  N7_ic_sei_thickness -.->|supports| N9_ic_heterogeneous
  N3_method_stem_eels -->|observes| N8_li_lih_dendrites
  N14__task_sei_growth -->|uses| N11_ethod_ec_lc_stem
  N11_ethod_ec_lc_stem -->|observes| N10__p2_material_sei
  N11_ethod_ec_lc_stem -->|supports| N15_multistep_mosaic
  N10__p2_material_sei -->|formed_at| N12_ial_gc_electrode
  N9_ic_heterogeneous -->|false_conflict| N15_multistep_mosaic
  N3_method_stem_eels -->|unreported_or_unknowable| N11_ethod_ec_lc_stem
  N2__p1_material_sei -.-|not_merged| N10__p2_material_sei
  N3_method_stem_eels -.-|not_merged| N11_ethod_ec_lc_stem
```

## 3. Reader Queries & Multi-Hop Evidence Paths

### `EXAMPLE-q1-sei-alias` — In these two papers, is the abbreviation SEI the same thing as solid-electrolyte interphase, or solid electrolyte interphase?
- **Status**: `answered`
- **Answer**: SEI vs solid-electrolyte interphase: merged (Primary abstract and introduction expand SEI as solid-electrolyte interphase (SEI) in the same paper; dual locators support same-object alias merge within primary.). SEI vs solid electrolyte interphase: merged (Secondary abstract/intro expand SEI as solid electrolyte interphase; merge within secondary only.). SEI (graphite / LiClO4 EC:DMC ultrathin cell) vs SEI (GC / LiPF6 EC:EMC liquid cell): not_merged (Same generic term SEI, but electrode, electrolyte, and cell protocol differ; official rule: identical generic method/material terms do not imply the same physical sample. Keep distinct nodes.).
- **Supporting Graph Paths**:
  - (3-hop) `solid-electrolyte interphase (SEI) <--[observes]-- operando STEM-EELS --[unreported_or_unknowable]--> operando ec-LC-STEM --[observes]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-primary` §`p-abs-001`; `EXAMPLE-paper-primary` §`p-result-002`; `EXAMPLE-paper-secondary` §`p-concl-001`)
  - (1-hop) `operando STEM-EELS --[observes]--> solid-electrolyte interphase (SEI)` (`EXAMPLE-paper-primary` §`p-abs-001`)
  - (1-hop) `solid-electrolyte interphase (SEI) --[formed_at]--> natural graphite anode (primary cell)` (`EXAMPLE-paper-primary` §`p-intro-001`)
  - (1-hop) `operando ec-LC-STEM --[observes]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-secondary` §`p-concl-001`)
  - (1-hop) `solid electrolyte interphase (SEI) on GC / LiPF6 cell --[formed_at]--> glassy carbon working electrode` (`EXAMPLE-paper-secondary` §`p-concl-001`)

### `EXAMPLE-q2-same-sample` — When both papers discuss SEI, do they use the same physical electrode, electrolyte, or experimental cell?
- **Status**: `answered`
- **Answer**: No — kept separate (not_merged): Same generic term SEI, but electrode, electrolyte, and cell protocol differ; official rule: identical generic method/material terms do not imply the same physical sample. Keep distinct nodes.
- **Supporting Graph Paths**:
  - (3-hop) `solid-electrolyte interphase (SEI) <--[observes]-- operando STEM-EELS --[unreported_or_unknowable]--> operando ec-LC-STEM --[observes]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-primary` §`p-abs-001`; `EXAMPLE-paper-primary` §`p-result-002`; `EXAMPLE-paper-secondary` §`p-concl-001`)
  - (1-hop) `operando STEM-EELS --[observes]--> solid-electrolyte interphase (SEI)` (`EXAMPLE-paper-primary` §`p-abs-001`)
  - (1-hop) `solid-electrolyte interphase (SEI) --[formed_at]--> natural graphite anode (primary cell)` (`EXAMPLE-paper-primary` §`p-intro-001`)
  - (1-hop) `operando ec-LC-STEM --[observes]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-secondary` §`p-concl-001`)
  - (1-hop) `solid electrolyte interphase (SEI) on GC / LiPF6 cell --[formed_at]--> glassy carbon working electrode` (`EXAMPLE-paper-secondary` §`p-concl-001`)
- **Unknowns / Gaps**: No shared physical specimen or identical experimental setup is reported across the two sources.

### `EXAMPLE-q3-method-outperforms` — Can we conclude that STEM-EELS in the first paper outperforms ec-LC-STEM in the second paper for measuring SEI thickness?
- **Status**: `unknowable`
- **Answer**: Cannot conclude superiority or direct cross-paper performance ranking because comparability gates failed: edge EXAMPLE-e-candidate-outperforms-stem-vs-eclc rejected (The first paper says its STEM-EELS work combines spatial resolution and chemical identification in a way unmatched by other techniques. That statement is about their own setup. It is not a comparison with the second paper's ec-LC-STEM method, which uses a different electrode, electrolyte, and procedure, so it is not kept as a finding that one method outperforms the other.); gate EXAMPLE-e-cross-false-conflict-sei-structure=not_comparable (failing: electrode, electrolyte, protocol); gate EXAMPLE-e-cross-unknowable-thickness-rank=not_comparable (failing: electrode, electrolyte, protocol, metric).
- **Supporting Graph Paths**:
  - (2-hop) `SEI thickness (tens–hundreds nm) <--[measures]-- operando STEM-EELS --[observes]--> solid-electrolyte interphase (SEI)` (`EXAMPLE-paper-primary` §`p-result-002`; `EXAMPLE-paper-primary` §`p-abs-001`)
  - (2-hop) `SEI thickness (tens–hundreds nm) <--[measures]-- operando STEM-EELS --[unreported_or_unknowable]--> operando ec-LC-STEM` (`EXAMPLE-paper-primary` §`p-result-002`)
  - (2-hop) `SEI thickness (tens–hundreds nm) --[supports]--> SEI primarily inorganic Li compounds (heterogeneous) --[false_conflict]--> mosaic SEI forms via multistep nucleation and densification` (`EXAMPLE-paper-primary` §`p-concl-001`; `EXAMPLE-paper-primary` §`p-result-002`)
  - (2-hop) `operando ec-LC-STEM --[supports]--> mosaic SEI forms via multistep nucleation and densification <--[false_conflict]-- SEI primarily inorganic Li compounds (heterogeneous)` (`EXAMPLE-paper-secondary` §`p-concl-001`; `EXAMPLE-paper-primary` §`p-result-002`)
  - (2-hop) `operando ec-LC-STEM <--[unreported_or_unknowable]-- operando STEM-EELS --[observes]--> solid-electrolyte interphase (SEI)` (`EXAMPLE-paper-primary` §`p-result-002`; `EXAMPLE-paper-primary` §`p-abs-001`)
- **Unknowns / Gaps**: Cross-paper performance comparison is blocked by mismatched experimental/dataset conditions; no pooling or ranking performed.

## 4. Conditional Claim Nodes & Attribution Table

| Node ID | Type | Source §Para | Attribution | Tier | Evidence-Backed Claim | Verbatim Quote |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-n-p1-researcher-lodico` | `researcher` | `EXAMPLE-paper-primary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Named as an author of the primary study. | "we demonstrate operando spectrum imaging of a Li-ion battery anode" |
| `EXAMPLE-n-p1-material-sei` | `material` | `EXAMPLE-paper-primary` §`p-intro-001` | `own_finding` | Tier 1 (Verified Direct) | Primary text defines SEI as the solid-electrolyte interphase layer at the electrode-electrolyt… | "This solid-electrolyte interphase (SEI) layer has been famously referred to as the m…" |
| `EXAMPLE-n-p1-method-stem-eels` | `method` | `EXAMPLE-paper-primary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Authors demonstrate operando spectrum imaging using EELS in STEM on ultrathin Li-ion cells. | "using electron energy-loss spectroscopy (EELS) in a scanning transmission electron m…" |
| `EXAMPLE-n-p1-material-graphite-anode` | `material` | `EXAMPLE-paper-primary` §`p-method-003` | `own_finding` | Tier 1 (Verified Direct) | Primary describes assembling a cell with a natural-graphite flake anode fixed to a platinum le… | "a single-crystal flake of natural graphite (1, 36), which serves as the anode (the n…" |
| `EXAMPLE-n-p1-material-electrolyte-liclo4` | `material` | `EXAMPLE-paper-primary` §`p-method-002` | `own_finding` | Tier 1 (Verified Direct) | Figure caption states a droplet of 1 M LiClO4 in EC:DMC serves as electrolyte and lithium sour… | "A droplet of 1 M LiClO 4 in EC:DMC serves as the electrolyte and as the lithium sour…" |
| `EXAMPLE-n-p1-task-sei-imaging` | `task` | `EXAMPLE-paper-primary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Authors perform operando EELS spectrum imaging of graphite-electrolyte interface through lithi… | "we demonstrate operando spectrum imaging of a Li-ion battery anode over multiple cha…" |
| `EXAMPLE-n-p1-metric-sei-thickness` | `metric` | `EXAMPLE-paper-primary` §`p-result-002` | `own_finding` | Tier 1 (Verified Direct) | Primary reports SEI thickness from tens to hundreds of nanometers depending on charging condit… | "we see an SEI that ranges from tens to hundreds of nanometers thick, depending on th…" |
| `EXAMPLE-n-p1-material-li-lih-dendrites` | `material` | `EXAMPLE-paper-primary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Authors observe growth of Li and LiH dendrites in the SEI during operando imaging. | "We observe the growth of Li and LiH dendrites in the SEI and fingerprint the SEI its…" |
| `EXAMPLE-n-p1-conclusion-inorganic-heterogeneous` | `conclusion` | `EXAMPLE-paper-primary` §`p-concl-001` | `own_finding` | Tier 1 (Verified Direct) | Evidence supports a chemically heterogeneous, primarily inorganic SEI with Li/LiH dendrites an… | "we observe a chemically heterogeneous SEI that consists primarily of inorganic Li co…" |
| `EXAMPLE-n-p2-material-sei` | `material` | `EXAMPLE-paper-secondary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Secondary defines SEI and tracks its multistep growth on a GC electrode in 1 M LiPF6 EC/EMC el… | "The solid electrolyte interphase (SEI) is a key component of a lithium-ion battery f…" |
| `EXAMPLE-n-p2-method-ec-lc-stem` | `method` | `EXAMPLE-paper-secondary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Secondary employs operando ec-LC-STEM to monitor anode-electrolyte interface processes. | "operando electrochemical liquid cell scanning transmission electron microscopy (ec-L…" |
| `EXAMPLE-n-p2-material-gc-electrode` | `material` | `EXAMPLE-paper-secondary` §`p-method-002` | `own_finding` | Tier 1 (Verified Direct) | Secondary cell uses GC as working electrode. | "the Si 3 N 4 viewing window supports glassy carbon (GC) acting as the working electr…" |
| `EXAMPLE-n-p2-material-electrolyte-lipf6` | `material` | `EXAMPLE-paper-secondary` §`p-method-001` | `own_finding` | Tier 1 (Verified Direct) | Materials section states 1 M LiPF6 in EC/EMC = 3/7 (v/v) purchased under argon. | "1 M LiPF 6 in EC/EMC = 3/7 (v/v), 99.9% under argon" |
| `EXAMPLE-n-p2-task-sei-growth` | `task` | `EXAMPLE-paper-secondary` §`p-abs-001` | `own_finding` | Tier 1 (Verified Direct) | Secondary tracks multistep SEI nucleation and evolution on GC. | "To unravel the formation of the SEI layer during the first cycles, operando electroc…" |
| `EXAMPLE-n-p2-conclusion-multistep-mosaic` | `conclusion` | `EXAMPLE-paper-secondary` §`p-concl-001` | `own_finding` | Tier 1 (Verified Direct) | Under GC + LiPF6/EC:EMC operando imaging, SEI formation proceeds via nucleation of inorganic n… | "We demonstrated that the growth of the mosaic SEI layer is a multistep process" |
| `EXAMPLE-n-p2-researcher-dachraoui` | `researcher` | `EXAMPLE-paper-secondary` §`p-concl-001` | `own_finding` | Tier 1 (Verified Direct) | Named corresponding author context in secondary materials. | "In this work, we have reported that fast imaging in STEM combined with in situ elect…" |
| `EXAMPLE-n-p1-concept-mosaic-model` | `concept_or_theory` | `EXAMPLE-paper-primary` §`p-result-002` | `citation_of_others` | Tier 2 (Scoped / Inferred) | Primary authors cite the prior mosaic model (refs 4, 6) as matching SEI composition while cont… | "The SEI that we observe has a composition that is fully consistent with that propose…" |
| `EXAMPLE-n-p1-speculation-eels-libraries` | `conclusion` | `EXAMPLE-paper-primary` §`p-concl-001` | `speculation` | Tier 2 (Scoped / Inferred) | Prospective outlook: current operando STEM-EELS only detects well-known suspect compounds; exp… | "Expanded libraries of EELS fingerprints would allow these methods to provide a more …" |

## 5. Verified Relations & Citation Stance

| Edge ID | Subject → Predicate → Object | Stance | Strength | Gate | Source §Para | Quote |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-e-p1-uses-stem-eels` | `EXAMPLE-n-p1-task-sei-imaging` → **`uses`** → `EXAMPLE-n-p1-method-stem-eels` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-abs-001` | "operando spectrum imaging of a Li-ion battery anode ... using electron ene…" |
| `EXAMPLE-e-p1-observes-sei` | `EXAMPLE-n-p1-method-stem-eels` → **`observes`** → `EXAMPLE-n-p1-material-sei` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-abs-001` | "acquire reference EELS spectra for the various constituents of the solid-e…" |
| `EXAMPLE-e-p1-sei-formed-at-graphite` | `EXAMPLE-n-p1-material-sei` → **`formed_at`** → `EXAMPLE-n-p1-material-graphite-anode` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-intro-001` | "a fragile and multicomponent structure forms at the electrode-electrolyte …" |
| `EXAMPLE-e-p1-measures-thickness` | `EXAMPLE-n-p1-method-stem-eels` → **`measures`** → `EXAMPLE-n-p1-metric-sei-thickness` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-result-002` | "Under operando conditions ... we see an SEI that ranges from tens to hundr…" |
| `EXAMPLE-e-p1-supports-inorganic-conclusion` | `EXAMPLE-n-p1-metric-sei-thickness` → **`supports`** → `EXAMPLE-n-p1-conclusion-inorganic-heterogeneous` | `own_primary_relation` | `inferred` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-concl-001` | "operando STEM EELS allows this interfacial layer to be observed, as it gro…" |
| `EXAMPLE-e-p1-observes-dendrites-in-sei` | `EXAMPLE-n-p1-method-stem-eels` → **`observes`** → `EXAMPLE-n-p1-material-li-lih-dendrites` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-primary` §`p-abs-001` | "We observe the growth of Li and LiH dendrites in the SEI" |
| `EXAMPLE-e-p2-uses-ec-lc-stem` | `EXAMPLE-n-p2-task-sei-growth` → **`uses`** → `EXAMPLE-n-p2-method-ec-lc-stem` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-secondary` §`p-abs-001` | "operando electrochemical liquid cell scanning transmission electron micros…" |
| `EXAMPLE-e-p2-observes-sei` | `EXAMPLE-n-p2-method-ec-lc-stem` → **`observes`** → `EXAMPLE-n-p2-material-sei` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-secondary` §`p-concl-001` | "nucleation of the SEI between a GC electrode and a classic 1 M LiPF 6 in E…" |
| `EXAMPLE-e-p2-supports-multistep` | `EXAMPLE-n-p2-method-ec-lc-stem` → **`supports`** → `EXAMPLE-n-p2-conclusion-multistep-mosaic` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-secondary` §`p-concl-001` | "We demonstrated that the growth of the mosaic SEI layer is a multistep pro…" |
| `EXAMPLE-e-p2-sei-formed-at-gc` | `EXAMPLE-n-p2-material-sei` → **`formed_at`** → `EXAMPLE-n-p2-material-gc-electrode` | `own_primary_relation` | `direct_evidence` | `gate_not_required` | `EXAMPLE-paper-secondary` §`p-concl-001` | "nucleation of the SEI between a GC electrode and a classic 1 M LiPF 6 in E…" |
| `EXAMPLE-e-cross-false-conflict-sei-structure` | `EXAMPLE-n-p1-conclusion-inorganic-heterogeneous` → **`false_conflict`** → `EXAMPLE-n-p2-conclusion-multistep-mosaic` | `own_primary_relation` | `insufficient` | `not_comparable` | `EXAMPLE-paper-primary` §`p-result-002` | "The SEI that we observe has a composition that is fully consistent with th…" |
| `EXAMPLE-e-cross-unknowable-thickness-rank` | `EXAMPLE-n-p1-method-stem-eels` → **`unreported_or_unknowable`** → `EXAMPLE-n-p2-method-ec-lc-stem` | `own_primary_relation` | `unreported` | `not_comparable` | `EXAMPLE-paper-primary` §`p-result-002` | "we see an SEI that ranges from tens to hundreds of nanometers thick, depen…" |

## 6. Entity Resolution, Deduplication & Concept Drift Log

| Alignment ID | Decision | Kind | Left ↔ Right | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-align-merge-p1-sei-abbr` | `merged` | `explicit` | SEI ↔ solid-electrolyte interphase | Primary abstract and introduction expand SEI as solid-electrolyte interphase (SEI) in the same paper; dual lo… |
| `EXAMPLE-align-merge-p2-sei-abbr` | `merged` | `explicit` | SEI ↔ solid electrolyte interphase | Secondary abstract/intro expand SEI as solid electrolyte interphase; merge within secondary only. |
| `EXAMPLE-align-notmerge-cross-sei` | `not_merged` | `explicit` | SEI (graphite / LiClO4 EC:DMC ultra… ↔ SEI (GC / LiPF6 EC:EMC liquid cell) | Same generic term SEI, but electrode, electrolyte, and cell protocol differ; official rule: identical generic… |
| `EXAMPLE-align-notmerge-stem-methods` | `not_merged` | `explicit` | operando STEM-EELS (ultrathin seale… ↔ operando ec-LC-STEM (Protochips liq… | Both are STEM-family operando methods, but instrumentation modality (EELS spectrum imaging vs electrochemical… |

## 7. Comparability Gates, Rejected Edges & Conflict Clusters

| Edge ID | Relation | Gate Status | Failing Dimensions | Rejected? |
| :--- | :--- | :--- | :--- | :---: |
| `EXAMPLE-e-cross-false-conflict-sei-structure` | `false_conflict` | `not_comparable` | electrode, electrolyte, protocol | `False` |
| `EXAMPLE-e-cross-unknowable-thickness-rank` | `unreported_or_unknowable` | `not_comparable` | electrode, electrolyte, protocol, metric | `False` |
| `EXAMPLE-e-candidate-outperforms-stem-vs-eclc` | `outperforms` | `not_comparable` | electrode, electrolyte, protocol, metric | `True` |

### Conflict Clusters

- **`kg-conflict-001`** (`false_conflict_different_conditions`): `EXAMPLE-n-p1-conclusion-inorganic-heterogeneous` (w=0.6, tier1_verified_direct) vs `EXAMPLE-n-p2-conclusion-multistep-mosaic` (w=0.6, tier1_verified_direct) — Apparent disagreement explained by differing conditions (['electrode', 'electrolyte', 'protocol']); not a true contradiction.
- **`kg-conflict-002`** (`gate_rejected_comparison`): `EXAMPLE-n-p1-method-stem-eels` (w=2.4, tier1_verified_direct) vs `EXAMPLE-n-p2-method-ec-lc-stem` (w=2.4, tier1_verified_direct) — Rejected outperforms: comparability gate failed (not_comparable; failing=['electrode', 'electrolyte', 'protocol', 'metric']). Retain both sides without ranking.

## 8. Incremental Update & ID Preservation Log

- **Base sources**: `EXAMPLE-paper-primary` (preserved `11` nodes / `8` edges unchanged)
- **Added sources**: `EXAMPLE-paper-secondary` (added `7` nodes / `4` edges)
- **Within-paper alignments**: merged `2`, not_merged `0`, deferred `0`
- **Cross-paper alignments**: merged `0`, not_merged `2`, deferred `0`

## 9. Uncertainties, Data Boundaries & Alerts

- **`query_unknowable`**: Cannot conclude superiority or direct cross-paper performance ranking because comparability gates failed: edge EXAMPLE-e-candidate-outperforms-stem-vs-eclc rejected (The first pap…
- **`gate_rejected_edge`**: The first paper says its STEM-EELS work combines spatial resolution and chemical identification in a way unmatched by other techniques. That statement is about their own setup. It…
