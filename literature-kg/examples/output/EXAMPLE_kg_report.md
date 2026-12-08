# Literature Knowledge Graph Audit Report — `EXAMPLE-kg-sei-operando-001`

- **Run Status**: `success` (parse=`ok`, case=`complete`) — bundled_example_verified
- **Graph Size**: `16` nodes · `12` kept edges · `1` gate-rejected edges · `4` alignment records · `3` queries
- **Trust Tiers**: Tier 1 Verified `25` | Tier 2 Scoped/Inferred `2` | Tier 3 Flagged `1`
- **Provenance Grounding**: ID verified `28/28` (`100.0%`), quotes grounded `28`, reported numerics verified `1/1`

## 0. Automated Verification Ledger (`8/8` passed)

| Check | Status | Evidence / Count |
| :--- | :---: | :--- |
| `contract_coverage` | `pass` | Populated 11/11 output_contract keys |
| `provenance_locators` | `pass` | 16 nodes, 12 edges; missing_provenance_errors=0 |
| `quote_grounding` | `pass` | Verbatim/token quote grounding 28/28 (rate=1.0) |
| `numeric_grounding` | `pass` | Reported numerics verified against cited paragraphs: 1/1 |
| `primary_secondary_metadata_isolation` | `pass` | Distinct sources=2 (EXAMPLE-paper-primary, EXAMPLE-paper-secondary); primary_metadata_on_secondary_leaks=0 |
| `no_invented_pdf_pages` | `pass` | has_pdf=False; invented_non_pdf_page_entries=0 |
| `comparability_gate_and_alignment_legality` | `pass` | alignment_records=4, rejected_edges=1, legality_errors=0 |
| `reader_query_coverage_and_uncertainty` | `pass` | answered_queries=3 (with_paths=3), uncertainty_items=2 |

## 1. Paper-Scoped Knowledge Graph View

```mermaid
flowchart TD
  subgraph S1["EXAMPLE-paper-primary"]
    N9_ic_heterogeneous["(conclusion|T1) SEI primarily inorganic Li compounds …"]
    N5_ectrolyte_liclo4["(material|T1) 1 M LiClO4 in EC:DMC electrolyte"]
    N4_l_graphite_anode["(material|T1) natural graphite anode (primary cell)"]
    N8_li_lih_dendrites["(material|T1) Li and LiH dendrites"]
    N2__p1_material_sei["(material|T1) solid-electrolyte interphase (SEI)"]
    N3_method_stem_eels["(method|T1) operando STEM-EELS"]
    N7_ic_sei_thickness["(metric|T1) SEI thickness (tens–hundreds nm)"]
    N6_task_sei_imaging["(task|T1) operando SEI spectrum imaging"]
    N1_esearcher_lodico["(researcher|T1) Jared J. Lodico"]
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

## 2. Reader Queries & Multi-Hop Evidence Paths

### `EXAMPLE-q1-sei-alias` — In these two papers, is the abbreviation SEI the same thing as solid-electrolyte interphase, or solid electrolyte interphase?
- **Status**: `answered`
- **Answer**: In each paper, the authors write SEI as short for solid-electrolyte interphase or solid electrolyte interphase. That is the same name within that paper. Across papers they are not treated as the same object when the electrodes and electrolytes differ, so this is not the same physical sample or setup.
- **Supporting Graph Paths**:
  - `operando STEM-EELS --[observes | own_primary_relation]--> solid-electrolyte interphase (SEI)` (`EXAMPLE-paper-primary` §`p-abs-001`)
  - `solid-electrolyte interphase (SEI) --[formed_at | own_primary_relation]--> natural graphite anode (primary cell)` (`EXAMPLE-paper-primary` §`p-intro-001`)
  - `operando STEM-EELS --[observes | own_primary_relation]--> Li and LiH dendrites` (`EXAMPLE-paper-primary` §`p-abs-001`)
  - `operando ec-LC-STEM --[observes | own_primary_relation]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-secondary` §`p-concl-001`)
  - `solid electrolyte interphase (SEI) on GC / LiPF6 cell --[formed_at | own_primary_relation]--> glassy carbon working electrode` (`EXAMPLE-paper-secondary` §`p-concl-001`)

### `EXAMPLE-q2-same-sample` — When both papers discuss SEI, do they use the same physical electrode, electrolyte, or experimental cell?
- **Status**: `answered`
- **Answer**: From the text we have, they do not. The first paper uses a natural graphite flake anode with 1 M LiClO4 in EC:DMC in ultrathin Li-ion fluid cell. The second uses a glassy carbon (GC) working electrode with 1 M LiPF6 in EC/EMC = 3/7 (v/v) in electrochemical liquid cell. Both use the word SEI, but the electrodes and electrolytes differ, so they are not treated as the same object.
- **Supporting Graph Paths**:
  - `solid-electrolyte interphase (SEI) --[formed_at | own_primary_relation]--> natural graphite anode (primary cell)` (`EXAMPLE-paper-primary` §`p-intro-001`)
  - `SEI thickness (tens–hundreds nm) --[supports | own_primary_relation]--> SEI primarily inorganic Li compounds (heterogeneous)` (`EXAMPLE-paper-primary` §`p-concl-001`)
  - `SEI nucleation and evolution imaging --[uses | own_primary_relation]--> operando ec-LC-STEM` (`EXAMPLE-paper-secondary` §`p-abs-001`)
  - `operando ec-LC-STEM --[observes | own_primary_relation]--> solid electrolyte interphase (SEI) on GC / LiPF6 cell` (`EXAMPLE-paper-secondary` §`p-concl-001`)
  - `operando ec-LC-STEM --[supports | own_primary_relation]--> mosaic SEI forms via multistep nucleation and densification` (`EXAMPLE-paper-secondary` §`p-concl-001`)

### `EXAMPLE-q3-method-outperforms` — Can we conclude that STEM-EELS in the first paper outperforms ec-LC-STEM in the second paper for measuring SEI thickness?
- **Status**: `unknowable`
- **Answer**: No. The first paper reports SEI thickness from tens to hundreds of nanometers depending on charging conditions under their operando setup, using operando STEM-EELS on a natural graphite flake anode and 1 M LiClO4 in EC:DMC cell. The second paper describes mosaic SEI growth as a multistep process: inorganic nanoparticle nucleation, island-like growth, then densification with organic matrix on glassy carbon (GC) working electrode in 1 M LiPF6 in EC/EMC = 3/7 (v/v) with operando ec-LC-STEM, and does not report a thickness measurement that can be compared on the same basis. Because the electrodes, electrolytes, and procedures differ, the methods cannot be ranked.
- **Supporting Graph Paths**:
  - `SEI primarily inorganic Li compounds (heterogeneous) --[false_conflict | own_primary_relation]--> mosaic SEI forms via multistep nucleation and densification` (`EXAMPLE-paper-primary` §`p-result-002`)
  - `operando STEM-EELS --[unreported_or_unknowable | own_primary_relation]--> operando ec-LC-STEM` (`EXAMPLE-paper-primary` §`p-result-002`)
- **Unknowns / Gaps**: A head-to-head thickness measurement under matching conditions is not reported.

## 3. Entity Resolution & Concept Drift Log

| Alignment ID | Decision | Kind | Left ↔ Right | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| `EXAMPLE-align-merge-p1-sei-abbr` | `merged` | `explicit` | SEI ↔ solid-electrolyte interphase | Primary abstract and introduction expand SEI as solid-electrolyte interphase (SEI) in the same paper; dual lo… |
| `EXAMPLE-align-merge-p2-sei-abbr` | `merged` | `explicit` | SEI ↔ solid electrolyte interphase | Secondary abstract/intro expand SEI as solid electrolyte interphase; merge within secondary only. |
| `EXAMPLE-align-notmerge-cross-sei` | `not_merged` | `explicit` | SEI (graphite / LiClO4 EC:DMC ultra… ↔ SEI (GC / LiPF6 EC:EMC liquid cell) | Same generic term SEI, but electrode, electrolyte, and cell protocol differ; official rule: identical generic… |
| `EXAMPLE-align-notmerge-stem-methods` | `not_merged` | `explicit` | operando STEM-EELS (ultrathin seale… ↔ operando ec-LC-STEM (Protochips liq… | Both are STEM-family operando methods, but instrumentation modality (EELS spectrum imaging vs electrochemical… |

## 4. Comparability Gates & Conflict Clusters

| Edge ID | Relation | Gate Status | Failing Dimensions | Rejected? |
| :--- | :--- | :--- | :--- | :---: |
| `EXAMPLE-e-cross-false-conflict-sei-structure` | `false_conflict` | `not_comparable` | electrode, electrolyte, protocol, task | `False` |
| `EXAMPLE-e-cross-unknowable-thickness-rank` | `unreported_or_unknowable` | `not_comparable` | electrode, electrolyte, protocol, metric, task | `False` |
| `EXAMPLE-e-candidate-outperforms-stem-vs-eclc` | `outperforms` | `not_comparable` | electrode, electrolyte, protocol, metric, task | `True` |

### Conflict Clusters

- **`kg-conflict-001`** (`false_conflict_different_conditions`): `EXAMPLE-n-p1-conclusion-inorganic-heterogeneous` (w=0.6, tier1_verified_direct) vs `EXAMPLE-n-p2-conclusion-multistep-mosaic` (w=0.6, tier1_verified_direct) — Apparent disagreement explained by differing conditions (['electrode', 'electrolyte', 'protocol', 'task']); not a true contradiction.
- **`kg-conflict-002`** (`gate_rejected_comparison`): `EXAMPLE-n-p1-method-stem-eels` (w=2.4, tier1_verified_direct) vs `EXAMPLE-n-p2-method-ec-lc-stem` (w=2.4, tier1_verified_direct) — Rejected outperforms: comparability gate failed (not_comparable; failing=['electrode', 'electrolyte', 'protocol', 'metric', 'task']). Retain both sides without ranking.

## 5. Citation Stance Distribution

| Citation Stance | Edges |
| :--- | :---: |
| `own_primary_relation` | 12 |
