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


def _xml_text(elem: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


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


def parse_jats_xml(xml_path: Path, source_id: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Extract JATS XML paragraphs, table-wraps, figure captions, display formulas, and article metadata."""
    out: List[Dict[str, Any]] = []
    meta: Dict[str, Any] = {"xml_path": str(xml_path), "source_id": source_id}
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        meta["parse_error"] = str(exc)
        return out, meta

    for el in root.iter():
        lt = _local_tag(el.tag)
        if lt == "article-id" and el.attrib.get("pub-id-type") == "doi":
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
            if txt:
                raw_id = elem.attrib.get("id") or ""
                mod = {"p": "text", "table-wrap": "table", "fig": "figure_caption", "disp-formula": "formula"}[lt]
                pid = raw_id or f"xml-{mod}-{len(out) + 1:03d}"
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    out.append(
                        {
                            "source_id": source_id,
                            "paragraph_id": pid,
                            "namespaced_id": f"{source_id}:{pid}",
                            "section": cur_sec,
                            "modality": mod,
                            "text": txt,
                            "page": "unreported",
                            "id_origin": "jats_xml" if raw_id else "generated_xml",
                        }
                    )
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


def _try_extract_pdf(pdf_path: Path) -> Optional[str]:
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, timeout=30)
            if proc.returncode == 0 and len((proc.stdout or "").strip()) >= 40:
                return proc.stdout
        except Exception:
            pass
    for mod in ("pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            reader = m.PdfReader(str(pdf_path))
            txt = "\n\n".join((pg.extract_text() or "") for pg in reader.pages)
            if len(txt.strip()) >= 40:
                return txt
        except Exception:
            pass
    return None


def _build_index(paragraphs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    by_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for p in paragraphs:
        sid = str(p.get("source_id") or "")
        pid = str(p.get("paragraph_id") or "")
        if sid and pid:
            by_doc.setdefault(sid, {})[pid] = p
    return by_doc


def _merge_paragraphs(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge paragraphs without overwriting richer JSON paragraphs with abbreviated XML snippets."""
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
            # Keep longer text, but record xml cross-check note if XML supplied extra metadata
            if len(str(p.get("text") or "")) > len(str(by_key[k].get("text") or "")):
                by_key[k] = p
            else:
                by_key[k]["xml_crosschecked"] = True
    return [by_key[k] for k in order]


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
        existing_map = read_json(out) if out.exists() else {"paragraphs": [], "sources": []}
        existing_paras = [p for p in (existing_map.get("paragraphs") or []) if p.get("source_id") != sid]
        new_paras = segment_plain_text(txt_p.read_text(encoding="utf-8"), sid)
        merged = existing_paras + new_paras
        sources = sorted({str(p["source_id"]) for p in merged})
        existing_map.update(
            {
                "n_paragraphs": len(merged),
                "sources": sources,
                "paragraphs": merged,
                "by_document": _build_index(merged),
            }
        )
        write_json(out, existing_map)
        print(json.dumps({"wrote": str(out), "ingested_source": sid, "n_paragraphs": len(merged)}, ensure_ascii=False))
        return 0

    paragraphs: List[Dict[str, Any]] = []
    xml_meta: List[Dict[str, Any]] = []
    pdf_anomalies: List[Dict[str, Any]] = []

    # Map DOI -> source_id and authoritative primary/secondary source_ids from corpus-manifest.json
    doi_to_sid: Dict[str, str] = {}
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
                sid_val = d.get("source_id") or d.get("source_document_id") or d.get("id")
                if not sid_val:
                    continue
                if d.get("doi") or d.get("identifier"):
                    doi_to_sid[normalize_str(d.get("doi") or d.get("identifier"))] = str(sid_val)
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
    for xp in sorted(input_dir.rglob("*.xml")):
        # Determine matching source_id via DOI inside XML or secondary role
        prelim_paras, xmeta = parse_jats_xml(xp, xp.stem)
        matched_sid = doi_to_sid.get(normalize_str(xmeta.get("doi")))
        if not matched_sid and "secondary" in xp.name.lower():
            matched_sid = secondary_sid
        target_sid = matched_sid or xp.stem
        for p in prelim_paras:
            p["source_id"] = target_sid
            p["namespaced_id"] = f"{target_sid}:{p['paragraph_id']}"
        xmeta["source_id"] = target_sid
        xml_meta.append(xmeta)
        paragraphs = _merge_paragraphs(paragraphs, prelim_paras)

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

    # 6. Offline PDF extraction (honest fallback if scanned)
    for pdfp in sorted(input_dir.rglob("*.pdf")):
        extracted = _try_extract_pdf(pdfp)
        if extracted:
            paragraphs = _merge_paragraphs(paragraphs, segment_plain_text(extracted, pdfp.stem))
        else:
            pdf_anomalies.append({"code": "pdf_needs_parse", "source_id": pdfp.stem, "path": str(pdfp)})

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
        "page_policy": "If no PDF page numbers are provided, page MUST be 'unreported'. Do not invent PDF pages.",
    }
    write_json(out, mapping)
    print(json.dumps({"wrote": str(out), "n_paragraphs": len(paragraphs), "sources": sources_seen, "modality_counts": modality_counts}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
