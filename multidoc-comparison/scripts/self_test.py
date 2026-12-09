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


if __name__ == "__main__":
    unittest.main(verbosity=2)
