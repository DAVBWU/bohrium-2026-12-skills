#!/usr/bin/env python3
"""One-command pipeline accelerator: gates + provenance verification + consensus validation + assembly + reports.

Saves Agent turns under Harbor's 64-request budget by running all deterministic stages in a single call.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from common import default_output_dir, default_work_dir, ensure_dir, read_json, skill_root


def _run_py(script_name: str, argv: List[str]) -> Dict[str, Any]:
    script = skill_root() / "scripts" / script_name
    cmd = [sys.executable, "-B", str(script), *argv]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    parsed: Any = None
    out_text = (proc.stdout or "").strip()
    if out_text:
        try:
            parsed = json.loads(out_text.splitlines()[-1])
        except Exception:  # noqa: BLE001
            parsed = out_text
    return {
        "script": script_name,
        "returncode": proc.returncode,
        "stdout": parsed,
        "stderr": (proc.stderr or "").strip() or None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run full deterministic verification & assembly pipeline in one call")
    ap.add_argument("--extractions", type=Path, required=True, help="Extractions JSON file or shard directory")
    ap.add_argument("--workorder", type=Path, default=None)
    ap.add_argument("--consensus", type=Path, default=None, help="Optional consensus_draft.json")
    ap.add_argument("--synthesis", type=Path, default=None, help="Optional proposed_pools.json for anti-pooling check")
    ap.add_argument("--extra-fields", type=Path, default=None, help="Optional JSON dict for custom output_contract keys")
    ap.add_argument("--uncertainties", type=Path, default=None, help="Optional JSON list of extra scientific uncertainties")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--case-id", default=None, help="Optional case_id override when no workorder exists")
    ap.add_argument("--status", default=None, choices=["success", "partial", "unknowable", "refused"])
    ap.add_argument("--reason", default="")
    ap.add_argument("--synthesis-notes", default="")
    ap.add_argument("--auto-fix", action="store_true", help="Pass --auto-fix to validate_consensus.py")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    stages: List[Dict[str, Any]] = []

    # 1. Comparability gates + conflict attribution + anti-pooling
    gate_args = ["--extractions", str(args.extractions), "--work-dir", str(args.work_dir)]
    if args.workorder:
        gate_args.extend(["--workorder", str(args.workorder)])
    if args.synthesis:
        gate_args.extend(["--synthesis", str(args.synthesis)])
    stages.append(_run_py("comparability_gate.py", gate_args))
    gates_path = args.work_dir / "comparability_gates.json"

    # 2. Deterministic provenance & numeric grounding verification
    pmap = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    prov_path = args.work_dir / "provenance_verification.json"
    if pmap.exists():
        prov_args = [
            "--extractions",
            str(args.extractions),
            "--paragraph-map",
            str(pmap),
            "--work-dir",
            str(args.work_dir),
        ]
        if args.consensus and args.consensus.exists():
            prov_args.extend(["--consensus", str(args.consensus)])
        stages.append(_run_py("verify_provenance.py", prov_args))

    # 3. Conditional consensus validation (if consensus draft provided)
    val_path = args.work_dir / "consensus_validation.json"
    if args.consensus and args.consensus.exists() and gates_path.exists():
        val_args = [
            "--consensus",
            str(args.consensus),
            "--gates",
            str(gates_path),
            "--work-dir",
            str(args.work_dir),
        ]
        if args.workorder:
            val_args.extend(["--workorder", str(args.workorder)])
        if args.auto_fix:
            val_args.append("--auto-fix")
        stages.append(_run_py("validate_consensus.py", val_args))

    # 4. Assemble final result.json + render comparison_report.md + comparison_matrix.csv
    asm_args = [
        "--work-dir",
        str(args.work_dir),
        "--output-dir",
        str(args.output_dir),
        "--matrix",
        str(args.extractions),
        "--merge-existing",
    ]
    if args.workorder:
        asm_args.extend(["--workorder", str(args.workorder)])
    if gates_path.exists():
        asm_args.extend(["--gates", str(gates_path)])
    if val_path.exists():
        asm_args.extend(["--consensus", str(val_path)])
    elif args.consensus and args.consensus.exists():
        asm_args.extend(["--consensus", str(args.consensus)])
    if prov_path.exists():
        asm_args.extend(["--provenance", str(prov_path)])
    extra_p = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (args.work_dir / "contract_fields.json" if (args.work_dir / "contract_fields.json").exists() else None)
    if extra_p:
        asm_args.extend(["--extra-fields", str(extra_p)])
    if args.uncertainties and args.uncertainties.exists():
        asm_args.extend(["--uncertainties", str(args.uncertainties)])
    if args.case_id:
        asm_args.extend(["--case-id", args.case_id])
    if args.status:
        asm_args.extend(["--status", args.status])
    if args.reason:
        asm_args.extend(["--reason", args.reason])
    if args.synthesis_notes:
        asm_args.extend(["--synthesis-notes", args.synthesis_notes])
    stages.append(_run_py("assemble_result.py", asm_args))

    all_ok = all(s["returncode"] == 0 for s in stages)
    summary = {"ok": all_ok, "stages": stages}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
