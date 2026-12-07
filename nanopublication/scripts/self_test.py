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


if __name__ == "__main__":
    unittest.main(verbosity=2)
