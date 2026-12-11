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


def _run_py(script_name: str, argv: List[str], timeout_sec: int = 60) -> Dict[str, Any]:
    script = skill_root() / "scripts" / script_name
    cmd = [sys.executable, "-B", str(script), *argv]
    try:
        proc = subprocess.run(
            cmd,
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
    ap.add_argument("--human-handoff", default=None, help="Optional human handoff instruction when blocked/partial")
    ap.add_argument("--anomalies", type=Path, default=None, help="Optional JSON file of run anomalies")
    ap.add_argument(
        "--anomaly",
        action="append",
        default=[],
        help="Repeatable inline anomaly string (e.g. 'off_topic_document_excluded:PaperZ')",
    )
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
    gate_res = _run_py("comparability_gate.py", gate_args)
    stages.append(gate_res)
    gates_path = args.work_dir / "comparability_gates.json"
    if gate_res["returncode"] != 0 or not gates_path.exists():
        print(json.dumps({"ok": False, "aborted_after": "comparability_gate.py", "stages": stages}, ensure_ascii=False, indent=2))
        return 1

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

    # 3. Conditional consensus validation (ONLY when consensus draft is passed on this invocation)
    val_path = args.work_dir / "consensus_validation.json"
    hygiene_path = args.work_dir / "corpus_hygiene.json"
    ran_consensus = False
    if args.consensus and args.consensus.exists() and gates_path.exists():
        ran_consensus = True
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
        if hygiene_path.exists():
            val_args.extend(["--hygiene", str(hygiene_path)])
        if args.auto_fix:
            val_args.append("--auto-fix")
        stages.append(_run_py("validate_consensus.py", val_args))

    # 3b. Comparable cliques, within-subset quantitative synthesis, conflict taxonomy & stratified sampling audit
    subsets_path = args.work_dir / "subset_synthesis.json"
    if gates_path.exists():
        sub_args = [
            "--extractions",
            str(args.extractions),
            "--gates",
            str(gates_path),
            "--work-dir",
            str(args.work_dir),
        ]
        if ran_consensus and val_path.exists():
            sub_args.extend(["--consensus", str(val_path)])
        elif args.consensus and args.consensus.exists():
            sub_args.extend(["--consensus", str(args.consensus)])
        if prov_path.exists():
            sub_args.extend(["--provenance", str(prov_path)])
        if pmap.exists():
            sub_args.extend(["--paragraph-map", str(pmap)])
        stages.append(_run_py("comparable_subsets.py", sub_args))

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
    if ran_consensus and val_path.exists():
        asm_args.extend(["--consensus", str(val_path)])
    elif args.consensus and args.consensus.exists():
        asm_args.extend(["--consensus", str(args.consensus)])
    if prov_path.exists():
        asm_args.extend(["--provenance", str(prov_path)])
    if subsets_path.exists():
        asm_args.extend(["--subsets", str(subsets_path)])
    if hygiene_path.exists():
        asm_args.extend(["--hygiene", str(hygiene_path)])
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
    if args.human_handoff is not None:
        asm_args.extend(["--human-handoff", args.human_handoff])
    if args.anomalies and args.anomalies.exists():
        asm_args.extend(["--anomalies", str(args.anomalies)])
    for anom in args.anomaly or []:
        asm_args.extend(["--anomaly", anom])
    stages.append(_run_py("assemble_result.py", asm_args))

    all_ok = all(s["returncode"] == 0 for s in stages)
    blocking_reasons: List[str] = []
    if args.status == "success":
        asm_rep_path = args.work_dir / "assemble_report.json"
        if asm_rep_path.exists():
            try:
                asm_rep = read_json(asm_rep_path)
                if int(asm_rep.get("provenance_errors") or 0) > 0:
                    blocking_reasons.append(f"provenance_errors={asm_rep['provenance_errors']}")
                cid = asm_rep.get("case_id")
                if not cid or cid == "UNKNOWN_CASE_ID":
                    blocking_reasons.append("missing_case_id")
                cc = asm_rep.get("contract_coverage") or {}
                empty_ck = cc.get("empty_or_null_keys") or []
                if empty_ck:
                    blocking_reasons.append(f"unfilled_contract_keys={empty_ck}")
                ver = asm_rep.get("verification") or {}
                if ver and ver.get("overall_pass") is False:
                    blocking_reasons.append(
                        f"verification_ledger_failed ({ver.get('passed')}/{ver.get('total')})"
                    )
            except Exception:  # noqa: BLE001
                pass
        if blocking_reasons:
            all_ok = False

    summary: Dict[str, Any] = {"ok": all_ok, "stages": stages}
    if blocking_reasons:
        summary["blocking_reasons"] = blocking_reasons
        hints: List[str] = []
        for s in stages:
            if s.get("returncode") != 0 and isinstance(s.get("stdout"), dict):
                st_out = s["stdout"]
                if s["script"] == "validate_consensus.py" and st_out.get("errors_preview"):
                    hints.append(f"consensus: {st_out['errors_preview'][:3]}")
        val_path = args.work_dir / "consensus_validation.json"
        if not any(h.startswith("consensus:") for h in hints) and val_path.exists():
            try:
                cv = read_json(val_path)
                hard_cv = [
                    {"question_id": e.get("question_id"), "type": e.get("type"), "detail": str(e.get("detail") or "")[:180]}
                    for e in (cv.get("errors") or [])
                    if e.get("severity") == "error"
                ][:3]
                if hard_cv:
                    hints.append(f"consensus: {hard_cv}")
            except Exception:
                pass
        if any("provenance_errors" in r for r in blocking_reasons) and prov_path.exists():
            try:
                pv = read_json(prov_path)
                hard_pv = [i for i in (pv.get("issues") or []) if i.get("severity") == "error"][:3]
                if hard_pv:
                    hints.append(f"provenance_hard_errors: {hard_pv}")
            except Exception:
                pass
        if hints:
            summary["repair_hints"] = hints[:5]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
