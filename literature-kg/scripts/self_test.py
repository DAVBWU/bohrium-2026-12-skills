#!/usr/bin/env python3
"""Automated regression test suite for the Literature Knowledge Graph Skill (Python stdlib only)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import assemble_result  # noqa: E402
import assist_authoring  # noqa: E402
import common  # noqa: E402
import comparability_gate  # noqa: E402
import export_graph  # noqa: E402
import incremental_update  # noqa: E402
import query_graph  # noqa: E402
import resolve_entities  # noqa: E402
import segment_paragraphs  # noqa: E402
import validate_graph  # noqa: E402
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


class TestLiteratureKGSkill(unittest.TestCase):
    def test_01_output_contract_json_schema_and_lean_passthrough(self) -> None:
        res = assemble_result.load_template()
        case_obj = {
            "case_id": "KG-SCHEMA-01",
            "output_contract": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "nodes": {"type": "array"},
                    "custom_summary": {"type": "string"},
                    "extra_list": {"type": "array"},
                },
                "required": ["case_id", "nodes", "custom_summary", "extra_list"],
            },
        }
        out = assemble_result.apply_output_contract(res, case_obj, extra_fields={"custom_summary": "Ready"})
        self.assertEqual(out["case_id"], "KG-SCHEMA-01")
        self.assertEqual(out["custom_summary"], "Ready")
        self.assertEqual(out["extra_list"], [])
        self.assertTrue(out["output_contract_passthrough"]["all_keys_present"])
        self.assertNotIn("nodes", out["output_contract_passthrough"])

        # Descriptive string hint like "array" must become [], never literal "array"
        res2 = assemble_result.load_template()
        out2 = assemble_result.apply_output_contract(res2, {"case_id": "KG-HINT", "output_contract": {"custom_items": "array of objects"}})
        self.assertEqual(out2["custom_items"], [])

    def test_02_multimodal_jats_xml_tables_figures_formulas(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            in_dir.mkdir()
            (in_dir / "secondary-publisher.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<article><article-meta><article-id pub-id-type="doi">10.1/xml</article-id></article-meta>'
                '<body><sec><title>Results</title>'
                '<p id="p-1">Main observation paragraph.</p>'
                '<table-wrap id="tab-1"><caption>Table 1: Accuracy 92.4% on TestSet.</caption></table-wrap>'
                '<fig id="fig-2"><caption>Fig. 2: TEM cross-section showing 45 nm layer.</caption></fig>'
                '<disp-formula id="eq-1">E = mc^2</disp-formula>'
                '</sec></body></article>',
                encoding="utf-8",
            )
            p = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p.returncode, 0, p.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            by_pid = next(iter(pmap["by_document"].values()))
            self.assertEqual(by_pid["p-1"]["modality"], "text")
            self.assertEqual(by_pid["tab-1"]["modality"], "table")
            self.assertEqual(by_pid["fig-2"]["modality"], "figure_caption")
            self.assertEqual(by_pid["eq-1"]["modality"], "formula")

    def test_03_entity_resolution_abbreviations_openie_and_concept_drift(self) -> None:
        pmap = {
            "paragraphs": [
                {"source_id": "P1", "paragraph_id": "p1", "text": "The solid-electrolyte interphase (SEI) forms on graphite."},
                {"source_id": "P1", "paragraph_id": "p2", "text": "Further SEI growth was observed."},
            ]
        }
        nodes = [
            {
                "node_id": "n1", "entity_type": "concept_or_theory", "surface_form": "Agent",
                "claim_scope": {"protocol": "rule-based BDI planning"}, "source_id": "P_2014", "paragraph_id": "p1",
                "quote": "BDI agent executes symbolic plans", "source_metadata": {"year": "2014"},
                "evidence_backed_claim": "Symbolic BDI agent", "confidence": "reported",
            },
            {
                "node_id": "n2", "entity_type": "concept_or_theory", "surface_form": "Agent",
                "claim_scope": {"protocol": "LLM tool-calling ReAct loop"}, "source_id": "P_2025", "paragraph_id": "p1",
                "quote": "LLM-based agent invokes external tools", "source_metadata": {"year": "2025"},
                "evidence_backed_claim": "LLM tool-using agent", "confidence": "reported",
            },
            {
                "node_id": "n3", "entity_type": "material", "surface_form": "SEI",
                "claim_scope": {"electrode": "graphite"}, "source_id": "P1", "paragraph_id": "p2",
                "quote": "Further SEI growth", "source_metadata": {"year": "2023"},
                "evidence_backed_claim": "SEI on graphite", "confidence": "reported",
            },
            {
                "node_id": "n4", "entity_type": "material", "surface_form": "solid-electrolyte interphase",
                "claim_scope": {"electrode": "graphite"}, "source_id": "P1", "paragraph_id": "p1",
                "quote": "solid-electrolyte interphase (SEI)", "source_metadata": {"year": "2023"},
                "evidence_backed_claim": "SEI full term", "confidence": "reported",
            },
        ]
        edges = [
            {
                "edge_id": "e1", "subject_id": "n2", "object_id": "n1",
                "relation_type": "beats", "source_id": "P_2025", "paragraph_id": "p1",
                "quote": "LLM agent beats symbolic agent", "evidence_strength": "direct_evidence", "confidence": "reported",
            },
            {
                "edge_id": "e2", "subject_id": "n2", "object_id": "n1",
                "relation_type": "challenges", "source_id": "P_2025", "paragraph_id": "p1",
                "quote": "challenges prior BDI assumptions", "evidence_strength": "direct_evidence", "confidence": "reported",
            },
        ]
        res = resolve_entities.resolve(nodes, edges, [], pmap)
        self.assertGreaterEqual(res["summary"]["n_abbreviations_mined"], 1)
        self.assertEqual(res["edges"][0]["relation_type"], "outperforms")
        self.assertEqual(res["edges"][0]["raw_relation_label"], "beats")
        self.assertEqual(res["edges"][1]["relation_type"], "critiques")
        self.assertEqual(res["edges"][1]["citation_stance"], "critiques_or_limits")
        self.assertEqual(res["summary"]["n_temporal_drift_alerts"], 1)
        kinds = {a.get("conflict_kind") for a in res["alignment_log"]}
        self.assertIn("temporal_concept_drift", kinds)
        self.assertTrue(any(a["decision"] == "merged" and {a["left_node_id"], a["right_node_id"]} == {"n3", "n4"} for a in res["alignment_log"]))

    def test_04_comparability_gate_node_precedence_and_unit_normalization(self) -> None:
        # Chemical spacing & SI unit equivalence should MATCH
        self.assertTrue(comparability_gate.values_equal("1 M LiClO 4 in EC:DMC", "1 M LiClO4 in EC:DMC"))
        self.assertTrue(comparability_gate.values_equal("100 nm", "0.1 um"))
        self.assertFalse(comparability_gate.values_equal("1 M LiClO4", "1 M LiPF6"))

        # Node-level scope must override earlier source-level node (preventing multi-condition clobbering)
        nodes = [
            {"node_id": "p1_early", "source_id": "P1", "entity_type": "material", "claim_scope": {"electrode": "copper", "electrolyte": "LiBF4"}},
            {"node_id": "p1_target", "source_id": "P1", "entity_type": "method", "claim_scope": {"electrode": "graphite", "electrolyte": "1 M LiClO 4"}},
            {"node_id": "p2_target", "source_id": "P2", "entity_type": "method", "claim_scope": {"electrode": "graphite", "electrolyte": "1 M LiClO4"}},
            {"node_id": "p2_diff", "source_id": "P2", "entity_type": "method", "claim_scope": {"electrode": "glassy carbon", "electrolyte": "1 M LiPF6"}},
        ]
        edges = [
            {"edge_id": "e_ok", "subject_id": "p1_target", "object_id": "p2_target", "relation_type": "outperforms", "required_gate_dimensions": ["electrode", "electrolyte"]},
            {"edge_id": "e_bad", "subject_id": "p1_target", "object_id": "p2_diff", "relation_type": "outperforms", "required_gate_dimensions": ["electrode", "electrolyte"]},
        ]
        nbi = {n["node_id"]: n for n in nodes}
        profs = comparability_gate.collect_condition_profiles(nodes, edges)
        rows = {r["edge_id"]: r for r in comparability_gate.evaluate_candidate_edges(edges, profs, ["electrode", "electrolyte"], nbi)}
        self.assertEqual(rows["e_ok"]["status"], "comparable")
        self.assertFalse(rows["e_ok"]["illegal_if_kept_as_stated"])
        self.assertEqual(rows["e_bad"]["status"], "not_comparable")
        self.assertTrue(rows["e_bad"]["illegal_if_kept_as_stated"])

    def test_05_provenance_verifier_char_span_hallucinations_and_tiers(self) -> None:
        para_t = "Table 1: Model X achieved 91.5% F1 on Benchmark Z (n = 200)."
        pmap = {"by_document": {"P1": {"tab-1": {"text": para_t, "section": "Results", "modality": "table"}}, "P2": {"p9": {"text": "Other doc."}}}}
        nodes = [
            {
                "node_id": "n_ok", "source_id": "P1", "paragraph_id": "tab-1",
                "quote": "Model X achieved 91.5% F1 on Benchmark Z",
                "evidence_backed_claim": "Model X reached 91.5% F1 on Benchmark Z.",
                "confidence": "reported", "statement_type": "own_finding",
            },
            {
                "node_id": "n_inf", "source_id": "P1", "paragraph_id": "tab-1",
                "quote": "Model X achieved 91.5% F1",
                "evidence_backed_claim": "Model X may generalize.",
                "confidence": "inferred", "statement_type": "speculation",
            },
            {
                "node_id": "n_bad_num", "source_id": "P1", "paragraph_id": "tab-1",
                "quote": "Model X achieved 91.5% F1",
                "evidence_backed_claim": "Model X achieved 98.7% F1.",
                "confidence": "reported", "statement_type": "own_finding",
            },
            {
                "node_id": "n_cross_pid", "source_id": "P1", "paragraph_id": "p9",
                "quote": "Other doc.",
                "evidence_backed_claim": "Other doc claim.",
                "confidence": "reported", "statement_type": "own_finding",
            },
        ]
        rep = verify_provenance.verify(nodes, [], pmap)
        self.assertFalse(rep["ok"])
        itypes = {i["type"] for i in rep["issues"]}
        self.assertIn("reported_numeric_not_in_paragraph", itypes)
        self.assertIn("cross_document_paragraph_mismatch", itypes)
        d_ok = rep["by_node_id"]["n_ok"]
        self.assertEqual(d_ok["trust_tier"], "tier1_verified_direct")
        self.assertEqual(d_ok["provenance_detail"]["modality"], "table")
        s, e = d_ok["provenance_detail"]["char_span"]
        self.assertEqual(para_t[s:e], nodes[0]["quote"])
        self.assertEqual(rep["by_node_id"]["n_inf"]["trust_tier"], "tier2_scoped_or_inferred")
        self.assertEqual(rep["by_node_id"]["n_bad_num"]["trust_tier"], "tier3_flagged_review")

    def test_06_validate_graph_catches_cooccurrence_forced_merge_and_primary_leak(self) -> None:
        nodes = [
            {"node_id": "n1", "entity_type": "material", "source_id": "P1", "paragraph_id": "p1", "quote": "q1", "claim_scope": {"electrode": "graphite"}, "source_metadata": {"doi": "10.1/p1"}},
            {"node_id": "n2", "entity_type": "material", "source_id": "P2", "paragraph_id": "p1", "quote": "q2", "claim_scope": {"electrode": "glassy carbon"}, "source_metadata": {"doi": "10.1/p1"}},
        ]
        edges = [
            {"edge_id": "e1", "subject_id": "n1", "object_id": "n2", "relation_type": "outperforms", "gate_status": "not_comparable", "source_id": "P1", "paragraph_id": "p1", "quote": "q", "page": "unreported", "cooccurrence_only": True},
        ]
        align = [{"alignment_id": "a1", "decision": "merged", "left_node_id": "n1", "right_node_id": "n2", "rationale": "same word", "evidence_locators": [{"source_id": "P1", "paragraph_id": "p1", "quote": "q1"}]}]
        rep = validate_graph.validate(nodes, edges, align, {"source_id": "P1", "doi": "10.1/p1"})
        self.assertFalse(rep["ok"])
        etypes = {e["type"] for e in rep["errors"]}
        self.assertIn("primary_metadata_on_secondary", etypes)
        self.assertIn("cooccurrence_as_direct_edge", etypes)
        self.assertIn("gate_illegal_relation", etypes)
        self.assertIn("forced_cross_paper_merge_with_condition_mismatch", etypes)

    def test_07_incremental_update_preserves_ids_and_propagates_retractions(self) -> None:
        base_nodes = [
            {"node_id": "base-n1", "entity_type": "conclusion", "surface_form": "Room-temp LK claim", "source_id": "P_old", "paragraph_id": "p1", "quote": "claimed effect", "source_metadata": {"year": "2020"}, "retraction_status": "active"},
        ]
        base_edges: list[dict] = []
        delta_nodes = [
            {"node_id": "base-n1", "entity_type": "conclusion", "surface_form": "Attempted overwrite", "source_id": "P_new", "paragraph_id": "p1", "quote": "x"},
            {"node_id": "new-n2", "entity_type": "method", "surface_form": "Follow-up Protocol", "source_id": "P_new", "paragraph_id": "p2", "quote": "builds on P_old", "source_metadata": {"year": "2024"}},
        ]
        delta_edges = [
            {"edge_id": "new-e1", "subject_id": "new-n2", "object_id": "base-n1", "relation_type": "extends_method", "source_id": "P_new", "paragraph_id": "p2", "quote": "extends P_old"},
        ]
        merged = incremental_update.incremental_merge(base_nodes, base_edges, [], delta_nodes, delta_edges, batch_label="batch_2", retracted_sources={"P_old"})
        n_by_id = {n["node_id"]: n for n in merged["nodes"]}
        # Original base-n1 MUST be preserved (not overwritten)
        self.assertEqual(n_by_id["base-n1"]["surface_form"], "Room-temp LK claim")
        self.assertIn("base-n1", merged["update_log"]["skipped_existing_node_ids"])
        self.assertIn("new-n2", merged["update_log"]["added_node_ids"])
        # Retraction must propagate to dependent new-n2
        self.assertEqual(n_by_id["base-n1"]["retraction_status"], "retracted")
        self.assertTrue(n_by_id["new-n2"].get("downstream_retraction_warning"))
        self.assertEqual(n_by_id["new-n2"]["trust_tier"], "tier3_flagged_review")
        self.assertEqual(len(merged["update_log"]["retraction_propagation_alerts"]), 1)

    def test_08_assist_authoring_notes_low_friction_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(json.dumps({"case_id": "KG-NOTES-01"}), encoding="utf-8")
            (in_dir / "primary-material.json").write_text(
                json.dumps(
                    {
                        "source_id": "DOC-1",
                        "paragraphs": [
                            {"paragraph_id": "p1", "text": "Sparse Graph Router (SGR) builds on Transformer baselines and reports 88% accuracy on GraphBench."},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])

            notes_p = work_dir / "notes.json"
            notes_p.write_text(
                json.dumps(
                    {
                        "case_id": "KG-NOTES-01",
                        "sources": [{"source_id": "DOC-1", "title": "Sparse Graph Routing", "authors": "A. Author", "year": "2026", "doi": "10.1/sgr"}],
                        "notes": [
                            {"key": "sgr", "surface_form": "Sparse Graph Router (SGR)", "entity_type": "method", "claim": "SGR routes sparse graph tokens.", "quote": "Sparse Graph Router (SGR) builds on Transformer baselines", "source_id": "DOC-1", "paragraph_id": "p1"},
                            {"key": "trf", "surface_form": "Transformer baselines", "entity_type": "method", "claim": "Transformer baseline model.", "quote": "builds on Transformer baselines", "source_id": "DOC-1", "paragraph_id": "p1"},
                            {"key": "acc", "surface_form": "88% accuracy on GraphBench", "entity_type": "metric", "claim": "SGR reports 88% accuracy on GraphBench.", "quote": "reports 88% accuracy on GraphBench.", "source_id": "DOC-1", "paragraph_id": "p1"},
                        ],
                        "relations": [
                            {"from": "sgr", "rel": "builds_on", "to": "trf", "quote": "Sparse Graph Router (SGR) builds on Transformer baselines", "source_id": "DOC-1", "paragraph_id": "p1"},
                            {"from": "sgr", "rel": "quantifies", "to": "acc", "quote": "reports 88% accuracy on GraphBench.", "source_id": "DOC-1", "paragraph_id": "p1"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            p = _run_script(
                "run_checks.py",
                ["--notes", str(notes_p), "--input-dir", str(in_dir), "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--case", str(in_dir / "case.json")],
            )
            self.assertEqual(p.returncode, 0, f"{p.stdout}\n{p.stderr}")
            res = common.read_json(out_dir / "result.json")
            self.assertEqual(res["edges"][0]["relation_type"], "extends_method")
            self.assertEqual(res["edges"][0]["raw_relation_label"], "builds_on")
            self.assertEqual(res["edges"][1]["relation_type"], "measures")
            self.assertGreaterEqual(len(res["queries"]), 1)

    def test_09_query_fallback_and_supporting_paths(self) -> None:
        nodes = [
            {"node_id": "n1", "entity_type": "method", "surface_form": "Method A", "source_id": "P1", "paragraph_id": "p1", "quote": "Method A measured 10 ms", "evidence_backed_claim": "Method A measured 10 ms.", "claim_scope": {"protocol": "lab1"}},
            {"node_id": "n2", "entity_type": "method", "surface_form": "Method B", "source_id": "P2", "paragraph_id": "p1", "quote": "Method B measured 12 ms", "evidence_backed_claim": "Method B measured 12 ms.", "claim_scope": {"protocol": "lab2"}},
            {"node_id": "n3", "entity_type": "conclusion", "surface_form": "Finding 1", "source_id": "P1", "paragraph_id": "p2", "quote": "Method A improves speed", "evidence_backed_claim": "Method A improves speed under lab1.", "claim_scope": {"protocol": "lab1"}},
        ]
        edges = [
            {"edge_id": "e1", "subject_id": "n1", "object_id": "n3", "relation_type": "supports", "citation_stance": "own_primary_relation", "source_id": "P1", "paragraph_id": "p2", "quote": "Method A improves speed"},
        ]
        align = [{"alignment_id": "a1", "decision": "not_merged", "left_node_id": "n1", "right_node_id": "n2", "left_surface": "Protocol", "right_surface": "Protocol", "rationale": "lab1 vs lab2"}]
        specs = query_graph.synthesize_fallback_queries(nodes, edges, align, {})
        self.assertGreaterEqual(len(specs), 3)
        qres = query_graph.run_queries(specs, nodes, edges, align, {}, [{"source_id": "P1"}, {"source_id": "P2"}])
        self.assertEqual(len(qres), len(specs))
        self.assertTrue(all("supporting_paths" in q for q in qres))

    def test_10_anti_hairball_exports_graphml_jsonld_obsidian_zotero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            result = {
                "case_id": "KG-EXP-01",
                "run_status": {"status": "success", "reason": "ok", "anomalies": [], "human_handoff": ""},
                "trust_tier_summary": {"tier1_verified_direct": 2, "tier2_scoped_or_inferred": 0, "tier3_flagged_review": 0},
                "nodes": [
                    {"node_id": "n1", "entity_type": "method", "surface_form": "STEM-EELS", "normalized_label": "operando STEM-EELS", "source_id": "P1", "paragraph_id": "p1", "quote": "STEM-EELS", "evidence_backed_claim": "Measures SEI.", "trust_tier": "tier1_verified_direct", "evidence_modality": "text"},
                    {"node_id": "n2", "entity_type": "material", "surface_form": "SEI", "normalized_label": "SEI", "source_id": "P1", "paragraph_id": "p1", "quote": "SEI layer", "evidence_backed_claim": "Forms on graphite.", "trust_tier": "tier1_verified_direct", "evidence_modality": "table"},
                ],
                "edges": [
                    {"edge_id": "e1", "subject_id": "n1", "object_id": "n2", "relation_type": "observes", "citation_stance": "own_primary_relation", "evidence_strength": "direct_evidence", "source_id": "P1", "paragraph_id": "p1", "quote": "STEM-EELS observes SEI"},
                ],
                "alignment_log": [],
                "gate_table": [],
                "queries": [],
                "sources": [{"source_id": "P1", "title": "Operando SEI", "authors": "J. Lodico; B. Regan", "year": "2023", "doi": "10.1126/sciadv.adg5135"}],
            }
            export_graph.export_all(result, out_dir)
            gml = ET.parse(out_dir / "graph_export.graphml").getroot()
            keys = [el.attrib.get("attr.name") for el in gml.iter() if el.tag.endswith("key")]
            self.assertIn("entity_type", keys)
            self.assertIn("citation_stance", keys)
            self.assertIn("trust_tier", keys)

            jld = common.read_json(out_dir / "graph_export.jsonld")
            self.assertEqual(len(jld["@graph"]), 3)

            rep = (out_dir / "kg_report.md").read_text(encoding="utf-8")
            self.assertIn("flowchart TD", rep)
            self.assertNotIn("<br", rep)

            obs = (out_dir / "kg_obsidian.md").read_text(encoding="utf-8")
            self.assertTrue(obs.startswith("---\ncase_id: KG-EXP-01"))
            self.assertIn("[[operando STEM-EELS]]", obs)
            self.assertIn("> [!success]", obs)
            self.assertIn("@article{", obs)
            csl_str = obs.split("### CSL-JSON", 1)[1].split("```json", 1)[1].split("```", 1)[0]
            self.assertEqual(json.loads(csl_str)[0]["DOI"], "10.1126/sciadv.adg5135")

    def test_11_scanned_pdf_honest_partial_and_validate_consistency(self) -> None:
        obj = {
            "case_id": "KG-PDF-01",
            "run_status": {"status": "partial", "reason": "pdf_parse_failed_no_text_layer", "anomalies": [{"code": "pdf_parse_failed"}]},
            "nodes": [{"node_id": "n1", "entity_type": "material", "source_id": "P_scan", "paragraph_id": "unreported", "quote": "Title metadata only"}],
            "edges": [],
            "queries": [],
            "sources": [{"source_id": "P_scan"}],
            "uncertainty": [],
            "change_log": [],
        }
        gv = validate_graph.validate(obj["nodes"], obj["edges"], [], {})
        rv = validate_result.validate_result(obj)
        self.assertTrue(gv["ok"], gv["errors"])
        self.assertTrue(rv["ok"], rv["errors"])

    def test_12_end_to_end_bundled_sei_example(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir = SKILL_ROOT / "examples" / "input"
            draft_dir = SKILL_ROOT / "examples" / "draft"
            work_dir.mkdir()
            shutil.copy2(draft_dir / "EXAMPLE_nodes_draft.json", work_dir / "nodes_draft.json")
            shutil.copy2(draft_dir / "EXAMPLE_edges_draft.json", work_dir / "edges_draft.json")
            shutil.copy2(draft_dir / "EXAMPLE_alignment_log.json", work_dir / "alignment_log.json")

            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            p3 = _run_script(
                "run_checks.py",
                [
                    "--input-dir", str(in_dir),
                    "--work-dir", str(work_dir),
                    "--output-dir", str(out_dir),
                    "--case", str(in_dir / "case.json"),
                    "--status", "success",
                    "--reason", "e2e_sei_example",
                ],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            self.assertEqual(res["run_status"]["status"], "success")
            self.assertEqual(res["run_status"]["human_handoff"], "")
            self.assertTrue(res["provenance_verification"]["ok"])
            self.assertEqual(len(res["rejected_edges"]), 1)
            self.assertEqual(len(res["queries"]), 3)
            self.assertTrue(any(q["result_status"] == "unknowable" for q in res["queries"]))
            self.assertTrue(all(len(q.get("supporting_paths") or []) >= 0 for q in res["queries"]))
            for fname in ("result.json", "graph_export.json", "graph_export.graphml", "graph_export.jsonld", "kg_report.md", "kg_obsidian.md"):
                self.assertTrue((out_dir / fname).exists(), f"Missing export: {fname}")
            self.assertTrue(res["verification"]["overall_pass"])
            self.assertEqual(res["run_status"]["case_status"], "complete")

    def test_13_contract_alias_mirroring_verification_ledger_and_material_source_ids(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            work_dir.mkdir()

            case_obj = {
                "case_id": "KG-CONTRACT-13",
                "output_contract": {
                    "type": "object",
                    "properties": {
                        "case_id": {"type": "string"},
                        "entities": {"type": "array"},
                        "relations": {"type": "array"},
                        "query_results": {"type": "array"},
                        "alignments": {"type": "array"},
                        "summary": {"type": "string"},
                        "status": {"type": "string"},
                        "verification": {"type": "object"},
                        "evidence": {"type": "array"},
                    },
                    "required": ["case_id", "entities", "relations", "query_results", "alignments", "summary", "status", "verification", "evidence"],
                },
            }
            (in_dir / "case.json").write_text(json.dumps(case_obj), encoding="utf-8")
            (in_dir / "corpus-manifest.json").write_text(
                json.dumps(
                    {
                        "documents": [
                            {"source_id": "DOC_PRIM", "role": "primary", "title": "Primary Paper", "authors": "A. One", "year": "2024", "doi": "10.1/prim"},
                            {"source_id": "DOC_SEC", "role": "secondary", "title": "Secondary Paper", "authors": "B. Two", "year": "2025", "doi": "10.1/sec"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            # Combined material.json with per-paragraph source_id (must NOT create phantom 'material' source!)
            (in_dir / "material.json").write_text(
                json.dumps(
                    {
                        "paragraphs": [
                            {"source_id": "DOC_PRIM", "paragraph_id": "p1", "text": "Catalyst X achieved 91.2% yield under protocol A."},
                            {"source_id": "DOC_SEC", "paragraph_id": "p1", "text": "Catalyst X achieved 78.5% yield under protocol B."},
                        ]
                    }
                ),
                encoding="utf-8",
            )

            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            chk = common.read_json(work_dir / "contract_checklist.json")
            self.assertIn("entities", [d["key"] for d in chk["output_contract_details"]])
            self.assertFalse(chk["has_pdf"])

            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            pmap = common.read_json(work_dir / "paragraph_map.json")
            self.assertEqual(sorted(pmap["sources"]), ["DOC_PRIM", "DOC_SEC"])
            self.assertNotIn("material", pmap["sources"])

            # Draft nodes WITHOUT source_metadata (must hydrate strictly per source_id) + shorthand edge keys
            common.write_json(
                work_dir / "nodes_draft.json",
                {
                    "nodes": [
                        {
                            "id": "n1",
                            "type": "material",
                            "label": "Catalyst X",
                            "source_document_id": "DOC_PRIM",
                            "paragraph_id": "p1",
                            "snippet": "Catalyst X achieved 91.2% yield under protocol A.",
                            "evidence_backed_claim": "Catalyst X achieved 91.2% yield under protocol A.",
                            "claim_scope": {"protocol": "protocol A"},
                            "confidence": "reported",
                        },
                        {
                            "id": "n2",
                            "type": "material",
                            "label": "Catalyst X",
                            "source_document_id": "DOC_SEC",
                            "paragraph_id": "p1",
                            "snippet": "Catalyst X achieved 78.5% yield under protocol B.",
                            "evidence_backed_claim": "Catalyst X achieved 78.5% yield under protocol B.",
                            "claim_scope": {"protocol": "protocol B"},
                            "confidence": "reported",
                        },
                    ]
                },
            )
            common.write_json(
                work_dir / "edges_draft.json",
                {
                    "edges": [
                        {
                            "id": "e1",
                            "from": "n1",
                            "to": "n2",
                            "predicate": "compares",
                            "source_id": "DOC_SEC",
                            "paragraph_id": "p1",
                            "quote": "Catalyst X achieved 78.5% yield under protocol B.",
                            "evidence_strength": "direct_evidence",
                            "confidence": "reported",
                        }
                    ]
                },
            )
            common.write_json(
                work_dir / "alignment_log.json",
                {
                    "alignment_log": [
                        {
                            "alignment_id": "a1",
                            "decision": "not_merged",
                            "left_node_id": "n1",
                            "right_node_id": "n2",
                            "left_surface": "Catalyst X",
                            "right_surface": "Catalyst X",
                            "rationale": "Different protocols A vs B across two papers.",
                        }
                    ]
                },
            )
            # Only 1 Agent-authored query -> run_checks MUST preserve it AND supplement to >=3!
            common.write_json(
                work_dir / "query_results.json",
                {
                    "queries": [
                        {
                            "query_id": "Q1",
                            "question": "Why are the two Catalyst X nodes kept separate?",
                            "result_status": "answered",
                            "answer_summary": "DOC_PRIM uses protocol A (91.2%) while DOC_SEC uses protocol B (78.5%), so they are logged as not_merged.",
                            "subgraph_node_ids": ["n1", "n2"],
                            "subgraph_edge_ids": ["e1"],
                            "evidence": [{"source_id": "DOC_PRIM", "paragraph_id": "p1", "quote": "Catalyst X achieved 91.2% yield under protocol A."}],
                            "unknowns": [],
                        }
                    ]
                },
            )

            p3 = _run_script(
                "run_checks.py",
                ["--input-dir", str(in_dir), "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--case", str(in_dir / "case.json")],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            # Strict per-source metadata hydration without cross-paper leak
            n_by_id = {n["node_id"]: n for n in res["nodes"]}
            self.assertEqual(n_by_id["n1"]["source_metadata"]["identifier"], "10.1/prim")
            self.assertEqual(n_by_id["n2"]["source_metadata"]["identifier"], "10.1/sec")
            # All 9 official alias keys populated!
            ocp = res["output_contract_passthrough"]
            self.assertTrue(ocp["all_keys_populated"], f"Empty keys: {ocp['empty_or_null_keys']}")
            self.assertEqual(len(res["entities"]), 2)
            self.assertEqual(len(res["relations"]), 1)
            self.assertGreaterEqual(len(res["query_results"]), 3)
            self.assertEqual(res["query_results"][0]["query_id"], "Q1")
            self.assertEqual(res["status"], "success")
            self.assertTrue(len(res["summary"]) > 20)
            # Decoupled parse_status / case_status + 8-point verification ledger
            self.assertEqual(res["run_status"]["parse_status"], "ok")
            self.assertEqual(res["run_status"]["case_status"], "complete")
            self.assertTrue(res["verification"]["overall_pass"])
            self.assertEqual(res["verification"]["passed_count"], 8)
            rep_md = (out_dir / "kg_report.md").read_text(encoding="utf-8")
            self.assertIn("Automated Verification Ledger (`8/8` passed)", rep_md)
            self.assertIn("## 8. Incremental Update & ID Preservation Log", rep_md)
            self.assertIn("incremental_update_log", res)

    def test_14_empty_shard_dir_no_wipe_xml_crosscheck_and_multihop_bfs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            # Explicitly reproduce Bug #1: empty /app/work/nodes and /app/work/edges dirs MUST NOT wipe drafts!
            (work_dir / "nodes").mkdir(parents=True)
            (work_dir / "edges").mkdir(parents=True)

            (in_dir / "case.json").write_text(json.dumps({"case_id": "KG-BUGFIX-14"}), encoding="utf-8")
            (in_dir / "corpus-manifest.json").write_text(
                json.dumps(
                    {
                        "documents": [
                            {"source_id": "P1", "role": "primary", "title": "Paper One", "authors": "A. Author", "year": "2024", "doi": "10.1/p1"},
                            {"source_id": "P2", "role": "secondary", "title": "Paper Two", "authors": "B. Author", "year": "2025", "doi": "10.1/p2"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (in_dir / "primary-material.json").write_text(
                json.dumps({"source_id": "P1", "paragraphs": [{"paragraph_id": "p1", "text": "Method M1 measures Metric K at 92% accuracy, supporting Conclusion C1."}]}),
                encoding="utf-8",
            )
            (in_dir / "secondary-publisher.xml").write_text(
                '<article><article-meta><article-id pub-id-type="doi">https://doi.org/10.1/p2</article-id></article-meta>'
                '<body><sec><title>Results</title><p id="s1">Electrolyte LiClO<sub>4</sub> reached 10<sup>-3</sup> S/cm.</p></sec></body></article>',
                encoding="utf-8",
            )

            p1 = _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p1.returncode, 0, p1.stderr)
            p2 = _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertTrue((work_dir / "corpus_outline.md").exists())
            self.assertTrue((work_dir / "xml_crosscheck.json").exists())
            xcc = common.read_json(work_dir / "xml_crosscheck.json")
            self.assertGreaterEqual(xcc["total_formula_or_script_items"], 1)

            # Write drafts while empty nodes/ and edges/ dirs exist!
            common.write_json(
                work_dir / "nodes_draft.json",
                {
                    "nodes": [
                        {"node_id": "n_m1", "entity_type": "method", "surface_form": "Method M1", "source_id": "P1", "paragraph_id": "p1", "quote": "Method M1 measures Metric K", "evidence_backed_claim": "Method M1 measures Metric K.", "confidence": "reported"},
                        {"node_id": "n_k", "entity_type": "metric", "surface_form": "Metric K", "source_id": "P1", "paragraph_id": "p1", "quote": "Metric K at 92% accuracy", "evidence_backed_claim": "Metric K reached 92% accuracy.", "confidence": "reported"},
                        {"node_id": "n_c1", "entity_type": "conclusion", "surface_form": "Conclusion C1", "source_id": "P1", "paragraph_id": "p1", "quote": "supporting Conclusion C1.", "evidence_backed_claim": "Metric K supports Conclusion C1.", "confidence": "reported"},
                        {"node_id": "n_p2", "entity_type": "material", "surface_form": "LiClO4", "source_id": "P2", "paragraph_id": "s1", "quote": "Electrolyte LiClO4 reached", "evidence_backed_claim": "LiClO4 electrolyte tested.", "confidence": "reported"},
                    ]
                },
            )
            common.write_json(
                work_dir / "edges_draft.json",
                {
                    "edges": [
                        {"edge_id": "e1", "subject_id": "n_m1", "object_id": "n_k", "relation_type": "measures", "source_id": "P1", "paragraph_id": "p1", "quote": "Method M1 measures Metric K", "evidence_strength": "direct_evidence", "confidence": "reported"},
                        {"edge_id": "e2", "subject_id": "n_k", "object_id": "n_c1", "relation_type": "supports", "source_id": "P1", "paragraph_id": "p1", "quote": "supporting Conclusion C1.", "evidence_strength": "direct_evidence", "confidence": "reported"},
                    ]
                },
            )
            common.write_json(
                work_dir / "query_results.json",
                {
                    "queries": [
                        {
                            "query_id": "Q1",
                            "question": "How does Method M1 connect to Conclusion C1?",
                            "result_status": "partially_answered",
                            "answer_summary": "Method M1 measures Metric K (92%), which directly supports Conclusion C1.",
                            "subgraph_node_ids": ["n_m1", "n_c1", "NON_EXISTENT_ID"],
                            "subgraph_edge_ids": ["e1", "e2"],
                            "evidence": [{"source_id": "P1", "paragraph_id": "p1", "quote": "Method M1 measures Metric K at 92% accuracy, supporting Conclusion C1."}],
                            "unknowns": [],
                        }
                    ]
                },
            )

            p3 = _run_script(
                "run_checks.py",
                ["--input-dir", str(in_dir), "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--case", str(in_dir / "case.json")],
            )
            self.assertEqual(p3.returncode, 0, f"{p3.stdout}\n{p3.stderr}")
            res = common.read_json(out_dir / "result.json")
            # Nodes & edges MUST NOT have been wiped by empty nodes/ edges/ directories!
            self.assertEqual(len(res["nodes"]), 4)
            self.assertEqual(len(res["edges"]), 2)
            # Dangling subgraph node pruned & status normalized ('partially_answered' -> 'partial')
            q1 = res["queries"][0]
            self.assertEqual(q1["result_status"], "partial")
            self.assertNotIn("NON_EXISTENT_ID", q1["subgraph_node_ids"])
            # True 2-hop BFS supporting path discovered (n_m1 -> n_k -> n_c1)!
            self.assertTrue(any(sp.get("hops") == 2 for sp in q1["supporting_paths"]), q1["supporting_paths"])
            # XML cross-check & incremental update log embedded in result.json & kg_report.md
            self.assertIn("xml_crosscheck_report", res)
            self.assertIn("incremental_update_log", res)
            rep_md = (out_dir / "kg_report.md").read_text(encoding="utf-8")
            self.assertIn("JATS XML Formula / Subscript", rep_md)
            self.assertIn("## 4. Conditional Claim Nodes & Attribution Table", rep_md)

    def test_15_pass2_p0_regressions(self) -> None:
        # 1. Chemical formulas & negation/boundary-safe canonicalize_relation
        self.assertEqual(common.canonical_term("Si 3 N 4"), common.canonical_term("Si3N4"))
        self.assertEqual(common.canonical_term("Li 2 CO 3"), common.canonical_term("Li2CO3"))
        self.assertEqual(common.canonical_term("Li 2 O"), common.canonical_term("Li2O"))
        rel_exc, _ = common.canonicalize_relation("excites")
        self.assertNotEqual(rel_exc, "background_cites")
        rel_neg, _ = common.canonicalize_relation("does_not_confirm")
        self.assertNotEqual(rel_neg, "supports")
        self.assertIn("reports", common.load_relation_types())

        # 2. Numeric verification: "1 M LiClO4", "5 h", "two methods" MUST NOT trigger false errors
        pmap = {
            "by_document": {
                "P1": {
                    "p1": {
                        "text": "The 1 mol/L LiClO4 electrolyte ran for 5 hours comparing Method A and Method B in 3D tomography.",
                        "section": "Methods",
                        "modality": "text",
                    }
                }
            }
        }
        nodes_num = [
            {
                "node_id": "n_ok",
                "source_id": "P1",
                "paragraph_id": "p1",
                "quote": "1 mol/L LiClO4 electrolyte ran for 5 hours",
                "evidence_backed_claim": "Compares two methods in 1 M LiClO4 for 5 h with 3D imaging.",
                "confidence": "reported",
                "statement_type": "own_finding",
            }
        ]
        pv = verify_provenance.verify(nodes_num, [], pmap)
        self.assertTrue(pv["ok"], pv["issues"])

        # 3. Comparability gate: zero-condition cross-paper outperforms rejected; same-condition Method_A vs Method_B allowed
        nodes_g = [
            {"node_id": "m1", "entity_type": "method", "surface_form": "Method A", "source_id": "P1", "claim_scope": {"dataset_version": "DS1", "metric": "F1"}},
            {"node_id": "m2", "entity_type": "method", "surface_form": "Method B", "source_id": "P2", "claim_scope": {"dataset_version": "DS1", "metric": "F1"}},
            {"node_id": "z1", "entity_type": "method", "surface_form": "Zero A", "source_id": "P3", "claim_scope": {}},
            {"node_id": "z2", "entity_type": "method", "surface_form": "Zero B", "source_id": "P4", "claim_scope": {}},
        ]
        edges_g = [
            {"edge_id": "e_same", "subject_id": "m1", "object_id": "m2", "relation_type": "outperforms", "required_gate_dimensions": ["dataset_version", "metric", "protocol"]},
            {"edge_id": "e_zero", "subject_id": "z1", "object_id": "z2", "relation_type": "outperforms", "required_gate_dimensions": ["dataset_version", "metric"]},
        ]
        nbi = {n["node_id"]: n for n in nodes_g}
        profs = comparability_gate.collect_condition_profiles(nodes_g, edges_g)
        rows = {r["edge_id"]: r for r in comparability_gate.evaluate_candidate_edges(edges_g, profs, ["dataset_version", "metric", "protocol"], nbi)}
        self.assertEqual(rows["e_same"]["status"], "comparable")
        self.assertFalse(rows["e_same"]["illegal_if_kept_as_stated"])
        self.assertEqual(rows["e_zero"]["status"], "unreported")
        self.assertTrue(rows["e_zero"]["illegal_if_kept_as_stated"])

        # 4. End-to-end XML table cell spacing, XML markup retention over longer JSON, Step 1 -> Step 4 -> Step 5 mirror refresh + exports contract + within-paper vs cross-paper alignment summary
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "input"
            work_dir = Path(td) / "work"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "KG-P2-15",
                        "output_contract": {
                            "type": "object",
                            "properties": {
                                "case_id": {"type": "string"},
                                "entities": {"type": "array"},
                                "status": {"type": "string"},
                                "exports": {"type": "object"},
                                "conflicts": {"type": "array"},
                            },
                            "required": ["case_id", "entities", "status", "exports", "conflicts"],
                        },
                    }
                ),
                encoding="utf-8",
            )
            (in_dir / "corpus-manifest.json").write_text(
                json.dumps(
                    {
                        "documents": [
                            {"source_id": "DOC1", "role": "primary", "title": "Paper 1", "authors": ["A. One", "B. Two"], "year": "2025", "doi": "10.1/d1"},
                            {"source_id": "DOC2", "role": "secondary", "title": "Paper 2", "authors": ["C. Three"], "year": "2026", "doi": "10.1/d2"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (in_dir / "primary-material.json").write_text(
                json.dumps({"source_id": "DOC1", "paragraphs": [{"paragraph_id": "p1", "text": "Solid-electrolyte interphase (SEI) formed in 1 M LiPF 6 electrolyte."}]}),
                encoding="utf-8",
            )
            (in_dir / "secondary-material.json").write_text(
                json.dumps({"source_id": "DOC2", "paragraphs": [{"paragraph_id": "s1", "text": "We tested 1 M LiPF 6 with a silicon electrode."}]}),
                encoding="utf-8",
            )
            (in_dir / "secondary-publisher.xml").write_text(
                '<article><article-meta><article-id pub-id-type="doi">10.1/d2</article-id></article-meta>'
                '<body><sec><title>Results</title><p id="s1">We tested 1 M LiPF<sub>6</sub> with a silicon electrode.</p>'
                '<table-wrap id="tab1"><label>Table 1</label><table><tr><td>92.4</td><td>88.1</td></tr></table></table-wrap>'
                '</sec></body><sub-article><front-stub><article-id pub-id-type="doi">10.1/peer-review</article-id></front-stub></sub-article></article>',
                encoding="utf-8",
            )
            _run_script("discover_input.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            _run_script("segment_paragraphs.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir)])
            pmap2 = common.read_json(work_dir / "paragraph_map.json")
            # Table cells MUST be separated by " | ", not concatenated into "92.488.1"
            self.assertIn("92.4 | 88.1", pmap2["by_document"]["DOC2"]["tab1"]["text"])
            # XML markup preserved even though linearized JSON "1 M LiPF 6" is 1 char longer than "1 M LiPF6"
            self.assertTrue(pmap2["by_document"]["DOC2"]["s1"].get("xml_markup_tokens"))

            # Step 1 partial stub sets status="partial"
            _run_script("assemble_result.py", ["--case", str(in_dir / "case.json"), "--input-dir", str(in_dir), "--partial", "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--no-export"])
            stub = common.read_json(out_dir / "result.json")
            self.assertEqual(stub["status"], "partial")

            # Step 4 with 2 nodes (within-paper alias pair) -> collapsed to 1 + DOC2 node
            common.write_json(
                work_dir / "nodes_draft.json",
                {
                    "nodes": [
                        {"node_id": "n1", "entity_type": "material", "surface_form": "solid-electrolyte interphase", "source_id": "DOC1", "paragraph_id": "p1", "quote": "Solid-electrolyte interphase (SEI) formed", "evidence_backed_claim": "SEI formed.", "confidence": "reported"},
                        {"node_id": "n1b", "entity_type": "material", "surface_form": "SEI", "source_id": "DOC1", "paragraph_id": "p1", "quote": "Solid-electrolyte interphase (SEI) formed", "evidence_backed_claim": "SEI formed.", "confidence": "reported"},
                        {"node_id": "n2", "entity_type": "material", "surface_form": "LiPF6", "source_id": "DOC2", "paragraph_id": "s1", "quote": "We tested 1 M LiPF 6", "evidence_backed_claim": "Tested 1 M LiPF6.", "confidence": "reported"},
                    ]
                },
            )
            common.write_json(
                work_dir / "edges_draft.json",
                {"edges": [{"edge_id": "e1", "subject_id": "n1b", "object_id": "n2", "relation_type": "compares", "source_id": "DOC2", "paragraph_id": "s1", "quote": "We tested 1 M LiPF 6", "evidence_strength": "direct_evidence", "confidence": "reported"}]},
            )
            p4 = _run_script("run_checks.py", ["--input-dir", str(in_dir), "--work-dir", str(work_dir), "--output-dir", str(out_dir), "--case", str(in_dir / "case.json"), "--status", "success"])
            self.assertEqual(p4.returncode, 0, f"{p4.stdout}\n{p4.stderr}")
            res = common.read_json(out_dir / "result.json")
            # Step 1 status="partial" MUST have refreshed to "success" under --merge-existing!
            self.assertEqual(res["status"], "success")
            # exports contract key populated AND verification check #1 passed!
            self.assertTrue(res["verification"]["overall_pass"], res["verification"])
            self.assertEqual(res["run_status"]["case_status"], "complete")
            # Within-paper alias merge MUST NOT be counted as cross-paper merge!
            inc = res["incremental_update_log"]
            self.assertEqual(inc["cross_paper_alignment_summary"]["merged"], 0, inc)
            self.assertGreaterEqual(inc["within_paper_alignment_summary"]["merged"], 1, inc)
            # Alias intent catches "abbreviation"
            self.assertEqual(query_graph.classify_intent("Is SEI an abbreviation of solid-electrolyte interphase?"), "alias")


if __name__ == "__main__":
    unittest.main(verbosity=2)
