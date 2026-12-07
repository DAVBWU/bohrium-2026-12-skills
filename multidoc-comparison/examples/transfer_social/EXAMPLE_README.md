# Auxiliary Worked Example — Social Science (Synthetic)

Synthetic sample case showing the same comparability gates on non-chemistry studies (tutoring and test-score papers; example output only).

## What to inspect

1. Shared fields across S1, S2, and S3 in `output/EXAMPLE_result.json` (`comparison_matrix`) and `output/EXAMPLE_comparison_report.md`.
2. Comparability gates block ranking S1 math scores (0–100) against S2 GPA (0–4) on `metric`, `units`, `sample_population`, and `protocol`, rejecting the pooled average.
3. Conditional consensus covers `true_contradiction` (S1 78 vs S3 72 under matched grade-8 remote math gates), `false_conflict` (S1 vs S2, distinct metrics), and `citation_distortion` (S3 overstates S1, citing both papers).

## Reproduce locally

Run `python3 -B scripts/self_test.py` from the Skill root, or point `MULTIDOC_INPUT_DIR` to `transfer_social/input/`.
