#!/usr/bin/env python3
"""Automated regression & verification suite for the Nanopublication Skill (Python stdlib only)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import assemble_result  # noqa: E402
import assist_authoring  # noqa: E402
import build_argument_graph  # noqa: E402
import common  # noqa: E402
import dedup_merge  # noqa: E402
import discover_input  # noqa: E402
import export_nanopub  # noqa: E402
import quality_check  # noqa: E402
import validate_result  # noqa: E402
import verify_provenance  # noqa: E402


def _run_script(name: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class TestNanopubSkill(unittest.TestCase):
    def test_01_json_schema_output_contract_and_extra_fields(self) -> None:
        res = assemble_result.load_template()
        case_obj = {
            "case_id": "NP-SCHEMA-01",
            "output_contract": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "nanopubs": {"type": "array"},
                    "custom_summary": {"type": "string"},
                    "extra_array": {"type": "array"},
                },
                "required": ["case_id", "nanopubs", "custom_summary", "extra_array"],
            },
        }
        out = assemble_result.apply_output_contract(res, case_obj, extra_fields={"custom_summary": "Ready"})
        self.assertEqual(out["case_id"], "NP-SCHEMA-01")
        self.assertEqual(out["custom_summary"], "Ready")
        self.assertEqual(out["extra_array"], [])
        self.assertTrue(out["output_contract_passthrough"]["all_keys_present"])
        self.assertNotIn("nanopubs", out["output_contract_passthrough"])

        # Descriptive string hint like 'array of atomic assertions' must become [], not literal string
        res2 = assemble_result.load_template()
        out2 = assemble_result.apply_output_contract(
            res2,
            {"case_id": "NP-HINT", "output_contract": {"custom_list": "array of atomic assertions"}},
        )
        self.assertEqual(out2["custom_list"], [])

    def test_02_idempotent_success_clears_step0_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            case_p = Path(td) / "case.json"
            case_p.write_text(json.dumps({"case_id": "NP-CLEAN-01"}), encoding="utf-8")

            _run_script(
                "assemble_result.py",
                ["--partial", "--reason", "stub", "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--no-export"],
            )
            r0 = common.read_json(out_dir / "result.json")
            self.assertTrue(r0["run_status"]["human_handoff"])
            self.assertTrue(any(a.get("type") == "missing_case_id" for a in r0["run_status"]["anomalies"]))

            proc = _run_script(
                "assemble_result.py",
                [
                    "--case",
                    str(case_p),
                    "--status",
                    "success",
                    "--reason",
                    "done",
                    "--merge-existing",
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                    "--no-export",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            r1 = common.read_json(out_dir / "result.json")
            self.assertEqual(r1["run_status"]["status"], "success")
            self.assertEqual(r1["run_status"]["human_handoff"], "")
            self.assertFalse(any(a.get("type") == "missing_case_id" for a in r1["run_status"]["anomalies"]))

    def test_03_jats_xml_and_multisection_json_native_ids(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            in_dir.mkdir()
            case_obj = {
                "case_id": "NP-XML-01",
                "documents": [
                    {"source_document_id": "doc_xml", "path": "article.xml"},
                    {"source_document_id": "doc_json", "path": "nested.json"},
                ],
            }
            (in_dir / "case.json").write_text(json.dumps(case_obj), encoding="utf-8")
            (in_dir / "article.xml").write_text(
                '<article><body><sec><title>Results</title><p id="p_res_1">Drug A reduced pain by 32% (p = 0.002).</p></sec>'
                '<table-wrap id="tab2"><caption>Table 2 results</caption></table-wrap></body></article>',
                encoding="utf-8",
            )
            (in_dir / "nested.json").write_text(
                json.dumps(
                    {
                        "sections": [
                            {"title": "Intro", "paragraphs": [{"paragraph_id": "s1p1", "text": "Background."}]},
                            {"title": "Results", "paragraphs": [{"paragraph_id": "s2p3", "text": "Outcome rose by 14%."}]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            man = discover_input.discover(in_dir)
            common.write_json(work_dir / "input_manifest.json", man)
            proc = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertIn("p_res_1", pmap["by_document"]["doc_xml"])
            self.assertIn("tab2", pmap["by_document"]["doc_xml"])
            self.assertIn("s1p1", pmap["by_document"]["doc_json"])
            self.assertIn("s2p3", pmap["by_document"]["doc_json"])

    def test_04_general_pvalue_and_independent_relation_polarity(self) -> None:
        vocab = common.load_relation_vocab()
        # Any numeric p > 0.05 (e.g. p = 0.34, p = .08) must fire claim_evidence_conflict
        np_p = {
            "author_claim": "Treatment X significantly improved recovery score by 12 points.",
            "evidence_backed_claim": "No significant change was observed (p = 0.34).",
            "minimal_evidence": "Recovery score differed by 2.1 points (t(58) = 0.96, p = 0.34).",
            "relation_type": "improves",
            "relation_direction": "subject_to_object",
            "statement_type": "own_finding",
            "subject": "Treatment X",
            "object": "recovery score",
            "claim_scope": "n=60 trial",
            "claim_overbroad": {"value": "no", "reason": "ok"},
            "evidence_type": "direct_evidence",
            "confidence": "reported",
            "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
            "source": {"paper": "Test", "identifier": "10.1/test"},
        }
        flags = {f["code"]: f for f in quality_check.evaluate_nanopub(np_p, vocab)}
        self.assertTrue(flags["claim_evidence_conflict"]["hit"])

        # Evidence says decreased while author + relation say increases -> wrong_relation MUST NOT be masked by author!
        np_pol = dict(np_p)
        np_pol["author_claim"] = "Compound Z increased enzyme activity by 40%."
        np_pol["relation_type"] = "increases"
        np_pol["minimal_evidence"] = "Compound Z significantly decreased enzyme activity by 40% (p < 0.001)."
        flags2 = {f["code"]: f for f in quality_check.evaluate_nanopub(np_pol, vocab)}
        self.assertTrue(flags2["wrong_relation"]["hit"])
        self.assertTrue(flags2["claim_evidence_conflict"]["hit"])

    def test_05_dedup_general_stat_stripping_and_polarity_guard(self) -> None:
        # Two distinct findings sharing n=120 and t(119) MUST NOT be merged
        a = {
            "nanopub_id": "np1",
            "author_claim": "Intervention A increased systolic blood pressure by 8 mmHg (n = 120, t(119) = 2.5).",
            "subject": "Intervention A",
            "relation_type": "increases",
            "object": "systolic blood pressure (+8 mmHg)",
            "claim_scope": "n = 120 adults",
            "confidence": "reported",
            "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
        }
        b = {
            "nanopub_id": "np2",
            "author_claim": "Intervention A increased fasting glucose by 15 mg/dL (n = 120, t(119) = 3.1).",
            "subject": "Intervention A",
            "relation_type": "increases",
            "object": "fasting glucose (+15 mg/dL)",
            "claim_scope": "n = 120 adults",
            "confidence": "reported",
            "locator": {"source_document_id": "D1", "paragraph_id": "p2"},
        }
        self.assertEqual(dedup_merge.choose_groups([a, b]), [])

        # Restated same finding (Abstract vs Results) MUST group
        c = dict(a)
        c["nanopub_id"] = "np3"
        c["author_claim"] = "In 120 adults, Intervention A increased systolic blood pressure by 8 mmHg."
        groups = dedup_merge.choose_groups([a, c])
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["members"]), 2)

    def test_06_provenance_verifier_catches_hallucinations(self) -> None:
        pmap = {
            "by_document": {
                "D1": {"p1": {"text": "Catalyst A achieved 82% conversion at 60 min (p = 0.002)."}},
                "D2": {"p9": {"text": "Catalyst B achieved 45% conversion at 60 min."}},
            }
        }
        bad = [
            {
                "nanopub_id": "np_bad_num",
                "evidence_backed_claim": "Catalyst A achieved 99% conversion at 60 min.",
                "minimal_evidence": "Catalyst A achieved 82% conversion at 60 min (p = 0.002).",
                "confidence": "reported",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "np_wrong_doc",
                "evidence_backed_claim": "Catalyst B achieved 45% conversion.",
                "minimal_evidence": "Catalyst B achieved 45% conversion at 60 min.",
                "confidence": "reported",
                "locator": {"source_document_id": "D1", "paragraph_id": "p9"},
                "quality_flags": [],
            },
        ]
        rep = verify_provenance.verify(bad, pmap)
        self.assertFalse(rep["ok"])
        types = {i["type"] for i in rep["issues"]}
        self.assertIn("reported_numeric_not_in_paragraph", types)
        self.assertIn("cross_document_paragraph_mismatch", types)

    def test_07_sharded_directory_loading(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "shards"
            d.mkdir()
            (d / "sec01.json").write_text(json.dumps({"nanopubs": [{"nanopub_id": "n1"}]}), encoding="utf-8")
            (d / "sec02.json").write_text(json.dumps({"nanopubs": [{"nanopub_id": "n2"}]}), encoding="utf-8")
            items, _ = common.load_nanopubs_any(d)
            self.assertEqual([x["nanopub_id"] for x in items], ["n1", "n2"])

    def test_08_w3c_export_and_sample20_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            s20 = SKILL_ROOT / "examples" / "EXAMPLE_assertions_sample20.json"
            p = _run_script(
                "run_checks.py",
                [
                    "--nanopubs",
                    str(s20),
                    "--case",
                    str(SKILL_ROOT / "examples" / "input" / "EXAMPLE_case.json"),
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                    "--status",
                    "success",
                    "--reason",
                    "sample20_test",
                ],
            )
            self.assertEqual(p.returncode, 0, f"{p.stdout}\n{p.stderr}")
            jld = common.read_json(out_dir / "nanopubs.jsonld")
            self.assertEqual(len(jld["@graph"]), 20)
            self.assertIn("np:hasHead", jld["@graph"][0])
            trig = (out_dir / "nanopubs.trig").read_text(encoding="utf-8")
            self.assertIn("#Head>", trig)
            self.assertIn("#assertion>", trig)
            self.assertIn("#provenance>", trig)
            self.assertIn("#pubinfo>", trig)
            self.assertTrue((out_dir / "nanopub_report.md").exists())
            self.assertTrue((out_dir / "nanopubs.csv").exists())

    def test_09_end_to_end_worked_example(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir = SKILL_ROOT / "examples" / "input"
            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            p3 = _run_script(
                "run_checks.py",
                [
                    "--nanopubs",
                    str(SKILL_ROOT / "examples" / "EXAMPLE_nanopubs_draft.json"),
                    "--case",
                    str(in_dir / "EXAMPLE_case.json"),
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                    "--status",
                    "success",
                    "--reason",
                    "end_to_end_example_test",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            pv = common.read_json(work_dir / "provenance_verification.json")
            self.assertTrue(pv["ok"], f"Provenance errors: {pv['issues']}")
            self.assertGreaterEqual(len(res["dedup_groups"]), 1)
            self.assertEqual(res["run_status"]["human_handoff"], "")
            self.assertIn("argument_graph", res)
            self.assertIn("conflict_clusters", res)
            self.assertIn("trust_tier_summary", res)
            self.assertTrue((out_dir / "nanopub_obsidian.md").exists())

    def test_10_hedge_or_context_lost_and_epistemic_profile(self) -> None:
        vocab = common.load_relation_vocab()
        base = {
            "nanopub_id": "NP-HEDGE:np001",
            "statement_type": "own_finding",
            "subject": "Compound K",
            "object": "inflammation marker IL-6",
            "relation_type": "decreases",
            "relation_direction": "subject_to_object",
            "claim_overbroad": {"value": "no", "reason": "ok"},
            "evidence_type": "direct_evidence",
            "confidence": "reported",
            "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
            "source": {"paper": "Test Study", "identifier": "10.1/hedge"},
        }
        # Stripped FDR non-survival + in vitro boundary -> must trigger hedge_or_context_lost
        stripped = dict(
            base,
            author_claim="Compound K decreased inflammation marker IL-6 by 18%.",
            evidence_backed_claim="Compound K decreased IL-6 by 18%.",
            claim_scope="cultured cells (n = 24)",
            minimal_evidence="In an in vitro pilot study (n = 24), Compound K may reduce IL-6 by 18%, though this effect did not survive FDR correction (p = 0.04 uncorrected).",
        )
        flags_s = {f["code"]: f for f in quality_check.evaluate_nanopub(stripped, vocab)}
        self.assertTrue(flags_s["hedge_or_context_lost"]["hit"])
        self.assertIn("did not survive FDR", flags_s["hedge_or_context_lost"]["reason"])

        # Preserved hedging + boundary -> must NOT trigger hedge_or_context_lost
        preserved = dict(
            base,
            author_claim="In an in vitro pilot study (n = 24), Compound K may tentatively reduce IL-6 by 18%, although the effect did not survive FDR correction.",
            evidence_backed_claim="In vitro pilot data (n = 24) showed an uncorrected 18% reduction in IL-6 that did not survive FDR correction.",
            claim_scope="in vitro pilot study; n = 24; uncorrected p = 0.04",
            minimal_evidence="In an in vitro pilot study (n = 24), Compound K may reduce IL-6 by 18%, though this effect did not survive FDR correction (p = 0.04 uncorrected).",
        )
        flags_p = {f["code"]: f for f in quality_check.evaluate_nanopub(preserved, vocab)}
        self.assertFalse(flags_p["hedge_or_context_lost"]["hit"], flags_p["hedge_or_context_lost"]["reason"])

        ep = common.extract_epistemic_profile(preserved["author_claim"], preserved["minimal_evidence"])
        self.assertEqual(ep["modality_strength"], "tentative")
        self.assertIn(24, ep["stats"]["sample_sizes"])
        self.assertTrue(any("0.04" in pv for pv in ep["stats"]["p_values"]))
        ep_neg = common.extract_epistemic_profile("Compound K did not significantly alter IL-6 levels (p = 0.61).", "")
        self.assertEqual(ep_neg["modality_strength"], "negated")

    def test_11_assist_authoring_notes_and_novel_terms(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(
                json.dumps({"case_id": "NP-NOTES-01", "documents": [{"source_document_id": "doc_notes", "path": "paper.md"}]}),
                encoding="utf-8",
            )
            (in_dir / "paper.md").write_text(
                "# Methods\n\nParticipants included 60 volunteers randomized into intervention and control groups using a standard protocol.\n\n"
                "# Results\n\nChrono-adaptive scaffolding increased retention score by 14% (t(58) = 3.2, p = 0.002).\n",
                encoding="utf-8",
            )
            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            res_pid = next(pid for pid, rec in pmap["by_document"]["doc_notes"].items() if "Chrono-adaptive" in rec["text"])

            notes_p = work_dir / "reading_notes.json"
            notes_p.write_text(
                json.dumps(
                    {
                        "case_id": "NP-NOTES-01",
                        "source": {
                            "paper": "Chrono-adaptive scaffolding in adult learning",
                            "authors": "A. Writer; B. Reader",
                            "year": "2026",
                            "identifier": "10.1000/notes.01",
                        },
                        "notes": [
                            {
                                "claim": "Chrono-adaptive scaffolding increased retention score by 14% (p = 0.002).",
                                "evidence": "Chrono-adaptive scaffolding increased retention score by 14% (t(58) = 3.2, p = 0.002).",
                                "source_document_id": "doc_notes",
                                "paragraph_id": res_pid,
                                "scope": "60 volunteers; randomized intervention vs control",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            p3 = _run_script(
                "run_checks.py",
                [
                    "--notes",
                    str(notes_p),
                    "--case",
                    str(in_dir / "case.json"),
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                    "--status",
                    "success",
                    "--reason",
                    "notes_pipeline_test",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            self.assertEqual(len(res["nanopubs"]), 1)
            np0 = res["nanopubs"][0]
            self.assertEqual(np0["relation_type"], "increases")
            self.assertEqual(np0["ontology_alignment"]["subject_status"], "unmapped_novel_term")
            self.assertIsNone(np0["ontology_alignment"]["subject_uri"])
            self.assertEqual(np0["trust_tier"], "tier1_verified_direct")

    def test_12_provenance_char_span_methods_anchors_and_trust_tiers(self) -> None:
        para_methods = "Methods: Forty participants were randomized into a treatment cohort and a dark control group under a standardized assay protocol."
        para_results = "In the primary trial, Drug M reduced systolic pressure by 9 mmHg (p = 0.004) compared with placebo."
        pmap = {
            "by_document": {
                "D1": {
                    "p_methods": {"text": para_methods, "section": "Methods"},
                    "p_results": {"text": para_results, "section": "Results"},
                }
            }
        }
        nanopubs = [
            {
                "nanopub_id": "t1",
                "evidence_backed_claim": "Drug M reduced systolic pressure by 9 mmHg (p = 0.004).",
                "minimal_evidence": "Drug M reduced systolic pressure by 9 mmHg (p = 0.004)",
                "evidence_type": "direct_evidence",
                "confidence": "reported",
                "locator": {"source_document_id": "D1", "paragraph_id": "p_results"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "t2",
                "evidence_backed_claim": "Drug M may lower long-term risk.",
                "minimal_evidence": "Drug M reduced systolic pressure by 9 mmHg",
                "evidence_type": "inferred",
                "confidence": "inferred",
                "locator": {"source_document_id": "D1", "paragraph_id": "p_results"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "t3",
                "evidence_backed_claim": "Drug M cures hypertension in all patients.",
                "minimal_evidence": "Drug M reduced systolic pressure by 9 mmHg",
                "evidence_type": "direct_evidence",
                "confidence": "reported",
                "locator": {"source_document_id": "D1", "paragraph_id": "p_results"},
                "quality_flags": [{"code": "overbroad", "hit": True, "reason": "universal booster"}],
            },
        ]
        rep = verify_provenance.verify(nanopubs, pmap)
        self.assertTrue(rep["ok"], rep["issues"])
        self.assertEqual(rep["trust_tier_summary"]["tier1_verified_direct"], 1)
        self.assertEqual(rep["trust_tier_summary"]["tier2_scoped_or_inferred"], 1)
        self.assertEqual(rep["trust_tier_summary"]["tier3_flagged_review"], 1)

        d1 = rep["by_nanopub_id"]["t1"]["provenance_detail"]
        self.assertIsNotNone(d1["char_span"])
        s, e = d1["char_span"]
        self.assertEqual(para_results[s:e], nanopubs[0]["minimal_evidence"])
        anchor_pids = [a["paragraph_id"] for a in d1["method_anchors"]]
        self.assertIn("p_methods", anchor_pids)

    def test_13_argument_graph_mermaid_orphans_and_conflict_clusters(self) -> None:
        nanopubs = [
            {
                "nanopub_id": "G:np1",
                "discourse_role": "research_gap",
                "statement_type": "own_finding",
                "subject": "graph attention layers",
                "relation_type": "reports",
                "object": "poorly understood over-smoothing under sparse labels",
                "author_claim": "Over-smoothing of graph attention layers under sparse labels remains poorly understood.",
                "evidence_backed_claim": "Few studies evaluate graph attention over-smoothing under sparse labels.",
                "claim_scope": "literature review",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"year": "2026"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "G:np2",
                "discourse_role": "empirical_finding",
                "statement_type": "own_finding",
                "subject": "graph attention layers",
                "relation_type": "increases",
                "object": "classification accuracy under sparse labels (+6.2%)",
                "author_claim": "Residual graph attention layers increased classification accuracy under sparse labels by 6.2%.",
                "evidence_backed_claim": "Residual graph attention layers increased classification accuracy under sparse labels by 6.2%.",
                "claim_scope": "Cora & CiteSeer sparse split",
                "locator": {"source_document_id": "D1", "paragraph_id": "p5"},
                "source": {"year": "2026"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "G:np3",
                "discourse_role": "prior_claim",
                "statement_type": "citation_of_others",
                "subject": "graph attention layers",
                "relation_type": "decreases",
                "object": "classification accuracy under sparse labels",
                "author_claim": "Prior work (Lee et al.) reported that graph attention layers did not improve and decreased classification accuracy under sparse labels.",
                "evidence_backed_claim": "Lee et al. reported decreased accuracy for standard graph attention under sparse labels.",
                "claim_scope": "standard GAT without residuals",
                "locator": {"source_document_id": "D1", "paragraph_id": "p2"},
                "source": {"year": "2023"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "G:np4",
                "discourse_role": "inference",
                "statement_type": "speculation",
                "subject": "quantum annealing",
                "relation_type": "improves",
                "object": "molecular docking throughput",
                "author_claim": "Quantum annealing may accelerate unrelated molecular docking workflows.",
                "evidence_backed_claim": "Unmeasured speculation about molecular docking.",
                "claim_scope": "speculative",
                "locator": {"source_document_id": "D1", "paragraph_id": "p9"},
                "source": {"year": "2026"},
                "quality_flags": [],
            },
            {
                "nanopub_id": "G:np5",
                "discourse_role": "empirical_finding",
                "statement_type": "own_finding",
                "subject": "regularization term",
                "relation_type": "improves",
                "object": "convergence speed",
                "author_claim": "Regularization significantly improved convergence speed.",
                "evidence_backed_claim": "No significant convergence speed change (p = 0.42).",
                "claim_scope": "ablation",
                "locator": {"source_document_id": "D1", "paragraph_id": "p6"},
                "source": {"year": "2026"},
                "quality_flags": [{"code": "claim_evidence_conflict", "hit": True, "reason": "p=0.42"}],
            },
        ]
        res = build_argument_graph.build_graph_and_conflicts(nanopubs)
        ag = res["argument_graph"]
        self.assertIn("flowchart TD", ag["mermaid_flowchart"])
        self.assertNotIn("<br", ag["mermaid_flowchart"])
        self.assertIn("G:np4", ag["orphan_inferences"])
        ctypes = {c["conflict_type"] for c in res["conflict_clusters"]}
        self.assertIn("prior_vs_current_finding", ctypes)
        self.assertIn("internal_claim_evidence_conflict", ctypes)

    def test_14_cross_disciplinary_paradigms_and_obsidian_zotero_export(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(
                json.dumps({"case_id": "NP-HUM-01", "documents": [{"source_document_id": "doc_hum", "path": "essay.md"}]}),
                encoding="utf-8",
            )
            (in_dir / "essay.md").write_text(
                "# Archival Framework\n\nDrawing on municipal tax ledgers from 1780-1820, this study proposes a relational governance framework and critiques linear modernization models.\n\n"
                "# Methodological Boundaries\n\nOur archival protocol is restricted to coastal port guilds and does not generalize to inland agrarian communes.\n",
                encoding="utf-8",
            )
            _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            pmap = common.read_json(work_dir / "paragraph_map.json")
            pids = list(pmap["by_document"]["doc_hum"].keys())
            p_arch = next(pid for pid in pids if "relational governance" in pmap["by_document"]["doc_hum"][pid]["text"])
            p_lim = next(pid for pid in pids if "coastal port guilds" in pmap["by_document"]["doc_hum"][pid]["text"])

            draft = {
                "case_id": "NP-HUM-01",
                "nanopubs": [
                    {
                        "nanopub_id": "NP-HUM-01:np001",
                        "author_claim": "The study proposes a relational governance framework based on 1780-1820 municipal tax ledgers.",
                        "evidence_backed_claim": "Based on 1780-1820 municipal tax ledgers, the paper formulates a relational governance framework.",
                        "claim_scope": "1780-1820 municipal tax ledgers",
                        "claim_overbroad": {"value": "no", "reason": "Scoped to archival ledger corpus."},
                        "statement_type": "own_finding",
                        "discourse_role": "method_design",
                        "assertion_paradigm": "methodological_claim",
                        "premise": "Guild charters and municipal tax records co-evolved through negotiated reciprocity.",
                        "interpretive_frame": "institutional historiography",
                        "subject": "archival ledger study",
                        "object": "relational governance framework",
                        "relation_type": "proposes_framework",
                        "relation_direction": "subject_to_object",
                        "minimal_evidence": "Drawing on municipal tax ledgers from 1780-1820, this study proposes a relational governance framework",
                        "evidence_type": "direct_evidence",
                        "locator": {"source_document_id": "doc_hum", "paragraph_id": p_arch, "page": "unreported", "figure_or_table": "unreported", "formula_or_equation": "unreported"},
                        "source": {"paper": "Negotiated Ledgers", "authors": "H. Historian; D. Theorist", "year": "2025", "version": "v1", "identifier": "10.1000/hist.2025"},
                        "confidence": "reported",
                        "confidence_rationale": "Explicitly articulated in the Archival Framework section.",
                        "quality_flags": [],
                    },
                    {
                        "nanopub_id": "NP-HUM-01:np002",
                        "author_claim": "The relational governance reading critiques linear modernization models.",
                        "evidence_backed_claim": "The authors critique linear modernization models within the 1780-1820 ledger context.",
                        "claim_scope": "1780-1820 municipal tax ledgers",
                        "claim_overbroad": {"value": "no", "reason": "Explicit interpretive critique."},
                        "statement_type": "own_finding",
                        "discourse_role": "inference",
                        "assertion_paradigm": "interpretive_argument",
                        "subject": "relational governance reading",
                        "object": "linear modernization models",
                        "relation_type": "critiques",
                        "relation_direction": "subject_to_object",
                        "minimal_evidence": "this study proposes a relational governance framework and critiques linear modernization models.",
                        "evidence_type": "direct_evidence",
                        "links": [{"target_nanopub_id": "NP-HUM-01:np001", "link_type": "supported_by", "reason": "critique builds on proposed framework"}],
                        "locator": {"source_document_id": "doc_hum", "paragraph_id": p_arch, "page": "unreported", "figure_or_table": "unreported", "formula_or_equation": "unreported"},
                        "source": {"paper": "Negotiated Ledgers", "authors": "H. Historian; D. Theorist", "year": "2025", "version": "v1", "identifier": "10.1000/hist.2025"},
                        "confidence": "reported",
                        "confidence_rationale": "Explicitly stated critique.",
                        "quality_flags": [],
                    },
                    {
                        "nanopub_id": "NP-HUM-01:np003",
                        "author_claim": "The archival protocol is restricted to coastal port guilds and does not generalize to inland agrarian communes.",
                        "evidence_backed_claim": "Findings are bounded to coastal port guilds and exclude inland agrarian communes.",
                        "claim_scope": "coastal port guilds only",
                        "claim_overbroad": {"value": "no", "reason": "Explicit boundary limitation."},
                        "statement_type": "own_finding",
                        "discourse_role": "limitation",
                        "assertion_paradigm": "methodological_claim",
                        "subject": "archival protocol",
                        "object": "generalization to inland agrarian communes",
                        "relation_type": "demonstrates_limitation_of",
                        "relation_direction": "subject_to_object",
                        "minimal_evidence": "Our archival protocol is restricted to coastal port guilds and does not generalize to inland agrarian communes.",
                        "evidence_type": "direct_evidence",
                        "locator": {"source_document_id": "doc_hum", "paragraph_id": p_lim, "page": "unreported", "figure_or_table": "unreported", "formula_or_equation": "unreported"},
                        "source": {"paper": "Negotiated Ledgers", "authors": "H. Historian; D. Theorist", "year": "2025", "version": "v1", "identifier": "10.1000/hist.2025"},
                        "confidence": "reported",
                        "confidence_rationale": "Stated explicitly in Methodological Boundaries.",
                        "quality_flags": [],
                    },
                ],
            }
            draft_p = work_dir / "draft_hum.json"
            draft_p.write_text(json.dumps(draft), encoding="utf-8")
            p = _run_script(
                "run_checks.py",
                [
                    "--nanopubs",
                    str(draft_p),
                    "--case",
                    str(in_dir / "case.json"),
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                    "--status",
                    "success",
                    "--reason",
                    "humanities_test",
                ],
            )
            self.assertEqual(p.returncode, 0, f"{p.stdout}\n{p.stderr}")
            vrep = common.read_json(work_dir / "validation_report.json")
            self.assertTrue(vrep["ok"], vrep["errors"])
            self.assertEqual(vrep["n_warnings"], 0, vrep["warnings"])

            obs = (out_dir / "nanopub_obsidian.md").read_text(encoding="utf-8")
            self.assertTrue(obs.startswith("---\ncase_id: NP-HUM-01"))
            self.assertIn("[[archival ledger study]]", obs)
            self.assertIn("flowchart TD", obs)
            self.assertIn("> [!success]", obs)
            self.assertIn("@article{", obs)
            self.assertIn("```json", obs)
            csl_part = obs.split("### CSL-JSON", 1)[1].split("```json", 1)[1].split("```", 1)[0]
            csl_obj = json.loads(csl_part)
            self.assertEqual(csl_obj[0]["DOI"], "10.1000/hist.2025")

    def test_15_contract_alias_mirroring_verification_ledger_and_case_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            case_obj = {
                "case_id": "NP-CONTRACT-15",
                "output_contract": {
                    "type": "object",
                    "properties": {
                        "case_id": {"type": "string"},
                        "nanopublications": {"type": "array"},
                        "evidence": {"type": "array"},
                        "quality_checks": {"type": "object"},
                        "summary": {"type": "string"},
                        "status": {"type": "string"},
                        "verification": {"type": "object"},
                        "exports": {"type": "object"},
                    },
                    "required": ["case_id", "nanopublications", "evidence", "quality_checks", "summary", "status", "verification", "exports"],
                },
            }
            (in_dir / "case.json").write_text(json.dumps(case_obj), encoding="utf-8")
            (in_dir / "material.json").write_text(
                json.dumps(
                    {
                        "paragraphs": [
                            {"source_id": "DOC1", "paragraph_id": "p1", "text": "Catalyst Y increased yield by 22% (p = 0.003, n = 40)."},
                            {"source_id": "DOC2", "paragraph_id": "p1", "text": "Baseline Z achieved 61% yield under standard conditions."},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            chk = common.read_json(work_dir / "contract_checklist.json")
            self.assertIn("nanopublications", [d["key"] for d in chk["output_contract_details"]])

            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertIn("DOC1", pmap["by_document"])
            self.assertIn("DOC2", pmap["by_document"])

            draft_p = work_dir / "draft.json"
            draft_p.write_text(
                json.dumps(
                    {
                        "nanopubs": [
                            {
                                "nanopub_id": "NP-CONTRACT-15:np001",
                                "author_claim": "Catalyst Y increased yield by 22% (p = 0.003, n = 40).",
                                "evidence_backed_claim": "Catalyst Y increased yield by 22% (p = 0.003, n = 40).",
                                "claim_scope": "n = 40; p = 0.003",
                                "claim_overbroad": {"value": "no", "reason": "Scoped to reported sample."},
                                "statement_type": "own_finding",
                                "subject": "Catalyst Y",
                                "object": "yield (+22%)",
                                "relation_type": "increases",
                                "relation_direction": "subject_to_object",
                                "minimal_evidence": "Catalyst Y increased yield by 22% (p = 0.003, n = 40).",
                                "evidence_type": "direct_evidence",
                                "locator": {"source_document_id": "DOC1", "paragraph_id": "p1", "page": "unreported", "figure_or_table": "unreported", "formula_or_equation": "unreported"},
                                "source": {"paper": "Catalyst Study", "authors": "A. One", "year": "2026", "version": "v1", "identifier": "10.1/cat"},
                                "confidence": "reported",
                                "confidence_rationale": "Direct empirical result.",
                                "quality_flags": [],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            p3 = _run_script(
                "run_checks.py",
                [
                    "--nanopubs", str(draft_p),
                    "--case", str(in_dir / "case.json"),
                    "--work-dir", str(work_dir),
                    "--output-dir", str(out_dir),
                    "--status", "success",
                    "--reason", "contract_test",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            ocp = res["output_contract_passthrough"]
            self.assertTrue(ocp["all_keys_populated"], f"Empty keys: {ocp['empty_or_null_keys']}")
            self.assertEqual(len(res["nanopublications"]), 1)
            self.assertEqual(len(res["evidence"]), 1)
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["run_status"]["parse_status"], "ok")
            self.assertEqual(res["run_status"]["case_status"], "complete")
            self.assertTrue(res["verification"]["overall_pass"])
            self.assertEqual(res["verification"]["passed_count"], 7)
            rep_md = (out_dir / "nanopub_report.md").read_text(encoding="utf-8")
            self.assertIn("Automated Verification Ledger (`7/7` passed)", rep_md)

    def test_16_false_positive_guards_and_universal_draft_normalization(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "NP-GUARD-16",
                        "documents": [{"source_document_id": "BIO1", "path": "paper.md"}],
                    }
                ),
                encoding="utf-8",
            )
            (in_dir / "paper.md").write_text(
                "# Synthetic Clinical Trial of Compound K\n\n"
                "Authors: J. Doe; M. Smith (2026). DOI: 10.1000/bio.2026.16\n\n"
                "## Methods\n\n"
                "All 48 patients (including 19 never-smokers) were randomized to Compound K or placebo and evaluated at 24 h and 48 h.\n\n"
                "## Results\n\n"
                "In patients with elevated baseline lactate, Compound K decreased serum IL-6 by 31% (p = 0.004) and accelerated dermal wound healing at 24 h and 48 h.\n",
                encoding="utf-8",
            )
            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertTrue((work_dir / "corpus_outline.md").exists())
            self.assertTrue((work_dir / "document_sources.json").exists())

            pmap = common.read_json(work_dir / "paragraph_map.json")
            doc_paras = pmap["by_document"]["BIO1"]
            pid_res = next(pid for pid, rec in doc_paras.items() if "wound healing" in rec["text"])
            pid_meth = next(pid for pid, rec in doc_paras.items() if "All 48 patients" in rec["text"])

            # Create an EMPTY /work/nanopubs dir AND write compact draft (missing source, using synonym 'reduces') to nanopubs_draft.json
            (work_dir / "nanopubs").mkdir(parents=True, exist_ok=True)
            compact_draft = {
                "nanopubs": [
                    {
                        "nanopub_id": "NP-GUARD-16:np001",
                        "author_claim": "In patients with elevated baseline lactate (n = 48 cohort), Compound K decreased serum IL-6 by 31% (p = 0.004).",
                        "evidence_backed_claim": "In patients with elevated baseline lactate from the n = 48 cohort, Compound K decreased serum IL-6 by 31% (p = 0.004).",
                        "claim_scope": "n = 48 randomized cohort, elevated baseline lactate",
                        "subject": "Compound K",
                        "relation_type": "reduces",
                        "object": "serum IL-6 (-31%, p = 0.004)",
                        "minimal_evidence": "In patients with elevated baseline lactate, Compound K decreased serum IL-6 by 31% (p = 0.004)",
                        "source_document_id": "BIO1",
                        "paragraph_id": pid_res,
                    },
                    {
                        "nanopub_id": "NP-GUARD-16:np002",
                        "author_claim": "Compound K accelerated dermal wound healing at 24 h and 48 h.",
                        "evidence_backed_claim": "Compound K accelerated dermal wound healing at 24 h and 48 h.",
                        "claim_scope": "evaluated at 24 h and 48 h",
                        "subject": "Compound K",
                        "relation_type": "enhances",
                        "object": "dermal wound healing at 24 h and 48 h",
                        "minimal_evidence": "accelerated dermal wound healing at 24 h and 48 h.",
                        "source_document_id": "BIO1",
                        "paragraph_id": pid_res,
                    },
                    {
                        "nanopub_id": "NP-GUARD-16:np003",
                        "author_claim": "All 48 patients (including 19 never-smokers) were randomized to Compound K or placebo.",
                        "evidence_backed_claim": "All 48 patients (including 19 never-smokers) were randomized to Compound K or placebo.",
                        "claim_scope": "n = 48 cohort",
                        "subject": "trial cohort",
                        "relation_type": "shows",
                        "object": "randomization of all 48 patients (19 never-smokers)",
                        "minimal_evidence": "All 48 patients (including 19 never-smokers) were randomized to Compound K or placebo",
                        "source_document_id": "BIO1",
                        "paragraph_id": pid_meth,
                    },
                ]
            }
            (work_dir / "nanopubs_draft.json").write_text(json.dumps(compact_draft), encoding="utf-8")

            p3 = _run_script(
                "run_checks.py",
                [
                    "--nanopubs", str(work_dir / "nanopubs"),
                    "--case", str(in_dir / "case.json"),
                    "--work-dir", str(work_dir),
                    "--output-dir", str(out_dir),
                    "--status", "success",
                    "--reason", "guard_and_hydration_test",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            self.assertEqual(len(res["nanopubs"]), 3)
            # Synonym canonicalization check
            rels = [x["relation_type"] for x in res["nanopubs"]]
            self.assertEqual(rels, ["decreases", "increases", "reports"])
            # Zero false-positive quality hits across all 3 real-paper traps
            self.assertEqual(res["quality_summary"]["n_with_quality_hits"], 0, res["nanopubs"])
            # Source metadata auto-hydrated from document_sources.json (no all-unreported phantom)
            self.assertTrue(res["sources"], "sources should be hydrated")
            self.assertIn("10.1000/bio.2026.16", res["sources"][0]["identifier"])
            # All 3 should achieve Tier 1 verified direct (cross-paragraph n=48 is non-demoting warning)
            self.assertEqual(res["trust_tier_summary"]["tier1_verified_direct"], 3, res["trust_tier_summary"])
            # Report includes full verifiable cards for Tier 1/2
            rep_md = (out_dir / "nanopub_report.md").read_text(encoding="utf-8")
            self.assertIn("## 7. Verified & Scoped Assertion Cards (Tier 1 & Tier 2)", rep_md)
            self.assertIn("NP-GUARD-16:np001", rep_md)

        # Also verify the 20-assertion local synthetic benchmark passes 20/20
        p_bm = _run_script("eval_benchmark.py", [])
        self.assertEqual(p_bm.returncode, 0, f"Benchmark failed:\n{p_bm.stdout}\n{p_bm.stderr}")

    def test_17_pass2_p0_regressions(self) -> None:
        vocab = common.load_relation_vocab()

        # 1. Base-form verb polarity ('increase', 'reduce', 'improve') MUST match!
        self.assertIn("up", common.evidence_polarities("Object-relative clauses therefore increase go-past time."))
        self.assertIn("down", common.evidence_polarities("Compound X may reduce serum IL-6."))
        self.assertIn("up", common.evidence_polarities("Method A can improve recall."))

        # 2. Clinical trial & CS false-positive guards (0 false hits!) + dropped preliminary/may DOES hit!
        clean_cases = [
            {
                "nanopub_id": "FP:1",
                "author_claim": "Primary endpoint occurred in 34.2% of the Drug X group and 41.5% of the placebo group (p = 0.01).",
                "evidence_backed_claim": "Primary endpoint occurred in 34.2% of the Drug X group and 41.5% of the placebo group (p = 0.01).",
                "claim_scope": "randomized trial, n = 400",
                "claim_overbroad": {"value": "no", "reason": "Scoped."},
                "statement_type": "own_finding",
                "subject": "Drug X",
                "object": "primary endpoint (34.2% vs 41.5%)",
                "relation_type": "decreases",
                "relation_direction": "subject_to_object",
                "minimal_evidence": "Primary endpoint occurred in 34.2% of the Drug X group and 41.5% of the placebo group (p = 0.01).",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "RCT", "authors": "A. One", "year": "2026", "version": "v1", "identifier": "10.1/a"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
            {
                "nanopub_id": "FP:2",
                "author_claim": "Mean systolic blood pressure was 148 mmHg (SD 12) in the Drug X arm and 147 mmHg (SD 11) in the placebo arm.",
                "evidence_backed_claim": "Mean systolic blood pressure was 148 mmHg (SD 12) in the Drug X arm and 147 mmHg (SD 11) in the placebo arm.",
                "claim_scope": "baseline arm comparison",
                "claim_overbroad": {"value": "no", "reason": "Scoped."},
                "statement_type": "own_finding",
                "subject": "systolic blood pressure",
                "object": "148 mmHg vs 147 mmHg",
                "relation_type": "compares",
                "relation_direction": "undirected",
                "minimal_evidence": "Mean systolic blood pressure was 148 mmHg (SD 12) in the Drug X arm and 147 mmHg (SD 11) in the placebo arm.",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "RCT", "authors": "A. One", "year": "2026", "version": "v1", "identifier": "10.1/a"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
            {
                "nanopub_id": "FP:3",
                "author_claim": "Adverse events were comparable between Drug X (14.2%) and placebo (13.8%, p = 0.78).",
                "evidence_backed_claim": "Adverse events were comparable between Drug X (14.2%) and placebo (13.8%, p = 0.78).",
                "claim_scope": "safety population",
                "claim_overbroad": {"value": "no", "reason": "Scoped."},
                "statement_type": "own_finding",
                "subject": "Drug X",
                "object": "adverse event rate vs placebo",
                "relation_type": "compares",
                "relation_direction": "undirected",
                "minimal_evidence": "Adverse events were comparable between Drug X (14.2%) and placebo (13.8%, p = 0.78).",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "RCT", "authors": "A. One", "year": "2026", "version": "v1", "identifier": "10.1/a"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
            {
                "nanopub_id": "FP:4",
                "author_claim": "On ImageNet-1K, Model X reaches 84.6% top-1 accuracy, outperforming prior state-of-the-art baselines by 2.4%.",
                "evidence_backed_claim": "On ImageNet-1K, Model X reaches 84.6% top-1 accuracy, outperforming prior state-of-the-art baselines by 2.4%.",
                "claim_scope": "ImageNet-1K validation split",
                "claim_overbroad": {"value": "no", "reason": "Scoped to ImageNet-1K."},
                "statement_type": "own_finding",
                "subject": "Model X",
                "object": "prior state-of-the-art baselines (+2.4% top-1 accuracy)",
                "relation_type": "outperforms",
                "relation_direction": "subject_to_object",
                "minimal_evidence": "On ImageNet-1K, Model X reaches 84.6% top-1 accuracy, outperforming prior state-of-the-art baselines by 2.4%.",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "Vision Paper", "authors": "B. Two", "year": "2026", "version": "v1", "identifier": "10.1/b"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
            {
                "nanopub_id": "FP:5",
                "author_claim": "Drug X 10 mg every 12 hours reduced LDL-C by 14% in an exploratory cohort.",
                "evidence_backed_claim": "Drug X 10 mg every 12 hours reduced LDL-C by 14% in an exploratory cohort.",
                "claim_scope": "exploratory cohort, 10 mg every 12 hours",
                "claim_overbroad": {"value": "no", "reason": "Scoped."},
                "statement_type": "own_finding",
                "subject": "Drug X",
                "object": "LDL-C (-14%)",
                "relation_type": "decreases",
                "relation_direction": "subject_to_object",
                "minimal_evidence": "Compared with atorvastatin 20 mg, Drug X reduced LDL-C by 14% in this exploratory analysis.",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "Lipid RCT", "authors": "C. Three", "year": "2026", "version": "v1", "identifier": "10.1/c"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
            {
                "nanopub_id": "FP:6",
                "author_claim": "Exercise training increased VO2max by 3.4 mL/kg/min in older patients.",
                "evidence_backed_claim": "Exercise training increased VO2max by 3.4 mL/kg/min in older patients.",
                "claim_scope": "older patients",
                "claim_overbroad": {"value": "no", "reason": "Scoped."},
                "statement_type": "own_finding",
                "subject": "exercise training",
                "object": "VO2max (+3.4 mL/kg/min)",
                "relation_type": "increases",
                "relation_direction": "subject_to_object",
                "minimal_evidence": "Older patients achieved a 3.4 mL/kg/min gain in VO2max (p = 0.002).",
                "evidence_type": "direct_evidence",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "source": {"paper": "Exercise RCT", "authors": "D. Four", "year": "2026", "version": "v1", "identifier": "10.1/d"},
                "confidence": "reported",
                "confidence_rationale": "Direct.",
            },
        ]
        for np in clean_cases:
            hits = [f["code"] for f in quality_check.evaluate_nanopub(np, vocab) if f["hit"]]
            self.assertEqual(hits, [], f"False positive on {np['nanopub_id']}: {hits}")

        # Dropped preliminary/may hedge MUST trigger hedge_or_context_lost
        dropped_hedge = {
            "nanopub_id": "DH:1",
            "author_claim": "Protein P inhibits tumor growth.",
            "evidence_backed_claim": "Protein P inhibits tumor growth.",
            "claim_scope": "preclinical",
            "claim_overbroad": {"value": "no", "reason": "Test."},
            "statement_type": "own_finding",
            "subject": "Protein P",
            "object": "tumor growth",
            "relation_type": "inhibits",
            "relation_direction": "subject_to_object",
            "minimal_evidence": "These preliminary findings suggest that Protein P may inhibit tumor growth.",
            "evidence_type": "direct_evidence",
            "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
            "source": {"paper": "Bio Paper", "authors": "E. Five", "year": "2026", "version": "v1", "identifier": "10.1/e"},
            "confidence": "reported",
            "confidence_rationale": "Test.",
        }
        dh_hits = [f["code"] for f in quality_check.evaluate_nanopub(dropped_hedge, vocab) if f["hit"]]
        self.assertIn("hedge_or_context_lost", dh_hits)

        # 3. APA leading-dot decimals (p = .001), COVID-19/IL-6/Phase 3, and PDF wrap char_span
        pmap_apa = {
            "by_document": {
                "D1": {
                    "p1": {
                        "text": "In Phase 3 COVID-19 patients, Drug A lowered\nIL-6 significantly (p = .001, r = -.21).",
                        "section": "Results",
                    }
                }
            }
        }
        np_apa = [
            {
                "nanopub_id": "APA:1",
                "evidence_backed_claim": "In Phase 3 COVID-19 patients, Drug A lowered IL-6 (p = 0.001, r = -0.21).",
                "minimal_evidence": "Drug A lowered IL-6 significantly (p = .001, r = -.21).",
                "evidence_type": "direct_evidence",
                "confidence": "reported",
                "locator": {"source_document_id": "D1", "paragraph_id": "p1"},
                "quality_flags": [],
            }
        ]
        pv_apa = verify_provenance.verify(np_apa, pmap_apa)
        self.assertTrue(pv_apa["ok"], pv_apa["issues"])
        self.assertIsNotNone(pv_apa["by_nanopub_id"]["APA:1"]["provenance_detail"]["char_span"])

        # 4. End-to-end: JATS XML author/pub-date/Abstract-Methods + Step 1 -> Step 4 -> Step 5 contract refresh + empty conflicts:[] + Uncertainty MD rendering + --notes hydration
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "NP-P2-17",
                        "output_contract": {
                            "type": "object",
                            "properties": {
                                "case_id": {"type": "string"},
                                "assertions": {"type": "array"},
                                "status": {"type": "string"},
                                "conflicts": {"type": "array"},
                                "uncertainties": {"type": "array"},
                            },
                            "required": ["case_id", "assertions", "status", "conflicts", "uncertainties"],
                        },
                        "documents": [{"source_document_id": "JATS1", "path": "paper.xml"}],
                    }
                ),
                encoding="utf-8",
            )
            (in_dir / "paper.xml").write_text(
                '<article><front><article-meta>'
                '<article-id pub-id-type="doi">10.1000/jats.2024</article-id>'
                '<title-group><article-title>JATS Metadata Trial</article-title></title-group>'
                '<contrib-group><contrib contrib-type="author"><name><surname>Lin</surname><given-names>Wei</given-names></name></contrib></contrib-group>'
                '<history><date date-type="received"><year>2023</year></date></history>'
                '<pub-date pub-type="epub"><year>2024</year></pub-date>'
                '<abstract><sec><title>Methods</title><p id="abs_m">Randomized 40 patients in brief abstract methods.</p></sec></abstract>'
                '</article-meta></front><body>'
                '<sec><title>Methods</title><p id="body_m">Detailed study protocol: 40 adult participants were randomized to Drug Z or control in a blinded trial.</p></sec>'
                '<sec><title>Results</title><p id="body_r">Drug Z reduced blood pressure by 8 mmHg (p = .003).</p></sec>'
                '</body></article>',
                encoding="utf-8",
            )
            _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            ds = common.read_json(work_dir / "document_sources.json")["JATS1"]
            self.assertEqual(ds["year"], "2024")
            self.assertIn("Wei Lin", ds["authors"])
            self.assertEqual(ds["paper"], "JATS Metadata Trial")

            # Step 1 partial stub -> status="partial"
            _run_script("assemble_result.py", ["--case", str(in_dir / "case.json"), "--partial", "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--no-export"])
            stub = common.read_json(out_dir / "result.json")
            self.assertEqual(stub["status"], "partial")

            # Step 4 via --notes (testing --notes doc_sources hydration & 'uses' -> 'measures')
            notes_p = work_dir / "notes.json"
            notes_p.write_text(
                json.dumps(
                    {
                        "notes": [
                            {
                                "claim": "Drug Z decreased blood pressure by 8 mmHg (p = 0.003).",
                                "evidence": "Drug Z reduced blood pressure by 8 mmHg (p = .003).",
                                "relation_type": "decreases",
                                "source_document_id": "JATS1",
                                "paragraph_id": "body_r",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            p4 = _run_script("run_checks.py", ["--notes", str(notes_p), "--case", str(in_dir / "case.json"), "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--status", "success"])
            self.assertEqual(p4.returncode, 0, f"{p4.stdout}\n{p4.stderr}")
            res = common.read_json(out_dir / "result.json")
            # Step 1 status="partial" MUST have refreshed to "success" under --merge-existing!
            self.assertEqual(res["status"], "success")
            self.assertEqual(len(res["assertions"]), 1)
            # Empty conflicts: [] MUST NOT fail contract_coverage or downgrade case_status!
            self.assertTrue(res["output_contract_passthrough"]["all_keys_populated"], res["output_contract_passthrough"])
            self.assertEqual(res["run_status"]["case_status"], "complete")
            self.assertTrue(res["verification"]["overall_pass"])
            # Method anchor MUST pick body_m, NOT abstract abs_m!
            anchors = [a["paragraph_id"] for a in res["nanopubs"][0]["provenance_detail"]["method_anchors"]]
            self.assertIn("body_m", anchors)
            self.assertNotIn("abs_m", anchors)
            # Check report has ZERO broken '- **[boundary]** —' lines
            rep_md = (out_dir / "nanopub_report.md").read_text(encoding="utf-8")
            self.assertNotIn("**[boundary]** —", rep_md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
