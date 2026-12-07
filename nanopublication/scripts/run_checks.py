#!/usr/bin/env python3
"""One-command pipeline runner: quality_check -> verify_provenance -> dedup_merge -> assemble (+export) -> validate."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from common import default_output_dir, default_work_dir, ensure_dir, skill_root


def _run_py(script_name: str, argv: List[str]) -> Dict[str, Any]:
    script = skill_root() / "scripts" / script_name
    proc = subprocess.run(
        [sys.executable, "-B", str(script), *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out_text = (proc.stdout or "").strip()
    parsed: Any = None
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
    ap = argparse.ArgumentParser(description="Run full nanopub quality, provenance, dedup, assembly, export & validation pipeline")
    ap.add_argument("--nanopubs", type=Path, required=True, help="Draft nanopubs JSON file or shard directory")
    ap.add_argument("--case", type=Path, default=None, help="case.json / workorder path")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--extra-fields", type=Path, default=None, help="Optional JSON dict of custom output_contract keys")
    ap.add_argument("--anomalies-json", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--status", default=None, choices=["success", "partial", "unknowable", "refused"])
    ap.add_argument("--reason", default="")
    ap.add_argument("--human-handoff", default="")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    stages: List[Dict[str, Any]] = []

    # 1. Quality checks (+ content_hash)
    stages.append(
        _run_py(
            "quality_check.py",
            ["--nanopubs", str(args.nanopubs), "--work-dir", str(args.work_dir)],
        )
    )
    checked_path = args.work_dir / "nanopubs_quality_checked.json"

    # 2. Provenance & numeric grounding verification
    pmap = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    prov_path = args.work_dir / "provenance_verification.json"
    if pmap.exists() and checked_path.exists():
        stages.append(
            _run_py(
                "verify_provenance.py",
                ["--nanopubs", str(checked_path), "--paragraph-map", str(pmap), "--work-dir", str(args.work_dir)],
            )
        )

    # 3. Near-duplicate grouping
    if checked_path.exists():
        stages.append(
            _run_py(
                "dedup_merge.py",
                ["--nanopubs", str(checked_path), "--work-dir", str(args.work_dir)],
            )
        )
    dedup_path = args.work_dir / "dedup_groups.json"

    # 4. Assemble result.json + export JSON-LD / TriG / Markdown / CSV
    asm_args = [
        "--work-dir",
        str(args.work_dir),
        "--output-dir",
        str(args.output_dir),
        "--nanopubs",
        str(checked_path if checked_path.exists() else args.nanopubs),
        "--merge-existing",
    ]
    if args.case:
        asm_args.extend(["--case", str(args.case)])
    if dedup_path.exists():
        asm_args.extend(["--dedup", str(dedup_path)])
    if prov_path.exists():
        asm_args.extend(["--provenance", str(prov_path)])
    if args.extra_fields and args.extra_fields.exists():
        asm_args.extend(["--extra-fields", str(args.extra_fields)])
    if args.anomalies_json and args.anomalies_json.exists():
        asm_args.extend(["--anomalies-json", str(args.anomalies_json)])
    if args.status:
        asm_args.extend(["--status", args.status])
    if args.reason:
        asm_args.extend(["--reason", args.reason])
    if args.human_handoff:
        asm_args.extend(["--human-handoff", args.human_handoff])
    stages.append(_run_py("assemble_result.py", asm_args))

    # 5. Structural + JSON-LD validation
    stages.append(
        _run_py(
            "validate_result.py",
            ["--result", str(args.output_dir / "result.json"), "--work-dir", str(args.work_dir)],
        )
    )

    all_ok = all(s["returncode"] == 0 for s in stages)
    print(json.dumps({"ok": all_ok, "stages": stages}, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
