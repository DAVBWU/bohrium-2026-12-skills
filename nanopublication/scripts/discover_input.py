#!/usr/bin/env python3
"""Enumerate /input (or --input-dir), extract authoritative case metadata & PDF tools, write manifest."""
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
    is_probably_case,
    is_probably_metadata_file,
    read_json,
    write_json,
)

CORPUS_TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".json", ".csv", ".tsv", ".html", ".xml", ".tex"}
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
    lower = name.lower()
    role = "other"
    if lower in {"task.md", "task.txt"} or lower.endswith("_task.md") or lower.endswith("-task.md") or lower.endswith("_task.txt"):
        role = "task"
    elif is_probably_case(name) or (lower.startswith("example_") and suf == ".json" and "case" in lower):
        role = "case_or_workorder"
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
            if k not in {"properties", "required", "type", "additionalProperties", "$schema", "definitions"}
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
    matches = [m for m in input_dir.rglob(p.name) if m.is_file()]
    if len(matches) == 1:
        return matches[0]
    return None


def parse_case_metadata(
    cases: List[Dict[str, Any]],
    metadata_files: List[Dict[str, Any]],
    input_dir: Path,
) -> Dict[str, Any]:
    preferred: Optional[Path] = None
    for c in cases:
        if c["name"].lower() == "case.json":
            preferred = Path(c["path"])
            break
    if preferred is None and cases:
        preferred = Path(cases[0]["path"])

    summary: Dict[str, Any] = {
        "primary_case": str(preferred) if preferred else None,
        "case_id": None,
        "authoritative_documents": [],
        "output_contract_keys": [],
        "parse_warnings": [],
    }
    if not preferred:
        return summary

    try:
        case_obj = read_json(preferred)
    except Exception as exc:  # noqa: BLE001
        summary["parse_warnings"].append(f"Failed to parse {preferred.name}: {exc}")
        return summary

    if not isinstance(case_obj, dict):
        return summary

    summary["case_id"] = case_obj.get("case_id") or case_obj.get("id")
    summary["output_contract_keys"] = _extract_contract_keys(case_obj.get("output_contract"))

    seen_ids = set()
    raw_docs = case_obj.get("documents") or case_obj.get("corpus") or case_obj.get("papers") or []
    if isinstance(raw_docs, list):
        for d in raw_docs:
            if not isinstance(d, dict):
                continue
            sid = d.get("source_document_id") or d.get("document_id") or d.get("doc_id") or d.get("id")
            raw_p = d.get("path") or d.get("file") or d.get("filename") or d.get("relative_path")
            resolved = _resolve_doc_path(input_dir, raw_p)
            if sid and sid not in seen_ids:
                seen_ids.add(sid)
                summary["authoritative_documents"].append(
                    {
                        "source_document_id": str(sid),
                        "declared_path": raw_p,
                        "resolved_path": str(resolved) if resolved else None,
                    }
                )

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
            "cases": [],
            "tasks": [],
            "metadata": [],
            "corpus": [],
            "case_summary": {},
            "available_pdf_tools": detect_available_pdf_tools(),
            "anomalies": [{"type": "input_missing", "detail": f"Input directory does not exist: {input_dir}"}],
            "discovered_at": datetime.now(timezone.utc).isoformat(),
        }

    for p in sorted(input_dir.rglob("*")):
        if p.is_symlink():
            files.append(
                {
                    "path": str(p),
                    "relative_path": str(p.relative_to(input_dir)),
                    "name": p.name,
                    "role": "symlink_note",
                }
            )
            continue
        if p.is_file():
            files.append(classify(p, input_dir))

    cases = [f for f in files if f.get("role") == "case_or_workorder"]
    tasks = [f for f in files if f.get("role") == "task"]
    metadata = [f for f in files if f.get("role") == "metadata"]
    corpus = [f for f in files if f.get("role") in ("corpus_text", "corpus_binary")]
    case_summary = parse_case_metadata(cases, metadata, input_dir)

    anomalies = []
    if not cases and not tasks:
        anomalies.append({"type": "no_case_or_task", "detail": "No case.json / task.md found under input."})
    if not corpus and not case_summary.get("authoritative_documents"):
        anomalies.append({"type": "no_corpus", "detail": "No corpus documents discovered under input."})

    return {
        "input_dir": str(input_dir),
        "exists": True,
        "files": files,
        "cases": cases,
        "tasks": tasks,
        "metadata": metadata,
        "corpus": corpus,
        "case_summary": case_summary,
        "available_pdf_tools": detect_available_pdf_tools(),
        "anomalies": anomalies,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Discover nanopublication inputs")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--out-name", default="input_manifest.json")
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    manifest = discover(args.input_dir)
    out = args.work_dir / args.out_name
    write_json(out, manifest)
    cs = manifest.get("case_summary") or {}
    print(
        json.dumps(
            {
                "wrote": str(out),
                "n_files": len(manifest["files"]),
                "n_corpus": len(manifest["corpus"]),
                "case_id": cs.get("case_id"),
                "output_contract_keys": cs.get("output_contract_keys") or [],
                "anomalies": manifest["anomalies"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
