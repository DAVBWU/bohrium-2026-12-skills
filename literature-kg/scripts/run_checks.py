#!/usr/bin/env python3
"""One-command KG pipeline: [assist_authoring] -> resolve_entities -> comparability_gate -> verify_provenance -> validate_graph -> evolution/conflicts -> query_graph -> assemble/export -> validate_result."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from common import default_input_dir, default_output_dir, default_work_dir, ensure_dir, skill_root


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


def main() -> int:
    ap = argparse.ArgumentParser(description="Run full literature KG resolution, gating, provenance, query, export, and validation pipeline")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--notes", type=Path, default=None, help="Optional compact reading notes JSON expanded via assist_authoring.py")
    ap.add_argument("--queries-file", type=Path, default=None)
    ap.add_argument("--extra-fields", type=Path, default=None)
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
    if args.extra_fields and args.extra_fields.exists():
        asm_args.extend(["--extra-fields", str(args.extra_fields)])
    stages.append(_run("assemble_result.py", asm_args))

    stages.append(_run("validate_result.py", ["--work-dir", str(args.work_dir), "--output-dir", str(args.output_dir)]))

    ok = all(s["returncode"] == 0 for s in stages)
    print(json.dumps({"ok": ok, "stages": stages}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
