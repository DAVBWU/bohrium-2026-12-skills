# Worked Example (Synthetic)

Synthetic eye-tracking paper case illustrating atomic assertion decomposition, nine quality checks (including `hedge_or_context_lost`), character-span and Methods-anchor provenance verification, deduplication, paper argumentation graph reconstruction, conflict clustering, and 5-format export (example output only).

## Included files

- `input/EXAMPLE_case.json`, `input/EXAMPLE_task.md`, `input/EXAMPLE_paper_synth_01.md` — synthetic input bundle
- `EXAMPLE_nanopubs_draft.json` — 16 atomic assertions covering clean findings (`np001`, `np002`), overbroad/insufficient claims (`np005`, `np007`, `np008`, `np013`), compound/relation/subject/source flags (`np009`–`np012`), near-duplicate Abstract vs Results pair (`np001` + `np014`), claim–evidence conflict (`np015`), and non-minimal evidence (`np016`)
- `EXAMPLE_assertions_sample20.json` — 20-assertion reference sample
- `EXAMPLE_nanopubs_quality_checked.json` — script-checked assertions with `epistemic_profile`, `discourse_role`, `assertion_paradigm`, and 9 quality flags
- `EXAMPLE_result.json` — assembled result with `argument_graph`, `conflict_clusters`, `trust_tier_summary`, and `provenance_detail`
- `EXAMPLE_nanopubs_jsonld.json`, `EXAMPLE_nanopubs_trig.txt`, `EXAMPLE_nanopub_report.md`, `EXAMPLE_nanopub_obsidian.md` — regenerated sample exports (stored with Harbor-compatible `.json`/`.txt` extensions; runtime exports write `.jsonld`/`.trig` under `/app/output/`)

## Reproduce locally

From the Skill root:

```bash
python3 -B scripts/self_test.py
```
