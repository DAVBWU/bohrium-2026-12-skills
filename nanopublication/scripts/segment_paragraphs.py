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
from mine_candidates import write_candidates_artifacts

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
        if tag == "abstract":
            for ch in node:
                _walk(ch, section="Abstract")
            return
        if tag == "sec":
            sec_title = None
            for ch in node:
                if _strip_ns(ch.tag).lower() == "title":
                    sec_title = _xml_text(ch)
                    break
            raw_sec = sec_title or node.attrib.get("id") or section
            # Keep Abstract prefix on structured Abstract subsections (e.g. Abstract — Methods) so method_anchors skips them
            next_sec = f"Abstract — {raw_sec}" if (section == "Abstract" and raw_sec and not str(raw_sec).lower().startswith("abstract")) else raw_sec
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


def _try_extract_pdf_pages(path: Path) -> Tuple[Optional[List[Tuple[int, str]]], Optional[str], int]:
    """Column-safe PDF text extraction (fitz reading-order -> plain pdftotext -> pdf-text -> pdfplumber -> pypdf).
    Returns (pages_with_text, tool_name, total_page_count).
    """
    total_pages = 0
    try:
        import time
        import fitz  # type: ignore

        t0 = time.monotonic()
        doc = fitz.open(str(path))
        total_pages = len(doc)
        pages = []
        for i, pg in enumerate(doc):
            if i >= 60 or (time.monotonic() - t0) > 30.0:
                break
            # Filter text blocks ONLY (b[6] == 0 prevents '<image: ...>' dumps); only 2-column sort on real 2-col pages
            w = float(getattr(pg.rect, "width", 612.0) or 612.0)
            raw_blocks = [b for b in (pg.get_text("blocks") or []) if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
            full_w = [b for b in raw_blocks if (b[2] - b[0]) > w * 0.58]
            left_col = [b for b in raw_blocks if (b[2] - b[0]) <= w * 0.58 and b[2] <= w * 0.56]
            right_col = [b for b in raw_blocks if (b[2] - b[0]) <= w * 0.58 and b[2] > w * 0.56]
            is_two_col = (
                len(left_col) >= 2
                and len(right_col) >= 2
                and any(b[0] >= w * 0.45 for b in right_col)
                and (min(r[1] for r in right_col) < max(l[3] for l in left_col))
            )
            if is_two_col:
                top_y = min(b[1] for b in (left_col + right_col))
                headers = sorted([b for b in full_w if b[1] <= top_y], key=lambda b: (b[1], b[0]))
                footers = sorted([b for b in full_w if b[1] > top_y], key=lambda b: (b[1], b[0]))
                ordered = (
                    headers
                    + sorted(left_col, key=lambda b: (b[1], b[0]))
                    + sorted(right_col, key=lambda b: (b[1], b[0]))
                    + footers
                )
            else:
                ordered = sorted(raw_blocks, key=lambda b: (b[1], b[0]))
            t = "\n\n".join(str(b[4]).strip() for b in ordered).strip()
            if not t:
                t = (pg.get_text("text") or "").strip()
            if len(t) >= 30:
                pages.append((i + 1, t))
        doc.close()
        if pages:
            return pages, "pymupdf", total_pages
    except Exception:  # noqa: BLE001
        pass

    # Prefer plain pdftotext WITHOUT -layout so 2-column academic PDFs do not interleave horizontally!
    for cli in ("pdftotext", "pdf-text", "pdf-text-tool"):
        if shutil.which(cli):
            try:
                cmd = [cli, str(path), "-"] if cli == "pdftotext" else [cli, str(path)]
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
                if proc.returncode == 0 and proc.stdout.strip():
                    raw_pages = proc.stdout.split("\x0c")
                    total_pages = max(total_pages, len(raw_pages))
                    pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw_pages) if len(pg.strip()) >= 30]
                    if pages:
                        return pages, cli, total_pages
            except Exception:  # noqa: BLE001
                pass

    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(str(path)) as pdf:
            total_pages = max(total_pages, len(pdf.pages))
            pages = [(i + 1, (pg.extract_text() or "").strip()) for i, pg in enumerate(pdf.pages)]
        pages = [(n, t) for n, t in pages if len(t) >= 30]
        if pages:
            return pages, "pdfplumber", total_pages
    except Exception:  # noqa: BLE001
        pass

    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(path))
            total_pages = max(total_pages, len(reader.pages))
            pages = [(i + 1, (pg.extract_text() or "").strip()) for i, pg in enumerate(reader.pages)]
            pages = [(n, t) for n, t in pages if len(t) >= 30]
            if pages:
                return pages, mod_name, total_pages
        except Exception:  # noqa: BLE001
            pass
    return None, None, total_pages


def _unwrap_pdf_paragraph(chunk: str) -> str:
    """Unwrap PDF soft hyphenation and intra-paragraph line breaks so verbatim quotes match char_span."""
    s = re.sub(r"([a-z])-\n([a-z])", r"\1\2", chunk or "")
    return re.sub(r"[ \t]*\n[ \t]*", " ", s).strip()


_PDF_SEC_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(abstract|introduction|background|methods?|materials?\s+and\s+methods?|"
    r"patients?\s+and\s+methods?|results?|discussion|limitations?|conclusions?|acknowledgements?|references?)\b",
    re.I,
)


def _pages_to_paragraphs(doc_id: str, pages: List[Tuple[int, str]], source_path: str, extractor: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seq = 0
    cur_sec = ""
    for page_num, txt in pages:
        for raw_chunk in split_paragraphs(txt):
            chunk = _unwrap_pdf_paragraph(raw_chunk)
            if not chunk:
                continue
            if len(chunk) <= 80 and _PDF_SEC_HEADING_RE.match(chunk):
                cur_sec = chunk
                continue
            seq += 1
            rec = {
                "paragraph_id": f"{doc_id}:page{page_num}_p{seq:03d}",
                "text": chunk,
                "page": str(page_num),
                "figure_or_table": "unreported",
                "source_path": source_path,
                "source": f"pdf_{extractor}",
            }
            if cur_sec:
                rec["section"] = cur_sec
            out.append(rec)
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
            pages, tool, total_pgs = _try_extract_pdf_pages(path)
            if pages and tool:
                return [(doc_id, _pages_to_paragraphs(doc_id, pages, str(path), tool))], anomalies
            if total_pgs > 0:
                anomalies.append(
                    {
                        "type": "pdf_no_text_layer",
                        "path": str(path),
                        "detail": f"PDF {path.name} has {total_pgs} page(s) with no extractable text layer; run ocr / pdf-render then --ingest-text {doc_id}.",
                    }
                )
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

    # Track Markdown/plain-text headings as section metadata so Methods anchors work on MD/TXT papers
    paras: List[Dict[str, Any]] = []
    cur_sec: Optional[str] = None
    seq = 0
    for chunk in split_paragraphs(text):
        first_line = chunk.splitlines()[0].strip()
        m_h = re.match(r"^#{1,4}\s+(.+)$", first_line)
        if m_h:
            cur_sec = m_h.group(1).strip()
            if len(chunk.splitlines()) == 1:
                continue
        seq += 1
        rec_p: Dict[str, Any] = {
            "paragraph_id": f"{doc_id}:p{seq:03d}",
            "text": chunk,
            "page": "unreported",
            "figure_or_table": "unreported",
            "source_path": str(path),
            "source": "generated_stable_split",
        }
        if cur_sec:
            rec_p["section"] = cur_sec
        paras.append(rec_p)
    return [(doc_id, paras)], anomalies


def _extract_doc_bibliographic_meta(doc_id: str, doc_rec: Dict[str, Any]) -> Dict[str, str]:
    """Auto-extract best-effort paper/authors/year/DOI from XML/JSON/Markdown/PDF text for zero-boilerplate source hydration."""
    meta = {"paper": "unreported", "authors": "unreported", "year": "unreported", "version": "unreported", "identifier": "unreported"}
    sp = Path(str(doc_rec.get("source_path") or ""))
    if sp.is_file() and sp.suffix.lower() == ".json":
        try:
            obj = read_json(sp)
            if isinstance(obj, dict):
                # Check multi-doc JSON array first for per-document metadata matching doc_id
                target_obj: Dict[str, Any] = obj
                for lk in ("documents", "papers", "articles", "sources"):
                    if isinstance(obj.get(lk), list):
                        for d in obj[lk]:
                            if isinstance(d, dict) and str(d.get("source_document_id") or d.get("source_id") or d.get("doc_id") or d.get("id") or "") == doc_id:
                                target_obj = d
                                break
                for k, tk in (("title", "paper"), ("paper", "paper"), ("authors", "authors"), ("year", "year"), ("version", "version"), ("doi", "identifier"), ("identifier", "identifier")):
                    if target_obj.get(k) and meta[tk] == "unreported":
                        meta[tk] = str(target_obj[k]) if not isinstance(target_obj[k], list) else "; ".join(str(x) for x in target_obj[k])
        except Exception:
            pass
    elif sp.is_file() and sp.suffix.lower() == ".xml":
        try:
            root = ET.parse(sp).getroot()
            xml_authors: List[str] = []
            pub_year = ""
            fallback_year = ""
            for el in root.iter():
                lt = _strip_ns(el.tag).lower()
                if lt == "article-title" and meta["paper"] == "unreported":
                    meta["paper"] = _xml_text(el)
                elif lt == "article-id" and el.attrib.get("pub-id-type") == "doi" and meta["identifier"] == "unreported":
                    meta["identifier"] = _xml_text(el)
                elif lt == "contrib" and el.attrib.get("contrib-type", "author") == "author":
                    sur = ""
                    giv = ""
                    for sub in el.iter():
                        slt = _strip_ns(sub.tag).lower()
                        if slt == "surname":
                            sur = _xml_text(sub)
                        elif slt == "given-names":
                            giv = _xml_text(sub)
                    full = f"{giv} {sur}".strip() if (giv or sur) else ""
                    if full:
                        xml_authors.append(full)
                elif lt == "pub-date" and not pub_year:
                    for sub in el:
                        if _strip_ns(sub.tag).lower() == "year":
                            yr = _xml_text(sub)
                            if re.match(r"^(19|20)\d{2}$", yr):
                                pub_year = yr
                                break
                elif lt in {"copyright-year", "year"} and not fallback_year:
                    yr = _xml_text(el)
                    if re.match(r"^(19|20)\d{2}$", yr):
                        fallback_year = yr
            if xml_authors and meta["authors"] == "unreported":
                meta["authors"] = "; ".join(xml_authors[:12])
            if meta["year"] == "unreported" and (pub_year or fallback_year):
                meta["year"] = pub_year or fallback_year
        except Exception:
            pass
    elif sp.is_file() and sp.suffix.lower() in {".md", ".markdown", ".txt"}:
        try:
            raw_head = read_text(sp)[:2000]
            m_t = re.search(r"(?m)^\s*\*{0,2}Title(?:\s*\([^)]*\))?:\*{0,2}\s*(.+)$", raw_head, re.I)
            if m_t:
                meta["paper"] = m_t.group(1).strip()
            else:
                m_h1 = re.search(r"(?m)^#\s+(.+)$", raw_head)
                if m_h1 and "EXAMPLE ONLY" not in m_h1.group(1).upper():
                    meta["paper"] = m_h1.group(1).strip()
            m_a = re.search(r"(?m)^\s*\*{0,2}Authors?(?:\s*\([^)]*\))?:\*{0,2}\s*(.+)$", raw_head, re.I)
            if m_a:
                meta["authors"] = re.sub(r"\s*\((?:19|20)\d{2}\).*$", "", m_a.group(1)).strip()
            m_v = re.search(r"(?m)^\s*\*{0,2}Version(?:\s*\([^)]*\))?:\*{0,2}\s*(.+)$", raw_head, re.I)
            if m_v:
                meta["version"] = m_v.group(1).strip()
        except Exception:
            pass
    # Fallback header scan from first 3 paragraphs (covers PDFs & plain text too)
    first_paras = [str(p.get("text") or "").strip() for p in (doc_rec.get("paragraphs") or [])[:3] if str(p.get("text") or "").strip()]
    first_txt = "\n".join(first_paras)
    if meta["paper"] == "unreported" and first_paras:
        p0 = first_paras[0]
        if 15 <= len(p0) <= 220 and not re.match(r"^(abstract|introduction|methods|results)\b", p0, re.I):
            meta["paper"] = p0
    if meta["authors"] == "unreported":
        m_a2 = re.search(r"(?i)\bAuthors?\s*:\s*([^\n]+)", first_txt)
        if m_a2:
            meta["authors"] = re.sub(r"\s*(?:\((?:19|20)\d{2}\)|DOI\s*:).*$", "", m_a2.group(1)).strip()
    if meta["identifier"] == "unreported":
        m_id = re.search(r"\b(10\.\d{4,9}/[^\s,;)\"']+|PMC\d{5,}|PMID:\s*\d{6,}|arXiv:\d{4}\.\d{4,5}(?:v\d+)?|NCT\d{8})\b", first_txt, re.I)
        if m_id:
            meta["identifier"] = m_id.group(1).rstrip(".")
    if meta["year"] == "unreported":
        m_yr = re.search(r"\b(20[0-2]\d|19[89]\d)\b", first_txt)
        if m_yr:
            meta["year"] = m_yr.group(1)
    return meta


def _build_corpus_outline(documents: Dict[str, Any], doc_sources: Dict[str, Dict[str, str]]) -> str:
    lines = ["# Corpus Reading Outline (Compact Index for Atomic Nanopub Extraction)", ""]
    for doc_id, rec in documents.items():
        sm = doc_sources.get(doc_id) or {}
        lines.append(
            f"## Document `{doc_id}` ({rec.get('n_paragraphs', 0)} paragraphs) — "
            f"Paper: {sm.get('paper', 'unreported')} | Year: {sm.get('year', 'unreported')} | ID: `{sm.get('identifier', 'unreported')}`"
        )
        lines.append("")
        for p in rec.get("paragraphs") or []:
            pid = p.get("paragraph_id")
            sec = p.get("section") or ""
            pg = p.get("page") or "unreported"
            txt = re.sub(r"\s+", " ", str(p.get("text") or "")).strip()
            prev = (txt[:220] + "…") if len(txt) > 220 else txt
            tag = f"`{pid}`" + (f" [{sec}]" if sec else "") + (f" (p.{pg})" if pg != "unreported" else "")
            lines.append(f"- {tag}: {prev}")
        lines.append("")
    return "\n".join(lines)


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


def write_indexed_docs(documents: Dict[str, Any], work_dir: Path) -> Path:
    """Emit clean per-doc indexed_docs/<doc_id>.txt with exact [§pid] tags (section/page outside brackets)."""
    import hashlib
    idx_dir = ensure_dir(work_dir / "indexed_docs")
    for doc_id, rec in documents.items():
        paras = rec.get("paragraphs") or []
        raw_id = str(doc_id)
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_id).strip("_") or "doc"
        if safe_stem != raw_id:
            suffix = hashlib.sha1(raw_id.encode("utf-8")).hexdigest()[:6]
            safe = f"{safe_stem}_{suffix}.txt"
        else:
            safe = f"{safe_stem}.txt"
        lines = [f"# Document: {doc_id} ({len(paras)} paragraphs)", ""]
        for p in paras:
            pid = str(p.get("paragraph_id") or "")
            meta: List[str] = []
            sec = p.get("section")
            if sec and str(sec).lower() != "unreported":
                meta.append(str(sec))
            pg = p.get("page")
            if pg not in (None, "", "unreported"):
                meta.append(f"p.{pg}")
            meta_tag = f" ({' | '.join(meta)})" if meta else ""
            lines.append(f"[§{pid}]{meta_tag} {p.get('text', '')}")
        (idx_dir / safe).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return idx_dir


def ingest_extracted_text(map_path: Path, doc_id: str, text_path: Path) -> Dict[str, Any]:
    if map_path.exists():
        data = read_json(map_path)
        documents = data.get("documents") or {}
        anoms = [
            a
            for a in (data.get("anomalies") or [])
            if str(a.get("source_document_id") or "") != doc_id
            and not re.search(rf"\b{re.escape(doc_id)}\b", str(a.get("detail", "")))
        ]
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
        paras = []
        cur_sec: Optional[str] = None
        seq = 0
        for chunk in split_paragraphs(raw):
            first_line = chunk.splitlines()[0].strip()
            m_h = re.match(r"^#{1,4}\s+(.+)$", first_line)
            if m_h:
                cur_sec = m_h.group(1).strip()
                if len(chunk.splitlines()) == 1:
                    continue
            elif len(first_line) <= 60 and re.match(
                r"^(?:\d+\.?\s+)?(?:Abstract|Introduction|Background|Methods?|Materials?\s+and\s+Methods?|Results?|Discussion|Limitations?|Conclusions?|References|摘要|引言|方法|结果|讨论|局限性|结论|参考文献)\b",
                first_line,
                re.I,
            ) and len(chunk.splitlines()) == 1:
                cur_sec = first_line
                continue
            seq += 1
            rec_p: Dict[str, Any] = {
                "paragraph_id": f"{doc_id}:p{seq:03d}",
                "text": chunk,
                "page": "unreported",
                "figure_or_table": "unreported",
                "source_path": str(text_path),
                "source": "ingested_text",
            }
            if cur_sec:
                rec_p["section"] = cur_sec
            paras.append(rec_p)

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
        # Also refresh document_sources.json and corpus_outline.md after ingesting OCR/pdf-text!
        ds_path = args.work_dir / "document_sources.json"
        doc_sources = read_json(ds_path) if ds_path.exists() else {}
        if not isinstance(doc_sources, dict):
            doc_sources = {}
        for did, rec in (payload.get("documents") or {}).items():
            if did == doc_id or did not in doc_sources:
                doc_sources[did] = _extract_doc_bibliographic_meta(did, rec)
        write_json(ds_path, doc_sources)
        outline_path = args.work_dir / "corpus_outline.md"
        outline_path.write_text(_build_corpus_outline(payload["documents"], doc_sources), encoding="utf-8")
        write_indexed_docs(payload["documents"], args.work_dir)
        cand_md, _, _ = write_candidates_artifacts(payload, args.work_dir)
        print(
            json.dumps(
                {
                    "wrote": str(out_path),
                    "corpus_outline": str(outline_path),
                    "claim_candidates": str(cand_md),
                    "document_sources": str(ds_path),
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

    # Auto-extract per-document bibliographic metadata for zero-boilerplate source hydration + compact corpus_outline.md
    doc_sources: Dict[str, Dict[str, str]] = {}
    for doc_id, rec in documents.items():
        doc_sources[doc_id] = _extract_doc_bibliographic_meta(doc_id, rec)
    # Overlay authoritative metadata from discovered case/manifest paths (plus standard fallbacks)
    meta_cands: List[Path] = [args.input_dir / "corpus-manifest.json", args.input_dir / "case.json"]
    if manifest_path.exists():
        try:
            m_disc = read_json(manifest_path)
            cs_m = m_disc.get("case_summary") or {}
            cp = cs_m.get("primary_case") or cs_m.get("case_path")
            if cp:
                meta_cands.append(Path(cp))
            for mp in (m_disc.get("metadata") or m_disc.get("metadata_files") or []):
                if isinstance(mp, dict) and mp.get("path"):
                    meta_cands.append(Path(mp["path"]))
        except Exception:
            pass
    for meta_cand in dict.fromkeys(meta_cands):
        if meta_cand.exists():
            try:
                mobj = read_json(meta_cand)
            except Exception:
                continue
            if isinstance(mobj, dict):
                for d in mobj.get("documents") or mobj.get("sources") or mobj.get("papers") or []:
                    if not isinstance(d, dict):
                        continue
                    sid = str(d.get("source_document_id") or d.get("source_id") or d.get("id") or "")
                    if sid and sid in doc_sources:
                        for k, tk in (("title", "paper"), ("paper", "paper"), ("authors", "authors"), ("year", "year"), ("version", "version"), ("doi", "identifier"), ("identifier", "identifier")):
                            if d.get(k):
                                doc_sources[sid][tk] = str(d[k]) if not isinstance(d[k], list) else "; ".join(str(x) for x in d[k])
    write_json(args.work_dir / "document_sources.json", doc_sources)
    outline_path = args.work_dir / "corpus_outline.md"
    outline_path.write_text(_build_corpus_outline(documents, doc_sources), encoding="utf-8")
    write_indexed_docs(documents, args.work_dir)
    cand_md, _, mined_info = write_candidates_artifacts(payload, args.work_dir)

    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "corpus_outline": str(outline_path),
                "claim_candidates": str(cand_md),
                "n_claim_candidates": mined_info["n_selected"],
                "document_sources": str(args.work_dir / "document_sources.json"),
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
