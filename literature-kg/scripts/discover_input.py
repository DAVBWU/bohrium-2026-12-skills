#!/usr/bin/env python3
"""Enumerate input dir; recognize official KG files, primary metadata, contract keys, and PDF tools."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from common import (
    KNOWN_INPUT_NAMES,
    default_input_dir,
    default_work_dir,
    ensure_dir,
    is_probably_case,
    read_json,
    write_json,
)

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".json", ".csv", ".tsv", ".html", ".xml", ".tex"}
BINARY_HINTS = {".docx", ".doc", ".pptx", ".xlsx", ".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff"}


def pdf_has_extractable_text(path: Path) -> bool:
    """Stdlib heuristic: True if the PDF appears to contain an extractable text layer."""
    try:
        data = path.read_bytes()
    except Exception:
        return False
    if not data:
        return False
    blobs: List[bytes] = []
    for m in re.finditer(rb"BT(.{0,8000}?)ET", data, re.S):
        blobs.append(m.group(1))
    for m in re.finditer(rb"stream\r?\n(.{1,200000}?)\r?\nendstream", data, re.S):
        chunk = m.group(1)
        for wbits in (zlib.MAX_WBITS, -15):
            try:
                dec = zlib.decompress(chunk, wbits)
            except Exception:
                continue
            if b"BT" in dec or re.search(rb"[A-Za-z]{4,}", dec):
                blobs.append(dec)
            break
    joined = b" ".join(blobs)
    letters = sum(1 for c in joined if 65 <= c <= 90 or 97 <= c <= 122)
    return letters >= 12


def detect_pdf_tools() -> Dict[str, bool]:
    tools = {
        "pdftotext": bool(shutil.which("pdftotext")),
        "pdf-text": bool(shutil.which("pdf-text") or shutil.which("pdf-text-tool")),
        "pdf-render": bool(shutil.which("pdf-render") or shutil.which("pdf-render-tool") or shutil.which("pdftoppm")),
        "ocr": bool(shutil.which("ocr") or shutil.which("ocr-tool") or shutil.which("tesseract")),
    }
    for mod in ("pypdf", "PyPDF2", "fitz", "pdfplumber"):
        try:
            __import__(mod)
            tools[mod] = True
        except Exception:
            tools[mod] = False
    return tools


def classify(path: Path, input_root: Path) -> Dict[str, Any]:
    rel = str(path.relative_to(input_root)) if path.is_relative_to(input_root) else str(path)
    name = path.name
    lower = name.lower()
    suf = path.suffix.lower()
    role = KNOWN_INPUT_NAMES.get(lower)
    if role is None:
        if lower in {"task.md", "task.txt"} or lower.endswith("_task.md") or lower.endswith("-task.md"):
            role = "task"
        elif is_probably_case(name):
            role = "case"
        elif "corpus-manifest" in lower or "corpus_manifest" in lower:
            role = "corpus_manifest"
        elif lower == "material.json" or lower.endswith("-material.json"):
            if "primary" in lower:
                role = "primary_material"
            elif "secondary" in lower:
                role = "secondary_material"
            else:
                role = "material_index"
        elif "publisher" in lower and suf == ".xml":
            role = "secondary_publisher_xml"
        elif suf == ".xml":
            role = "jats_xml"
        elif suf == ".pdf":
            role = "pdf"
        elif suf in BINARY_HINTS:
            role = "corpus_binary"
        elif suf in TEXT_SUFFIXES:
            role = "corpus_text"
        else:
            role = "other"
    if role == "corpus_text" and is_probably_case(name):
        role = "case"
    return {
        "path": str(path),
        "relative_path": rel,
        "name": name,
        "suffix": suf,
        "role": role,
        "size_bytes": path.stat().st_size if path.is_file() else None,
    }


def _extract_contract_keys(contract: Any) -> List[str]:
    if isinstance(contract, list):
        return [str(x) for x in contract if isinstance(x, str)]
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"].keys())
        return [
            k for k in contract.keys()
            if k not in {"properties", "required", "type", "additionalProperties", "$schema", "definitions"}
        ]
    return []


def discover(input_dir: Path) -> Dict[str, Any]:
    files: List[Dict[str, Any]] = []
    if not input_dir.exists():
        return {
            "input_dir": str(input_dir),
            "exists": False,
            "files": [],
            "by_role": {},
            "case_summary": {},
            "authoritative_documents": [],
            "primary_meta": {},
            "pdf_tools": detect_pdf_tools(),
            "anomalies": [{"code": "input_missing", "detail": str(input_dir)}],
            "discovered_at": datetime.now(timezone.utc).isoformat(),
        }
    for p in sorted(input_dir.rglob("*")):
        if p.is_file():
            files.append(classify(p, input_dir))
    by_role: Dict[str, List[str]] = {}
    for f in files:
        by_role.setdefault(f["role"], []).append(f["relative_path"])

    anomalies: List[Dict[str, Any]] = []
    if not files:
        anomalies.append({"code": "empty_input", "detail": str(input_dir)})
    if "case" not in by_role:
        anomalies.append({"code": "case_json_not_found", "detail": "No case.json-like file"})

    # Parse case.json summary & primary metadata
    case_summary: Dict[str, Any] = {}
    primary_meta: Dict[str, Any] = {}
    auth_docs: List[Dict[str, Any]] = []

    for rel in by_role.get("case", []):
        cpath = input_dir / rel
        try:
            cobj = read_json(cpath)
        except Exception:
            continue
        if isinstance(cobj, dict):
            case_summary = {
                "case_path": str(cpath),
                "case_id": cobj.get("case_id") or cobj.get("id") or "",
                "output_contract_keys": _extract_contract_keys(cobj.get("output_contract")),
                "comparability_dimensions": cobj.get("comparability_dimensions") or cobj.get("gate_dimensions") or [],
                "n_queries_suggested": len(cobj.get("queries_suggested") or cobj.get("queries") or []),
            }
            if cobj.get("doi") or cobj.get("title_paper") or cobj.get("authors"):
                primary_meta = {
                    "doi": cobj.get("doi"),
                    "title": cobj.get("title_paper") or cobj.get("title"),
                    "authors": cobj.get("authors"),
                    "year": str(cobj.get("year") or ""),
                }
            break

    # Parse corpus-manifest.json for authoritative per-document source_ids & metadata
    for rel in by_role.get("corpus_manifest", []):
        mpath = input_dir / rel
        try:
            mobj = read_json(mpath)
        except Exception:
            continue
        docs = mobj.get("documents") if isinstance(mobj, dict) else (mobj if isinstance(mobj, list) else [])
        for d in docs or []:
            if not isinstance(d, dict):
                continue
            auth_docs.append(d)
            if str(d.get("role") or "").lower() == "primary" or not primary_meta.get("source_id"):
                if str(d.get("role") or "").lower() == "primary":
                    primary_meta = {
                        "source_id": d.get("source_id"),
                        "doi": d.get("doi") or d.get("identifier") or primary_meta.get("doi"),
                        "title": d.get("title") or primary_meta.get("title"),
                        "authors": d.get("authors") or primary_meta.get("authors"),
                        "year": str(d.get("year") or primary_meta.get("year") or ""),
                    }

    # PDFs with no extractable text layer
    for f in files:
        if f.get("role") != "pdf" and f.get("suffix") != ".pdf":
            continue
        pdf_path = Path(f["path"])
        has_text = pdf_has_extractable_text(pdf_path)
        f["pdf_text_layer"] = bool(has_text)
        if not has_text:
            anomalies.append(
                {
                    "code": "pdf_parse_failed",
                    "detail": f"No extractable text layer in {f.get('relative_path')}",
                    "path": f.get("relative_path"),
                    "reason": "pdf_parse_failed_no_text_layer",
                }
            )

    return {
        "input_dir": str(input_dir),
        "exists": True,
        "files": files,
        "by_role": by_role,
        "case_summary": case_summary,
        "authoritative_documents": auth_docs,
        "primary_meta": primary_meta,
        "pdf_tools": detect_pdf_tools(),
        "anomalies": anomalies,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
        "notes": [
            "Root DOI/title/authors in case.json belong to PRIMARY paper only.",
            "Secondary publisher XML preserves inline formulas, tables, and figure captions for cross-checking.",
            "If no PDF page numbers exist, set page='unreported' on all nodes and edges.",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=None)
    args = ap.parse_args()
    input_dir = args.input_dir or default_input_dir()
    work_dir = args.work_dir or default_work_dir()
    ensure_dir(work_dir)
    manifest = discover(input_dir)
    out = work_dir / "input_manifest.json"
    write_json(out, manifest)
    # Persist auto-discovered primary_meta if not already written
    if manifest.get("primary_meta") and not (work_dir / "primary_meta.json").exists():
        write_json(work_dir / "primary_meta.json", manifest["primary_meta"])
    print(json.dumps({"wrote": str(out), "n_files": len(manifest.get("files", [])), "n_auth_docs": len(manifest.get("authoritative_documents", []))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
