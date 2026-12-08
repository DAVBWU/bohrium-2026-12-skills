#!/usr/bin/env python3
"""Segment corpus (JATS XML, nested/multi-doc JSON, Markdown/Text, PDF) preserving native paragraph_ids."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    default_input_dir,
    default_work_dir,
    ensure_dir,
    is_probably_case,
    is_probably_metadata_file,
    read_json,
    read_text,
    write_json,
)

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".html", ".tex", ".csv", ".tsv"}


def doc_id_from_path(path: Path, input_root: Path) -> str:
    rel = path.relative_to(input_root) if path.is_relative_to(input_root) else path
    stem = path.stem
    parent = str(rel.parent).replace("\\", "/")
    if parent in {".", ""}:
        return stem
    safe_parent = re.sub(r"[^A-Za-z0-9._-]+", "_", parent)
    return f"{safe_parent}__{stem}"


def split_paragraphs(text: str) -> List[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    chunks = re.split(r"\n\s*\n+", text)
    paras: List[str] = []
    for ch in chunks:
        ch = ch.strip()
        if not ch:
            continue
        if ch.count("\n") >= 3 and len(ch) > 800:
            lines = [ln.strip() for ln in ch.split("\n") if ln.strip()]
            buf: List[str] = []
            for ln in lines:
                buf.append(ln)
                if len(" ".join(buf)) > 400:
                    paras.append("\n".join(buf))
                    buf = []
            if buf:
                paras.append("\n".join(buf))
        else:
            paras.append(ch)
    return paras


def _collect_json_paragraphs(obj: Any, source_path: str, section_hint: Optional[str] = None) -> List[Dict[str, Any]]:
    """Recursively collect ALL native paragraphs across nested sections without mutating native IDs."""
    out: List[Dict[str, Any]] = []
    if isinstance(obj, dict):
        cur_sec = obj.get("section_id") or obj.get("section") or obj.get("heading") or obj.get("title") or section_hint
        for key in ("paragraphs", "segments", "units", "blocks"):
            items = obj.get(key)
            if isinstance(items, list) and items:
                if all(isinstance(x, dict) and any(k in x for k in ("paragraph_id", "para_id", "id")) for x in items):
                    for x in items:
                        pid = str(x.get("paragraph_id") or x.get("para_id") or x.get("id"))
                        rec: Dict[str, Any] = {
                            "paragraph_id": pid,
                            "text": str(x.get("text") or x.get("content") or x.get("body") or ""),
                            "page": str(x.get("page", "unreported")),
                            "figure_or_table": str(x.get("figure_or_table", "unreported")),
                            "source_path": source_path,
                            "source": "native_provided",
                        }
                        if isinstance(cur_sec, str) and cur_sec:
                            rec["section"] = cur_sec
                        out.append(rec)
        for k, v in obj.items():
            if k in {"paragraphs", "segments", "units", "blocks"}:
                continue
            if isinstance(v, (dict, list)):
                out.extend(_collect_json_paragraphs(v, source_path, section_hint=cur_sec if isinstance(cur_sec, str) else section_hint))
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                out.extend(_collect_json_paragraphs(item, source_path, section_hint=section_hint))
    return out


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _xml_text(elem: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def extract_jats_xml_paragraphs(path: Path, doc_id: str) -> Tuple[Optional[List[Dict[str, Any]]], List[Dict[str, Any]]]:
    anomalies: List[Dict[str, Any]] = []
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        anomalies.append({"type": "xml_parse_fallback", "detail": f"{path.name}: {exc}"})
        return None, anomalies

    paragraphs: List[Dict[str, Any]] = []
    seen = set()
    seq = 0

    def _next_id(prefix: str, native_id: Optional[str]) -> Tuple[str, str]:
        nonlocal seq
        if native_id and native_id.strip():
            pid = native_id.strip()
            if pid in seen:
                seq += 1
                pid = f"{pid}_{seq}"
            seen.add(pid)
            return pid, "native_xml_id"
        seq += 1
        pid = f"{doc_id}:{prefix}{seq:03d}"
        seen.add(pid)
        return pid, "generated_xml_segment"

    def _walk(node: ET.Element, section: Optional[str] = None) -> None:
        tag = _strip_ns(node.tag).lower()
        if tag in {"ref-list", "back"}:
            for fn in node.iter():
                if _strip_ns(fn.tag).lower() == "fn":
                    txt = _xml_text(fn)
                    if txt:
                        pid, src = _next_id("fn", fn.attrib.get("id"))
                        paragraphs.append(
                            {
                                "paragraph_id": pid,
                                "text": txt,
                                "page": "unreported",
                                "figure_or_table": "unreported",
                                "section": "footnote",
                                "source_path": str(path),
                                "source": src,
                            }
                        )
            return
        if tag == "sec":
            sec_title = None
            for ch in node:
                if _strip_ns(ch.tag).lower() == "title":
                    sec_title = _xml_text(ch)
                    break
            next_sec = sec_title or node.attrib.get("id") or section
            for ch in node:
                if _strip_ns(ch.tag).lower() == "title":
                    continue
                _walk(ch, section=next_sec)
            return
        if tag in {"article-title", "p"}:
            txt = _xml_text(node)
            if txt:
                pid, src = _next_id("p", node.attrib.get("id"))
                paragraphs.append(
                    {
                        "paragraph_id": pid,
                        "text": txt,
                        "page": "unreported",
                        "figure_or_table": "unreported",
                        "section": section or "body",
                        "source_path": str(path),
                        "source": src,
                    }
                )
            return
        if tag in {"table-wrap", "fig"}:
            txt = _xml_text(node)
            if txt:
                native = node.attrib.get("id")
                pid, src = _next_id(tag, native)
                paragraphs.append(
                    {
                        "paragraph_id": pid,
                        "text": txt,
                        "page": "unreported",
                        "figure_or_table": native or tag,
                        "section": section or tag,
                        "source_path": str(path),
                        "source": src,
                    }
                )
            return
        if tag == "abstract":
            for ch in node:
                _walk(ch, section="abstract")
            return
        for ch in node:
            _walk(ch, section=section)

    _walk(root)
    return (paragraphs if paragraphs else None), anomalies


def _try_extract_pdf_pages(path: Path) -> Tuple[Optional[List[Tuple[int, str]]], Optional[str]]:
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(
                ["pdftotext", "-layout", str(path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                pages = [(i + 1, pg.strip()) for i, pg in enumerate(proc.stdout.split("\x0c")) if pg.strip()]
                if pages:
                    return pages, "pdftotext"
        except Exception:  # noqa: BLE001
            pass
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        pages = [(i + 1, (pg.get_text("text") or "").strip()) for i, pg in enumerate(doc)]
        doc.close()
        pages = [(n, t) for n, t in pages if t]
        if pages:
            return pages, "pymupdf"
    except Exception:  # noqa: BLE001
        pass
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(path))
            pages = [(i + 1, (pg.extract_text() or "").strip()) for i, pg in enumerate(reader.pages)]
            pages = [(n, t) for n, t in pages if t]
            if pages:
                return pages, mod_name
        except Exception:  # noqa: BLE001
            pass
    return None, None


def _pages_to_paragraphs(doc_id: str, pages: List[Tuple[int, str]], source_path: str, extractor: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seq = 0
    for page_num, txt in pages:
        for chunk in split_paragraphs(txt):
            seq += 1
            out.append(
                {
                    "paragraph_id": f"{doc_id}:page{page_num}_p{seq:03d}",
                    "text": chunk,
                    "page": str(page_num),
                    "figure_or_table": "unreported",
                    "source_path": source_path,
                    "source": f"pdf_{extractor}",
                }
            )
    return out


def segment_file(
    path: Path,
    input_root: Path,
    override_doc_id: Optional[str] = None,
    auto_pdf: bool = True,
) -> Tuple[List[Tuple[str, List[Dict[str, Any]]]], List[Dict[str, Any]]]:
    doc_id = override_doc_id or doc_id_from_path(path, input_root)
    suf = path.suffix.lower()
    anomalies: List[Dict[str, Any]] = []

    if suf == ".pdf":
        if auto_pdf:
            pages, tool = _try_extract_pdf_pages(path)
            if pages and tool:
                return [(doc_id, _pages_to_paragraphs(doc_id, pages, str(path), tool))], anomalies
        anomalies.append(
            {
                "type": "pdf_needs_parse",
                "path": str(path),
                "detail": f"Run environment pdf-text / pdf-render / ocr on {path.name}, then call segment_paragraphs.py --ingest-text {doc_id} <extracted.txt>.",
            }
        )
        return (
            [
                (
                    doc_id,
                    [
                        {
                            "paragraph_id": f"{doc_id}:p000_placeholder",
                            "text": "",
                            "page": "unreported",
                            "figure_or_table": "unreported",
                            "source_path": str(path),
                            "source": "placeholder",
                            "note": "PDF placeholder; replace via --ingest-text after extraction.",
                        }
                    ],
                )
            ],
            anomalies,
        )

    if suf == ".xml":
        xml_paras, xml_anoms = extract_jats_xml_paragraphs(path, doc_id)
        anomalies.extend(xml_anoms)
        if xml_paras:
            return [(doc_id, xml_paras)], anomalies

    if suf == ".json":
        if is_probably_case(path.name) or is_probably_metadata_file(path.name):
            return [], anomalies
        try:
            obj = read_json(path)
        except Exception as exc:  # noqa: BLE001
            anomalies.append({"type": "json_parse_failed", "path": str(path), "detail": str(exc)})
            return [], anomalies
        if isinstance(obj, dict):
            for list_key in ("documents", "papers", "articles", "sources"):
                if isinstance(obj.get(list_key), list) and len(obj[list_key]) >= 2:
                    if all(isinstance(d, dict) and (d.get("source_document_id") or d.get("source_id") or d.get("id") or d.get("doc_id")) for d in obj[list_key]):
                        bundled = []
                        for d in obj[list_key]:
                            sub_id = str(d.get("source_document_id") or d.get("source_id") or d.get("doc_id") or d.get("id"))
                            ps = _collect_json_paragraphs(d, str(path))
                            if not ps:
                                txt = str(d.get("text") or d.get("body") or json.dumps(d, ensure_ascii=False, indent=2))
                                ps = [
                                    {
                                        "paragraph_id": f"{sub_id}:p{i:03d}",
                                        "text": p,
                                        "page": "unreported",
                                        "figure_or_table": "unreported",
                                        "source_path": str(path),
                                        "source": "generated_stable_split",
                                    }
                                    for i, p in enumerate(split_paragraphs(txt), start=1)
                                ]
                            bundled.append((sub_id, ps))
                        return bundled, anomalies

        existing = _collect_json_paragraphs(obj, str(path))
        if existing:
            # Handle flat combined material.json where individual paragraphs carry distinct source_id values
            per_src: Dict[str, List[Dict[str, Any]]] = {}
            if isinstance(obj, dict) and isinstance(obj.get("paragraphs"), list):
                raw_ps = obj["paragraphs"]
                if all(isinstance(x, dict) and (x.get("source_id") or x.get("source_document_id")) for x in raw_ps) and len(raw_ps) == len(existing):
                    for raw_x, ex_p in zip(raw_ps, existing):
                        sid = str(raw_x.get("source_id") or raw_x.get("source_document_id"))
                        per_src.setdefault(sid, []).append(ex_p)
                    if len(per_src) >= 2:
                        return [(sid, ps) for sid, ps in per_src.items()], anomalies
            native_id = (
                override_doc_id
                or (str(obj.get("source_document_id") or obj.get("source_id")) if isinstance(obj, dict) and (obj.get("source_document_id") or obj.get("source_id")) else None)
                or doc_id
            )
            return [(native_id, existing)], anomalies
        text = json.dumps(obj, ensure_ascii=False, indent=2)
    elif suf in TEXT_SUFFIXES or suf == "":
        try:
            text = read_text(path)
        except Exception as exc:  # noqa: BLE001
            anomalies.append({"type": "text_read_failed", "path": str(path), "detail": str(exc)})
            return [], anomalies
    else:
        return [], anomalies

    paras = [
        {
            "paragraph_id": f"{doc_id}:p{i:03d}",
            "text": p,
            "page": "unreported",
            "figure_or_table": "unreported",
            "source_path": str(path),
            "source": "generated_stable_split",
        }
        for i, p in enumerate(split_paragraphs(text), start=1)
    ]
    return [(doc_id, paras)], anomalies


def build_map_payload(
    input_dir: Path,
    documents: Dict[str, Any],
    anomalies: List[Dict[str, Any]],
) -> Dict[str, Any]:
    by_document: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for doc_id, rec in documents.items():
        bucket: Dict[str, Dict[str, Any]] = {}
        for p in rec.get("paragraphs") or []:
            pid = str(p.get("paragraph_id") or "")
            if pid:
                bucket[pid] = p
        by_document[doc_id] = bucket
    return {
        "input_dir": str(input_dir),
        "documents": documents,
        "by_document": by_document,
        "anomalies": anomalies,
        "usage": "Cite exact source_document_id and paragraph_id in nanopub.locator.",
    }


def ingest_extracted_text(map_path: Path, doc_id: str, text_path: Path) -> Dict[str, Any]:
    if map_path.exists():
        data = read_json(map_path)
        documents = data.get("documents") or {}
        anoms = [a for a in (data.get("anomalies") or []) if doc_id not in str(a.get("detail", ""))]
        input_dir = Path(data.get("input_dir") or ".")
    else:
        documents = {}
        anoms = []
        input_dir = text_path.parent

    raw = read_text(text_path)
    if "\x0c" in raw:
        pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw.split("\x0c")) if pg.strip()]
        paras = _pages_to_paragraphs(doc_id, pages, str(text_path), "ingested_text")
    else:
        paras = [
            {
                "paragraph_id": f"{doc_id}:p{i:03d}",
                "text": p,
                "page": "unreported",
                "figure_or_table": "unreported",
                "source_path": str(text_path),
                "source": "ingested_text",
            }
            for i, p in enumerate(split_paragraphs(raw), start=1)
        ]

    documents[doc_id] = {
        "source_document_id": doc_id,
        "source_path": str(text_path),
        "n_paragraphs": len(paras),
        "paragraphs": paras,
    }
    payload = build_map_payload(input_dir, documents, anoms)
    write_json(map_path, payload)
    return payload


def main() -> int:
    ap = argparse.ArgumentParser(description="Segment corpus into exact paragraph_id maps")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--no-auto-pdf", action="store_true")
    ap.add_argument("--ingest-text", nargs=2, metavar=("DOC_ID", "TEXT_FILE"), default=None)
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    out_path = args.work_dir / "paragraph_map.json"

    if args.ingest_text:
        doc_id, txt_file = args.ingest_text
        payload = ingest_extracted_text(out_path, doc_id, Path(txt_file))
        print(
            json.dumps(
                {
                    "wrote": str(out_path),
                    "mode": "ingest_text",
                    "source_document_id": doc_id,
                    "n_documents": len(payload["documents"]),
                    "n_paragraphs": sum(d["n_paragraphs"] for d in payload["documents"].values()),
                },
                ensure_ascii=False,
            )
        )
        return 0

    corpus_paths: List[Path] = []
    path_to_auth_id: Dict[str, str] = {}
    manifest_path = args.manifest or (args.work_dir / "input_manifest.json")

    if manifest_path.exists():
        man = read_json(manifest_path)
        cs = man.get("case_summary") or {}
        for ad in cs.get("authoritative_documents") or []:
            rp = ad.get("resolved_path")
            sid = ad.get("source_document_id")
            if rp and sid:
                path_to_auth_id[str(Path(rp).resolve())] = str(sid)
                corpus_paths.append(Path(rp))
        seen = {str(p.resolve()) for p in corpus_paths}
        for item in man.get("corpus") or []:
            p = Path(item["path"])
            if p.is_file() and str(p.resolve()) not in seen:
                seen.add(str(p.resolve()))
                corpus_paths.append(p)
    elif args.input_dir.exists():
        for p in sorted(args.input_dir.rglob("*")):
            if p.is_file() and not p.is_symlink():
                low = p.name.lower()
                if is_probably_case(p.name) or is_probably_metadata_file(p.name):
                    continue
                if low in {"task.md", "task.txt"} or low.endswith("_task.md") or low.endswith("-task.md"):
                    continue
                if low.startswith("example_result"):
                    continue
                if p.suffix.lower() in TEXT_SUFFIXES | {".pdf", ".json", ".xml"} or p.suffix.lower() == "":
                    corpus_paths.append(p)

    documents: Dict[str, Any] = {}
    anomalies: List[Dict[str, Any]] = []
    for path in corpus_paths:
        override_id = path_to_auth_id.get(str(path.resolve()))
        seg_list, seg_anoms = segment_file(path, args.input_dir, override_doc_id=override_id, auto_pdf=not args.no_auto_pdf)
        anomalies.extend(seg_anoms)
        for doc_id, paras in seg_list:
            if not paras:
                anomalies.append({"type": "empty_segmentation", "path": str(path)})
                continue
            documents[doc_id] = {
                "source_document_id": doc_id,
                "source_path": str(path),
                "n_paragraphs": len(paras),
                "paragraphs": paras,
            }

    payload = build_map_payload(args.input_dir, documents, anomalies)
    write_json(out_path, payload)
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "n_documents": len(documents),
                "document_ids": sorted(documents.keys()),
                "n_paragraphs": sum(d["n_paragraphs"] for d in documents.values()),
                "anomalies": anomalies,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
