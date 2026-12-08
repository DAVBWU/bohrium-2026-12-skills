#!/usr/bin/env python3
"""Enumerate /input (or --input-dir), extract authoritative workorder metadata & PDF tools, write manifest."""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import (
    default_input_dir,
    default_work_dir,
    ensure_dir,
    is_probably_metadata_file,
    is_probably_workorder,
    merge_workorder_dicts,
    read_json,
    write_json,
)

CORPUS_TEXT_SUFFIXES = {
    ".txt",
    ".md",
    ".markdown",
    ".json",
    ".csv",
    ".tsv",
    ".html",
    ".xml",
    ".tex",
}
CORPUS_BINARY_HINTS = {
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".xlsx",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".tif",
    ".tiff",
}


def classify(path: Path, input_root: Path) -> Dict[str, Any]:
    rel = str(path.relative_to(input_root)) if path.is_relative_to(input_root) else str(path)
    name = path.name
    suf = path.suffix.lower()
    role = "other"
    if name.lower() in {"task.md", "task.txt"}:
        role = "task"
    elif is_probably_workorder(name):
        role = "workorder_or_case"
    elif is_probably_metadata_file(name):
        role = "metadata"
    elif suf in CORPUS_BINARY_HINTS:
        role = "corpus_binary"
    elif suf in CORPUS_TEXT_SUFFIXES or suf == "":
        role = "corpus_text"
    return {
        "path": str(path),
        "relative_path": rel,
        "name": name,
        "suffix": suf,
        "role": role,
        "size_bytes": path.stat().st_size if path.is_file() else None,
    }


def detect_available_pdf_tools() -> Dict[str, bool]:
    """Probe offline PDF/OCR utilities available in the current runtime."""
    return {
        "cli_pdftotext": shutil.which("pdftotext") is not None,
        "cli_pdf_text": shutil.which("pdf-text") is not None,
        "cli_pdf_render": shutil.which("pdf-render") is not None,
        "cli_ocr": shutil.which("ocr") is not None or shutil.which("tesseract") is not None,
        "py_pypdf": importlib.util.find_spec("pypdf") is not None or importlib.util.find_spec("PyPDF2") is not None,
        "py_fitz": importlib.util.find_spec("fitz") is not None,
        "py_pdfplumber": importlib.util.find_spec("pdfplumber") is not None,
    }


def _extract_contract_details(contract: Any) -> List[Dict[str, Any]]:
    details: List[Dict[str, Any]] = []
    if isinstance(contract, list):
        return [{"key": str(k), "expected_type": "any", "required": True, "description": ""} for k in contract if isinstance(k, str)]
    if isinstance(contract, dict):
        req_set = {str(x) for x in (contract.get("required") or []) if isinstance(x, str)}
        props = contract.get("properties")
        if isinstance(props, dict):
            for k, spec in props.items():
                if isinstance(spec, dict):
                    details.append(
                        {
                            "key": str(k),
                            "expected_type": str(spec.get("type") or "any"),
                            "required": (str(k) in req_set) if req_set else True,
                            "description": str(spec.get("description") or ""),
                        }
                    )
                else:
                    details.append({"key": str(k), "expected_type": str(spec or "any"), "required": (str(k) in req_set) if req_set else True, "description": ""})
            for rk in contract.get("required") or []:
                if isinstance(rk, str) and rk not in props:
                    details.append({"key": rk, "expected_type": "any", "required": True, "description": ""})
            return details
        if isinstance(contract.get("required"), list) and len(contract) <= 3:
            return [{"key": str(k), "expected_type": "any", "required": True, "description": ""} for k in contract["required"] if isinstance(k, str)]
        for k, spec in contract.items():
            if k in {"properties", "required", "type", "additionalProperties", "$schema", "definitions", "title", "description"}:
                continue
            if isinstance(spec, dict):
                details.append({"key": str(k), "expected_type": str(spec.get("type") or "any"), "required": True, "description": str(spec.get("description") or "")})
            else:
                details.append({"key": str(k), "expected_type": str(spec or "any"), "required": True, "description": ""})
    return details


def _extract_contract_keys(contract: Any) -> List[str]:
    return [d["key"] for d in _extract_contract_details(contract)]


def _extract_task_paths(tasks: List[Dict[str, Any]]) -> List[str]:
    paths: List[str] = []
    for t in tasks:
        try:
            txt = Path(t["path"]).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for m in re.finditer(r"/app/output/[A-Za-z0-9._/-]+", txt):
            v = m.group(0).rstrip(".,;:`'\")")
            if v not in paths:
                paths.append(v)
    return paths


def _resolve_doc_path(input_dir: Path, raw_path: Optional[str]) -> Optional[Path]:
    if not raw_path:
        return None
    p = Path(raw_path)
    if p.is_absolute() and p.exists():
        return p
    cand = input_dir / raw_path
    if cand.exists():
        return cand
    # Match by basename under input_dir
    matches = [m for m in input_dir.rglob(p.name) if m.is_file()]
    if len(matches) == 1:
        return matches[0]
    return None


def parse_workorder_metadata(
    workorders: List[Dict[str, Any]],
    metadata_files: List[Dict[str, Any]],
    input_dir: Path,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Merge case.json + comparison-workorder.json so neither output_contract nor documents/questions are ever missed."""
    # Order base -> overlay: case.json first, then other workorders, then comparison-workorder.json on top
    ordered_wos = sorted(
        workorders,
        key=lambda w: (
            0 if w["name"].lower() == "case.json" else (2 if w["name"].lower() == "comparison-workorder.json" else 1),
            w["name"].lower(),
        ),
    )
    preferred: Optional[Path] = Path(ordered_wos[-1]["path"]) if ordered_wos else None

    summary: Dict[str, Any] = {
        "primary_workorder": str(preferred) if preferred else None,
        "merged_workorder_files": [str(w["path"]) for w in ordered_wos],
        "case_id": None,
        "authoritative_documents": [],
        "comparison_questions": [],
        "output_contract_keys": [],
        "extra_gate_dimensions": [],
        "parse_warnings": [],
    }
    if not ordered_wos:
        return summary, None

    wo: Dict[str, Any] = {}
    for w_item in ordered_wos:
        wp = Path(w_item["path"])
        try:
            parsed_wo = read_json(wp)
            if isinstance(parsed_wo, dict):
                wo = merge_workorder_dicts(wo, parsed_wo)
        except Exception as exc:  # noqa: BLE001
            summary["parse_warnings"].append(f"Failed to parse workorder {wp}: {exc}")

    if not wo:
        return summary, None

    summary["case_id"] = wo.get("case_id") or wo.get("id")
    contract_details = _extract_contract_details(wo.get("output_contract"))
    summary["output_contract_keys"] = [d["key"] for d in contract_details]
    summary["output_contract_details"] = contract_details

    # Extra gate dimensions (top-level + nested constraints/comparison)
    dims: List[str] = []
    for k in ("comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"):
        if isinstance(wo.get(k), list):
            dims.extend(str(x) for x in wo[k])
    for nested_k in ("constraints", "comparison"):
        nested = wo.get(nested_k)
        if isinstance(nested, dict):
            for k in ("comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"):
                if isinstance(nested.get(k), list):
                    dims.extend(str(x) for x in nested[k])
    summary["extra_gate_dimensions"] = list(dict.fromkeys(dims))

    # Comparison questions
    raw_qs = wo.get("comparison_questions") or wo.get("questions") or []
    if isinstance(raw_qs, list):
        for i, q in enumerate(raw_qs, start=1):
            if isinstance(q, dict):
                summary["comparison_questions"].append(
                    {
                        "question_id": q.get("question_id") or q.get("id") or f"Q{i}",
                        "text": q.get("text") or q.get("question") or q.get("prompt") or "",
                    }
                )
            elif isinstance(q, str):
                summary["comparison_questions"].append({"question_id": f"Q{i}", "text": q})

    # Authoritative document list from workorder (and fallback manifest files)
    raw_docs = wo.get("documents") or wo.get("corpus") or wo.get("papers") or wo.get("sources") or wo.get("articles") or []
    seen_ids = set()
    if isinstance(raw_docs, list):
        for d in raw_docs:
            if not isinstance(d, dict):
                continue
            sid = (
                d.get("source_document_id")
                or d.get("source_id")
                or d.get("document_id")
                or d.get("doc_id")
                or d.get("id")
            )
            raw_p = d.get("path") or d.get("file") or d.get("filename") or d.get("relative_path")
            resolved = _resolve_doc_path(input_dir, raw_p)
            if sid and sid not in seen_ids:
                seen_ids.add(sid)
                summary["authoritative_documents"].append(
                    {
                        "source_document_id": str(sid),
                        "declared_path": raw_p,
                        "resolved_path": str(resolved) if resolved else None,
                        "role": d.get("role"),
                    }
                )

    # Supplement from corpus-manifest.json if workorder omitted documents
    if not summary["authoritative_documents"]:
        for mf in metadata_files:
            if not mf["name"].lower().endswith(".json"):
                continue
            try:
                mobj = read_json(Path(mf["path"]))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(mobj, dict):
                continue
            for d in mobj.get("documents") or mobj.get("corpus") or mobj.get("sources") or []:
                if not isinstance(d, dict):
                    continue
                sid = d.get("source_document_id") or d.get("source_id") or d.get("id")
                raw_p = d.get("path") or d.get("file") or d.get("filename")
                resolved = _resolve_doc_path(input_dir, raw_p)
                if sid and sid not in seen_ids:
                    seen_ids.add(sid)
                    summary["authoritative_documents"].append(
                        {
                            "source_document_id": str(sid),
                            "declared_path": raw_p,
                            "resolved_path": str(resolved) if resolved else None,
                            "role": d.get("role"),
                        }
                    )

    return summary, wo


def discover_with_workorder(input_dir: Path) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    files: List[Dict[str, Any]] = []
    if not input_dir.exists():
        return (
            {
                "input_dir": str(input_dir),
                "exists": False,
                "files": [],
                "workorders": [],
                "tasks": [],
                "metadata": [],
                "corpus": [],
                "workorder_summary": {},
                "available_pdf_tools": detect_available_pdf_tools(),
                "anomalies": [
                    {
                        "type": "input_missing",
                        "detail": f"Input directory does not exist: {input_dir}",
                    }
                ],
                "discovered_at": datetime.now(timezone.utc).isoformat(),
            },
            None,
        )

    for p in sorted(input_dir.rglob("*")):
        if p.is_symlink():
            files.append(
                {
                    "path": str(p),
                    "relative_path": str(p.relative_to(input_dir)),
                    "name": p.name,
                    "role": "symlink_forbidden_for_skill_resources",
                    "note": "Runtime input may contain links; skill resources must not.",
                }
            )
            continue
        if p.is_file():
            files.append(classify(p, input_dir))

    workorders = [f for f in files if f.get("role") == "workorder_or_case"]
    tasks = [f for f in files if f.get("role") == "task"]
    metadata = [f for f in files if f.get("role") == "metadata"]
    corpus = [f for f in files if f.get("role") in ("corpus_text", "corpus_binary")]
    wo_summary, merged_wo = parse_workorder_metadata(workorders, metadata, input_dir)

    anomalies = []
    if not workorders and not tasks:
        anomalies.append(
            {
                "type": "no_workorder_or_task",
                "detail": "No comparison-workorder.json / case.json / task.md found; Agent must still inspect files.",
            }
        )
    if not corpus and not wo_summary.get("authoritative_documents"):
        anomalies.append(
            {
                "type": "no_corpus",
                "detail": "No corpus documents discovered under input.",
            }
        )
    for w in wo_summary.get("parse_warnings") or []:
        anomalies.append({"type": "workorder_parse_warning", "detail": w})

    has_pdf = any(f.get("suffix") == ".pdf" for f in files)
    mentioned_paths = _extract_task_paths(tasks)

    return (
        {
            "input_dir": str(input_dir),
            "exists": True,
            "has_pdf": has_pdf,
            "files": files,
            "workorders": workorders,
            "tasks": tasks,
            "metadata": metadata,
            "corpus": corpus,
            "workorder_summary": wo_summary,
            "mentioned_output_paths": mentioned_paths,
            "available_pdf_tools": detect_available_pdf_tools(),
            "anomalies": anomalies,
            "discovered_at": datetime.now(timezone.utc).isoformat(),
            "read_order_hint": [
                "1) Read /app/work/contract_checklist.json, /app/work/doc_index.json, and /input/task.md FIRST",
                "2) Read each paper via /app/work/indexed_docs/<source_document_id>.txt (never dump raw paragraph_map.json)",
                "3) Use authoritative source_document_id values from workorder_summary",
                "4) PDFs: parse actual PDF bytes using available_pdf_tools or environment tools",
            ],
        },
        merged_wo,
    )


def discover(input_dir: Path) -> Dict[str, Any]:
    """Backward-compatible wrapper returning only the input manifest dict."""
    manifest, _ = discover_with_workorder(input_dir)
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Discover multi-doc comparison inputs")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="input_manifest.json", help="Manifest filename under work dir")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    manifest, merged_wo = discover_with_workorder(args.input_dir)
    out = args.work_dir / args.out_name
    write_json(out, manifest)
    if merged_wo:
        write_json(args.work_dir / "merged_workorder.json", merged_wo)
    wo = manifest.get("workorder_summary") or {}
    checklist = {
        "case_id": wo.get("case_id") or "",
        "output_contract_details": wo.get("output_contract_details") or [],
        "mentioned_output_paths": manifest.get("mentioned_output_paths") or [],
        "authoritative_source_ids": [d.get("source_document_id") for d in (wo.get("authoritative_documents") or []) if d.get("source_document_id")],
        "comparison_questions": wo.get("comparison_questions") or [],
        "extra_gate_dimensions": wo.get("extra_gate_dimensions") or [],
        "has_pdf": bool(manifest.get("has_pdf")),
    }
    write_json(args.work_dir / "contract_checklist.json", checklist)
    print(
        json.dumps(
            {
                "wrote": str(out),
                "contract_checklist": str(args.work_dir / "contract_checklist.json"),
                "n_files": len(manifest["files"]),
                "n_corpus": len(manifest["corpus"]),
                "case_id": wo.get("case_id"),
                "authoritative_source_ids": checklist["authoritative_source_ids"],
                "n_authoritative_docs": len(wo.get("authoritative_documents") or []),
                "n_questions": len(wo.get("comparison_questions") or []),
                "output_contract_keys": wo.get("output_contract_keys") or [],
                "has_pdf": checklist["has_pdf"],
                "anomalies": manifest["anomalies"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
