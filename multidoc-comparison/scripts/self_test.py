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


if __name__ == "__main__":
    unittest.main(verbosity=2)
