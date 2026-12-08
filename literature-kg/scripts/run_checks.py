#!/usr/bin/env python3
"""One-command KG pipeline: [assist_authoring] -> resolve_entities -> comparability_gate -> verify_provenance -> validate_graph -> evolution/conflicts -> query_graph (or preserve Agent-authored queries) -> assemble/export -> validate_result."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from common import default_input_dir, default_output_dir, default_work_dir, ensure_dir, load_list_any, normalize_str, read_json, skill_root, write_json
from query_graph import build_supporting_paths, run_queries, synthesize_fallback_queries


def _run(script: str, argv: List[str]) -> Dict[str, Any]:
    path = skill_root() / "scripts" / script
    proc = subprocess.run([sys.executable, "-B", str(path), *argv], capture_output=True, text=True, encoding="utf-8", errors="replace")
    txt = (proc.stdout or "").strip()
    parsed: Any = txt
    if txt:
        try:
            parsed = json.loads(txt.splitlines()[-1])
        except Exception:
            parsed = txt
    return {"script": script, "returncode": proc.returncode, "stdout": parsed, "stderr": (proc.stderr or "").strip() or None}


def _enrich_existing_queries(work_dir: Path, input_dir: Path) -> bool:
    """Preserve substantive Agent-authored queries in query_results.json, enrich supporting_paths, and supplement up to >=3 if needed."""
    qp = work_dir / "query_results.json"
    if not qp.exists():
        return False
    try:
        qobj = read_json(qp)
    except Exception:
        return False
    qlist = qobj.get("queries") if isinstance(qobj, dict) else (qobj if isinstance(qobj, list) else [])
    if not isinstance(qlist, list) or not qlist:
        return False
    valid_q = [q for q in qlist if isinstance(q, dict) and str(q.get("answer_summary") or "").strip()]
    if not valid_q:
        return False
    nodes, _ = load_list_any(work_dir / "nodes_draft.json", "nodes")
    ep = work_dir / "edges_gated.json" if (work_dir / "edges_gated.json").exists() else work_dir / "edges_draft.json"
    edges, _ = load_list_any(ep, "edges")
    align, _ = load_list_any(work_dir / "alignment_log.json", "alignment_log")
    gate_obj = read_json(work_dir / "gate_table.json") if (work_dir / "gate_table.json").exists() else {}
    im = read_json(work_dir / "input_manifest.json") if (work_dir / "input_manifest.json").exists() else {}
    sources = im.get("authoritative_documents") or [] if isinstance(im, dict) else []

    for q in valid_q:
        if not q.get("supporting_paths"):
            q["supporting_paths"] = build_supporting_paths(
                q.get("subgraph_node_ids") or [],
                q.get("subgraph_edge_ids") or [],
                nodes,
                edges,
            )

    # If Agent wrote 1-2 great queries, supplement with fallback queries to reach >=3 (including unknowable boundary)
    if len(valid_q) < 3 and nodes:
        existing_ids = {str(q.get("query_id") or "") for q in valid_q}
        fallback_specs = synthesize_fallback_queries(nodes, edges, align, gate_obj)
        fallback_ans = run_queries(fallback_specs, nodes, edges, align, gate_obj, sources)
        has_unk = any(normalize_str(q.get("result_status")) == "unknowable" for q in valid_q)
        # Prioritize an unknowable boundary query first if missing
        fallback_ans.sort(key=lambda x: (0 if (not has_unk and normalize_str(x.get("result_status")) == "unknowable") else 1))
        for fq in fallback_ans:
            if len(valid_q) >= 3:
                break
            fq_id = str(fq.get("query_id") or f"Q{len(valid_q) + 1}")
            if fq_id in existing_ids:
                fq["query_id"] = f"Q_SUPP_{len(valid_q) + 1}"
            valid_q.append(fq)
            existing_ids.add(str(fq["query_id"]))

    write_json(qp, {"queries": valid_q, "query_source": "agent_authored_enriched"})
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Run full literature KG resolution, gating, provenance, query, export, and validation pipeline")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--notes", type=Path, default=None, help="Optional compact reading notes JSON expanded via assist_authoring.py")
    ap.add_argument("--queries-file", type=Path, default=None)
    ap.add_argument("--force-query", action="store_true", help="Re-run query_graph.py even if Agent-authored query_results.json already exists")
    ap.add_argument("--extra-fields", type=Path, default=None)
    ap.add_argument("--case-id", type=str, default="")
    ap.add_argument("--retracted-source", action="append", default=[])
    ap.add_argument("--status", default="success", choices=["success", "partial", "unknowable", "refused"])
    ap.add_argument("--reason", default="graph_built_with_queries")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    stages: List[Dict[str, Any]] = []

    if args.notes and args.notes.exists():
        aa = ["--notes", str(args.notes), "--work-dir", str(args.work_dir)]
        if args.case:
            aa.extend(["--case", str(args.case)])
        stages.append(_run("assist_authoring.py", aa))

    stages.append(_run("resolve_entities.py", ["--work-dir", str(args.work_dir)]))

    cg_args = ["--work-dir", str(args.work_dir)]
    if args.case:
        cg_args.extend(["--case", str(args.case)])
    stages.append(_run("comparability_gate.py", cg_args))

    if (args.work_dir / "paragraph_map.json").exists():
        stages.append(_run("verify_provenance.py", ["--work-dir", str(args.work_dir)]))

    stages.append(_run("validate_graph.py", ["--work-dir", str(args.work_dir)]))

    inc_args = ["--work-dir", str(args.work_dir)]
    for rs in args.retracted_source or []:
        inc_args.extend(["--retracted-source", rs])
    stages.append(_run("incremental_update.py", inc_args))

    if not args.force_query and not args.queries_file and _enrich_existing_queries(args.work_dir, args.input_dir):
        stages.append({"script": "query_graph.py", "returncode": 0, "stdout": {"preserved_agent_queries": True}, "stderr": None})
    else:
        qg_args = ["--work-dir", str(args.work_dir), "--input-dir", str(args.input_dir)]
        if args.queries_file and args.queries_file.exists():
            qg_args.extend(["--queries-file", str(args.queries_file)])
        stages.append(_run("query_graph.py", qg_args))

    asm_args = [
        "--work-dir", str(args.work_dir),
        "--output-dir", str(args.output_dir),
        "--input-dir", str(args.input_dir),
        "--merge-existing",
        "--status", args.status,
        "--reason", args.reason,
    ]
    if args.case:
        asm_args.extend(["--case", str(args.case)])
    if args.case_id:
        asm_args.extend(["--case-id", args.case_id])
    extra_p = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (args.work_dir / "contract_fields.json" if (args.work_dir / "contract_fields.json").exists() else None)
    if extra_p:
        asm_args.extend(["--extra-fields", str(extra_p)])
    stages.append(_run("assemble_result.py", asm_args))

    stages.append(_run("validate_result.py", ["--work-dir", str(args.work_dir), "--output-dir", str(args.output_dir)]))

    ok = all(s["returncode"] == 0 for s in stages)
    print(json.dumps({"ok": ok, "stages": stages}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
