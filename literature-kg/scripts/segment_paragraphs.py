#!/usr/bin/env python3
"""Build multimodal paragraph_map.json preserving native/JATS IDs across JSON, XML (tables/figs/formulas), MD/TXT, and PDFs."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common import default_input_dir, default_work_dir, ensure_dir, normalize_str, read_json, write_json


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _xml_text_with_markup(elem: ET.Element) -> Tuple[str, List[str]]:
    """Extract readable text while recording preserved <sub>/<sup>/<inline-formula>/<disp-formula>/<tex-math> tokens."""
    markup_tokens: List[str] = []

    def _render(el: ET.Element) -> str:
        lt = _local_tag(el.tag)
        inner = (el.text or "") + "".join(_render(c) + (c.tail or "") for c in el)
        if lt == "sub":
            tok = f"_{{{inner.strip()}}}"
            markup_tokens.append(f"sub:{inner.strip()}")
            return tok
        if lt == "sup":
            tok = f"^{{{inner.strip()}}}"
            markup_tokens.append(f"sup:{inner.strip()}")
            return tok
        if lt in {"inline-formula", "disp-formula", "tex-math"}:
            clean_f = re.sub(r"\s+", " ", inner).strip()
            if clean_f:
                markup_tokens.append(f"{lt}:{clean_f[:100]}")
            return f" {clean_f} "
        return inner

    rendered = re.sub(r"\s+", " ", _render(elem)).strip()
    return rendered, markup_tokens


def _normalize_doi(raw: Any) -> str:
    s = normalize_str(raw)
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s)
    return s.strip()


def _infer_modality(text: str, pid: str = "", explicit: str = "") -> str:
    ex = normalize_str(explicit)
    if ex in {"text", "table", "figure_caption", "formula"}:
        return ex
    low_pid = pid.lower()
    low_t = (text or "").strip().lower()
    if any(k in low_pid for k in ("tab", "table")) or re.match(r"^(?:table\s+\d+|tab\.\s*\d+|\|.*\|)", low_t):
        return "table"
    if any(k in low_pid for k in ("fig", "figure")) or re.match(r"^(?:fig(?:ure)?\.?\s*\d+)", low_t):
        return "figure_caption"
    if any(k in low_pid for k in ("eq", "formula")) or re.search(r"(?:\\begin\{equation\}|\$\$[^$]+\$\$|\beq\.\s*\(?\d+\)?)", low_t):
        return "formula"
    return "text"


def _paras_from_material_obj(obj: Dict[str, Any], fallback_source: str) -> List[Dict[str, Any]]:
    default_source = str(obj.get("source_id") or obj.get("source_document_id") or obj.get("doc_id") or fallback_source)
    out: List[Dict[str, Any]] = []

    def _emit_list(plist: List[Any], sec_hint: str = "", sec_source: str = "") -> None:
        for i, p in enumerate(plist, 1):
            if isinstance(p, str):
                p_source = sec_source or default_source
                pid = f"p-{len(out) + 1:03d}"
                text = p
                section = sec_hint
                page = "unreported"
                origin = "generated"
                mod = _infer_modality(text, pid)
            elif isinstance(p, dict):
                p_source = str(
                    p.get("source_id")
                    or p.get("source_document_id")
                    or p.get("doc_id")
                    or sec_source
                    or default_source
                )
                pid = str(p.get("paragraph_id") or p.get("id") or f"p-{len(out) + 1:03d}")
                text = str(p.get("text") or p.get("content") or "")
                section = str(p.get("section") or sec_hint or "")
                page = str(p.get("page") or "unreported")
                origin = "provided" if (p.get("paragraph_id") or p.get("id")) else "generated"
                mod = _infer_modality(text, pid, str(p.get("modality") or p.get("type") or ""))
            else:
                continue
            out.append(
                {
                    "source_id": p_source,
                    "paragraph_id": pid,
                    "namespaced_id": f"{p_source}:{pid}",
                    "section": section,
                    "modality": mod,
                    "text": text,
                    "page": page,
                    "id_origin": origin,
                }
            )

    if isinstance(obj.get("paragraphs"), list):
        _emit_list(obj["paragraphs"])
    if isinstance(obj.get("sections"), list):
        for sec in obj["sections"]:
            if isinstance(sec, dict):
                stitle = str(sec.get("title") or sec.get("heading") or "")
                ssrc = str(sec.get("source_id") or sec.get("source_document_id") or "")
                if isinstance(sec.get("paragraphs"), list):
                    _emit_list(sec["paragraphs"], sec_hint=stitle, sec_source=ssrc)
    # Multimodal tables / figures / formulas embedded in JSON
    for key, mod_name in (("tables", "table"), ("figures", "figure_caption"), ("formulas", "formula")):
        for idx, item in enumerate(obj.get(key) or [], 1):
            if isinstance(item, dict):
                item_src = str(item.get("source_id") or item.get("source_document_id") or default_source)
                pid = str(item.get("id") or item.get(f"{mod_name}_id") or f"{mod_name}-{idx:02d}")
                txt = str(item.get("caption") or item.get("text") or item.get("content") or json.dumps(item, ensure_ascii=False))
                out.append(
                    {
                        "source_id": item_src,
                        "paragraph_id": pid,
                        "namespaced_id": f"{item_src}:{pid}",
                        "section": str(item.get("section") or key),
                        "modality": mod_name,
                        "text": txt,
                        "page": str(item.get("page") or "unreported"),
                        "id_origin": "provided" if (item.get("id") or item.get(f"{mod_name}_id")) else "generated",
                    }
                )
    return out


def _xml_text(elem: ET.Element) -> str:
    if _local_tag(elem.tag) == "table-wrap":
        rows: List[str] = []
        for child in elem.iter():
            lt = _local_tag(child.tag)
            if lt in {"label", "caption"}:
                t = re.sub(r"\s+", " ", "".join(child.itertext())).strip()
                if t:
                    rows.append(t)
            elif lt == "tr":
                cells = [
                    re.sub(r"\s+", " ", "".join(td.itertext())).strip()
                    for td in child
                    if _local_tag(td.tag) in {"td", "th"}
                ]
                cells = [c for c in cells if c]
                if cells:
                    rows.append(" | ".join(cells))
        if rows:
            return "\n".join(rows)
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def parse_jats_xml(xml_path: Path, source_id: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Extract JATS XML paragraphs, table-wraps, figure captions, display formulas, markup tokens, and metadata."""
    out: List[Dict[str, Any]] = []
    meta: Dict[str, Any] = {"xml_path": str(xml_path), "source_id": source_id, "formula_or_script_items": [], "tables_and_figures": []}
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        meta["parse_error"] = str(exc)
        return out, meta

    for el in root.iter():
        lt = _local_tag(el.tag)
        if lt == "article-id" and el.attrib.get("pub-id-type") == "doi" and "doi" not in meta:
            meta["doi"] = _xml_text(el)
        elif lt == "article-title" and "title" not in meta:
            meta["title"] = _xml_text(el)

    seen_ids = set()

    def _walk(elem: ET.Element, sec_title: str = "") -> None:
        lt = _local_tag(elem.tag)
        cur_sec = sec_title
        if lt == "sec":
            for child in elem:
                if _local_tag(child.tag) == "title":
                    cur_sec = _xml_text(child) or cur_sec
                    break
        elif lt == "abstract":
            cur_sec = "Abstract"

        if lt in {"p", "table-wrap", "fig", "disp-formula"}:
            txt = _xml_text(elem)
            rich_txt, mtoks = _xml_text_with_markup(elem)
            if txt:
                raw_id = elem.attrib.get("id") or ""
                mod = {"p": "text", "table-wrap": "table", "fig": "figure_caption", "disp-formula": "formula"}[lt]
                pid = raw_id or f"xml-{mod}-{len(out) + 1:03d}"
                if mtoks:
                    meta["formula_or_script_items"].append(
                        {"paragraph_id": pid, "modality": mod, "markup_tokens": mtoks[:12], "markup_rendered": rich_txt[:220]}
                    )
                if lt in {"table-wrap", "fig"}:
                    meta["tables_and_figures"].append({"paragraph_id": pid, "modality": mod, "caption_preview": txt[:180]})
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    rec = {
                        "source_id": source_id,
                        "paragraph_id": pid,
                        "namespaced_id": f"{source_id}:{pid}",
                        "section": cur_sec,
                        "modality": mod,
                        "text": txt,
                        "page": "unreported",
                        "id_origin": "jats_xml" if raw_id else "generated_xml",
                    }
                    if mtoks:
                        rec["xml_markup_preview"] = rich_txt[:260]
                        rec["xml_markup_tokens"] = mtoks[:12]
                    out.append(rec)
            if lt in {"table-wrap", "fig", "disp-formula"}:
                return  # Avoid double-counting nested <p> inside captions

        for child in elem:
            _walk(child, cur_sec)

    _walk(root)
    return out, meta


def segment_plain_text(text: str, source_id: str) -> List[Dict[str, Any]]:
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    out: List[Dict[str, Any]] = []
    cur_sec = ""
    for i, c in enumerate(chunks, 1):
        m_h = re.match(r"^#{1,4}\s+(.+)$", c.splitlines()[0])
        if m_h and len(c.splitlines()) == 1:
            cur_sec = m_h.group(1).strip()
            continue
        pid = f"p-{len(out) + 1:03d}"
        out.append(
            {
                "source_id": source_id,
                "paragraph_id": pid,
                "namespaced_id": f"{source_id}:{pid}",
                "section": cur_sec,
                "modality": _infer_modality(c, pid),
                "text": c,
                "page": "unreported",
                "id_origin": "generated",
            }
        )
    return out


def _try_extract_pdf_pages(pdf_path: Path) -> Optional[List[Tuple[int, str]]]:
    """Extract 1-indexed (page_num, text) from real PDFs using fitz -> pdftotext -> pdf-text -> pdfplumber -> pypdf."""
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(pdf_path))
        pages = [(i + 1, (pg.get_text("text") or "").strip()) for i, pg in enumerate(doc)]
        doc.close()
        pages = [(n, t) for n, t in pages if len(t) >= 20]
        if pages:
            return pages
    except Exception:
        pass
    for cli in ("pdftotext", "pdf-text", "pdf-text-tool"):
        if shutil.which(cli):
            try:
                cmd = [cli, str(pdf_path), "-"] if cli == "pdftotext" else [cli, str(pdf_path)]
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
                if proc.returncode == 0 and len((proc.stdout or "").strip()) >= 40:
                    raw_pages = proc.stdout.split("\x0c")
                    pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw_pages) if pg.strip()]
                    if pages:
                        return pages
            except Exception:
                pass
    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(str(pdf_path)) as pdf:
            pages = [(i + 1, (pg.extract_text() or "").strip()) for i, pg in enumerate(pdf.pages)]
        pages = [(n, t) for n, t in pages if len(t) >= 20]
        if pages:
            return pages
    except Exception:
        pass
    for mod in ("pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            reader = m.PdfReader(str(pdf_path))
            pages = [(i + 1, (pg.extract_text() or "").strip()) for i, pg in enumerate(reader.pages)]
            pages = [(n, t) for n, t in pages if len(t) >= 20]
            if pages:
                return pages
        except Exception:
            pass
    return None


def _split_pdf_page_chunks(txt: str) -> List[str]:
    """Split PDF page text into readable paragraphs, falling back to ~1000-char breaks when a page has no blank lines."""
    # Unwrap soft hyphenation and preserve double-newline breaks
    cleaned = re.sub(r"([a-z])-\n([a-z])", r"\1\2", txt or "")
    raw_chunks = [c.strip() for c in re.split(r"\n\s*\n", cleaned) if c.strip()]
    out: List[str] = []
    for ch in raw_chunks:
        if len(ch) <= 1400:
            out.append(re.sub(r"[ \t]*\n[ \t]*", " ", ch).strip())
            continue
        # Fallback: split oversized single-block PDF pages on sentence/line boundaries
        buf: List[str] = []
        buf_len = 0
        for line in ch.splitlines():
            ln = line.strip()
            if not ln:
                continue
            buf.append(ln)
            buf_len += len(ln) + 1
            if buf_len >= 900 and ln.endswith((".", "!", "?", "。", "；")):
                out.append(" ".join(buf))
                buf, buf_len = [], 0
        if buf:
            out.append(" ".join(buf))
    return out


def _segment_pdf_pages(pages: List[Tuple[int, str]], source_id: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seq = 0
    cur_sec = ""
    for page_num, txt in pages:
        for chunk in _split_pdf_page_chunks(txt):
            if re.match(r"^(?:\d+\.?\s+)?(abstract|introduction|methods?|materials?\s+and\s+methods?|results?|discussion|limitations?|conclusions?|references?)\b", chunk, re.I) and len(chunk) <= 80:
                cur_sec = chunk
                continue
            seq += 1
            pid = f"page{page_num}_p{seq:03d}"
            out.append(
                {
                    "source_id": source_id,
                    "paragraph_id": pid,
                    "namespaced_id": f"{source_id}:{pid}",
                    "section": cur_sec,
                    "modality": _infer_modality(chunk, pid),
                    "text": chunk,
                    "page": str(page_num),
                    "id_origin": "pdf_page_extracted",
                }
            )
    return out


def _build_corpus_outline(
    paragraphs: List[Dict[str, Any]],
    auth_docs: List[Dict[str, Any]],
    xml_meta: List[Dict[str, Any]],
) -> str:
    """Build a compact, Judge- and DeepSeek-friendly outline so the Agent can scan all papers in 1-2 turns."""
    lines = ["# Corpus Reading Outline (Compact Index for Extraction)", ""]
    if auth_docs:
        lines.append("## Authoritative Documents & Metadata Isolation")
        lines.append("")
        for d in auth_docs:
            lines.append(
                f"- **`{d.get('source_id') or d.get('id')}`** (`role={d.get('role', 'unspecified')}`): "
                f"Title={d.get('title', 'unreported')} | Authors={d.get('authors', 'unreported')} | "
                f"Year={d.get('year', 'unreported')} | DOI=`{d.get('doi') or d.get('identifier') or 'unreported'}`"
            )
        lines.append("")

    by_doc = _build_index(paragraphs)
    for sid, pdict in by_doc.items():
        lines.append(f"## Source `{sid}` ({len(pdict)} items)")
        lines.append("")
        for pid, rec in pdict.items():
            mod = rec.get("modality") or "text"
            sec = rec.get("section") or ""
            pg = rec.get("page") or "unreported"
            txt = re.sub(r"\s+", " ", str(rec.get("text") or "")).strip()
            preview = (txt[:220] + "…") if len(txt) > 220 else txt
            tag = f"`{pid}` [{mod}" + (f" | {sec}" if sec else "") + (f" | p.{pg}" if pg != "unreported" else "") + "]"
            lines.append(f"- {tag}: {preview}")
            if rec.get("xml_markup_tokens"):
                lines.append(f"  - *XML formula/subscript check*: `{', '.join(rec['xml_markup_tokens'][:6])}`")
        lines.append("")

    if xml_meta:
        lines.append("## JATS XML Formula/Subscript & Table/Figure Cross-Check Inventory")
        lines.append("")
        for xm in xml_meta:
            f_items = xm.get("formula_or_script_items") or []
            tf_items = xm.get("tables_and_figures") or []
            lines.append(f"- **`{xm.get('source_id')}`** (`{Path(xm.get('xml_path', '')).name}`): `{len(f_items)}` formula/sub/sup items, `{len(tf_items)}` table/figure captions")
        lines.append("")
    return "\n".join(lines)


def _build_index(paragraphs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for p in paragraphs:
        sid = str(p.get("source_id") or "")
        pid = str(p.get("paragraph_id") or "")
        if sid and pid:
            by_doc.setdefault(sid, {})[pid] = p
    return by_doc


def _merge_paragraphs(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge paragraphs without losing XML formula/subscript markup or clobbering richer JSON text."""
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    order: List[Tuple[str, str]] = []
    for p in existing:
        k = (str(p.get("source_id")), str(p.get("paragraph_id")))
        by_key[k] = p
        order.append(k)
    for p in incoming:
        k = (str(p.get("source_id")), str(p.get("paragraph_id")))
        if k not in by_key:
            by_key[k] = p
            order.append(k)
        else:
            cur = by_key[k]
            # Preserve existing JSON text (for exact char_span) while always attaching XML markup & cross-check metadata
            if p.get("xml_markup_tokens"):
                cur["xml_markup_tokens"] = p["xml_markup_tokens"]
            if p.get("xml_markup_preview"):
                cur["xml_markup_preview"] = p["xml_markup_preview"]
            if str(p.get("id_origin") or "").endswith("xml"):
                cur["xml_crosschecked"] = True
                if p.get("text") and p.get("text") != cur.get("text"):
                    cur["xml_text"] = p["text"]
            elif len(str(p.get("text") or "")) > len(str(cur.get("text") or "")):
                by_key[k] = p
    return [by_key[k] for k in order]


def _ingest_text_to_paragraphs(raw_text: str, source_id: str) -> List[Dict[str, Any]]:
    """Segment ingested OCR/pdf-text output, preserving 1-indexed page numbers when \\x0c form feeds exist."""
    if "\x0c" in (raw_text or ""):
        pages = [(i + 1, pg.strip()) for i, pg in enumerate(raw_text.split("\x0c")) if pg.strip()]
        if pages:
            return _segment_pdf_pages(pages, source_id)
    return segment_plain_text(raw_text, source_id)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build multimodal paragraph_map.json preserving native/JATS IDs")
    ap.add_argument("--input-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--ingest-text", nargs=2, metavar=("SOURCE_ID", "TXT_PATH"), default=None, help="Ingest OCR/extracted text into paragraph_map.json")
    args = ap.parse_args()
    input_dir = args.input_dir or default_input_dir()
    work_dir = args.work_dir or default_work_dir()
    ensure_dir(work_dir)
    out = work_dir / "paragraph_map.json"

    if args.ingest_text:
        sid, txt_p = args.ingest_text[0], Path(args.ingest_text[1])
        existing_map = read_json(out) if out.exists() else {"paragraphs": [], "sources": [], "pdf_anomalies": [], "xml_crosschecks": []}
        existing_paras = [p for p in (existing_map.get("paragraphs") or []) if p.get("source_id") != sid]
        new_paras = _ingest_text_to_paragraphs(txt_p.read_text(encoding="utf-8", errors="replace"), sid)
        merged = existing_paras + new_paras
        sources = sorted({str(p["source_id"]) for p in merged})
        rem_anoms = [a for a in (existing_map.get("pdf_anomalies") or []) if not (isinstance(a, dict) and str(a.get("source_id") or "") == sid)]
        existing_map.update(
            {
                "n_paragraphs": len(merged),
                "sources": sources,
                "pdf_anomalies": rem_anoms,
                "paragraphs": merged,
                "by_document": _build_index(merged),
            }
        )
        write_json(out, existing_map)
        im_p = work_dir / "input_manifest.json"
        auth_docs_list = (read_json(im_p).get("authoritative_documents") or []) if im_p.exists() else []
        outline_path = work_dir / "corpus_outline.md"
        outline_path.write_text(_build_corpus_outline(merged, auth_docs_list, existing_map.get("xml_crosschecks") or []), encoding="utf-8")
        print(json.dumps({"wrote": str(out), "corpus_outline": str(outline_path), "ingested_source": sid, "n_paragraphs": len(merged), "remaining_pdf_anomalies": len(rem_anoms)}, ensure_ascii=False))
        return 0

    paragraphs: List[Dict[str, Any]] = []
    xml_meta: List[Dict[str, Any]] = []
    pdf_anomalies: List[Dict[str, Any]] = []

    # Map DOI -> source_id and authoritative primary/secondary source_ids from corpus-manifest.json
    doi_to_sid: Dict[str, str] = {}
    auth_docs_list: List[Dict[str, Any]] = []
    primary_sid = "primary_paper"
    secondary_sid = "secondary_paper"
    manifest_p = input_dir / "corpus-manifest.json"
    if manifest_p.exists():
        mobj = read_json(manifest_p)
        docs_m = (
            (mobj.get("documents") or mobj.get("sources") or mobj.get("papers"))
            if isinstance(mobj, dict)
            else (mobj if isinstance(mobj, list) else [])
        )
        for d in docs_m or []:
            if isinstance(d, dict):
                auth_docs_list.append(d)
                sid_val = d.get("source_id") or d.get("source_document_id") or d.get("id")
                if not sid_val:
                    continue
                if d.get("doi") or d.get("identifier"):
                    doi_to_sid[_normalize_doi(d.get("doi") or d.get("identifier"))] = str(sid_val)
                role = normalize_str(d.get("role"))
                if role == "primary":
                    primary_sid = str(sid_val)
                elif role == "secondary":
                    secondary_sid = str(sid_val)

    # 1. Primary and secondary material JSON files
    for fname, fallback in [("primary-material.json", primary_sid), ("secondary-material.json", secondary_sid)]:
        fp = input_dir / fname
        if fp.exists():
            obj = read_json(fp)
            if isinstance(obj, dict):
                paragraphs = _merge_paragraphs(paragraphs, _paras_from_material_obj(obj, fallback))

    # 2. Combined material.json (may have documents/papers/sources/articles list or per-paragraph source_id list)
    mat_p = input_dir / "material.json"
    if mat_p.exists():
        mat = read_json(mat_p)
        if isinstance(mat, dict):
            bundle = None
            for lk in ("documents", "papers", "articles", "sources"):
                if isinstance(mat.get(lk), list) and mat[lk]:
                    bundle = mat[lk]
                    break
            if bundle is not None:
                for d in bundle:
                    if isinstance(d, dict) and (d.get("paragraphs") or d.get("sections")):
                        d_sid = str(d.get("source_id") or d.get("source_document_id") or d.get("id") or "doc")
                        paragraphs = _merge_paragraphs(paragraphs, _paras_from_material_obj(d, d_sid))
            elif mat.get("paragraphs") or mat.get("sections"):
                paragraphs = _merge_paragraphs(paragraphs, _paras_from_material_obj(mat, str(mat.get("source_id") or primary_sid)))
        elif isinstance(mat, list):
            for d in mat:
                if isinstance(d, dict) and (d.get("paragraphs") or d.get("sections")):
                    d_sid = str(d.get("source_id") or d.get("source_document_id") or d.get("id") or "doc")
                    paragraphs = _merge_paragraphs(paragraphs, _paras_from_material_obj(d, d_sid))

    # 3. JATS XML files (secondary-publisher.xml or any *.xml) -> multimodal tables/figures/formulas + cross-check
    existing_sids_from_json = {str(p.get("source_id") or "") for p in paragraphs if p.get("source_id")}
    for xp in sorted(input_dir.rglob("*.xml")):
        # Determine matching source_id via DOI inside XML or secondary role
        prelim_paras, xmeta = parse_jats_xml(xp, xp.stem)
        matched_sid = doi_to_sid.get(_normalize_doi(xmeta.get("doi")))
        if not matched_sid and "secondary" in xp.name.lower():
            matched_sid = secondary_sid
        target_sid = matched_sid or xp.stem
        filtered_xml: List[Dict[str, Any]] = []
        has_json_for_sid = target_sid in existing_sids_from_json
        for p in prelim_paras:
            p["source_id"] = target_sid
            p["namespaced_id"] = f"{target_sid}:{p['paragraph_id']}"
            # When authoritative JSON paragraphs already exist for target_sid, skip synthetic xml-text-* duplicates
            # (still keep real ID-matched <p> for cross-check plus all <table-wrap>/<fig>/<disp-formula> items)
            if has_json_for_sid and p.get("id_origin") == "generated_xml" and p.get("modality") == "text":
                continue
            filtered_xml.append(p)
        xmeta["source_id"] = target_sid
        xml_meta.append(xmeta)
        paragraphs = _merge_paragraphs(paragraphs, filtered_xml)

    # 4. Any additional JSON paper files not yet indexed
    skip_json = {"case.json", "corpus-manifest.json", "material.json", "primary-material.json", "secondary-material.json", "queries.json"}
    for jp in sorted(input_dir.rglob("*.json")):
        if jp.name.lower() in skip_json or jp.name.lower().endswith(("case.json", "workorder.json")):
            continue
        try:
            obj = read_json(jp)
        except Exception:
            continue
        if isinstance(obj, dict) and (obj.get("paragraphs") or obj.get("sections")):
            paragraphs = _merge_paragraphs(paragraphs, _paras_from_material_obj(obj, jp.stem))

    # 5. Markdown / TXT corpus fallback
    if not paragraphs:
        skip_names = {"task.md", "task.txt", "readme.md", "readme.txt", "readme"}
        for p in sorted(input_dir.rglob("*")):
            low = p.name.lower()
            if p.suffix.lower() not in {".md", ".txt"} or low in skip_names or low.startswith("readme"):
                continue
            paragraphs = _merge_paragraphs(paragraphs, segment_plain_text(p.read_text(encoding="utf-8"), p.stem))

    # 6. Offline PDF extraction preserving real 1-indexed page numbers & authoritative manifest source_ids
    pdf_name_to_sid: Dict[str, str] = {}
    for d in auth_docs_list:
        if not isinstance(d, dict):
            continue
        dsid = str(d.get("source_id") or d.get("source_document_id") or d.get("id") or "").strip()
        if not dsid:
            continue
        pdf_name_to_sid[dsid.lower()] = dsid
        for fk in ("file", "path", "filename", "pdf", "pdf_path"):
            fv = str(d.get(fk) or "").strip()
            if fv:
                pdf_name_to_sid[Path(fv).name.lower()] = dsid
                pdf_name_to_sid[Path(fv).stem.lower()] = dsid

    for pdfp in sorted(input_dir.rglob("*.pdf")):
        pdf_sid = pdf_name_to_sid.get(pdfp.name.lower()) or pdf_name_to_sid.get(pdfp.stem.lower()) or pdfp.stem
        pages = _try_extract_pdf_pages(pdfp)
        if pages:
            paragraphs = _merge_paragraphs(paragraphs, _segment_pdf_pages(pages, pdf_sid))
        else:
            pdf_anomalies.append({"code": "pdf_parse_failed", "source_id": pdf_sid, "path": str(pdfp)})

    modality_counts: Dict[str, int] = {}
    for p in paragraphs:
        m = str(p.get("modality") or "text")
        modality_counts[m] = modality_counts.get(m, 0) + 1

    sources_seen = sorted({str(p["source_id"]) for p in paragraphs if p.get("source_id")})
    mapping = {
        "input_dir": str(input_dir),
        "n_paragraphs": len(paragraphs),
        "sources": sources_seen,
        "modality_counts": modality_counts,
        "xml_crosschecks": xml_meta,
        "pdf_anomalies": pdf_anomalies,
        "paragraphs": paragraphs,
        "by_document": _build_index(paragraphs),
        "page_policy": "If no PDF page numbers are provided, page MUST be 'unreported'. Preserve real PDF pages when PDFs exist.",
    }
    write_json(out, mapping)
    if xml_meta:
        write_json(
            work_dir / "xml_crosscheck.json",
            {
                "n_xml_files": len(xml_meta),
                "total_formula_or_script_items": sum(len(x.get("formula_or_script_items") or []) for x in xml_meta),
                "total_tables_and_figures": sum(len(x.get("tables_and_figures") or []) for x in xml_meta),
                "files": xml_meta,
            },
        )
    outline_path = work_dir / "corpus_outline.md"
    outline_path.write_text(_build_corpus_outline(paragraphs, auth_docs_list, xml_meta), encoding="utf-8")
    print(
        json.dumps(
            {
                "wrote": str(out),
                "corpus_outline": str(outline_path),
                "xml_crosscheck": str(work_dir / "xml_crosscheck.json") if xml_meta else None,
                "n_paragraphs": len(paragraphs),
                "sources": sources_seen,
                "modality_counts": modality_counts,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
