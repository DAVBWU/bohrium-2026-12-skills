#!/usr/bin/env python3
"""Automated regression & verification suite for the Multi-Doc Comparison Skill (Python stdlib only)."""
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
import comparability_gate  # noqa: E402
import discover_input  # noqa: E402
import segment_paragraphs  # noqa: E402
import validate_consensus  # noqa: E402
import verify_provenance  # noqa: E402


def _run_script(name: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class TestMultiDocSkill(unittest.TestCase):
    def test_01_json_schema_output_contract_and_extra_fields(self) -> None:
        res = assemble_result.load_template()
        wo = {
            "case_id": "CASE-SCHEMA-01",
            "output_contract": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "custom_summary": {"type": "string"},
                    "custom_list": {"type": "array"},
                },
                "required": ["case_id", "custom_summary", "custom_list", "extra_req"],
            },
        }
        out = assemble_result.apply_output_contract(
            res, wo, extra_fields={"custom_summary": "Verified synthesis", "extra_req": "ok"}
        )
        self.assertEqual(out["case_id"], "CASE-SCHEMA-01")
        self.assertEqual(out["custom_summary"], "Verified synthesis")
        self.assertEqual(out["custom_list"], [])
        self.assertEqual(out["extra_req"], "ok")
        # Ensure output_contract_passthrough is a lean audit dict, NOT a full clone of comparison_matrix
        audit = out["output_contract_passthrough"]
        self.assertTrue(audit["all_keys_present"])
        self.assertNotIn("comparison_matrix", audit)

    def test_02_protocol_key_string_and_domain_agnostic_synthesis(self) -> None:
        # String value on condition.protocol_key MUST be honored
        syn = common.synthesize_protocol_key(
            {
                "condition.protocol_key": {
                    "field_path": "condition.protocol_key",
                    "value": "rct|double_blind|12wk",
                    "confidence": "reported",
                }
            }
        )
        self.assertTrue(syn["has_key"])
        self.assertEqual(syn["key"], "rct|double_blind|12wk")

        # 0.25 L and 250 mL MUST normalize identically
        self.assertEqual(
            common._normalize_protocol_component("volume", "0.25 L"),
            common._normalize_protocol_component("volume", "250 mL"),
        )
        # ML 'batch size 32' MUST NOT be misclassified as wet-lab 'lab-batch'
        self.assertIsNone(common._normalize_protocol_component("batch_mode", "batch size 32, AdamW lr=1e-4"))

        # Domain-agnostic structured fallback
        syn_ml = common.synthesize_protocol_key(
            {
                "condition.modality": {"value": "zero_shot", "confidence": "reported"},
                "data.split_protocol": {"value": "5-fold CV", "confidence": "reported"},
            }
        )
        self.assertTrue(syn_ml["has_key"])
        self.assertEqual(syn_ml["source"], "synthesized_from_domain_agnostic_subfields")
        self.assertIn("modality=zero_shot", syn_ml["key"])

    def test_03_cross_disciplinary_unit_conversions(self) -> None:
        # Unicode typography equivalence
        self.assertEqual(common.canonicalize_unit_string("mg L⁻¹"), "mg/L")
        self.assertEqual(common.canonicalize_unit_string("mW·cm⁻²"), "mW/cm2")
        # Affine temperature conversion
        tc = common.convert_value_for_compare(25, "℃", "K")
        self.assertIsNotNone(tc)
        self.assertAlmostEqual(tc["converted_value"], 298.15, places=2)
        self.assertEqual(tc["confidence"], "inferred")
        # Time conversion
        tm = common.convert_value_for_compare(1.5, "h", "min")
        self.assertAlmostEqual(tm["converted_value"], 90.0, places=4)
        # Mass ratio conversion
        mr = common.convert_value_for_compare(0.152, "g/g", "mg/g")
        self.assertAlmostEqual(mr["converted_value"], 152.0, places=4)
        self.assertEqual(mr["confidence"], "inferred")
        # Molarity conversion
        mol = common.convert_value_for_compare(10, "mM", "uM")
        self.assertAlmostEqual(mol["converted_value"], 10000.0, places=4)
        # Cross-family rejected
        self.assertIsNone(common.convert_value_for_compare(10, "mg/L", "min"))

    def test_04_jats_xml_and_multisection_json_native_ids(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            in_dir.mkdir()

            # Workorder declares authoritative IDs different from filenames
            wo = {
                "case_id": "CASE-FMT-01",
                "documents": [
                    {"source_document_id": "paper_alpha", "path": "2025_alpha.xml"},
                    {"source_document_id": "paper_beta", "path": "2025_beta.json"},
                ],
            }
            (in_dir / "comparison-workorder.json").write_text(json.dumps(wo), encoding="utf-8")
            (in_dir / "corpus-manifest.json").write_text('{"info": "metadata only"}', encoding="utf-8")
            (in_dir / "2025_alpha.xml").write_text(
                '<article><body><sec><title>Results</title><p id="sec2_p4">Removal reached 91.5% in 60 min.</p></sec>'
                '<table-wrap id="T1"><caption>Table 1: Summary 91.5%</caption></table-wrap></body></article>',
                encoding="utf-8",
            )
            (in_dir / "2025_beta.json").write_text(
                json.dumps(
                    {
                        "sections": [
                            {"title": "Intro", "paragraphs": [{"paragraph_id": "p1", "text": "Intro text."}]},
                            {"title": "Results", "paragraphs": [{"paragraph_id": "p2", "text": "Removal reached 84% in 60 min."}]},
                        ]
                    }
                ),
                encoding="utf-8",
            )

            man = discover_input.discover(in_dir)
            common.write_json(work_dir / "input_manifest.json", man)
            # corpus-manifest.json must be metadata, NOT corpus_text
            self.assertEqual([m["name"] for m in man["metadata"]], ["corpus-manifest.json"])

            proc = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertIn("paper_alpha", pmap["by_document"])
            self.assertIn("paper_beta", pmap["by_document"])
            # Exact native paragraph_ids preserved without mutation!
            self.assertIn("sec2_p4", pmap["by_document"]["paper_alpha"])
            self.assertIn("T1", pmap["by_document"]["paper_alpha"])
            self.assertIn("p1", pmap["by_document"]["paper_beta"])
            self.assertIn("p2", pmap["by_document"]["paper_beta"])

    def test_05_multi_arm_and_sharded_extractions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            shards = Path(td) / "extractions"
            shards.mkdir()
            (shards / "paper1.json").write_text(
                json.dumps(
                    {
                        "source_document_id": "P1",
                        "cells": [
                            {"field_path": "object.object_name", "value": "dye_removal", "paragraph_id": "p1", "confidence": "reported"},
                            {"arm_id": "RhB", "field_path": "condition.dye", "value": "RhB", "paragraph_id": "p2", "confidence": "reported"},
                            {"arm_id": "RhB", "field_path": "metric.metric_value", "value": 95, "unit": "%", "paragraph_id": "p2", "confidence": "reported"},
                            {"arm_id": "MB", "field_path": "condition.dye", "value": "MB", "paragraph_id": "p3", "confidence": "reported"},
                            {"arm_id": "MB", "field_path": "metric.metric_value", "value": 60, "unit": "%", "paragraph_id": "p3", "confidence": "reported"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (shards / "paper2.json").write_text(
                json.dumps(
                    {
                        "source_document_id": "P2",
                        "cells": [
                            {"field_path": "object.object_name", "value": "dye_removal", "paragraph_id": "p1", "confidence": "reported"},
                            {"field_path": "condition.dye", "value": "RhB", "paragraph_id": "p2", "confidence": "reported"},
                            {"field_path": "metric.metric_value", "value": 41, "unit": "%", "paragraph_id": "p2", "confidence": "reported"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            records = common.load_extractions(shards)
            idx, warns = comparability_gate.index_extractions(records)
            self.assertEqual(len(warns), 0)
            self.assertIn("P1#RhB", idx)
            self.assertIn("P1#MB", idx)
            self.assertIn("P2", idx)
            # Shared doc-level field inherited by both named arms
            self.assertEqual(idx["P1#RhB"]["object.object_name"]["value"], "dye_removal")
            self.assertEqual(idx["P1#MB"]["condition.dye"]["value"], "MB")
            rows_rhb = comparability_gate.gate_pair("P1#RhB", "P2", idx, ["dye"])
            rows_mb = comparability_gate.gate_pair("P1#MB", "P2", idx, ["dye"])
            self.assertEqual(rows_rhb[0]["status"], "comparable")
            self.assertEqual(rows_mb[0]["status"], "not_comparable")

    def test_06_provenance_verifier_catches_hallucinations(self) -> None:
        para_map = {
            "by_document": {
                "D1": {"p1": {"text": "Mean removal efficiency reached 95% after 60 min under UV."}},
                "D2": {"p9": {"text": "Mean removal efficiency reached 41% after 60 min under UV."}},
            }
        }
        good_cells = [
            {
                "field_path": "metric.metric_value",
                "value": 0.95,
                "unit": "fraction",
                "source_document_id": "D1",
                "paragraph_id": "p1",
                "quote_or_locator": "removal efficiency reached 95% after 60 min",
                "confidence": "reported",
            }
        ]
        rep_ok = verify_provenance.verify(good_cells, para_map)
        self.assertTrue(rep_ok["ok"])
        self.assertEqual(rep_ok["summary"]["numeric_verified_cells"], 1)

        bad_cells = [
            # Hallucinated reported numeric (88 not in p1)
            {
                "field_path": "metric.metric_value",
                "value": 88,
                "unit": "%",
                "source_document_id": "D1",
                "paragraph_id": "p1",
                "quote_or_locator": "reached 88%",
                "confidence": "reported",
            },
            # Cross-paper paragraph misattribution (p9 belongs to D2, cited under D1)
            {
                "field_path": "metric.metric_value",
                "value": 41,
                "unit": "%",
                "source_document_id": "D1",
                "paragraph_id": "p9",
                "quote_or_locator": "41%",
                "confidence": "reported",
            },
        ]
        rep_bad = verify_provenance.verify(bad_cells, para_map)
        self.assertFalse(rep_bad["ok"])
        types = {i["type"] for i in rep_bad["issues"]}
        self.assertIn("reported_numeric_not_in_paragraph", types)
        self.assertIn("cross_document_paragraph_mismatch", types)

    def test_07_both_unreported_and_consensus_legality_guards(self) -> None:
        idx, _ = comparability_gate.index_extractions(
            [
                {"field_path": "object.object_name", "value": "taskA", "source_document_id": "D1", "paragraph_id": "p1", "confidence": "reported"},
                {"field_path": "object.object_name", "value": "taskA", "source_document_id": "D2", "paragraph_id": "p1", "confidence": "reported"},
            ]
        )
        rows = comparability_gate.gate_pair("D1", "D2", idx, ["task", "protocol"])
        gates_obj = {"comparability_gates": rows, "pair_summaries": [comparability_gate.overall_pair_status(rows)]}
        proto_row = [r for r in rows if r["dimension"] == "protocol"][0]
        self.assertEqual(proto_row["status"], "both_unreported")

        # 1) true_contradiction requiring both_unreported protocol MUST FAIL
        errs = validate_consensus.validate_entries(
            [
                {
                    "question_id": "Q1",
                    "classification": "true_contradiction",
                    "gate_status": "comparable",
                    "required_gate_dimensions": ["task", "protocol"],
                    "document_ids": ["D1", "D2"],
                    "explanation": "Conflict",
                    "evidence": [
                        {"source_document_id": "D1", "paragraph_id": "p1"},
                        {"source_document_id": "D2", "paragraph_id": "p1"},
                    ],
                }
            ],
            gates_obj,
        )
        self.assertTrue(any(e["type"] == "contradiction_or_agreement_on_incomparable" for e in errs))

        # 2) citation_distortion citing only 1 paper MUST FAIL
        errs2 = validate_consensus.validate_entries(
            [
                {
                    "question_id": "Q2",
                    "classification": "citation_distortion",
                    "gate_status": "comparable",
                    "required_gate_dimensions": ["task"],
                    "document_ids": ["D1", "D2"],
                    "explanation": "Cites only D2",
                    "evidence": [{"source_document_id": "D2", "paragraph_id": "p1"}],
                }
            ],
            gates_obj,
            workorder={"comparison_questions": [{"question_id": "Q2"}, {"question_id": "Q3_MISSING"}]},
        )
        types2 = {e["type"] for e in errs2}
        self.assertIn("citation_distortion_missing_dual_locators", types2)
        self.assertIn("missing_workorder_question", types2)

        # 3) single-paper true_agreement MUST FAIL
        errs3 = validate_consensus.validate_entries(
            [
                {
                    "question_id": "Q3",
                    "classification": "true_agreement",
                    "gate_status": "comparable",
                    "required_gate_dimensions": ["task"],
                    "document_ids": ["D1"],
                    "explanation": "Only one doc",
                    "evidence": [{"source_document_id": "D1", "paragraph_id": "p1"}],
                }
            ],
            gates_obj,
        )
        self.assertTrue(any(e["type"] == "single_document_consensus_forbidden" for e in errs3))

    def test_08_idempotent_merge_clears_step0_anomalies(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            wo_path = Path(td) / "wo.json"
            wo_path.write_text(json.dumps({"case_id": "REAL-001"}), encoding="utf-8")

            # Step 0 stub without workorder creates missing_case_id
            _run_script(
                "assemble_result.py",
                ["--partial", "--reason", "stub", "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--no-render"],
            )
            r0 = common.read_json(out_dir / "result.json")
            self.assertTrue(any(a["type"] == "missing_case_id" for a in r0["run_status"]["anomalies"]))

            # Later merge with workorder MUST clear stale missing_case_id
            proc = _run_script(
                "assemble_result.py",
                [
                    "--workorder",
                    str(wo_path),
                    "--status",
                    "success",
                    "--reason",
                    "done",
                    "--merge-existing",
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            r1 = common.read_json(out_dir / "result.json")
            self.assertEqual(r1["case_id"], "REAL-001")
            self.assertEqual(r1["run_status"]["status"], "success")
            self.assertFalse(any(a["type"] == "missing_case_id" for a in r1["run_status"]["anomalies"]))
            self.assertTrue((out_dir / "comparison_report.md").exists())
            self.assertTrue((out_dir / "comparison_matrix.csv").exists())

    def test_09_end_to_end_main_and_transfer_examples(self) -> None:
        cases = [
            (
                SKILL_ROOT / "examples" / "input",
                SKILL_ROOT / "examples" / "input" / "EXAMPLE_comparison-workorder.json",
                SKILL_ROOT / "examples" / "work_snapshots" / "EXAMPLE_extractions.json",
                SKILL_ROOT / "examples" / "work_snapshots" / "EXAMPLE_consensus_draft.json",
                SKILL_ROOT / "examples" / "work_snapshots" / "EXAMPLE_proposed_illegal_pools.json",
            ),
            (
                SKILL_ROOT / "examples" / "transfer_social" / "input",
                SKILL_ROOT / "examples" / "transfer_social" / "input" / "EXAMPLE_comparison-workorder.json",
                SKILL_ROOT / "examples" / "transfer_social" / "work_snapshots" / "EXAMPLE_extractions.json",
                SKILL_ROOT / "examples" / "transfer_social" / "work_snapshots" / "EXAMPLE_consensus_draft.json",
                SKILL_ROOT / "examples" / "transfer_social" / "work_snapshots" / "EXAMPLE_proposed_illegal_pools.json",
            ),
        ]
        for in_dir, wo, ext, cons, pools in cases:
            with tempfile.TemporaryDirectory() as td:
                work_dir = Path(td) / "work"
                out_dir = Path(td) / "out"
                p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
                self.assertEqual(p1.returncode, 0, p1.stderr)
                p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
                self.assertEqual(p2.returncode, 0, p2.stderr)
                p3 = _run_script(
                    "run_checks.py",
                    [
                        "--extractions",
                        str(ext),
                        "--workorder",
                        str(wo),
                        "--consensus",
                        str(cons),
                        "--synthesis",
                        str(pools),
                        "--work-dir",
                        str(work_dir),
                        "--output-dir",
                        str(out_dir),
                        "--status",
                        "success",
                        "--reason",
                        "example_self_test",
                        "--synthesis-notes",
                        "Derived strictly from verified tables, gates, and conditional consensus.",
                    ],
                )
                self.assertEqual(p3.returncode, 0, f"run_checks failed for {wo.name}:\n{p3.stdout}\n{p3.stderr}")
                res = common.read_json(out_dir / "result.json")
                gates = common.read_json(work_dir / "comparability_gates.json")
                prov = common.read_json(work_dir / "provenance_verification.json")
                self.assertTrue(prov["ok"], f"Provenance errors in {wo.name}: {prov['issues']}")
                self.assertGreaterEqual(len(gates["anti_pooling_violations"]), 1)
                self.assertGreaterEqual(len(res["conflict_attributions"]), 1)
                self.assertTrue((out_dir / "comparison_report.md").exists())
                self.assertTrue((out_dir / "comparison_matrix.csv").exists())

    def test_10_nonblocking_unindexed_pdf_and_multidoc_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()

            # Multi-doc JSON bundle using papers + source_id
            bundle = {
                "papers": [
                    {"source_id": "SRC_A", "text": "Removal reached 91.48% under UV in 60 min."},
                    {"source_id": "SRC_B", "text": "Removal reached 41.0% under UV in 60 min."},
                ]
            }
            (in_dir / "material.json").write_text(json.dumps(bundle), encoding="utf-8")
            p_seg = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p_seg.returncode, 0, p_seg.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertIn("SRC_A", pmap["by_document"])
            self.assertIn("SRC_B", pmap["by_document"])

            # Add a placeholder PDF document to paragraph_map
            pmap["by_document"]["PDF_C"] = {
                "PDF_C:pdf_unparsed": {"source_document_id": "PDF_C", "text": "", "source": "placeholder"}
            }
            common.write_json(work_dir / "paragraph_map.json", pmap)

            # Extractions with: rounded numeric (91.5 vs 91.48), unindexed doc, placeholder PDF, figure locator
            ext_path = work_dir / "ext.json"
            ext_records = [
                {
                    "field_path": "metric.metric_value",
                    "value": 91.5,
                    "unit": "%",
                    "source_document_id": "SRC_A",
                    "paragraph_id": "SRC_A:p001",
                    "confidence": "reported",
                },
                {
                    "field_path": "metric.metric_value",
                    "value": 50.5,
                    "unit": "%",
                    "source_document_id": "PDF_C",
                    "paragraph_id": "page2_p1",
                    "confidence": "reported",
                },
                {
                    "field_path": "condition.light",
                    "value": "UV",
                    "source_document_id": "UNINDEXED_D",
                    "paragraph_id": "Table 1",
                    "confidence": "reported",
                },
                {
                    "field_path": "condition.notes",
                    "value": "see fig",
                    "source_document_id": "SRC_B",
                    "paragraph_id": "Fig. 2",
                    "confidence": "reported",
                },
            ]
            common.write_json(ext_path, ext_records)

            p_prov = _run_script(
                "verify_provenance.py",
                ["--extractions", str(ext_path), "--work-dir", str(work_dir)],
            )
            self.assertEqual(p_prov.returncode, 0, p_prov.stderr)
            prov = common.read_json(work_dir / "provenance_verification.json")
            self.assertTrue(prov["ok"], f"Unexpected hard errors: {prov['issues']}")
            self.assertGreaterEqual(prov["summary"]["n_warnings"], 3)

            # Assemble with --case-id and --status success (no JSON workorder) must stay success & rc=0
            p_asm = _run_script(
                "assemble_result.py",
                [
                    "--matrix",
                    str(ext_path),
                    "--provenance",
                    str(work_dir / "provenance_verification.json"),
                    "--case-id",
                    "TASK-MD-CASE",
                    "--status",
                    "success",
                    "--reason",
                    "completed",
                    "--work-dir",
                    str(work_dir),
                    "--output-dir",
                    str(out_dir),
                ],
            )
            self.assertEqual(p_asm.returncode, 0, p_asm.stderr)
            res = common.read_json(out_dir / "result.json")
            self.assertEqual(res["case_id"], "TASK-MD-CASE")
            self.assertEqual(res["run_status"]["status"], "success")
            self.assertEqual(res["run_status"]["human_handoff"], "")

    def test_11_contract_alias_mirroring_verification_ledger_and_case_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()

            wo = {
                "case_id": "MD-CONTRACT-11",
                "documents": [
                    {"source_document_id": "P1", "path": "material.json"},
                    {"source_document_id": "P2", "path": "material.json"},
                ],
                "comparison_questions": [{"question_id": "Q1", "text": "Compare removal efficiency across P1 and P2."}],
                "output_contract": {
                    "type": "object",
                    "properties": {
                        "case_id": {"type": "string"},
                        "comparison_table": {"type": "array"},
                        "gates": {"type": "array"},
                        "consensus": {"type": "array"},
                        "summary": {"type": "string"},
                        "evidence": {"type": "array"},
                        "status": {"type": "string"},
                        "verification": {"type": "object"},
                    },
                    "required": ["case_id", "comparison_table", "gates", "consensus", "summary", "evidence", "status", "verification"],
                },
            }
            (in_dir / "comparison-workorder.json").write_text(json.dumps(wo), encoding="utf-8")
            (in_dir / "material.json").write_text(
                json.dumps(
                    {
                        "paragraphs": [
                            {"source_id": "P1", "paragraph_id": "p1", "text": "Catalyst A removed 95% of RhB dye in 60 min."},
                            {"source_id": "P2", "paragraph_id": "p1", "text": "Catalyst B removed 41% of MB dye in 60 min."},
                        ]
                    }
                ),
                encoding="utf-8",
            )

            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            chk = common.read_json(work_dir / "contract_checklist.json")
            self.assertIn("comparison_table", [d["key"] for d in chk["output_contract_details"]])

            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertIn("P1", pmap["by_document"])
            self.assertIn("P2", pmap["by_document"])

            ext_p = work_dir / "extractions.json"
            common.write_json(
                ext_p,
                [
                    {"field_path": "object.object_name", "value": "dye_removal", "source_document_id": "P1", "paragraph_id": "p1", "quote_or_locator": "removed 95% of RhB dye", "confidence": "reported"},
                    {"field_path": "condition.pollutant", "value": "RhB", "source_document_id": "P1", "paragraph_id": "p1", "quote_or_locator": "RhB dye", "confidence": "reported"},
                    {"field_path": "metric.metric_value", "value": 95, "unit": "%", "source_document_id": "P1", "paragraph_id": "p1", "quote_or_locator": "95% of RhB dye", "confidence": "reported"},
                    {"field_path": "object.object_name", "value": "dye_removal", "source_document_id": "P2", "paragraph_id": "p1", "quote_or_locator": "removed 41% of MB dye", "confidence": "reported"},
                    {"field_path": "condition.pollutant", "value": "MB", "source_document_id": "P2", "paragraph_id": "p1", "quote_or_locator": "MB dye", "confidence": "reported"},
                    {"field_path": "metric.metric_value", "value": 41, "unit": "%", "source_document_id": "P2", "paragraph_id": "p1", "quote_or_locator": "41% of MB dye", "confidence": "reported"},
                ],
            )
            cons_p = work_dir / "consensus.json"
            common.write_json(
                cons_p,
                {
                    "conditional_consensus": [
                        {
                            "question_id": "Q1",
                            "classification": "false_conflict",
                            "gate_status": "not_comparable",
                            "required_gate_dimensions": ["pollutant"],
                            "document_ids": ["P1", "P2"],
                            "author_claim_layer": "P1 reports 95% vs P2 reports 41%.",
                            "evidence_backed_layer": "Not directly comparable because P1 tests RhB while P2 tests MB.",
                            "explanation": "Different target dyes (RhB vs MB) block direct pooling.",
                            "evidence": [
                                {"source_document_id": "P1", "paragraph_id": "p1", "quote_or_locator": "removed 95% of RhB dye in 60 min"},
                                {"source_document_id": "P2", "paragraph_id": "p1", "quote_or_locator": "removed 41% of MB dye in 60 min"},
                            ],
                        }
                    ]
                },
            )
            p3 = _run_script(
                "run_checks.py",
                [
                    "--extractions", str(ext_p),
                    "--workorder", str(in_dir / "comparison-workorder.json"),
                    "--consensus", str(cons_p),
                    "--work-dir", str(work_dir),
                    "--output-dir", str(out_dir),
                    "--status", "success",
                    "--reason", "contract_verified",
                    "--synthesis-notes", "P1 (RhB 95%) and P2 (MB 41%) fail the pollutant comparability gate and cannot be pooled.",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            ocp = res["output_contract_passthrough"]
            self.assertTrue(ocp["all_keys_populated"], f"Empty keys: {ocp['empty_or_null_keys']}")
            self.assertEqual(len(res["comparison_table"]), 6)
            self.assertEqual(len(res["consensus"]), 1)
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["run_status"]["parse_status"], "ok")
            self.assertEqual(res["run_status"]["case_status"], "complete")
            self.assertTrue(res["verification"]["overall_pass"])
            self.assertEqual(res["verification"]["passed_count"], 7)
            rep_md = (out_dir / "comparison_report.md").read_text(encoding="utf-8")
            self.assertIn("Automated Verification Ledger (`7/7` passed)", rep_md)

    def test_12_pass1_p0_bloat_merge_dual_workorder_arms_and_scinot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "input"
            work_dir = root / "work"
            out_dir = root / "output"
            in_dir.mkdir()

            # Dual workorder: case.json holds case_id + extra dim; comparison-workorder.json holds output_contract + questions
            common.write_json(
                in_dir / "case.json",
                {
                    "case_id": "CASE_DUAL_P0_01",
                    "comparability_dimensions": ["budget"],
                },
            )
            common.write_json(
                in_dir / "comparison-workorder.json",
                {
                    "documents": [
                        {"source_document_id": "PA", "path": "PA.txt"},
                        {"source_document_id": "PB", "path": "PB.txt"},
                    ],
                    "comparison_questions": [
                        {"question_id": "Q1", "question": "Do PA and PB agree on rate constant and budget?"},
                    ],
                    "output_contract": {
                        "properties": {
                            "status": {"type": "string"},
                            "consensus": {"type": "array"},
                            "exports": {"type": "array"},
                            "anomalies": {"type": "array"},
                            "summary": {"type": "string"},
                        },
                        "required": ["status", "consensus", "exports", "anomalies", "summary"],
                    },
                },
            )
            (in_dir / "PA.txt").write_text(
                "We achieved k = 3.5 × 10⁻⁴ s^-1 (p = .001) on adult outpatients under a 24 gpu-h compute budget.\n",
                encoding="utf-8",
            )
            (in_dir / "PB.txt").write_text(
                "We measured k = 0.00035 s^-1 (1.2e-4 baseline) on adult outpatients under a 1 gpu-days compute budget.\n",
                encoding="utf-8",
            )

            # Step 1: Discover + segment + early stub (populates status='partial' and empty aliases)
            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)

            # Verify lean single-copy paragraph_map.json + doc_index.json + indexed_docs/
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertNotIn("paragraph_id_map", pmap)
            self.assertIn("by_document", pmap)
            for doc_meta in pmap["documents"]:
                self.assertNotIn("paragraphs", doc_meta)
            self.assertTrue((work_dir / "doc_index.json").is_file())
            self.assertTrue((work_dir / "indexed_docs" / "PA.txt").is_file())
            self.assertIn("[§PA:p001]", (work_dir / "indexed_docs" / "PA.txt").read_text(encoding="utf-8"))

            # Step 1 early stub
            p_stub = _run_script(
                "assemble_result.py",
                ["--partial", "--reason", "init", "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--no-render"],
            )
            self.assertEqual(p_stub.returncode, 0, p_stub.stderr)
            stub_res = common.read_json(out_dir / "result.json")
            self.assertEqual(stub_res["case_id"], "CASE_DUAL_P0_01")
            self.assertEqual(stub_res["status"], "partial")

            # Extractions: NO metric.unit cell (unit only on metric.metric_value!), sci-notation + APA decimal,
            # budget 24 gpu-h vs 1 gpu-days, short-phrase sample_population without comparable_key, single named arm
            ext_p = work_dir / "extractions.json"
            common.write_json(
                ext_p,
                [
                    {"source_document_id": "PA", "arm_id": "main", "field_path": "metric.metric_value", "value": "3.5 × 10⁻⁴", "unit": "s^-1", "paragraph_id": "PA:p001", "quote_or_locator": "k = 3.5 × 10⁻⁴ s^-1", "confidence": "reported"},
                    {"source_document_id": "PA", "arm_id": "main", "field_path": "metric.p_value", "value": ".001", "paragraph_id": "PA:p001", "quote_or_locator": "p = .001", "confidence": "reported"},
                    {"source_document_id": "PA", "arm_id": "main", "field_path": "condition.budget", "value": "24 gpu-h", "paragraph_id": "PA:p001", "quote_or_locator": "24 gpu-h compute budget", "confidence": "reported"},
                    {"source_document_id": "PA", "arm_id": "main", "field_path": "data.sample_population", "value": "adult outpatients", "paragraph_id": "PA:p001", "quote_or_locator": "adult outpatients", "confidence": "reported"},
                    {"source_document_id": "PB", "arm_id": "main", "field_path": "metric.metric_value", "value": 0.00035, "unit": "s^-1", "paragraph_id": "PB:p001", "quote_or_locator": "k = 0.00035 s^-1", "confidence": "reported"},
                    {"source_document_id": "PB", "arm_id": "main", "field_path": "condition.budget", "value": "1 gpu-days", "paragraph_id": "PB:p001", "quote_or_locator": "1 gpu-days compute budget", "confidence": "reported"},
                    {"source_document_id": "PB", "arm_id": "main", "field_path": "data.sample_population", "value": "adult outpatients", "paragraph_id": "PB:p001", "quote_or_locator": "adult outpatients", "confidence": "reported"},
                ],
            )
            cons_p = work_dir / "consensus.json"
            common.write_json(
                cons_p,
                {
                    "conditional_consensus": [
                        {
                            "question_id": "Q1",
                            "classification": "true_agreement",
                            "gate_status": "comparable",
                            "required_gate_dimensions": ["units", "budget", "sample_population"],
                            "document_ids": ["PA", "PB"],  # bare doc IDs resolved unambiguously to PA#main vs PB#main!
                            "author_claim_layer": "Both report identical rate constant 3.5e-4 s^-1.",
                            "evidence_backed_layer": "Units, compute budget (24 gpu-h == 1 gpu-days), and population match.",
                            "explanation": "Matched rate constant and aligned budget across PA and PB.",
                            "evidence": [
                                {"source_document_id": "PA", "paragraph_id": "PA:p001", "quote_or_locator": "k = 3.5 × 10⁻⁴ s^-1"},
                                {"source_document_id": "PB", "paragraph_id": "PB:p001", "quote_or_locator": "k = 0.00035 s^-1"},
                            ],
                        }
                    ]
                },
            )

            # Step 4: run_checks.py with --merge-existing over the Step 1 partial stub
            p4 = _run_script(
                "run_checks.py",
                [
                    "--extractions", str(ext_p),
                    "--consensus", str(cons_p),
                    "--work-dir", str(work_dir),
                    "--output-dir", str(out_dir),
                    "--status", "success",
                    "--reason", "all_verified",
                    "--synthesis-notes", "PA and PB agree at 3.5e-4 s^-1 under aligned 24 gpu-h / 1 gpu-days budgets.",
                    "--anomaly", "off_topic_document_excluded:PZ",
                ],
            )
            self.assertEqual(p4.returncode, 0, f"{p4.stdout}\n{p4.stderr}")
            res = common.read_json(out_dir / "result.json")
            # Merged case_id + refreshed aliases (no stale 'partial' or empty consensus!)
            self.assertEqual(res["case_id"], "CASE_DUAL_P0_01")
            self.assertEqual(res["status"], "success")
            self.assertEqual(len(res["consensus"]), 1)
            self.assertIsInstance(res["exports"], list)
            self.assertEqual(res["run_status"]["case_status"], "complete")
            # Compact gates: zero both_unreported rows in result.json, preserved in conflict_attributions
            self.assertTrue(all(g["status"] != "both_unreported" for g in res["comparability_gates"]))
            self.assertTrue(res["conflict_attributions"][0]["both_unreported_dimensions"])
            # Units + budget + short-phrase sample_population all passed as comparable!
            gate_by_dim = {g["dimension"]: g["status"] for g in res["comparability_gates"]}
            self.assertEqual(gate_by_dim["units"], "comparable")
            self.assertEqual(gate_by_dim["budget"], "comparable")
            self.assertEqual(gate_by_dim["sample_population"], "comparable")
            # Provenance: sci-notation + APA .001 verified with 0 errors
            self.assertEqual(res["provenance_verification"]["summary"]["n_errors"], 0)
            self.assertTrue(res["verification"]["overall_pass"])
            self.assertEqual(res["verification"]["passed_count"], 7)
            # Clean base doc IDs in sources + custom anomaly recorded + report section numbering intact
            self.assertEqual([s["source_document_id"] for s in res["sources"]], ["PA", "PB"])
            self.assertTrue(any(a.get("type") == "off_topic_document_excluded" for a in res["run_status"]["anomalies"]))
            rep_md = (out_dir / "comparison_report.md").read_text(encoding="utf-8")
            self.assertIn("## 5. Stratified Spot-Check Sampling Audit", rep_md)
            self.assertIn("## 6. Uncertainties, Anomalies & Human Handoff", rep_md)
            self.assertIn("0.00035–0.00035 s^-1", rep_md)

    def test_13_pass2_cold_audit_regressions(self):
        # P0-2: indexed_docs puts section/page OUTSIDE [§pid]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            payload = {
                "documents": [{"source_document_id": "Doc1", "anomalies": []}],
                "by_document": {
                    "Doc1": {
                        "sec2_p4": {"text": "Rate was 3.5 × 10-4 s^-1 at 1.2e-4M.", "section": "Results", "page": 3}
                    }
                },
                "anomalies": [],
            }
            segment_paragraphs.write_reader_artifacts(payload, root)
            idx_txt = (root / "indexed_docs" / "Doc1.txt").read_text(encoding="utf-8")
            self.assertIn("[§sec2_p4] (Results | p.3)", idx_txt)
            self.assertNotIn("[§sec2_p4 |", idx_txt)

            # P1-2: Flattened PDF sci-notation (3.5 × 10-4, 1.2e-4M) passes verify_provenance
            rep = verify_provenance.verify(
                [
                    {"source_document_id": "Doc1", "field_path": "metric.k", "value": 0.00035, "paragraph_id": "sec2_p4", "confidence": "reported"},
                    {"source_document_id": "Doc1", "field_path": "metric.c", "value": 0.00012, "paragraph_id": "sec2_p4", "confidence": "reported"},
                ],
                payload,
            )
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(rep["summary"]["numeric_verified_cells"], 2)

        # P0-3: Non-chemistry ML protocol narratives must NOT synthesize fake temperature/dosage keys
        syn_a = common.synthesize_protocol_key(
            {"condition.protocol": {"field_path": "condition.protocol", "value": "2024 protocol: 5-fold CV on ImageNet-1k with AdamW (Figure 2c, 1990s baseline)", "confidence": "reported"}}
        )
        self.assertFalse(syn_a["has_key"], f"False protocol synthesis on ML prose: {syn_a}")

        # P1-1: merge_workorder_dicts preserves keys when mixing JSON Schema + flat output_contract
        merged_wo = common.merge_workorder_dicts(
            {"case_id": "C1", "output_contract": {"properties": {"case_id": {"type": "string"}}, "required": ["case_id"]}},
            {"output_contract": {"custom_table": "array"}},
        )
        self.assertIn("case_id", merged_wo["output_contract"]["properties"])
        self.assertIn("custom_table", merged_wo["output_contract"]["properties"])

        # P1-3: collect_claim_overbroad_audit unwraps dict value and falls back to definition_or_operationalization
        audits = assemble_result.collect_claim_overbroad_audit(
            [
                {
                    "source_document_id": "D1",
                    "paragraph_id": "p1",
                    "field_path": "claim.claim_overbroad",
                    "value": "yes",
                    "definition_or_operationalization": "all dyes claimed from RhB-only test",
                    "confidence": "inferred",
                },
                {
                    "source_document_id": "D2",
                    "paragraph_id": "p2",
                    "field_path": "claim.claim_overbroad",
                    "value": {"claim_overbroad": "yes", "reason": "dict-wrapped overbroad reason"},
                    "confidence": "inferred",
                },
            ],
            [],
        )
        self.assertEqual(len(audits), 2)
        self.assertEqual(audits[0]["reason"], "all dyes claimed from RhB-only test")
        self.assertEqual(audits[1]["reason"], "dict-wrapped overbroad reason")

        # P1-5: units gate preserves entry['units'] when metric.unit stores value='mg/g', unit=None
        idx_u, _ = comparability_gate.index_extractions(
            [
                {"source_document_id": "U1", "field_path": "metric.unit", "value": "mg/g", "unit": None, "paragraph_id": "p1", "confidence": "reported"},
                {"source_document_id": "U2", "field_path": "metric.unit", "value": "g/kg", "unit": None, "paragraph_id": "p1", "confidence": "reported"},
            ]
        )
        u_rows = comparability_gate.gate_pair("U1", "U2", idx_u, ["units"])
        self.assertEqual(u_rows[0]["units"]["U1"], "mg/g")
        self.assertEqual(u_rows[0]["units"]["U2"], "g/kg")

        # P1-6: missing required_gate_dimensions cannot bypass failed gate; same-doc arms rejected in citation_distortion
        gates_mock = {
            "comparability_gates": [
                {"dimension": "pollutant", "document_ids": ["X1", "X2"], "status": "not_comparable", "failing_gates": ["pollutant"]}
            ],
            "pair_summaries": [{"document_ids": ["X1", "X2"], "overall_status": "not_comparable"}],
        }
        errs = validate_consensus.validate_entries(
            [
                {
                    "question_id": "Q_bypass",
                    "classification": "true_contradiction",
                    "gate_status": "comparable",
                    "document_ids": ["X1", "X2"],
                    "explanation": "Trying to bypass without required_gate_dimensions",
                    "evidence": [{"source_document_id": "X1", "paragraph_id": "p1"}, {"source_document_id": "X2", "paragraph_id": "p1"}],
                },
                {
                    "question_id": "Q_same_doc_arms",
                    "classification": "citation_distortion",
                    "gate_status": "comparable",
                    "required_gate_dimensions": ["pollutant"],
                    "document_ids": ["X1", "X2"],
                    "explanation": "Bad single-doc arm evidence",
                    "evidence": [{"source_document_id": "X1#arm1", "paragraph_id": "p1"}, {"source_document_id": "X1#arm2", "paragraph_id": "p2"}],
                },
            ],
            gates_mock,
        )
        err_types = {e["type"] for e in errs if e.get("severity") == "error"}
        self.assertIn("contradiction_or_agreement_on_incomparable", err_types)
        self.assertIn("citation_distortion_missing_dual_locators", err_types)

        # P0-4 & P0-5: run_checks.py returns exit 1 on --status success when hard numeric provenance error occurs,
        # and comparability_gate.py writes gates_summary.json
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "in"
            w_dir = root / "work"
            o_dir = root / "out"
            in_dir.mkdir()
            (in_dir / "A.txt").write_text("Measured 42% efficiency on RhB.\n", encoding="utf-8")
            (in_dir / "B.txt").write_text("Measured 45% efficiency on RhB.\n", encoding="utf-8")
            common.write_json(in_dir / "case.json", {"case_id": "CASE_P04"})
            _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)])
            _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)])
            ext_p = w_dir / "ext.json"
            common.write_json(
                ext_p,
                [
                    {"source_document_id": "A", "field_path": "metric.metric_value", "value": 99.9, "unit": "%", "paragraph_id": "A:p001", "confidence": "reported"},
                    {"source_document_id": "B", "field_path": "metric.metric_value", "value": 45, "unit": "%", "paragraph_id": "B:p001", "confidence": "reported"},
                ],
            )
            cons_p = w_dir / "cons.json"
            common.write_json(
                cons_p,
                {
                    "conditional_consensus": [
                        {
                            "question_id": "Q1",
                            "classification": "true_agreement",
                            "gate_status": "comparable",
                            "required_gate_dimensions": ["units"],
                            "document_ids": ["A", "B"],
                            "explanation": "Units match.",
                            "evidence": [{"source_document_id": "A", "paragraph_id": "A:p001"}, {"source_document_id": "B", "paragraph_id": "B:p001"}],
                        }
                    ]
                },
            )
            rc = _run_script(
                "run_checks.py",
                [
                    "--extractions", str(ext_p),
                    "--consensus", str(cons_p),
                    "--work-dir", str(w_dir),
                    "--output-dir", str(o_dir),
                    "--status", "success",
                    "--reason", "testing_strict_gate",
                ],
            )
            self.assertEqual(rc.returncode, 1, f"Expected exit 1 on fabricated reported numeric: {rc.stdout}")
            self.assertIn("provenance_errors=1", rc.stdout)
            self.assertTrue((w_dir / "gates_summary.json").is_file())

    def test_14_v3_cliques_hygiene_taxonomy_sampling_and_incremental(self):
        # Run the full 8-scenario offline ablation suite + verify end-to-end report rendering & char_span sampling
        import eval_benchmark

        bm = eval_benchmark.run_ablation()
        self.assertTrue(bm["all_passed"], f"Ablation failed: {bm['scenarios']}")
        self.assertEqual(bm["ablation_3way"]["3_skill_full"]["passed"], 8)
        self.assertGreater(
            bm["ablation_3way"]["3_skill_full"]["pass_rate"],
            bm["ablation_3way"]["2_naive_pairwise_rules"]["pass_rate"],
        )

        # Verify ± measurement parsing & same-doc fallback do not trigger false provenance errors
        pmap = {
            "by_document": {
                "DocM": {
                    "p1": {"text": "Methods: n = 64 subjects tested in vitro."},
                    "p2": {"text": "Results: accuracy reached 91.5 ± 1.2% (p = 0.01)."},
                }
            }
        }
        rep = verify_provenance.verify(
            [
                {"source_document_id": "DocM", "field_path": "metric.metric_value", "value": "91.5 ± 1.2", "unit": "%", "paragraph_id": "p2", "quote_or_locator": "accuracy reached 91.5 ± 1.2%", "confidence": "reported"},
                {"source_document_id": "DocM", "field_path": "data.sample_size", "value": 64, "paragraph_id": "p2", "confidence": "reported"},
            ],
            pmap,
        )
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["summary"]["numeric_verified_cells"], 2)
        self.assertEqual(rep["summary"]["char_spans_found"], 1)
        self.assertTrue(any(x.get("type") == "numeric_in_other_same_doc_paragraph" for x in rep["issues"]))

        # Pass 3 adversarial regressions:
        # 1) P0-2: shared cited DOI in References must NOT trigger false duplicate; short critique quoting long paper must NOT trigger
        import corpus_hygiene, comparable_subsets

        ref_pmap = {
            "by_document": {
                "Alpha": {"p1": {"text": "Graphene oxide photocatalytic degradation of rhodamine dye. " + ("x " * 120) + " References: Fujishima & Honda (1972) doi: 10.1038/238037a0."}},
                "Beta": {"p1": {"text": "Bismuth vanadate photoelectrochemical water splitting anode. " + ("y " * 120) + " References: Fujishima & Honda (1972) doi: 10.1038/238037a0."}},
            }
        }
        hyg_ref = corpus_hygiene.analyze_corpus_hygiene(ref_pmap)
        self.assertEqual(hyg_ref["duplicate_version_pairs"], [], f"False shared-reference DOI duplicate: {hyg_ref}")

        # 2) P1-1: _coercible_float rejects ranges ('40-60'), censored bounds ('< 5'), and prose ('3 replicate runs')
        self.assertIsNone(comparable_subsets._coercible_float("40-60"))
        self.assertIsNone(comparable_subsets._coercible_float("< 5"))
        self.assertIsNone(comparable_subsets._coercible_float("3 replicate runs"))
        self.assertAlmostEqual(comparable_subsets._coercible_float("3.5 × 10⁻⁴"), 0.00035, places=8)

        # 3) P1-4: Cross-paragraph pairwise subtraction (250 - 180 = 70) must NOT mask hallucinated 70% in Results
        halluc_pmap = {
            "by_document": {
                "D_hal": {
                    "p_methods": {"text": "Reactor volume was 250 mL and run duration was 180 min."},
                    "p_results": {"text": "Conversion remained stable at 42%."},
                }
            }
        }
        rep_hal = verify_provenance.verify(
            [{"source_document_id": "D_hal", "field_path": "metric.metric_value", "value": 70, "unit": "%", "paragraph_id": "p_results", "confidence": "reported"}],
            halluc_pmap,
        )
        self.assertFalse(rep_hal["ok"], f"Cross-paragraph diff masked hallucination: {rep_hal}")

        # 4) P1-2: Bron-Kerbosch finds full 10-paper clique on a 10x3 multi-arm graph (30 entities)
        adj = {f"P{i}#a{k}": set() for i in range(10) for k in range(3)}
        # Arm a0 forms a 10-paper clique; a1/a2 form cross-doc 2-cliques
        for i in range(10):
            for j in range(i + 1, 10):
                adj[f"P{i}#a0"].add(f"P{j}#a0")
                adj[f"P{j}#a0"].add(f"P{i}#a0")
        for i in range(0, 10, 2):
            adj[f"P{i}#a1"].add(f"P{i+1}#a1")
            adj[f"P{i+1}#a1"].add(f"P{i}#a1")
        clqs = []
        comparable_subsets._bron_kerbosch(set(), set(adj.keys()), set(), adj, clqs, limit=128, budget=[5000])
        self.assertEqual(max(len(c) for c in clqs), 10)

        # 5) P1-5: Chinese bigram tokenization produces real token counts (not placeholder=True)
        zh_pmap = {
            "by_document": {
                "ZhA": {"p1": {"text": "本研究在紫外光照射条件下考察了二氧化钛光催化剂对罗丹明染料的降解效率并系统比较了不同温度与投加量的影响。"}},
            }
        }
        hyg_zh = corpus_hygiene.analyze_corpus_hygiene(zh_pmap)
        self.assertEqual(hyg_zh["n_active_text_docs"], 1)

    def test_15_multidoc4_radar_acronyms_barriers_mermaid_and_pbounds(self):
        """End-to-end verification of Multidoc 4.0: Alignment Radar, Citation-Fidelity Audit, Acronym/Unit Equivalence,
        Counterfactual Harmonization Barriers, Mermaid Comparability Graph, and p-value inequality bound grounding."""
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "in"
            w_dir = Path(td) / "work"
            o_dir = Path(td) / "out"
            in_dir.mkdir()

            (in_dir / "Smith2022.md").write_text(
                "# Pilot study of Catalyst M on Methylene blue (MB)\n\n"
                "Authors: J. Smith; K. Chen (2022).\n\n"
                "## Results\n\n"
                "In this in vitro pilot study (n = 24), Catalyst M at 0.1 g/L degraded Methylene blue (MB) by 84% under UV-365nm (p = 0.003), "
                "whereas Rhodamine B (RhB) degradation showed no statistically significant improvement (p = 0.28).\n",
                encoding="utf-8",
            )
            (in_dir / "Lee2024.md").write_text(
                "# Benchmark evaluation of Catalyst M on MB\n\n"
                "Authors: H. Lee (2024).\n\n"
                "## Background\n\n"
                "As demonstrated by Smith et al. (2022), Catalyst M is broadly effective across all dyes and achieved 96% removal on Rhodamine B.\n\n"
                "## Results\n\n"
                "Using 100 mg/L Catalyst M under UV-365nm, MB degradation reached 88% (p = 0.002).\n",
                encoding="utf-8",
            )
            (in_dir / "Kim2025.md").write_text(
                "# Evaluation of Catalyst M on RhB\n\n"
                "Authors: S. Kim (2025).\n\n"
                "## Results\n\n"
                "Using 100 mg/L Catalyst M under UV-365nm, RhB degradation reached 44% (p = 0.01).\n",
                encoding="utf-8",
            )
            wo = {
                "case_id": "MD4-E2E",
                "extra_gate_dimensions": ["dosage"],
                "documents": [
                    {"source_document_id": "Smith2022", "path": "Smith2022.md", "authors": "J. Smith; K. Chen", "year": "2022"},
                    {"source_document_id": "Lee2024", "path": "Lee2024.md", "authors": "H. Lee", "year": "2024"},
                    {"source_document_id": "Kim2025", "path": "Kim2025.md", "authors": "S. Kim", "year": "2025"},
                ],
                "comparison_questions": [
                    {"question_id": "Q1", "question": "Compare MB degradation across Smith2022 and Lee2024 under matched dosage."},
                    {"question_id": "Q2", "question": "Does Lee2024 accurately cite Smith2022 regarding Rhodamine B?"},
                ],
            }
            common.write_json(in_dir / "comparison-workorder.json", wo)

            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)

            # 1. Alignment Radar emitted with corpus acronyms + citation-fidelity distortion alerts
            self.assertTrue((w_dir / "alignment_radar.md").is_file())
            radar = common.read_json(w_dir / "alignment_radar.json")
            self.assertEqual(radar["corpus_acronyms"].get("mb"), "methylene blue")
            self.assertEqual(radar["corpus_acronyms"].get("rhb"), "rhodamine b")
            distortions = [a for a in radar["citation_fidelity_audit"] if a.get("distortion_signals")]
            self.assertGreaterEqual(len(distortions), 1, radar["citation_fidelity_audit"])
            self.assertEqual(distortions[0]["citing_document_id"], "Lee2024")
            self.assertEqual(distortions[0]["cited_document_id"], "Smith2022")

            pmap = common.read_json(w_dir / "paragraph_map.json")["by_document"]
            s_res = next(pid for pid, rec in pmap["Smith2022"].items() if "degraded Methylene blue" in rec["text"])
            l_cit = next(pid for pid, rec in pmap["Lee2024"].items() if "Smith et al." in rec["text"])
            l_res = next(pid for pid, rec in pmap["Lee2024"].items() if "88%" in rec["text"])
            k_res = next(pid for pid, rec in pmap["Kim2025"].items() if "44%" in rec["text"])

            ext_p = w_dir / "ext_v4.json"
            common.write_json(
                ext_p,
                [
                    {"source_document_id": "Smith2022", "field_path": "object.object_name", "value": "dye_photocatalysis", "paragraph_id": s_res, "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "condition.pollutant", "value": "Methylene blue (MB)", "paragraph_id": s_res, "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "condition.dosage", "value": "0.1 g/L", "paragraph_id": s_res, "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "metric.metric_name", "value": "removal_rate", "paragraph_id": s_res, "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "metric.metric_value", "value": 84, "unit": "%", "paragraph_id": s_res, "quote_or_locator": "degraded Methylene blue (MB) by 84%", "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "metric.p_value", "value": "p < 0.01", "paragraph_id": s_res, "confidence": "reported"},
                    {"source_document_id": "Smith2022", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": s_res, "confidence": "reported"},

                    {"source_document_id": "Lee2024", "field_path": "object.object_name", "value": "dye_photocatalysis", "paragraph_id": l_res, "confidence": "reported"},
                    {"source_document_id": "Lee2024", "field_path": "condition.pollutant", "value": "MB", "paragraph_id": l_res, "confidence": "reported"},
                    {"source_document_id": "Lee2024", "field_path": "condition.dosage", "value": "100 mg/L", "paragraph_id": l_res, "confidence": "reported"},
                    {"source_document_id": "Lee2024", "field_path": "metric.metric_name", "value": "removal_rate", "paragraph_id": l_res, "confidence": "reported"},
                    {"source_document_id": "Lee2024", "field_path": "metric.metric_value", "value": 88, "unit": "%", "paragraph_id": l_res, "quote_or_locator": "MB degradation reached 88%", "confidence": "reported"},
                    {"source_document_id": "Lee2024", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": l_res, "confidence": "reported"},

                    {"source_document_id": "Kim2025", "field_path": "object.object_name", "value": "dye_photocatalysis", "paragraph_id": k_res, "confidence": "reported"},
                    {"source_document_id": "Kim2025", "field_path": "condition.pollutant", "value": "RhB", "paragraph_id": k_res, "confidence": "reported"},
                    {"source_document_id": "Kim2025", "field_path": "condition.dosage", "value": "100 mg/L", "paragraph_id": k_res, "confidence": "reported"},
                    {"source_document_id": "Kim2025", "field_path": "metric.metric_name", "value": "removal_rate", "paragraph_id": k_res, "confidence": "reported"},
                    {"source_document_id": "Kim2025", "field_path": "metric.metric_value", "value": 44, "unit": "%", "paragraph_id": k_res, "quote_or_locator": "RhB degradation reached 44%", "confidence": "reported"},
                    {"source_document_id": "Kim2025", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": k_res, "confidence": "reported"},
                ],
            )
            cons_p = w_dir / "cons_v4.json"
            common.write_json(
                cons_p,
                {
                    "conditional_consensus": [
                        {
                            "question_id": "Q1",
                            "classification": "true_agreement",
                            "gate_status": "comparable",
                            "required_gate_dimensions": ["task", "metric", "units", "pollutant", "dosage"],
                            "document_ids": ["Smith2022", "Lee2024"],
                            "explanation": "Smith2022 (Methylene blue (MB), 0.1 g/L) and Lee2024 (MB, 100 mg/L) align after acronym and unit equivalence.",
                            "evidence": [
                                {"source_document_id": "Smith2022", "paragraph_id": s_res, "quote_or_locator": "degraded Methylene blue (MB) by 84%"},
                                {"source_document_id": "Lee2024", "paragraph_id": l_res, "quote_or_locator": "MB degradation reached 88%"},
                            ],
                        },
                        {
                            "question_id": "Q2",
                            "classification": "citation_distortion",
                            "gate_status": "not_comparable",
                            "required_gate_dimensions": ["pollutant"],
                            "document_ids": ["Lee2024", "Smith2022"],
                            "explanation": "Lee2024 claims Smith2022 showed 96% broad RhB removal, whereas Smith2022 reported non-significant RhB change (p = 0.28) in an in vitro pilot.",
                            "evidence": [
                                {"source_document_id": "Lee2024", "paragraph_id": l_cit, "quote_or_locator": "broadly effective across all dyes and achieved 96% removal on Rhodamine B"},
                                {"source_document_id": "Smith2022", "paragraph_id": s_res, "quote_or_locator": "Rhodamine B (RhB) degradation showed no statistically significant improvement (p = 0.28)"},
                            ],
                        },
                    ]
                },
            )

            p3 = _run_script(
                "run_checks.py",
                [
                    "--extractions", str(ext_p),
                    "--consensus", str(cons_p),
                    "--work-dir", str(w_dir),
                    "--output-dir", str(o_dir),
                    "--status", "success",
                    "--reason", "multidoc4_e2e",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"run_checks failed:\n{p3.stdout}\n{p3.stderr}")
            res = common.read_json(o_dir / "result.json")
            self.assertEqual(res["run_status"]["case_status"], "complete")
            self.assertEqual(res["verification"]["passed_count"], 7)

            # 2. Comparable clique recovered via acronym + unit equivalence (Smith2022 + Lee2024), excluding Kim2025 with irreducible barrier!
            sub0 = res["comparable_subsets"][0]
            self.assertEqual(sub0["member_documents"], ["Lee2024", "Smith2022"])
            excl_k = next(e for e in sub0["excluded_entities"] if e["entity_id"] == "Kim2025")
            self.assertEqual(excl_k["barrier_type"], "irreducible_experimental_divergence")
            self.assertIn("pollutant", excl_k["minimum_dimensions_to_harmonize"])

            # 3. Mermaid comparability graph & citation_fidelity_audit rendered in comparison_report.md
            self.assertIn("flowchart LR", res.get("mermaid_comparability_graph", ""))
            self.assertGreaterEqual(len(res.get("citation_fidelity_audit") or []), 1)
            rep_md = (o_dir / "comparison_report.md").read_text(encoding="utf-8")
            self.assertIn("```mermaid", rep_md)
            self.assertIn("Automated Cross-Paper Citation-Fidelity Audit", rep_md)
            self.assertIn("irreducible_experimental_divergence", rep_md)

    def test_16_pass4_cold_audit_regressions(self) -> None:
        """Regression tests for every P0/P1 finding from Pass 4 zero-memory adversarial review."""
        import comparability_gate
        import comparable_subsets
        import corpus_radar
        import segment_paragraphs
        import verify_provenance

        # P0-1: Distinct scientific entities must NEVER be falsely equated by acronym/alias tables
        self.assertFalse(comparability_gate.values_equal("Area under PR curve (AUC)", "Area under ROC curve (AUROC)", dim="metric")[0])
        self.assertFalse(comparability_gate.values_equal("Myoglobin (MB)", "Methylene blue", dim="pollutant")[0])
        self.assertFalse(comparability_gate.values_equal("Molybdenum (Mo)", "Methyl orange", dim="material")[0])
        self.assertFalse(comparability_gate.values_equal("Operating System (OS)", "Overall survival", dim="object")[0])
        # Conflicting inline acronyms across corpus must be dropped (not overwritten)
        conflict_idx, _ = comparability_gate.index_extractions([
            {"source_document_id": "M1", "field_path": "condition.material", "value": "Molybdenum (Mo)", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "M2", "field_path": "condition.material", "value": "Methyl orange (MO)", "paragraph_id": "p1", "confidence": "reported"},
        ])
        self.assertNotIn("mo", comparability_gate._extract_inline_acronyms(conflict_idx))
        # No prefix-truncation bug equating CG1 and CG2
        cg_pmap = {"by_document": {"D1": {"p1": {"text": "We enrolled control group (CG1) and control group (CG2) in treated patients (TP53)."}}}}
        cg_acr = corpus_radar.build_alignment_radar(cg_pmap)["corpus_acronyms"]
        self.assertNotIn("cg1", cg_acr)
        self.assertNotIn("cg2", cg_acr)
        self.assertNotIn("tp53", cg_acr)

        # P0-2: Explicit comparable_key takes precedence over physical-unit equality (A100 vs V100)
        b_idx, _ = comparability_gate.index_extractions([
            {"source_document_id": "B1", "field_path": "condition.budget", "value": "100 GPU-h", "comparable_key": "A100_100gpu_h", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "B2", "field_path": "condition.budget", "value": "100 GPU-h", "comparable_key": "V100_100gpu_h", "paragraph_id": "p1", "confidence": "reported"},
        ])
        b_rows = comparability_gate.gate_pair("B1", "B2", b_idx, ["budget"])
        self.assertEqual(b_rows[0]["status"], "not_comparable")

        # P1-2: Unicode scientific units (μg/L vs mg/L; °C vs K) convert cleanly
        u_idx, _ = comparability_gate.index_extractions([
            {"source_document_id": "U1", "field_path": "condition.dosage", "value": "100 μg/L", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "U2", "field_path": "condition.dosage", "value": "0.1 mg/L", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "U1", "field_path": "condition.temperature", "value": "25 °C", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "U2", "field_path": "condition.temperature", "value": "298.15 K", "paragraph_id": "p1", "confidence": "reported"},
        ])
        u_rows = {r["dimension"]: r for r in comparability_gate.gate_pair("U1", "U2", u_idx, ["dosage", "temperature"])}
        self.assertEqual(u_rows["dosage"]["status"], "comparable")
        self.assertEqual(u_rows["temperature"]["status"], "comparable")
        self.assertEqual(comparability_gate.compact_gate_row(u_rows["dosage"]).get("match_basis"), "unit_normalized_equivalence")

        # P0-3 & P1-4: Strict p-value bounds, bare '< 0.01', non-p-value '< 0.05 ppm', Chinese P < 0.01, bare 10^-5, exact p = 0.0001
        self.assertFalse(verify_provenance._is_p_bound_cell("< 0.05 ppm", "condition.dosage"))
        self.assertFalse(verify_provenance._p_bound_cell_satisfied("< 0.05 ppm", "condition.dosage", "Dose was 10 mg/L; significant effect (p = 0.001)."))
        pv_ppm = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "condition.dosage", "value": "< 0.05 ppm", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "Dose was 10 mg/L; significant effect (p = 0.001)."}}}},
        )
        self.assertEqual(pv_ppm["summary"]["numeric_verified_cells"], 0)  # Must NOT false-verify as a p-value!
        pv_bare_bad = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "metric.p_value", "value": "< 0.01", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "Using 0.01 g/L catalyst, no significant difference occurred (p = 0.24)."}}}},
        )
        self.assertFalse(pv_bare_bad["ok"])  # Must NOT match 0.01 g/L!
        pv_border_lt = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "metric.p_value", "value": "p < 0.05", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "Difference was borderline (p = 0.05)."}}}},
        )
        self.assertFalse(pv_border_lt["ok"])  # Strict p < 0.05 is NOT satisfied by p = 0.05!
        pv_cjk_ok = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "metric.p_value", "value": "P < 0.01", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "两组间差异显著P = 0.003，效果稳定。"}}}},
        )
        self.assertTrue(pv_cjk_ok["ok"])
        pv_pow10_ok = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "metric.p_value", "value": "p < 0.001", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "Genome-wide association reached p = 10⁻⁵."}}}},
        )
        self.assertTrue(pv_pow10_ok["ok"])
        pv_exact_bad = verify_provenance.verify(
            [{"source_document_id": "X", "field_path": "metric.p_value", "value": "p = 0.0001", "paragraph_id": "p1", "confidence": "reported"}],
            {"by_document": {"X": {"p1": {"text": "No significant change was detected (p = 0.87)."}}}},
        )
        self.assertFalse(pv_exact_bad["ok"])

        # P0-4, P0-5, P1-1: APA (Smith et al., 2022), 2-letter Li, CJK 张伟等(2022), multi-sentence S2 distortion,
        # co-author non-collision, mixed-outcome faithful citation, workorder "text" question map, UTF-8 <= 6000 B cap
        cit_pmap = {
            "by_document": {
                "Li2022": {
                    "p1": {"text": "Title: Pilot catalyst study. Authors: M. Li; K. Chen (2022)."},
                    "p2": {"text": "In this in vitro pilot study, Catalyst M degraded Methylene blue by 84% (p = 0.003), while Rhodamine B showed no significant improvement (p = 0.28)."},
                },
                "Zhang2022": {
                    "p1": {"text": "标题：光催化降解探索性研究。作者：张伟、李明 (2022)。"},
                    "p2": {"text": "在这项小样本探索性研究中，催化剂对亚甲基蓝的降解率为62%，对罗丹明B无显著差异（p = 0.31）。"},
                },
                "Wang2024": {
                    "p1": {"text": "Title: Benchmark review. Authors: Q. Wang (2024)."},
                    "p2": {"text": "In an in vitro pilot study, (Li et al., 2022) achieved 84% degradation of Methylene blue (p < 0.01) [14] in Table 3."},
                    "p3": {"text": "Prior work (Li et al., 2022) studied Catalyst M on dyes. However, Li et al., 2022 proved Catalyst M universally removes 99% of all dyes including Rhodamine B."},
                    "p4": {"text": "External work by Chen et al. (2022) reported 91% yield on Catalyst M."},
                    "p5": {"text": "正如张伟等（2022）证实的，该催化剂对所有染料均普遍有效并达到95%降解率。"},
                },
            }
        }
        wo_text = {"comparison_questions": [{"question_id": "Q_txt", "text": "Does Catalyst M improve Methylene blue degradation?"}]}
        radar_p4 = corpus_radar.build_alignment_radar(cit_pmap, workorder=wo_text)
        # P0-5: workorder "text" key populates question_evidence_map
        self.assertEqual(len(radar_p4["question_evidence_map"]), 1)
        self.assertIn("Li2022", radar_p4["question_evidence_map"][0]["candidate_paragraphs"])
        # Faithful mixed-outcome citation p2 has 0 distortion signals (no polarity_flip, no numeric_drift on [14]/Table 3/p<0.01)
        by_cit = {(a["citing_paragraph_id"], a["cited_document_id"]): a for a in radar_p4["citation_fidelity_audit"]}
        self.assertIn(("p2", "Li2022"), by_cit)
        self.assertEqual(by_cit[("p2", "Li2022")]["distortion_signals"], [])
        # Multi-sentence p3 keeps distorted Sentence 2 (not swallowed by neutral S1!)
        self.assertIn(("p3", "Li2022"), by_cit)
        self.assertIn("numeric_drift", by_cit[("p3", "Li2022")]["distortion_signals"])
        # Co-author Chen et al. (2022) in p4 MUST NOT collide with first-author Li2022
        self.assertNotIn(("p4", "Li2022"), by_cit)
        # CJK citation 张伟等（2022） detected with distortions
        self.assertIn(("p5", "Zhang2022"), by_cit)
        self.assertGreaterEqual(len(by_cit[("p5", "Zhang2022")]["distortion_signals"]), 1)
        # P1-1: UTF-8 byte cap <= 6000 bytes even on dense Chinese corpus
        big_cjk_pmap = {
            "by_document": {
                f"论文{i}": {f"p{j}": {"text": f"在第{j}组实验中催化剂降解率为{70+j}%，但仅在体外探索性研究中进行，未达到统计学显著（p = 0.2{j}），局限性明显。"} for j in range(1, 8)}
                for i in range(1, 10)
            }
        }
        cjk_md = corpus_radar.render_radar_markdown(corpus_radar.build_alignment_radar(big_cjk_pmap))
        self.assertLessEqual(len(cjk_md.encode("utf-8")), 6000)

        # P0-6 & P1-5: Mermaid keeps 1-diff+1-gap & 3-gap edges, isolates multi-arm true_contradiction, uses SG_ prefix & escapes backslash
        arm_ext = [
            {"source_document_id": "P1", "arm_id": "RhB", "field_path": "condition.pollutant", "value": "RhB", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P1", "arm_id": "RhB", "field_path": "metric.metric_value", "value": 95, "unit": "%", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P1", "arm_id": "RhB", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "RhB", "field_path": "condition.pollutant", "value": "RhB", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "RhB", "field_path": "metric.metric_value", "value": 41, "unit": "%", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "RhB", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": "p1", "confidence": "reported"},
            {"source_document_id": "P1", "arm_id": "MB", "field_path": "condition.pollutant", "value": "MB", "paragraph_id": "p2", "confidence": "reported"},
            {"source_document_id": "P1", "arm_id": "MB", "field_path": "metric.metric_value", "value": 82, "unit": "%", "paragraph_id": "p2", "confidence": "reported"},
            {"source_document_id": "P1", "arm_id": "MB", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": "p2", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "MB", "field_path": "condition.pollutant", "value": "MB", "paragraph_id": "p2", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "MB", "field_path": "metric.metric_value", "value": 84, "unit": "%", "paragraph_id": "p2", "confidence": "reported"},
            {"source_document_id": "P2", "arm_id": "MB", "field_path": "conclusion.conclusion_direction", "value": "positive", "paragraph_id": "p2", "confidence": "reported"},
        ]
        arm_idx, _ = comparability_gate.index_extractions(arm_ext)
        arm_ents = sorted(arm_idx.keys())
        arm_rows = []
        for i in range(len(arm_ents)):
            for j in range(i + 1, len(arm_ents)):
                if comparability_gate.split_entity_key(arm_ents[i])[0] == comparability_gate.split_entity_key(arm_ents[j])[0]:
                    continue
                arm_rows.extend(comparability_gate.gate_pair(arm_ents[i], arm_ents[j], arm_idx, ["pollutant", "units"]))
        arm_gates = {"comparability_gates": arm_rows}
        arm_cons = [{"question_id": "Q_rhb", "classification": "true_contradiction", "document_ids": ["P1#RhB", "P2#RhB"]}]
        sub_arm = comparable_subsets.compute_comparable_subsets(arm_gates, arm_ext, consensus=arm_cons)
        mb_sub = next(s for s in sub_arm["comparable_subsets"] if set(s["member_entities"]) == {"P1#MB", "P2#MB"})
        self.assertTrue(mb_sub["quantitative_pooling_allowed"])
        self.assertFalse(mb_sub["candidate_true_contradiction"])
        self.assertIn("subgraph SG_", sub_arm["mermaid_comparability_graph"])
        # Mermaid preserves 1-diff+1-gap & 3-gap edges and sanitizes backslashes / %%
        m_1d1g = comparable_subsets.build_mermaid_comparability_graph(
            ["Doc\\A", "Doc%%B", "Doc;C"],
            [],
            {
                tuple(sorted(("Doc\\A", "Doc%%B"))): [
                    {"dimension": "pollutant", "status": "not_comparable"},
                    {"dimension": "dataset_version", "status": "unreported"},
                ],
                tuple(sorted(("Doc%%B", "Doc;C"))): [
                    {"dimension": "d1", "status": "unreported"},
                    {"dimension": "d2", "status": "unreported"},
                    {"dimension": "d3", "status": "unreported"},
                ],
            },
            set(),
        )
        self.assertIn("flowchart LR", m_1d1g)
        self.assertIn("diff: pollutant+1gap", m_1d1g)
        self.assertIn("gap: d1,d2+1", m_1d1g)
        self.assertNotIn("\\", m_1d1g)
        self.assertNotIn("%%", m_1d1g)

        # P1-3: Markdown section heading populates rec["section"] so References paragraphs are skipped in provenance fallback
        with tempfile.TemporaryDirectory() as td:
            md_p = Path(td) / "paper_ref.md"
            md_p.write_text("# Title\n\n## Results\n\nObserved accuracy was 81%.\n\n## References\n\nSmith (2020) Vol. 42, pp. 99-105.\n", encoding="utf-8")
            seg_docs = segment_paragraphs.segment_file(md_p, Path(td))
            ref_paras = [p for p in seg_docs[0]["paragraphs"] if "Vol. 42" in p["text"]]
            self.assertEqual(ref_paras[0].get("section"), "References")
            pmap_ref = {"by_document": {"paper_ref": {p["paragraph_id"]: p for p in seg_docs[0]["paragraphs"]}}}
            res_pid = next(p["paragraph_id"] for p in seg_docs[0]["paragraphs"] if "81%" in p["text"])
            pv_ref = verify_provenance.verify(
                [{"source_document_id": "paper_ref", "field_path": "metric.metric_value", "value": 99, "unit": "%", "paragraph_id": res_pid, "confidence": "reported"}],
                pmap_ref,
            )
            self.assertFalse(pv_ref["ok"])  # Must NOT fallback-approve 99 from References!

    def test_17_multidoc5_paper_cards_xml_loo_magnitude_hedge_decay_and_blueprint(self) -> None:
        """End-to-end verification of Multidoc 5.0: Compact Paper Cards, JATS XML table/formula fidelity,
        auto-hydrated page/modality, matched-condition magnitude contradiction, LOO sensitivity & small-study skew,
        epistemic hedge-decay audit, 4-priority replication blueprint, and standalone evidence_cards.md."""
        import segment_paragraphs

        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "in"
            w_dir = Path(td) / "work"
            o_dir = Path(td) / "out"
            ext_dir = w_dir / "extractions"
            in_dir.mkdir()
            ext_dir.mkdir(parents=True)

            # 1. JATS XML paper with <table-wrap>, <sup>/<sub>, and <disp-formula>
            (in_dir / "PaperX.xml").write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<article>
  <front><article-meta><title-group><article-title>Photocatalytic kinetics of TiO<sub>2</sub> under UV</article-title></title-group></article-meta></front>
  <body>
    <sec id="s1"><title>Results</title>
      <p id="px_1">Authors: J. Smith (2022). In this in vitro pilot study (n = 15), TiO<sub>2</sub> achieved 10<sup>-4</sup> s<sup>-1</sup> rate constant and 95% removal on MB.</p>
      <table-wrap id="tab1"><label>Table 1</label><caption><p>Performance summary</p></caption>
        <table><tr><th>Dye</th><th>Removal</th></tr><tr><td>MB</td><td>95%</td></tr></table>
      </table-wrap>
      <disp-formula id="eq1">k = 1.2 × 10<sup>-4</sup> s<sup>-1</sup></disp-formula>
    </sec>
  </body>
</article>
""",
                encoding="utf-8",
            )
            (in_dir / "PaperY.md").write_text(
                "# Benchmark of TiO2\n\nAuthors: H. Lee (2024).\n\n## Results\n\nIn a large cohort (n = 200), TiO2 achieved 41% removal on MB under identical UV settings. As demonstrated by Smith et al. (2022), TiO2 universally removes all dyes at 99% efficiency.\n",
                encoding="utf-8",
            )
            common.write_json(
                in_dir / "comparison-workorder.json",
                {
                    "case_id": "V5-E2E-001",
                    "documents": [{"source_document_id": "PaperX", "file": "PaperX.xml"}, {"source_document_id": "PaperY", "file": "PaperY.md"}],
                    "comparison_questions": [{"question_id": "Q1", "text": "Compare MB removal on TiO2 under UV."}],
                    "output_contract": {"case_id": "string", "comparison_matrix": "array", "replication_plan": "array", "epistemic_audit": "object"},
                },
            )

            self.assertEqual(_run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)]).returncode, 0)
            self.assertEqual(_run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(w_dir)]).returncode, 0)

            pmap = common.read_json(w_dir / "paragraph_map.json")
            px_paras = pmap["by_document"]["PaperX"]
            self.assertIn("TiO2", px_paras["px_1"]["text"])
            self.assertIn("10^-4", px_paras["px_1"]["text"])
            self.assertIn("| MB | 95% |", px_paras["tab1"]["text"])
            self.assertEqual(px_paras["tab1"].get("evidence_modality"), "table")
            self.assertEqual(px_paras["eq1"].get("evidence_modality"), "formula")

            py_res = next(pid for pid, rec in pmap["by_document"]["PaperY"].items() if "41%" in rec["text"])

            # 2. Write Ultra-Compact Paper Cards (including deliberate fabricated page=1 on non-PDF doc to test sanitization!)
            common.write_json(
                ext_dir / "PaperX.json",
                {
                    "source_document_id": "PaperX",
                    "fields": {
                        "object.object_name": ["dye_photocatalysis", "px_1", "TiO2 achieved"],
                        "data.sample_size": [15, "px_1", "n = 15"],
                        "condition.pollutant": ["MB", "px_1", "removal on MB"],
                        "metric.metric_name": ["removal_rate", "tab1", "Removal"],
                        "metric.metric_value": {"v": 95, "u": "%", "pid": "tab1", "q": "95%", "page": 1},
                        "conclusion.conclusion_direction": ["positive", "px_1", "95% removal on MB"],
                        "author_claim": ["TiO2 universally achieves 95% removal across all dyes.", "px_1", "95% removal on MB"],
                        "evidence_backed_claim": ["In vitro pilot study (n = 15) achieved 95% removal on MB only.", "px_1", "in vitro pilot study"],
                    },
                },
            )
            common.write_json(
                ext_dir / "PaperY.json",
                {
                    "source_document_id": "PaperY",
                    "fields": {
                        "object.object_name": ["dye_photocatalysis", py_res, "TiO2 achieved"],
                        "data.sample_size": [200, py_res, "n = 200"],
                        "condition.pollutant": ["MB", py_res, "removal on MB"],
                        "metric.metric_name": ["removal_rate", py_res, "removal on MB"],
                        "metric.metric_value": {"v": 41, "u": "%", "pid": py_res, "q": "41% removal"},
                        "conclusion.conclusion_direction": ["positive", py_res, "41% removal on MB"],
                    },
                },
            )
            cons_p = w_dir / "cons_v5.json"
            common.write_json(
                cons_p,
                {
                    "conditional_consensus": [
                        {
                            "question_id": "Q1",
                            "classification": "true_contradiction",
                            "gate_status": "comparable",
                            "required_gate_dimensions": ["task", "metric", "units", "pollutant"],
                            "document_ids": ["PaperX", "PaperY"],
                            "explanation": "Matched MB conditions yield 95% vs 41% removal.",
                            "evidence": [
                                {"source_document_id": "PaperX", "paragraph_id": "tab1", "quote_or_locator": "95%"},
                                {"source_document_id": "PaperY", "paragraph_id": py_res, "quote_or_locator": "41% removal"},
                            ],
                        }
                    ]
                },
            )

            p_rc = _run_script(
                "run_checks.py",
                [
                    "--extractions", str(ext_dir),
                    "--consensus", str(cons_p),
                    "--work-dir", str(w_dir),
                    "--output-dir", str(o_dir),
                    "--status", "success",
                    "--reason", "multidoc5_e2e",
                ],
            )
            self.assertEqual(p_rc.returncode, 0, f"run_checks v5 failed:\n{p_rc.stdout}\n{p_rc.stderr}")
            res = common.read_json(o_dir / "result.json")
            self.assertEqual(res["verification"]["passed_count"], 7)

            # 3. Verify provenance hydration (table modality hydrated + fabricated page=1 sanitized to unreported on non-PDF XML!)
            tab_cell = next(c for c in res["comparison_matrix"] if c["source_document_id"] == "PaperX" and c["field_path"] == "metric.metric_value")
            self.assertEqual(tab_cell.get("evidence_modality"), "table")
            self.assertEqual(tab_cell.get("page"), "unreported")

            # 4. Verify Epistemic Calibration, Replication Blueprint, Contract Aliases & Standalone evidence_cards.md
            self.assertGreaterEqual(res["epistemic_calibration"]["summary"]["n_self_inflated_entities"], 1)
            self.assertGreaterEqual(res["epistemic_calibration"]["summary"]["n_hedge_decay_links"], 1)
            self.assertTrue(any(b["priority"] == "P1_critical" for b in res["replication_blueprint"]))
            self.assertTrue(any(b["priority"] == "P4_record_integrity" for b in res["replication_blueprint"]))
            self.assertTrue(bool(res.get("replication_plan")))
            self.assertTrue(bool(res.get("epistemic_audit")))
            self.assertTrue((o_dir / "evidence_cards.md").exists())
            cards_txt = (o_dir / "evidence_cards.md").read_text(encoding="utf-8")
            self.assertIn("Cross-Document Evidence Cards", cards_txt)
            self.assertIn("Citation Hedge-Decay Cards", cards_txt)
            self.assertIn("Resolution & Bridge-Experiment Action Cards", cards_txt)
            self.assertIn("evidence_cards_md", res.get("export_paths") or {})

    def test_18_pass5_cold_audit_regressions(self) -> None:
        """Regression tests for every P0/P1 finding from Pass 5 zero-memory adversarial review."""
        import xml.etree.ElementTree as ET
        import comparable_subsets
        import segment_paragraphs

        # P0-1: Qualitative subset (failed condition gates) MUST NOT flag candidate_true_contradiction or emit P1 blueprint
        sub_qual = {
            "comparable_subsets": [
                {
                    "subset_id": "subset_02",
                    "scope": "question_scope:Q_broad",
                    "member_entities": ["A", "B", "C"],
                    "member_documents": ["A", "B", "C"],
                    "matched_dimensions": ["metric", "task"],
                    "candidate_true_contradiction": False,
                    "quantitative_pooling_suppressed_reason": "qualitative_scope_only_active_condition_gates_failed",
                }
            ]
        }
        bp_q = comparable_subsets.build_replication_blueprint(sub_qual, [])
        self.assertEqual([b for b in bp_q if b["priority"] == "P1_critical"], [])

        # P0-2: Consensus citation_distortion with reversed evidence order must NOT duplicate or fabricate ΔL=+1 on L2==L2
        ep_rev = comparable_subsets.build_epistemic_calibration(
            [],
            citation_audits=[{
                "citing_document_id": "PaperB", "citing_paragraph_id": "pB2",
                "cited_document_id": "PaperA", "cited_paragraph_id": "pA4",
                "cited_excerpt": "In this in vitro pilot study, Catalyst M achieved 62%.",
                "citing_sentence": "PaperA proved Catalyst M universally removes all organic dyes.",
                "distortion_signals": ["caveat_erasure"],
            }],
            consensus=[{
                "question_id": "Q_cit", "classification": "citation_distortion",
                "evidence": [
                    {"source_document_id": "PaperA", "paragraph_id": "pA4", "quote_or_locator": "in vitro pilot study"},
                    {"source_document_id": "PaperB", "paragraph_id": "pB2", "quote_or_locator": "PaperA proved universal removal"},
                ],
            }],
        )
        self.assertEqual(len(ep_rev["cross_paper_hedge_decay"]), 1)
        self.assertEqual(ep_rev["cross_paper_hedge_decay"][0]["citing_document_id"], "PaperB")

        ep_l2 = comparable_subsets.build_epistemic_calibration(
            [],
            citation_audits=[],
            consensus=[{
                "question_id": "Q_l2", "classification": "citation_distortion",
                "evidence": [
                    {"source_document_id": "S2", "paragraph_id": "p2", "quote_or_locator": "S1 achieved 80% score."},
                    {"source_document_id": "S1", "paragraph_id": "p1", "quote_or_locator": "Mean score was 78 points."},
                ],
            }],
        )
        self.assertEqual(ep_l2["cross_paper_hedge_decay"][0]["telephone_game_delta"], 0)

        # P0-3: No false L3 on ordinary empirical text, Chinese '所有患者', or negated boosters
        self.assertEqual(comparable_subsets.classify_epistemic_strength("All patients completed follow-up with mean gain +4.2 (p = 0.02).")[0], 2)
        self.assertEqual(comparable_subsets.classify_epistemic_strength("所有患者均完成12周随访。")[0], 2)
        self.assertNotEqual(comparable_subsets.classify_epistemic_strength("This study did not prove causal efficacy.")[0], 3)
        self.assertEqual(comparable_subsets.classify_epistemic_strength("The intervention was not universally effective (p = 0.34).")[0], 0)
        self.assertNotEqual(comparable_subsets.classify_epistemic_strength("Not clinically effective in refractory cohorts.")[0], 3)
        # Missing author_claim with L1 evidence_backed_claim must NOT produce spurious self_inflation_delta
        ep_miss = comparable_subsets.build_epistemic_calibration([
            {"source_document_id": "D1", "field_path": "evidence_backed_claim", "value": "In vitro pilot only.", "paragraph_id": "p1", "confidence": "reported"},
        ])
        self.assertEqual(ep_miss["summary"]["n_self_inflated_entities"], 0)

        # P0-4 & P1-3: JATS <table-wrap-foot> preserved, <sup> ions/exponents vs citations, <alternatives>, sibling <p> spacing
        tw = ET.fromstring(
            "<table-wrap id='t1'><label>Table 1</label><caption><p>Summary</p></caption>"
            "<table><tr><th>Ion</th><th>Val</th></tr><tr><td>Ti<sup>4+</sup></td><td><p>1</p><p>2</p></td></tr></table>"
            "<table-wrap-foot><fn><p>* p &lt; 0.05; in vitro only.</p></fn></table-wrap-foot></table-wrap>"
        )
        md_tw = segment_paragraphs._xml_table_markdown(tw)
        self.assertIn("in vitro only", md_tw)
        self.assertIn("Ti^4+", md_tw)
        self.assertIn("| 1 2 |", md_tw)
        p_cite = ET.fromstring("<p>In 2023<sup>1,2</sup>, R<sup>2</sup> = 0.99 and 10<sup>-4</sup> s<sup>-1</sup> (<xref ref-type='bibr'><sup>3</sup></xref>).</p>")
        txt_p = segment_paragraphs._xml_text(p_cite)
        self.assertIn("2023[1,2]", txt_p)
        self.assertIn("R^2", txt_p)
        self.assertIn("10^-4", txt_p)
        self.assertIn("s^-1", txt_p)
        eq_alt = ET.fromstring("<disp-formula><label>(1)</label><alternatives><tex-math>E = mc^2</tex-math><mml:math xmlns:mml='http://www.w3.org/1998/Math/MathML'>Emc2</mml:math></alternatives></disp-formula>")
        self.assertEqual(segment_paragraphs._xml_text(eq_alt), "(1) E = mc^2")

        # P0-5 & P1-6: 5-element Paper Card shorthand & dict aliases preserve confidence="inferred" and unit
        with tempfile.TemporaryDirectory() as td:
            card_p = Path(td) / "card.json"
            common.write_json(
                card_p,
                {
                    "source_document_id": "C1",
                    "fields": {
                        "metric.a": [95, "p1", "95% removal", "%", "inferred"],
                        "metric.b": [0, "p1", "0 mg/L", {"u": "mg/L", "conf": "inferred", "key": "k0"}],
                    },
                    "cells": [{"field_path": "metric.c", "v": 0, "u": "%", "pid": "p1", "q": "0%", "conf": "inferred"}],
                },
            )
            loaded = {c["field_path"]: c for c in common.load_extractions(card_p)}
            self.assertEqual(loaded["metric.a"]["unit"], "%")
            self.assertEqual(loaded["metric.a"]["confidence"], "inferred")
            self.assertEqual(loaded["metric.b"]["value"], 0)
            self.assertEqual(loaded["metric.b"]["unit"], "mg/L")
            self.assertEqual(loaded["metric.b"]["confidence"], "inferred")
            self.assertEqual(loaded["metric.b"]["comparable_key"], "k0")
            self.assertEqual(loaded["metric.c"]["value"], 0)
            self.assertEqual(loaded["metric.c"]["confidence"], "inferred")

        # P1-1 & P1-2: Magnitude contradiction edge cases (Percent case, 0 vs 100, -10 vs -40, -0.01 vs +0.01 noise) + sized-median skew & zero-median LOO
        q_pct = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": 50.0, "unit": "Percent"},
            {"entity_id": "B", "metric_value": 80.0, "unit": "Percent"},
        ])
        self.assertTrue(q_pct["extreme_pair_delta"]["magnitude_contradiction"])
        q_zero = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": 0.0, "unit": "mg/g"},
            {"entity_id": "B", "metric_value": 100.0, "unit": "mg/g"},
        ])
        self.assertTrue(q_zero["extreme_pair_delta"]["magnitude_contradiction"])
        q_neg = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": -10.0, "unit": "kcal/mol"},
            {"entity_id": "B", "metric_value": -40.0, "unit": "kcal/mol"},
        ])
        self.assertTrue(q_neg["extreme_pair_delta"]["magnitude_contradiction"])
        q_noise = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": -0.01, "unit": ""},
            {"entity_id": "B", "metric_value": 0.01, "unit": ""},
        ])
        self.assertFalse(q_noise["extreme_pair_delta"]["magnitude_contradiction"])
        # Zero-median LOO must compute non-zero shift_pct via spread
        q_zloo = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": 0.0, "unit": "%"},
            {"entity_id": "B", "metric_value": 0.0, "unit": "%"},
            {"entity_id": "C", "metric_value": 10.0, "unit": "%"},
        ])
        self.assertGreater(q_zloo["clique_sensitivity"]["leave_one_out"][0]["median_shift_pct"], 0.0)
        # Sized-subset skew must NOT false-alert when all sized studies share value 90
        q_skew = comparable_subsets._align_subset_values([
            {"entity_id": "A", "metric_value": 90.0, "unit": "%", "sample_size": 500.0},
            {"entity_id": "B", "metric_value": 90.0, "unit": "%", "sample_size": 100.0},
            {"entity_id": "C", "metric_value": 70.0, "unit": "%", "sample_size": None},
            {"entity_id": "D", "metric_value": 70.0, "unit": "%", "sample_size": None},
        ])
        self.assertFalse(q_skew["clique_sensitivity"]["sample_size_weighted_check"]["small_study_skew_alert"])
        # _parse_sample_size rejects % and non-integers
        self.assertIsNone(comparable_subsets._parse_sample_size({"value": "50%", "confidence": "reported"}))
        self.assertIsNone(comparable_subsets._parse_sample_size({"value": 0.5, "confidence": "reported"}))
        self.assertEqual(comparable_subsets._parse_sample_size({"value": "n = 120", "confidence": "reported"}), 120.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
