#!/usr/bin/env python3
"""Incremental multi-document table updater: add new paper extraction shards to an existing result.json
without re-extracting existing papers, and emit a deterministic incremental_diff audit record.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from common import (
    default_output_dir,
    default_work_dir,
    ensure_dir,
    load_extractions,
    read_json,
    skill_root,
    write_json,
    write_json_smart,
)
from render_report import render_outputs


def _cell_key(c: Dict[str, Any]) -> Tuple[str, str, str]:
    return (
        str(c.get("source_document_id") or ""),
        str(c.get("arm_id") or c.get("record_group") or "default"),
        str(c.get("field_path") or ""),
    )


def merge_matrix_cells(
    existing_cells: List[Dict[str, Any]],
    new_cells: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Merge new paper cells into existing comparison_matrix without losing prior papers."""
    existing_docs = {str(c.get("source_document_id") or "") for c in existing_cells if c.get("source_document_id")}
    merged_map: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    order: List[Tuple[str, str, str]] = []

    for c in existing_cells:
        k = _cell_key(c)
        if k not in merged_map:
            order.append(k)
        merged_map[k] = c

    added_cells = 0
    updated_cells = 0
    new_docs: Set[str] = set()
    for c in new_cells:
        doc = str(c.get("source_document_id") or "")
        if doc and doc not in existing_docs:
            new_docs.add(doc)
        k = _cell_key(c)
        if k in merged_map:
            updated_cells += 1
        else:
            order.append(k)
            added_cells += 1
        merged_map[k] = c

    merged = [merged_map[k] for k in order]
    stats = {
        "prior_documents": sorted(existing_docs),
        "added_documents": sorted(new_docs),
        "n_prior_cells": len(existing_cells),
        "n_added_cells": added_cells,
        "n_updated_cells": updated_cells,
        "n_total_cells": len(merged),
    }
    return merged, stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Incrementally add new paper extraction shards to an existing comparison result.json")
    ap.add_argument("--existing-result", type=Path, required=True, help="Existing /app/output/result.json")
    ap.add_argument("--add-extractions", type=Path, required=True, help="New paper extraction JSON file or shard directory")
    ap.add_argument("--workorder", type=Path, default=None)
    ap.add_argument("--consensus", type=Path, default=None, help="Optional updated consensus JSON")
    ap.add_argument("--paragraph-map", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--output-dir", type=Path, default=default_output_dir())
    ap.add_argument("--status", default=None, choices=["success", "partial", "unknowable", "refused"])
    ap.add_argument("--reason", default="incremental_paper_addition")
    ap.add_argument("--synthesis-notes", default="")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    ensure_dir(args.output_dir)

    prior = read_json(args.existing_result)
    prior_matrix = [c for c in (prior.get("comparison_matrix") or []) if isinstance(c, dict)]
    prior_subsets = {
        tuple(s.get("member_documents") or [])
        for s in (prior.get("comparable_subsets") or [])
        if isinstance(s, dict)
    }
    prior_pair_status = {
        tuple(sorted(a.get("document_ids") or [])): a.get("overall_status")
        for a in (prior.get("conflict_attributions") or [])
        if isinstance(a, dict)
    }

    new_cells = load_extractions(args.add_extractions)
    merged_cells, merge_stats = merge_matrix_cells(prior_matrix, new_cells)

    merged_ext_path = args.work_dir / "incremental_extractions_merged.json"
    write_json(merged_ext_path, merged_cells)

    # Preserve existing consensus if no updated consensus was supplied
    cons_path = args.consensus
    if not cons_path and prior.get("conditional_consensus"):
        cons_path = args.work_dir / "incremental_consensus_preserved.json"
        write_json(cons_path, {"conditional_consensus": prior["conditional_consensus"]})

    # Seed output_dir/result.json from prior if writing to a new output dir
    out_result_path = args.output_dir / "result.json"
    if args.existing_result.resolve() != out_result_path.resolve():
        write_json_smart(out_result_path, prior)

    cmd = [
        sys.executable,
        "-B",
        str(skill_root() / "scripts" / "run_checks.py"),
        "--extractions",
        str(merged_ext_path),
        "--work-dir",
        str(args.work_dir),
        "--output-dir",
        str(args.output_dir),
        "--reason",
        args.reason,
    ]
    if args.workorder:
        cmd.extend(["--workorder", str(args.workorder)])
    if cons_path and cons_path.exists():
        cmd.extend(["--consensus", str(cons_path)])
    if args.paragraph_map:
        cmd.extend(["--paragraph-map", str(args.paragraph_map)])
    prior_rs = prior.get("run_status") if isinstance(prior.get("run_status"), dict) else {}
    if args.status:
        cmd.extend(["--status", args.status])
    elif prior_rs.get("status"):
        cmd.extend(["--status", str(prior_rs["status"])])
    if args.synthesis_notes:
        cmd.extend(["--synthesis-notes", args.synthesis_notes])

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    run_checks_parsed: Any = None
    if (proc.stdout or "").strip():
        try:
            run_checks_parsed = json.loads(proc.stdout)
        except Exception:  # noqa: BLE001
            run_checks_parsed = proc.stdout.strip()

    # Check whether assemble_result actually ran and succeeded before attaching incremental_diff
    assemble_ok = False
    if isinstance(run_checks_parsed, dict):
        for st in run_checks_parsed.get("stages") or []:
            if isinstance(st, dict) and st.get("script") == "assemble_result.py" and st.get("returncode") == 0:
                assemble_ok = True

    if not assemble_ok and proc.returncode != 0:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "run_checks.py failed before assemble_result.py succeeded; result.json not mutated with incremental_diff.",
                    "run_checks_returncode": proc.returncode,
                    "run_checks_stdout": run_checks_parsed,
                    "run_checks_stderr": (proc.stderr or "").strip() or None,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return proc.returncode

    updated = read_json(out_result_path)
    new_subsets_list = list(
        dict.fromkeys(
            tuple(s.get("member_documents") or [])
            for s in (updated.get("comparable_subsets") or [])
            if isinstance(s, dict)
        )
    )
    new_pair_status = {
        tuple(sorted(a.get("document_ids") or [])): a.get("overall_status")
        for a in (updated.get("conflict_attributions") or [])
        if isinstance(a, dict)
    }
    changed_pairs = [
        {"pair": list(pk), "from": prior_pair_status.get(pk), "to": st}
        for pk, st in sorted(new_pair_status.items())
        if prior_pair_status.get(pk) != st
    ]
    recheck_qs = [
        str(c.get("question_id"))
        for c in (updated.get("conditional_consensus") or [])
        if isinstance(c, dict) and c.get("question_id")
    ]
    inc_diff = {
        **merge_stats,
        "new_comparable_subsets": [list(s) for s in new_subsets_list if s not in prior_subsets],
        "n_changed_or_new_pairs": len(changed_pairs),
        "changed_or_new_pairs": changed_pairs[:20],
        "questions_to_review": recheck_qs if merge_stats["added_documents"] else [],
    }
    updated["incremental_diff"] = inc_diff
    write_json_smart(out_result_path, updated)
    render_outputs(updated, args.output_dir)

    summary_out: Dict[str, Any] = {"ok": proc.returncode == 0, "wrote": str(out_result_path), "incremental_diff": inc_diff}
    if proc.returncode != 0:
        summary_out["run_checks_stdout"] = run_checks_parsed
        summary_out["run_checks_stderr"] = (proc.stderr or "").strip() or None
    print(json.dumps(summary_out, ensure_ascii=False, indent=2))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
