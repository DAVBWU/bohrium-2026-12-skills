#!/usr/bin/env python3
"""One-command pipeline runner: [assist_authoring] -> quality_check -> verify_provenance -> evidence_prover -> dedup -> argument_graph -> assemble/Trusty-URI export -> validate."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from common import default_output_dir, default_work_dir, ensure_dir, skill_root


def _run_py(script_name: str, argv: List[str], timeout_sec: int = 60) -> Dict[str, Any]:
    script = skill_root() / "scripts" / script_name
    try:
        proc = subprocess.run(
            [sys.executable, "-B", str(script), *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "script": script_name,
            "returncode": 124,
            "stdout": None,
            "stderr": f"Subprocess timed out after {timeout_sec}s: {exc}",
        }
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
    ap = argparse.ArgumentParser(description="Run full nanopub verification, graph, export & validation pipeline")
    ap.add_argument("--nanopubs", type=Path, default=None, help="Draft nanopubs JSON file or shard directory")
    ap.add_argument("--notes", type=Path, default=None, help="Optional compact reading notes JSON (expanded via assist_authoring.py)")
    ap.add_argument("--case", type=Path, default=None, help="case.json / workorder path")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--extra-fields", type=Path, default=None)
    ap.add_argument("--case-id", default="", help="Optional case_id override when only task.md exists")
    ap.add_argument("--anomalies-json", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--status", default=None, choices=["success", "partial", "unknowable", "refused"])
    ap.add_argument("--reason", default="")
    ap.add_argument("--human-handoff", default="")
    ap.add_argument("--portable-paths", action="store_true", help="Store basename-only export_paths")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    if not args.nanopubs and not args.notes:
        raise SystemExit("Provide either --nanopubs or --notes")

    stages: List[Dict[str, Any]] = []
    nanopubs_input = args.nanopubs
    if nanopubs_input and nanopubs_input.is_dir() and not any(p.is_file() for p in nanopubs_input.glob("*.json")):
        draft_fallback = args.work_dir / "nanopubs_draft.json"
        if draft_fallback.exists():
            nanopubs_input = draft_fallback

    # 0. Expand compact notes OR run universal draft normalization & source/locator auto-hydration
    # Never abort early before assemble_result.py so result.json is always written with honest status!
    if args.notes and args.notes.exists():
        aa_args = ["--notes", str(args.notes), "--work-dir", str(args.work_dir)]
        if args.case:
            aa_args.extend(["--case", str(args.case)])
        if args.case_id:
            aa_args.extend(["--case-id", args.case_id])
        st0 = _run_py("assist_authoring.py", aa_args)
        stages.append(st0)
        draft_p = args.work_dir / "nanopubs_draft.json"
        if st0["returncode"] == 0 and draft_p.exists():
            nanopubs_input = draft_p
    elif nanopubs_input and nanopubs_input.exists():
        aa_args = ["--normalize", str(nanopubs_input), "--work-dir", str(args.work_dir), "--out-name", "nanopubs_normalized.json"]
        if args.case:
            aa_args.extend(["--case", str(args.case)])
        if args.case_id:
            aa_args.extend(["--case-id", args.case_id])
        st0 = _run_py("assist_authoring.py", aa_args)
        stages.append(st0)
        norm_p = args.work_dir / "nanopubs_normalized.json"
        if st0["returncode"] == 0 and norm_p.exists():
            nanopubs_input = norm_p

    # 0.5 Phase-1 minimal-evidence slicing BEFORE quality_check & verify_provenance so flags, epistemic_profile, char_span, and trust_tier are 100% consistent
    pmap = args.paragraph_map or (args.work_dir / "paragraph_map.json")
    if nanopubs_input and nanopubs_input.exists() and pmap.exists():
        st_sl = _run_py(
            "evidence_prover.py",
            ["--nanopubs", str(nanopubs_input), "--paragraph-map", str(pmap), "--work-dir", str(args.work_dir), "--slice-only"],
        )
        stages.append(st_sl)
        sliced_p = args.work_dir / "nanopubs_sliced.json"
        if st_sl["returncode"] == 0 and sliced_p.exists():
            nanopubs_input = sliced_p

    # 1. Nine independent quality checks + epistemic_profile + content_hash
    checked_path = args.work_dir / "nanopubs_quality_checked.json"
    if nanopubs_input and nanopubs_input.exists():
        st1 = _run_py("quality_check.py", ["--nanopubs", str(nanopubs_input), "--work-dir", str(args.work_dir)])
        stages.append(st1)

    # 2. Provenance verification + char_span + Methods anchors + trust_tier
    prov_path = args.work_dir / "provenance_verification.json"
    if pmap.exists() and checked_path.exists():
        stages.append(
            _run_py(
                "verify_provenance.py",
                ["--nanopubs", str(checked_path), "--paragraph-map", str(pmap), "--work-dir", str(args.work_dir)],
            )
        )

    # 2.5 Phase-2 minimal-sufficiency prover [S,O,#,~] (with live method_anchors) + scope shrinkage + abstract-vs-results audit
    proved_path = args.work_dir / "nanopubs_proved.json"
    active_nps_path = checked_path if checked_path.exists() else nanopubs_input
    if checked_path.exists():
        ep_args = ["--nanopubs", str(checked_path), "--work-dir", str(args.work_dir), "--prove-only"]
        if pmap.exists():
            ep_args.extend(["--paragraph-map", str(pmap)])
        if prov_path.exists():
            ep_args.extend(["--provenance", str(prov_path)])
        st_ep = _run_py("evidence_prover.py", ep_args)
        stages.append(st_ep)
        if st_ep["returncode"] == 0 and proved_path.exists():
            active_nps_path = proved_path

    # 3. Near-duplicate grouping
    if active_nps_path and active_nps_path.exists():
        stages.append(_run_py("dedup_merge.py", ["--nanopubs", str(active_nps_path), "--work-dir", str(args.work_dir)]))
    dedup_path = args.work_dir / "dedup_groups.json"

    # 4. Paper argumentation graph (Mermaid + orphan inferences) & conflict clusters
    graph_path = args.work_dir / "argument_graph.json"
    if active_nps_path and active_nps_path.exists():
        bg_args = ["--nanopubs", str(active_nps_path), "--work-dir", str(args.work_dir)]
        if prov_path.exists():
            bg_args.extend(["--provenance", str(prov_path)])
        if dedup_path.exists():
            bg_args.extend(["--dedup", str(dedup_path)])
        stages.append(_run_py("build_argument_graph.py", bg_args))

    # 5. Assemble result.json + export W3C Trusty-URI JSON-LD, TriG, Markdown report, Obsidian+Zotero, CSV
    asm_args = [
        "--work-dir", str(args.work_dir),
        "--output-dir", str(args.output_dir),
        "--merge-existing",
    ]
    if active_nps_path and active_nps_path.exists():
        asm_args.extend(["--nanopubs", str(active_nps_path)])
    if proved_path.exists():
        asm_args.extend(["--proved", str(proved_path)])
    if args.portable_paths:
        asm_args.append("--portable-paths")
    if args.case:
        asm_args.extend(["--case", str(args.case)])
    if dedup_path.exists():
        asm_args.extend(["--dedup", str(dedup_path)])
    if prov_path.exists():
        asm_args.extend(["--provenance", str(prov_path)])
    if graph_path.exists():
        asm_args.extend(["--graph", str(graph_path)])
    extra_p = args.extra_fields if (args.extra_fields and args.extra_fields.exists()) else (args.work_dir / "contract_fields.json" if (args.work_dir / "contract_fields.json").exists() else None)
    if extra_p:
        asm_args.extend(["--extra-fields", str(extra_p)])
    if args.case_id:
        asm_args.extend(["--case-id", args.case_id])
    if args.anomalies_json and args.anomalies_json.exists():
        asm_args.extend(["--anomalies-json", str(args.anomalies_json)])
    if args.status:
        asm_args.extend(["--status", args.status])
    if args.reason:
        asm_args.extend(["--reason", args.reason])
    if args.human_handoff:
        asm_args.extend(["--human-handoff", args.human_handoff])
    stages.append(_run_py("assemble_result.py", asm_args))

    # 6. Validate result.json + JSON-LD export
    stages.append(_run_py("validate_result.py", ["--result", str(args.output_dir / "result.json"), "--work-dir", str(args.work_dir)]))

    all_ok = all(s["returncode"] == 0 for s in stages)
    print(json.dumps({"ok": all_ok, "stages": stages}, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
