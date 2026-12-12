#!/usr/bin/env python3
"""Segment corpus texts/JSON/JATS-XML/PDF into exact paragraph_id maps without mutating native IDs."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import (
    default_input_dir,
    default_work_dir,
    ensure_dir,
    is_probably_metadata_file,
    is_probably_workorder,
    load_merged_workorder,
    read_json,
    read_text,
    write_json,
)
from corpus_hygiene import analyze_corpus_hygiene
from corpus_radar import write_radar_artifacts

PARA_SPLIT_RE = re.compile(r"(?:\r?\n[ \t]*){2,}")


def _rel_display_path(path: Path, input_root: Optional[Path]) -> str:
    """Store relative path when inside input_root so local absolute host paths never leak into snapshots."""
    if input_root:
        try:
            return path.resolve().relative_to(input_root.resolve()).as_posix()
        except Exception:
            pass
    return path.name


def stable_doc_id(path: Path, input_root: Optional[Path] = None) -> str:
    """Fallback doc_id from filename when workorder does not supply an explicit source_document_id."""
    if input_root and path.is_relative_to(input_root):
        rel = path.relative_to(input_root)
    else:
        rel = Path(path.name)
    if len(rel.parts) == 1:
        base = rel.stem
    else:
        base = (
            rel.with_suffix("").as_posix()
            if rel.suffix.lower()
            in {".md", ".markdown", ".txt", ".json", ".csv", ".tsv", ".html", ".xml", ".tex", ".pdf"}
            else rel.as_posix()
        )
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base)


def paragraphs_from_text(text: str) -> List[str]:
    parts = [p.strip() for p in PARA_SPLIT_RE.split(text) if p.strip()]
    if parts:
        return parts
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines if lines else ([text.strip()] if text.strip() else [])


def _collect_existing_paragraphs(obj: Any, section_hint: Optional[str] = None) -> List[Dict[str, Any]]:
    """Recursively collect ALL native paragraph items across nested sections (never stops at section 1)."""
    out: List[Dict[str, Any]] = []
    if isinstance(obj, dict):
        cur_sec = obj.get("section_id") or obj.get("section") or obj.get("heading") or obj.get("title") or section_hint
        for key in ("paragraphs", "segments", "units", "blocks"):
            items = obj.get(key)
            if isinstance(items, list) and items:
                if all(isinstance(x, dict) and any(k in x for k in ("paragraph_id", "para_id", "id")) for x in items):
                    for x in items:
                        pid = x.get("paragraph_id") or x.get("para_id") or x.get("id")
                        text = x.get("text") or x.get("content") or x.get("body") or ""
                        rec: Dict[str, Any] = {
                            "paragraph_id": str(pid),
                            "text": str(text),
                            "source": "native_provided",
                        }
                        if cur_sec and isinstance(cur_sec, str):
                            rec["section"] = cur_sec
                        if x.get("page") is not None:
                            rec["page"] = x.get("page")
                        out.append(rec)
        # Recurse into child dicts/lists (e.g., sections[], body, content)
        for k, v in obj.items():
            if k in {"paragraphs", "segments", "units", "blocks"}:
                continue
            if isinstance(v, (dict, list)):
                out.extend(_collect_existing_paragraphs(v, section_hint=cur_sec if isinstance(cur_sec, str) else section_hint))
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                out.extend(_collect_existing_paragraphs(item, section_hint=section_hint))
    return out


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


_BLOCK_SEP_TAGS = {"p", "label", "title", "li", "fn", "tr"}


def _xml_text(elem: ET.Element) -> str:
    """Serialize XML element text while preserving scientific <sup> exponents/ions, tight <sub> chemical formulas,
    <alternatives> deduplication, and whitespace between sibling block children."""
    parts: List[str] = []

    def _rec(n: ET.Element) -> None:
        t = _strip_ns(n.tag).lower()
        if t == "alternatives":
            # Prefer <tex-math> inside <alternatives> (avoid duplicating TeX + MathML)
            children = list(n)
            picked = next((c for c in children if _strip_ns(c.tag).lower() == "tex-math"), children[0] if children else None)
            if picked is not None:
                _rec(picked)
            if n.tail:
                parts.append(n.tail)
            return
        if t == "sup":
            inner = re.sub(r"\s+", "", "".join(n.itertext())).replace("−", "-")
            has_xref = any(_strip_ns(c.tag).lower() == "xref" for c in n.iter())
            if inner:
                prev_tail = "".join(parts).rstrip(" ")
                is_ion = bool(re.fullmatch(r"\d*[+-]", inner) and re.search(r"[A-Za-z\)]$", prev_tail))
                is_neg_exp = bool(
                    re.fullmatch(r"-\d+", inner)
                    and re.search(r"(?:10|\)|(?:^|[^A-Za-z])(?:m|cm|mm|nm|km|um|μm|g|kg|mg|L|mL|s|ms|h|mol|K|W|V|A|Hz|Pa|eV|M))$", prev_tail)
                )
                is_pos_exp = bool(
                    re.fullmatch(r"[234]", inner)
                    and not re.search(r"\b(?:19|20)\d{2}$|(?:Table|Fig\.?|Section|Ref\.?)\s*\d+$", prev_tail, re.I)
                    and re.search(r"(?:\b10|(?:^|[^A-Za-z])(?:m|cm|mm|nm|km|um|μm|s|L|R|r|x|y|n|χ))$", prev_tail)
                )
                if (not has_xref) and (is_ion or is_neg_exp or is_pos_exp):
                    while parts and parts[-1].endswith(" "):
                        parts[-1] = parts[-1].rstrip(" ")
                        if parts[-1]:
                            break
                    parts.append(f"^{inner}")
                else:
                    parts.append(f"[{inner}]")
            if n.tail:
                parts.append(n.tail)
            return
        if t == "sub":
            inner = re.sub(r"\s+", "", "".join(n.itertext()))
            if inner:
                while parts and parts[-1].endswith(" "):
                    parts[-1] = parts[-1].rstrip(" ")
                    if parts[-1]:
                        break
                parts.append(inner)
            if n.tail:
                parts.append(n.tail)
            return
        if t in _BLOCK_SEP_TAGS and parts and not parts[-1].endswith((" ", "\n")):
            parts.append(" ")
        if n.text:
            parts.append(n.text)
        for ch in n:
            _rec(ch)
        if t in _BLOCK_SEP_TAGS and parts and not parts[-1].endswith((" ", "\n")):
            parts.append(" ")
        if n.tail:
            parts.append(n.tail)

    _rec(elem)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _xml_table_markdown(table_wrap: ET.Element) -> str:
    """Render JATS <table-wrap> with label/caption, pipe-delimited Markdown rows, AND <table-wrap-foot> footnotes."""
    header_bits: List[str] = []
    footer_bits: List[str] = []
    for ch in table_wrap:
        ct = _strip_ns(ch.tag).lower()
        if ct in {"label", "caption"}:
            txt = _xml_text(ch)
            if txt:
                header_bits.append(txt)
        elif ct == "table-wrap-foot":
            fns = [fn for fn in ch.iter() if _strip_ns(fn.tag).lower() == "fn"]
            if fns:
                for fn in fns:
                    ft = _xml_text(fn)
                    if ft:
                        footer_bits.append(ft)
            else:
                ft = _xml_text(ch)
                if ft:
                    footer_bits.append(ft)
    rows: List[str] = []
    for tr in table_wrap.iter():
        if _strip_ns(tr.tag).lower() == "tr":
            cells = [_xml_text(td).replace("|", "/") for td in tr if _strip_ns(td.tag).lower() in {"th", "td"}]
            if any(cells):
                rows.append("| " + " | ".join(cells) + " |")
    if rows:
        prefix = (" ".join(header_bits) + "\n") if header_bits else ""
        suffix = ("\n" + "\n".join(footer_bits)) if footer_bits else ""
        return prefix + "\n".join(rows) + suffix
    return _xml_text(table_wrap)


def extract_jats_xml_paragraphs(path: Path, doc_id: str) -> Tuple[Optional[List[Dict[str, Any]]], List[Dict[str, Any]]]:
    """Parse JATS / scholarly XML preserving native <p id=...>, <table-wrap id=...>, <fig id=...> IDs."""
    anomalies: List[Dict[str, Any]] = []
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        anomalies.append({"type": "xml_parse_fallback", "detail": f"{path.name}: {exc}"})
        return None, anomalies

    paragraphs: List[Dict[str, Any]] = []
    seen_ids = set()
    auto_idx = 0

    def _next_id(prefix: str, native_id: Optional[str]) -> Tuple[str, str]:
        nonlocal auto_idx
        if native_id and native_id.strip():
            pid = native_id.strip()
            if pid in seen_ids:
                auto_idx += 1
                pid = f"{pid}_{auto_idx}"
            seen_ids.add(pid)
            return pid, "native_xml_id"
        auto_idx += 1
        pid = f"{doc_id}:{prefix}{auto_idx:03d}"
        seen_ids.add(pid)
        return pid, "generated_xml_segment"

    def _walk(node: ET.Element, section: Optional[str] = None) -> None:
        tag = _strip_ns(node.tag).lower()
        if tag in {"ref-list", "back"}:
            # Skip bibliography noise unless references have explicit ids referenced; still capture <fn>
            for fn in node.iter():
                if _strip_ns(fn.tag).lower() == "fn":
                    txt = _xml_text(fn)
                    if txt:
                        pid, src = _next_id("fn", fn.attrib.get("id"))
                        paragraphs.append({"paragraph_id": pid, "text": txt, "source": src, "section": "footnote"})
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
                rec: Dict[str, Any] = {"paragraph_id": pid, "text": txt, "source": src}
                if section:
                    rec["section"] = section
                paragraphs.append(rec)
            return

        if tag == "table-wrap":
            txt = _xml_table_markdown(node)
            if txt:
                pid, src = _next_id(tag, node.attrib.get("id"))
                rec = {"paragraph_id": pid, "text": txt, "source": src, "element_type": "table", "evidence_modality": "table"}
                if section:
                    rec["section"] = section
                paragraphs.append(rec)
            return

        if tag == "fig":
            txt = _xml_text(node)
            if txt:
                pid, src = _next_id(tag, node.attrib.get("id"))
                rec = {"paragraph_id": pid, "text": txt, "source": src, "element_type": "fig", "evidence_modality": "figure_caption"}
                if section:
                    rec["section"] = section
                paragraphs.append(rec)
            return

        if tag == "disp-formula":
            txt = _xml_text(node)
            if txt:
                pid, src = _next_id("eq", node.attrib.get("id"))
                rec = {"paragraph_id": pid, "text": txt, "source": src, "element_type": "formula", "evidence_modality": "formula"}
                if section:
                    rec["section"] = section
                paragraphs.append(rec)
            return

        if tag == "abstract":
            for ch in node:
                _walk(ch, section="abstract")
            return

        for ch in node:
            _walk(ch, section=section)

    _walk(root)
    return (paragraphs if paragraphs else None), anomalies


def _pdf_pages_have_real_text(pages: List[Tuple[int, str]], total_pages: int) -> bool:
    """Reject scanned PDFs that only contain 1-line watermarks or headers (< 200 alnum chars or < 60 chars/page)."""
    if not pages:
        return False
    alnum_total = sum(len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", t)) for _, t in pages)
    if alnum_total < 200:
        return False
    if total_pages >= 2 and (alnum_total / max(1, total_pages)) < 60:
        return False
    return True


def _try_extract_pdf_pages(path: Path, max_pages: int = 60, time_budget_s: float = 30.0) -> Tuple[Optional[List[Tuple[int, str]]], Optional[str]]:
    """Column-safe offline PDF text extraction with page cap, time budget, and scanned-watermark density guard."""
    # 1) PyMuPDF (fitz) with text-only block filter (b[6] == 0) & 2-column reading-order sort
    t0 = time.monotonic()
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        total_pages = len(doc)
        pages: List[Tuple[int, str]] = []
        for idx, page in enumerate(doc, start=1):
            if idx > max_pages or (time.monotonic() - t0) > time_budget_s:
                break
            w = float(getattr(page.rect, "width", 612.0) or 612.0)
            raw_blocks = [b for b in (page.get_text("blocks") or []) if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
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
                t = (page.get_text("text") or "").strip()
            if t:
                pages.append((idx, t))
        doc.close()
        if _pdf_pages_have_real_text(pages, total_pages):
            return pages, "pymupdf"
    except Exception:  # noqa: BLE001
        pass

    # 2) Plain pdftotext WITHOUT -layout (avoids 2-column horizontal interleaving and huge whitespace bloat!)
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(
                ["pdftotext", "-l", str(max_pages), str(path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                raw_pages = proc.stdout.split("\x0c")
                pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw_pages) if pg.strip()]
                if _pdf_pages_have_real_text(pages, len(raw_pages)):
                    return pages, "pdftotext"
        except Exception:  # noqa: BLE001
            pass

    # 3) pypdf / PyPDF2 with page cap and time budget
    t1 = time.monotonic()
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(path))
            total_pages = len(reader.pages)
            pages = []
            for idx, page in enumerate(reader.pages[:max_pages], start=1):
                if (time.monotonic() - t1) > time_budget_s:
                    break
                t = (page.extract_text() or "").strip()
                if t:
                    pages.append((idx, t))
            if _pdf_pages_have_real_text(pages, total_pages):
                return pages, mod_name
        except Exception:  # noqa: BLE001
            pass

    return None, None


_MD_HEADING_RE = re.compile(r"^#{1,4}\s+(.+?)\s*$")
_PLAIN_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(abstract|introduction|background|methods?|materials?\s+and\s+methods?|experimental|results?|discussion|limitations?|conclusions?|references|bibliography|acknowledg\w*|supplementary|appendix|"
    r"摘要|引言|背景|方法|实验方法|材料与方法|结果|讨论|局限性?|结论|参考文献|致谢|附录)\b[:：]?\s*$",
    re.I,
)


def _detect_section_heading(chunk: str) -> Optional[str]:
    """Detect Markdown or standalone scholarly section heading to populate rec['section'] for .md/.txt/.pdf."""
    s = (chunk or "").strip()
    if not s or len(s) > 120 or "\n" in s:
        return None
    m = _MD_HEADING_RE.match(s)
    if m:
        return m.group(1).strip()[:80]
    m2 = _PLAIN_HEADING_RE.match(s)
    if m2:
        return s[:80]
    return None


def _unwrap_pdf_chunk(chunk: str) -> str:
    s = re.sub(r"([a-z])-\n([a-z])", r"\1\2", chunk or "")
    return re.sub(r"[ \t]*\n[ \t]*", " ", s).strip()


def segment_pdf_text_to_paragraphs(doc_id: str, pages: List[Tuple[int, str]], extractor: str) -> List[Dict[str, Any]]:
    paragraphs: List[Dict[str, Any]] = []
    seq = 0
    cur_sec: Optional[str] = None
    for page_num, text in pages:
        for raw_chunk in paragraphs_from_text(text):
            chunk = _unwrap_pdf_chunk(raw_chunk)
            if not chunk:
                continue
            hd = _detect_section_heading(chunk)
            if hd:
                cur_sec = hd
            seq += 1
            rec: Dict[str, Any] = {
                "paragraph_id": f"{doc_id}:page{page_num}_p{seq:03d}",
                "page": page_num,
                "text": chunk,
                "source": f"pdf_extracted_{extractor}",
            }
            if cur_sec:
                rec["section"] = cur_sec
            paragraphs.append(rec)
    return paragraphs


def segment_file(
    path: Path,
    input_root: Path,
    override_doc_id: Optional[str] = None,
    auto_pdf: bool = True,
) -> List[Dict[str, Any]]:
    """Segment a file into one or more document entries (handles multi-doc JSON bundles too)."""
    doc_id = override_doc_id or stable_doc_id(path, input_root)
    suf = path.suffix.lower()
    anomalies: List[Dict[str, Any]] = []

    if suf == ".pdf":
        if auto_pdf:
            pages, tool = _try_extract_pdf_pages(path)
            if pages and tool:
                paras = segment_pdf_text_to_paragraphs(doc_id, pages, tool)
                return [
                    {
                        "source_document_id": doc_id,
                        "path": str(path),
                        "paragraphs": paras,
                        "anomalies": anomalies,
                        "extractor": tool,
                    }
                ]
        anomalies.append(
            {
                "type": "pdf_needs_runtime_parse",
                "detail": (
                    f"PDF '{path.name}' could not be auto-parsed by local stdlib/CLI tools. "
                    "Run environment pdf-text / pdf-render / ocr on the actual file, then call "
                    f"segment_paragraphs.py --ingest-text {doc_id} <extracted.txt>."
                ),
            }
        )
        return [
            {
                "source_document_id": doc_id,
                "path": str(path),
                "paragraphs": [
                    {
                        "paragraph_id": f"{doc_id}:pdf_unparsed",
                        "text": "",
                        "source": "placeholder",
                        "note": "Replace via --ingest-text after PDF parse; do not invent content.",
                    }
                ],
                "anomalies": anomalies,
            }
        ]

    if suf == ".xml":
        xml_paras, xml_anoms = extract_jats_xml_paragraphs(path, doc_id)
        anomalies.extend(xml_anoms)
        if xml_paras:
            return [
                {
                    "source_document_id": doc_id,
                    "path": str(path),
                    "paragraphs": xml_paras,
                    "anomalies": anomalies,
                }
            ]

    if suf == ".json":
        try:
            obj = read_json(path)
        except Exception as exc:  # noqa: BLE001
            anomalies.append({"type": "json_parse_failed", "detail": str(exc)})
            return [{"source_document_id": doc_id, "path": str(path), "paragraphs": [], "anomalies": anomalies}]

        # Multi-document JSON bundle (dict with documents/papers/articles/sources, or top-level list of doc dicts)
        bundle_list: Optional[List[Any]] = None
        if isinstance(obj, dict):
            for list_key in ("documents", "papers", "articles", "sources"):
                cand = obj.get(list_key)
                if isinstance(cand, list) and len(cand) >= 1:
                    bundle_list = cand
                    break
        elif isinstance(obj, list) and len(obj) >= 2:
            bundle_list = obj

        def _extract_sub_id(d: Dict[str, Any]) -> Optional[str]:
            for k in ("source_document_id", "source_id", "document_id", "doc_id", "id"):
                v = d.get(k)
                if v:
                    return str(v)
            return None

        if (
            bundle_list is not None
            and all(isinstance(d, dict) and _extract_sub_id(d) is not None for d in bundle_list)
            and any(
                d.get("paragraphs") or d.get("sections") or d.get("text") or d.get("body") or d.get("content") or d.get("abstract")
                for d in bundle_list
            )
        ):
            bundled: List[Dict[str, Any]] = []
            for d in bundle_list:
                sub_id = _extract_sub_id(d) or doc_id
                existing = _collect_existing_paragraphs(d)
                if not existing:
                    txt = (
                        d.get("text")
                        or d.get("body")
                        or d.get("content")
                        or d.get("abstract")
                        or json.dumps(d, ensure_ascii=False, indent=2)
                    )
                    existing = [
                        {"paragraph_id": f"{sub_id}:p{i:03d}", "text": p, "source": "generated_stable_split"}
                        for i, p in enumerate(paragraphs_from_text(str(txt)), start=1)
                    ]
                bundled.append(
                    {
                        "source_document_id": sub_id,
                        "path": str(path),
                        "paragraphs": existing,
                        "anomalies": [],
                    }
                )
            return bundled

        # Single document JSON with native paragraphs (possibly across nested sections)
        existing = _collect_existing_paragraphs(obj)
        if existing:
            # Handle flat combined material.json where individual paragraphs carry distinct source_id values
            if isinstance(obj, dict) and isinstance(obj.get("paragraphs"), list):
                raw_ps = obj["paragraphs"]
                if all(isinstance(x, dict) and (x.get("source_id") or x.get("source_document_id")) for x in raw_ps) and len(raw_ps) == len(existing):
                    per_src: Dict[str, List[Dict[str, Any]]] = {}
                    for raw_x, ex_p in zip(raw_ps, existing):
                        sid = str(raw_x.get("source_id") or raw_x.get("source_document_id"))
                        per_src.setdefault(sid, []).append(ex_p)
                    if len(per_src) >= 2:
                        return [
                            {"source_document_id": sid, "path": str(path), "paragraphs": ps, "anomalies": []}
                            for sid, ps in per_src.items()
                        ]
            native_doc_id = (
                override_doc_id
                or (_extract_sub_id(obj) if isinstance(obj, dict) else None)
                or doc_id
            )
            # CRITICAL: Preserve exact native paragraph_id without mutating it!
            return [
                {
                    "source_document_id": native_doc_id,
                    "path": str(path),
                    "paragraphs": existing,
                    "anomalies": anomalies,
                }
            ]

        text = json.dumps(obj, ensure_ascii=False, indent=2)
        paras = paragraphs_from_text(text)
    else:
        try:
            text = read_text(path)
        except Exception as exc:  # noqa: BLE001
            anomalies.append({"type": "text_read_failed", "detail": str(exc)})
            return [{"source_document_id": doc_id, "path": str(path), "paragraphs": [], "anomalies": anomalies}]
        paras = paragraphs_from_text(text)

    paragraphs = []
    cur_sec: Optional[str] = None
    for i, p in enumerate(paras, start=1):
        hd = _detect_section_heading(p)
        if hd:
            cur_sec = hd
        rec_p: Dict[str, Any] = {"paragraph_id": f"{doc_id}:p{i:03d}", "text": p, "source": "generated_stable_split"}
        if cur_sec:
            rec_p["section"] = cur_sec
        paragraphs.append(rec_p)
    return [
        {
            "source_document_id": doc_id,
            "path": str(path),
            "paragraphs": paragraphs,
            "anomalies": anomalies,
        }
    ]


def build_paragraph_map_payload(
    docs: List[Dict[str, Any]],
    all_anomalies: List[Dict[str, Any]],
    input_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Store paragraph text ONCE in canonical by_document + lightweight documents metadata (eliminates 3x bloat)."""
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    doc_meta: List[Dict[str, Any]] = []
    for d in docs:
        sid = str(d["source_document_id"])
        raw_p = Path(str(d.get("path") or sid))
        disp_p = _rel_display_path(raw_p, input_root) if raw_p.is_absolute() else str(d.get("path") or sid)
        paras = d.get("paragraphs") or []
        doc_meta.append(
            {
                "source_document_id": sid,
                "path": disp_p,
                "n_paragraphs": len(paras),
                "anomalies": d.get("anomalies") or [],
            }
        )
        for para in paras:
            pid = str(para["paragraph_id"])
            rec: Dict[str, Any] = {
                "source_document_id": sid,
                "text": para.get("text", ""),
                "source": para.get("source"),
            }
            if para.get("page") is not None:
                rec["page"] = para.get("page")
            if para.get("section"):
                rec["section"] = para.get("section")
            if para.get("element_type"):
                rec["element_type"] = para.get("element_type")
            if para.get("evidence_modality"):
                rec["evidence_modality"] = para.get("evidence_modality")
            by_doc.setdefault(sid, {})[pid] = rec

    return {
        "documents": doc_meta,
        "by_document": by_doc,
        "anomalies": all_anomalies,
    }


def write_reader_artifacts(
    payload: Dict[str, Any],
    work_dir: Path,
    input_dir: Optional[Path] = None,
) -> Tuple[Path, Path]:
    """Emit tiny doc_index.json (<2KB), corpus_hygiene.json, and per-doc indexed_docs/<doc_id>.txt."""
    import hashlib
    indexed_dir = ensure_dir(work_dir / "indexed_docs")
    by_doc = payload.get("by_document") or {}
    index_docs: List[Dict[str, Any]] = []
    for dmeta in payload.get("documents") or []:
        sid = str(dmeta.get("source_document_id") or "")
        if not sid:
            continue
        pdict = by_doc.get(sid) or {}
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", sid).strip("_") or "doc"
        if safe_stem != sid:
            safe_name = f"{safe_stem}_{hashlib.sha1(sid.encode('utf-8')).hexdigest()[:6]}.txt"
        else:
            safe_name = f"{safe_stem}.txt"
        txt_path = indexed_dir / safe_name
        lines = [f"# Document: {sid} ({len(pdict)} paragraphs)", ""]
        for pid, rec in pdict.items():
            meta: List[str] = []
            if rec.get("section"):
                meta.append(str(rec["section"]))
            if rec.get("page") is not None:
                meta.append(f"p.{rec['page']}")
            meta_tag = f" ({' | '.join(meta)})" if meta else ""
            lines.append(f"[§{pid}]{meta_tag} {rec.get('text', '')}")
        txt_path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
        pids = list(pdict.keys())
        index_docs.append(
            {
                "source_document_id": sid,
                "n_paragraphs": len(pids),
                "indexed_text_file": f"indexed_docs/{safe_name}",
                "sample_paragraph_ids": pids[:5],
                "anomalies": dmeta.get("anomalies") or [],
            }
        )

    # Run deterministic offline corpus hygiene scan (duplicate multi-version + off-topic alerts)
    wo = load_merged_workorder(None, work_dir, input_dir)
    task_text = ""
    if input_dir and (input_dir / "task.md").is_file():
        task_text = (input_dir / "task.md").read_text(encoding="utf-8", errors="ignore")
    hygiene = analyze_corpus_hygiene(payload, workorder=wo, task_text=task_text)
    write_json(work_dir / "corpus_hygiene.json", hygiene)
    radar_md, _, radar_obj = write_radar_artifacts(payload, work_dir, workorder=wo)

    idx_path = work_dir / "doc_index.json"
    write_json(
        idx_path,
        {
            "n_documents": len(index_docs),
            "documents": index_docs,
            "anomalies": payload.get("anomalies") or [],
            "hygiene_alerts": hygiene.get("alerts") or [],
            "alignment_radar_md": str(radar_md.name),
            "n_citation_audits": len(radar_obj.get("citation_fidelity_audit") or []),
            "hint": "Start with /app/work/alignment_radar.md + /app/work/indexed_docs/<doc_id>.txt instead of opening full paragraph_map.json.",
        },
    )
    return idx_path, indexed_dir


def ingest_extracted_text(map_path: Path, doc_id: str, text_path: Path, work_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Replace placeholder paragraphs for a PDF doc with real extracted text and refresh doc_index + indexed_docs."""
    if map_path.exists():
        data = read_json(map_path)
        by_doc = data.get("by_document") or {}
        doc_metas = data.get("documents") or []
        # Reconstruct docs list from existing by_document; anomalies will be rebuilt cleanly per doc
        docs: List[Dict[str, Any]] = []
        for dm in doc_metas:
            sid = str(dm.get("source_document_id") or "")
            if not sid:
                continue
            pdict = by_doc.get(sid) or {}
            docs.append(
                {
                    "source_document_id": sid,
                    "path": dm.get("path") or sid,
                    "paragraphs": [{"paragraph_id": pid, **rec} for pid, rec in pdict.items()],
                    "anomalies": [] if sid == doc_id else list(dm.get("anomalies") or []),
                }
            )
    else:
        docs = []

    raw = read_text(text_path)
    if "\x0c" in raw:
        pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw.split("\x0c")) if pg.strip()]
        paras = segment_pdf_text_to_paragraphs(doc_id, pages, "ingested_text")
    else:
        paras = []
        cur_sec_in: Optional[str] = None
        for i, p in enumerate(paragraphs_from_text(raw), start=1):
            chunk = _unwrap_pdf_chunk(p)
            hd = _detect_section_heading(chunk)
            if hd:
                cur_sec_in = hd
            rec_in: Dict[str, Any] = {"paragraph_id": f"{doc_id}:p{i:03d}", "text": chunk, "source": "ingested_text"}
            if cur_sec_in:
                rec_in["section"] = cur_sec_in
            paras.append(rec_in)

    replaced = False
    for d in docs:
        if d.get("source_document_id") == doc_id:
            d["paragraphs"] = paras
            d["anomalies"] = []
            replaced = True
            break
    if not replaced:
        docs.append(
            {
                "source_document_id": doc_id,
                "path": text_path.name,
                "paragraphs": paras,
                "anomalies": [],
            }
        )

    anoms = [a for d in docs for a in (d.get("anomalies") or [])]
    payload = build_paragraph_map_payload(docs, anoms)
    write_json(map_path, payload)
    write_reader_artifacts(payload, work_dir or map_path.parent)
    return payload


def main() -> int:
    ap = argparse.ArgumentParser(description="Segment corpus into exact paragraph_id maps")
    ap.add_argument("--input-dir", type=Path, default=default_input_dir())
    ap.add_argument("--work-dir", type=Path, default=default_work_dir())
    ap.add_argument("--manifest", type=Path, default=None, help="Optional input_manifest.json")
    ap.add_argument("--paths", nargs="*", default=None, help="Explicit corpus file paths")
    ap.add_argument("--no-auto-pdf", action="store_true", help="Disable automatic offline PDF extraction")
    ap.add_argument(
        "--ingest-text",
        nargs=2,
        metavar=("DOC_ID", "TEXT_FILE"),
        default=None,
        help="Update paragraph_map.json for DOC_ID from an extracted PDF/OCR text file",
    )
    args = ap.parse_args()
    ensure_dir(args.work_dir)
    out_path = args.work_dir / "paragraph_map.json"

    if args.ingest_text:
        doc_id, txt_file = args.ingest_text
        payload = ingest_extracted_text(out_path, doc_id, Path(txt_file), work_dir=args.work_dir)
        n_paras = sum(int(d.get("n_paragraphs") or 0) for d in payload["documents"])
        print(
            json.dumps(
                {
                    "wrote": str(out_path),
                    "doc_index": str(args.work_dir / "doc_index.json"),
                    "mode": "ingest_text",
                    "source_document_id": doc_id,
                    "n_documents": len(payload["documents"]),
                    "n_paragraphs": n_paras,
                },
                ensure_ascii=False,
            )
        )
        return 0

    manifest_path = args.manifest or (args.work_dir / "input_manifest.json")
    path_to_auth_ids: Dict[str, List[str]] = {}
    paths: List[Path] = []
    seen_resolved: set = set()

    if args.paths:
        paths = [Path(p) for p in args.paths]
    elif manifest_path.exists():
        man = read_json(manifest_path)
        wo_sum = man.get("workorder_summary") or {}
        for ad in wo_sum.get("authoritative_documents") or []:
            rp = ad.get("resolved_path")
            sid = ad.get("source_document_id")
            if rp and sid:
                rkey = str(Path(rp).resolve())
                path_to_auth_ids.setdefault(rkey, []).append(str(sid))
                if rkey not in seen_resolved:
                    seen_resolved.add(rkey)
                    paths.append(Path(rp))
        # Also include any corpus files not explicitly listed in workorder
        for item in man.get("corpus") or []:
            p = Path(item["path"])
            rkey = str(p.resolve())
            if rkey not in seen_resolved:
                seen_resolved.add(rkey)
                paths.append(p)
    else:
        if args.input_dir.exists():
            for p in sorted(args.input_dir.rglob("*")):
                if (
                    p.is_file()
                    and not is_probably_workorder(p.name)
                    and not is_probably_metadata_file(p.name)
                    and p.name.lower() not in {"task.md", "task.txt"}
                ):
                    paths.append(p)

    docs: List[Dict[str, Any]] = []
    seen_doc_ids: set = set()
    all_anomalies: List[Dict[str, Any]] = []
    for p in paths:
        if is_probably_workorder(p.name) or is_probably_metadata_file(p.name):
            continue
        auth_ids = path_to_auth_ids.get(str(p.resolve())) or []
        # Only override doc_id when a file maps to a single doc; multi-doc bundle files (material.json) keep per-doc IDs!
        override_id = auth_ids[0] if len(auth_ids) == 1 else None
        seg_docs = segment_file(p, args.input_dir, override_doc_id=override_id, auto_pdf=not args.no_auto_pdf)
        for d in seg_docs:
            sid = str(d.get("source_document_id") or "")
            if sid and sid in seen_doc_ids:
                continue
            seen_doc_ids.add(sid)
            docs.append(d)
            all_anomalies.extend(d.get("anomalies") or [])

    payload = build_paragraph_map_payload(docs, all_anomalies, input_root=args.input_dir)
    write_json(out_path, payload)
    idx_path, _ = write_reader_artifacts(payload, args.work_dir, input_dir=args.input_dir)
    n_paras = sum(int(d.get("n_paragraphs") or 0) for d in payload["documents"])
    print(
        json.dumps(
            {
                "wrote": str(out_path),
                "doc_index": str(idx_path),
                "n_documents": len(payload["documents"]),
                "document_ids": [d["source_document_id"] for d in payload["documents"]],
                "n_paragraphs": n_paras,
                "anomalies": all_anomalies,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
