# Worked Example (Synthetic)

Synthetic sample case illustrating the input/output interface and verification workflow (example output only). A second domain-transfer example (education tutoring studies) is in `transfer_social/`.

## What to inspect

| # | Item | Location |
|---|------|----------|
| 1 | Aligned comparison matrix | `output/EXAMPLE_result.json` (`comparison_matrix`), `output/EXAMPLE_comparison_report.md` |
| 2 | Provenance verification (88/88 IDs and quotes, 3/3 reported numerics) | `output/EXAMPLE_result.json` (`provenance_verification`) |
| 3 | Cross-dye gate and blocked pooling | A 95% (`EXAMPLE_paper_A:p017`) vs B 62% (`EXAMPLE_paper_B:p017`); `dye`/`protocol` fail; `conflict_attributions` lists the differing fields; `anti_pooling_violations` blocks the 78.5% average |
| 4 | `true_contradiction` (question-scoped) | Q1: A `p017` 95% vs C `p017` 41% under matched required gates; unreported `reading_endpoint` (TOC) does not veto it |
| 5 | `false_conflict` | Q2: percentages differ while `dye` and `protocol` fail |
| 6 | `true_agreement` (direction subset) | Q3: all three beat dark controls (`p017`); raw percentages remain unpooled |
| 7 | `citation_distortion` (dual-paper locators) | Q4: C `p020` claims mineralization in 10 min vs A `p017`/`p021` 95% removal at 60 min with TOC unreported |
| 8 | Over-broad author claim audit | `claim_overbroad_audit`: A `p019` generalizes to all organic dyes while evidence covers RhB only |
| 9 | Uncertainties and readable report | `output/EXAMPLE_result.json` (`uncertainty`), `output/EXAMPLE_comparison_report.md` |

## Reproduce locally

```bash
python3 -B scripts/self_test.py
```
