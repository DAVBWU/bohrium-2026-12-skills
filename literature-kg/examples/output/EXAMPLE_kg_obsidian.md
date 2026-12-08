---
case_id: EXAMPLE-kg-sei-operando-001
tags:
  - literature-kg
  - knowledge-graph
n_nodes: 18
n_edges: 12
tier1_verified_items: 25
tier2_scoped_items: 5
tier3_flagged_items: 0
---

# Literature Knowledge Graph Note — EXAMPLE-kg-sei-operando-001

## Scoped Graph Overview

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

## Tier 1 — Verified Direct Evidence Nodes (16)

> [!success] EXAMPLE-n-p1-researcher-lodico · `researcher` · `text`
> **Entity**: [[Jared J. Lodico]]
> **Evidence-Backed Claim**: Named as an author of the primary study.
> **Provenance** (`EXAMPLE-paper-primary` §`p-abs-001` [298:364]): "we demonstrate operando spectrum imaging of a Li-ion battery anode"

> [!success] EXAMPLE-n-p1-material-sei · `material` · `text`
> **Entity**: [[solid-electrolyte interphase (SEI)]]
> **Evidence-Backed Claim**: Primary text defines SEI as the solid-electrolyte interphase layer at the electrode-electrolyte interface and fingerprints it with EELS.
> **Provenance** (`EXAMPLE-paper-primary` §`p-intro-001` [876:1015]): "This solid-electrolyte interphase (SEI) layer has been famously referred to as the most important and least understood component of the LIB"

> [!success] EXAMPLE-n-p1-method-stem-eels · `method` · `text`
> **Entity**: [[operando STEM-EELS]]
> **Evidence-Backed Claim**: Authors demonstrate operando spectrum imaging using EELS in STEM on ultrathin Li-ion cells.
> **Provenance** (`EXAMPLE-paper-primary` §`p-abs-001` [403:503]): "using electron energy-loss spectroscopy (EELS) in a scanning transmission electron microscope (STEM)"

> [!success] EXAMPLE-n-p1-material-graphite-anode · `material` · `text`
> **Entity**: [[natural graphite anode (primary cell)]]
> **Evidence-Backed Claim**: Primary describes assembling a cell with a natural-graphite flake anode fixed to a platinum lead.
> **Provenance** (`EXAMPLE-paper-primary` §`p-method-003` [22:124]): "a single-crystal flake of natural graphite (1, 36), which serves as the anode (the negative electrode)"

> [!success] EXAMPLE-n-p1-material-electrolyte-liclo4 · `material` · `figure_caption`
> **Entity**: [[1 M LiClO4 in EC:DMC electrolyte]]
> **Evidence-Backed Claim**: Figure caption states a droplet of 1 M LiClO4 in EC:DMC serves as electrolyte and lithium source.
> **Provenance** (`EXAMPLE-paper-primary` §`p-method-002` [58:144]): "A droplet of 1 M LiClO 4 in EC:DMC serves as the electrolyte and as the lithium source"

> [!success] EXAMPLE-n-p1-task-sei-imaging · `task` · `text`
> **Entity**: [[operando SEI spectrum imaging]]
> **Evidence-Backed Claim**: Authors perform operando EELS spectrum imaging of graphite-electrolyte interface through lithiations.
> **Provenance** (`EXAMPLE-paper-primary` §`p-abs-001` [298:402]): "we demonstrate operando spectrum imaging of a Li-ion battery anode over multiple charge-discharge cycles"

> [!success] EXAMPLE-n-p1-metric-sei-thickness · `metric` · `text`
> **Entity**: [[SEI thickness (tens–hundreds nm)]]
> **Evidence-Backed Claim**: Primary reports SEI thickness from tens to hundreds of nanometers depending on charging conditions under their operando setup.
> **Provenance** (`EXAMPLE-paper-primary` §`p-result-002` [71:176]): "we see an SEI that ranges from tens to hundreds of nanometers thick, depending on the charging conditions"

> [!success] EXAMPLE-n-p1-material-li-lih-dendrites · `material` · `text`
> **Entity**: [[Li and LiH dendrites]]
> **Evidence-Backed Claim**: Authors observe growth of Li and LiH dendrites in the SEI during operando imaging.
> **Provenance** (`EXAMPLE-paper-primary` §`p-abs-001` [772:859]): "We observe the growth of Li and LiH dendrites in the SEI and fingerprint the SEI itself"

> [!success] EXAMPLE-n-p1-conclusion-inorganic-heterogeneous · `conclusion` · `text`
> **Entity**: [[SEI primarily inorganic Li compounds (heterogeneous)]]
> **Evidence-Backed Claim**: Evidence supports a chemically heterogeneous, primarily inorganic SEI with Li/LiH dendrites and oxide shells under primary conditions. The 'unmatched by other techniques' phrasing is an author comparative claim without a gated cross-paper metric in this corpu…
> **Provenance** (`EXAMPLE-paper-primary` §`p-concl-001` [15:106]): "we observe a chemically heterogeneous SEI that consists primarily of inorganic Li compounds"

> [!success] EXAMPLE-n-p2-material-sei · `material` · `text`
> **Entity**: [[solid electrolyte interphase (SEI) on GC / LiPF6 cell]]
> **Evidence-Backed Claim**: Secondary defines SEI and tracks its multistep growth on a GC electrode in 1 M LiPF6 EC/EMC electrolyte.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-abs-001` [0:134]): "The solid electrolyte interphase (SEI) is a key component of a lithium-ion battery forming during the first few dischage/charge cycles"

> [!success] EXAMPLE-n-p2-method-ec-lc-stem · `method` · `text`
> **Entity**: [[operando ec-LC-STEM]]
> **Evidence-Backed Claim**: Secondary employs operando ec-LC-STEM to monitor anode-electrolyte interface processes.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-abs-001` [499:650]): "operando electrochemical liquid cell scanning transmission electron microscopy (ec-LC-STEM) is employed to monitor in real time the nanoscale processes"

> [!success] EXAMPLE-n-p2-material-gc-electrode · `material` · `text`
> **Entity**: [[glassy carbon working electrode]]
> **Evidence-Backed Claim**: Secondary cell uses GC as working electrode.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-method-002` [826:913]): "the Si 3 N 4 viewing window supports glassy carbon (GC) acting as the working electrode"

> [!success] EXAMPLE-n-p2-material-electrolyte-lipf6 · `material` · `text`
> **Entity**: [[1 M LiPF6 in EC/EMC 3:7 electrolyte]]
> **Evidence-Backed Claim**: Materials section states 1 M LiPF6 in EC/EMC = 3/7 (v/v) purchased under argon.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-method-001` [88:139]): "1 M LiPF 6 in EC/EMC = 3/7 (v/v), 99.9% under argon"

> [!success] EXAMPLE-n-p2-task-sei-growth · `task` · `text`
> **Entity**: [[SEI nucleation and evolution imaging]]
> **Evidence-Backed Claim**: Secondary tracks multistep SEI nucleation and evolution on GC.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-abs-001` [432:602]): "To unravel the formation of the SEI layer during the first cycles, operando electrochemical liquid cell scanning transmission electron microscopy (ec-LC-STEM) is employed"

> [!success] EXAMPLE-n-p2-conclusion-multistep-mosaic · `conclusion` · `text`
> **Entity**: [[mosaic SEI forms via multistep nucleation and densification]]
> **Evidence-Backed Claim**: Under GC + LiPF6/EC:EMC operando imaging, SEI formation proceeds via nucleation of inorganic nanoparticles, island-like layer, then dense mosaic with organic and inorganic compounds.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-concl-001` [489:567]): "We demonstrated that the growth of the mosaic SEI layer is a multistep process"

> [!success] EXAMPLE-n-p2-researcher-dachraoui · `researcher` · `text`
> **Entity**: [[Walid Dachraoui]]
> **Evidence-Backed Claim**: Named corresponding author context in secondary materials.
> **Provenance** (`EXAMPLE-paper-secondary` §`p-concl-001` [0:119]): "In this work, we have reported that fast imaging in STEM combined with in situ electrochemical liquid cell measurements"

## Tier 2 — Scoped, Prior, or Inferred Nodes (2)

> [!info] EXAMPLE-n-p1-concept-mosaic-model · `concept_or_theory` · `text`
> **Entity**: [[prior mosaic SEI model]]
> **Evidence-Backed Claim**: Primary authors cite the prior mosaic model (refs 4, 6) as matching SEI composition while contrasting its sharp-tile morphology against their operando STEM-EELS observations.
> **Provenance** (`EXAMPLE-paper-primary` §`p-result-002` [323:449]): "The SEI that we observe has a composition that is fully consistent with that proposed by the well-known "mosaic" model (4, 6)."

> [!info] EXAMPLE-n-p1-speculation-eels-libraries · `conclusion` · `text`
> **Entity**: [[expanded EELS fingerprint libraries outlook]]
> **Evidence-Backed Claim**: Prospective outlook: current operando STEM-EELS only detects well-known suspect compounds; expanded EELS libraries are proposed for future completeness.
> **Provenance** (`EXAMPLE-paper-primary` §`p-concl-001` [619:796]): "Expanded libraries of EELS fingerprints would allow these methods to provide a more complete picture of the form and function of the SEI, without adding experimental complexity."

## Zotero Import Metadata

### BibTeX

```bibtex
@article{Lodico_2023_1,
  title = {Operando spectral imaging of the lithium ion battery's solid-electrolyte interphase},
  author = {Jared J. Lodico and Matthew Mecklenburg and Ho Leung Chan and Yueyun Chen and Xin Yi Ling and B. C. Regan},
  year = {2023},
  doi = {10.1126/sciadv.adg5135},
}

@article{Dachraoui_2023_2,
  title = {Operando Electrochemical Liquid Cell Scanning Transmission Electron Microscopy Investigation of the Growth and Evolution of the Mosaic Solid Electrolyte Interphase for Lithium-Ion Batteries},
  author = {Walid Dachraoui and Robin Pauer and Corsin Battaglia and Rolf Erni},
  year = {2023},
  doi = {10.1021/acsnano.3c06879},
}
```

### CSL-JSON

```json
[
  {
    "id": "Lodico_2023_1",
    "type": "article-journal",
    "title": "Operando spectral imaging of the lithium ion battery's solid-electrolyte interphase",
    "author": [
      {
        "literal": "Jared J. Lodico"
      },
      {
        "literal": "Matthew Mecklenburg"
      },
      {
        "literal": "Ho Leung Chan"
      },
      {
        "literal": "Yueyun Chen"
      },
      {
        "literal": "Xin Yi Ling"
      },
      {
        "literal": "B. C. Regan"
      }
    ],
    "issued": {
      "date-parts": [
        [
          2023
        ]
      ]
    },
    "DOI": "10.1126/sciadv.adg5135"
  },
  {
    "id": "Dachraoui_2023_2",
    "type": "article-journal",
    "title": "Operando Electrochemical Liquid Cell Scanning Transmission Electron Microscopy Investigation of the Growth and Evolution of the Mosaic Solid Electrolyte Interphase for Lithium-Ion Batteries",
    "author": [
      {
        "literal": "Walid Dachraoui"
      },
      {
        "literal": "Robin Pauer"
      },
      {
        "literal": "Corsin Battaglia"
      },
      {
        "literal": "Rolf Erni"
      }
    ],
    "issued": {
      "date-parts": [
        [
          2023
        ]
      ]
    },
    "DOI": "10.1021/acsnano.3c06879"
  }
]
```
