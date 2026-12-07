#!/usr/bin/env python3
"""Enumerate /input (or --input-dir), extract authoritative workorder metadata & PDF tools, write manifest."""
from __future__ import annotations

import argparse
import importlib.util
import json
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


def _extract_contract_keys(contract: Any) -> List[str]:
    if isinstance(contract, list):
        return [str(k) for k in contract if isinstance(k, str)]
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"].keys())
        if isinstance(contract.get("required"), list) and len(contract) <= 3:
            return [str(k) for k in contract["required"] if isinstance(k, str)]
        return [
            k
            for k in contract.keys()
            if k not in {"properties", "required", "type", "additionalProperties", "$schema"}
        ]
    return []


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
) -> Dict[str, Any]:
    """Extract authoritative case_id, document id<->path map, questions, and output_contract keys."""
    preferred: Optional[Path] = None
    for w in workorders:
        if w["name"].lower() == "comparison-workorder.json":
            preferred = Path(w["path"])
            break
    if preferred is None and workorders:
        preferred = Path(workorders[0]["path"])

    summary: Dict[str, Any] = {
        "primary_workorder": str(preferred) if preferred else None,
        "case_id": None,
        "authoritative_documents": [],
        "comparison_questions": [],
        "output_contract_keys": [],
        "extra_gate_dimensions": [],
        "parse_warnings": [],
    }
    if not preferred:
        return summary

    try:
        wo = read_json(preferred)
    except Exception as exc:  # noqa: BLE001
        summary["parse_warnings"].append(f"Failed to parse workorder {preferred}: {exc}")
        return summary

    if not isinstance(wo, dict):
        return summary

    summary["case_id"] = wo.get("case_id") or wo.get("id")
    summary["output_contract_keys"] = _extract_contract_keys(wo.get("output_contract"))

    # Extra gate dimensions
    dims: List[str] = []
    for k in ("comparability_dimensions", "gate_dimensions", "condition_keys", "extra_gate_dimensions"):
        if isinstance(wo.get(k), list):
            dims.extend(str(x) for x in wo[k])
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

    return summary


def discover(input_dir: Path) -> Dict[str, Any]:
    files: List[Dict[str, Any]] = []
    if not input_dir.exists():
        return {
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
        }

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
    wo_summary = parse_workorder_metadata(workorders, metadata, input_dir)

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

    return {
        "input_dir": str(input_dir),
        "exists": True,
        "files": files,
        "workorders": workorders,
        "tasks": tasks,
        "metadata": metadata,
        "corpus": corpus,
        "workorder_summary": wo_summary,
        "available_pdf_tools": detect_available_pdf_tools(),
        "anomalies": anomalies,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
        "read_order_hint": [
            "1) Prefer comparison-workorder.json if present (else case.json)",
            "2) Read task.md for narrative constraints",
            "3) Use authoritative source_document_id values from workorder_summary",
            "4) Read ALL corpus files; never invent content from filenames or labels",
            "5) PDFs: parse actual PDF bytes using available_pdf_tools or environment tools",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Discover multi-doc comparison inputs")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="input_manifest.json", help="Manifest filename under work dir")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    manifest = discover(args.input_dir)
    out = args.work_dir / args.out_name
    write_json(out, manifest)
    wo = manifest.get("workorder_summary") or {}
    print(
        json.dumps(
            {
                "wrote": str(out),
                "n_files": len(manifest["files"]),
                "n_corpus": len(manifest["corpus"]),
                "case_id": wo.get("case_id"),
                "n_authoritative_docs": len(wo.get("authoritative_documents") or []),
                "n_questions": len(wo.get("comparison_questions") or []),
                "output_contract_keys": wo.get("output_contract_keys") or [],
                "anomalies": manifest["anomalies"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
