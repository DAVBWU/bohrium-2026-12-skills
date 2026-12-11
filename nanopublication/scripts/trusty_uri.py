#!/usr/bin/env python3
"""W3C Trusty-URI Cryptographic Nanopublication Compiler & Tamper Verifier (Nanopublication 3.0).

Implements deterministic content-addressable Trusty URI artifact codes (`RA` + 43-char Base64URL SHA-256
over canonicalized Assertion + Provenance + PublicationInfo triples, inspired by Kuhn & Dumontier 2014).
Python 3 stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common import claim_overbroad_value, read_json


def _canonical_quads_from_nanopub(np: Dict[str, Any]) -> List[str]:
    """Build deterministic canonical triple lines over the 3 content graphs (Assertion, Provenance, PubInfo)."""
    loc = np.get("locator") if isinstance(np.get("locator"), dict) else {}
    src = np.get("source") if isinstance(np.get("source"), dict) else {}
    triples = [
        ("A", "subject", str(np.get("subject") or "")),
        ("A", "predicate", str(np.get("relation_type") or "")),
        ("A", "direction", str(np.get("relation_direction") or "")),
        ("A", "object", str(np.get("object") or "")),
        ("A", "author_claim", str(np.get("author_claim") or "")),
        ("A", "evidence_backed_claim", str(np.get("evidence_backed_claim") or "")),
        ("A", "claim_scope", str(np.get("claim_scope") or "")),
        ("A", "claim_overbroad", claim_overbroad_value(np.get("claim_overbroad"))),
        ("P", "minimal_evidence", str(np.get("minimal_evidence") or "")),
        ("P", "evidence_type", str(np.get("evidence_type") or "")),
        ("P", "source_document_id", str(loc.get("source_document_id") or "")),
        ("P", "paragraph_id", str(loc.get("paragraph_id") or "")),
        ("P", "page", str(loc.get("page") or "")),
        ("P", "confidence", str(np.get("confidence") or "")),
        ("I", "statement_type", str(np.get("statement_type") or "")),
        ("I", "paper", str(src.get("paper") or "")),
        ("I", "authors", str(src.get("authors") or "")),
        ("I", "year", str(src.get("year") or "")),
        ("I", "version", str(src.get("version") or "")),
        ("I", "identifier", str(src.get("identifier") or "")),
    ]
    return [f"{g}\t{k}\t{v}" for g, k, v in sorted(triples)]


def _canonical_quads_from_jsonld_item(item: Dict[str, Any]) -> List[str]:
    """Extract the exact same canonical triple lines from an exported W3C JSON-LD 4-graph item."""
    a = item.get("np:hasAssertion") if isinstance(item.get("np:hasAssertion"), dict) else {}
    p = item.get("np:hasProvenance") if isinstance(item.get("np:hasProvenance"), dict) else {}
    wdf = p.get("prov:wasDerivedFrom") if isinstance(p.get("prov:wasDerivedFrom"), dict) else {}
    triples = [
        ("A", "subject", str(a.get("local:subject") or "")),
        ("A", "predicate", str(a.get("local:relationType") or "")),
        ("A", "direction", str(a.get("local:relationDirection") or "")),
        ("A", "object", str(a.get("local:object") or "")),
        ("A", "author_claim", str(a.get("local:authorClaim") or "")),
        ("A", "evidence_backed_claim", str(a.get("local:evidenceBackedClaim") or "")),
        ("A", "claim_scope", str(a.get("local:claimScope") or "")),
        ("A", "claim_overbroad", claim_overbroad_value(a.get("local:claimOverbroad"))),
        ("P", "minimal_evidence", str(p.get("local:minimalEvidence") or "")),
        ("P", "evidence_type", str(p.get("local:evidenceType") or "")),
        ("P", "source_document_id", str(wdf.get("local:sourceDocumentId") or "")),
        ("P", "paragraph_id", str(wdf.get("local:paragraphId") or "")),
        ("P", "page", str(wdf.get("local:page") or "")),
        ("P", "confidence", str(p.get("local:confidence") or "")),
        ("I", "statement_type", str(a.get("local:statementType") or "")),
        ("I", "paper", str(wdf.get("dcterms:title") or "")),
        ("I", "authors", str(wdf.get("dcterms:creator") or "")),
        ("I", "year", str(wdf.get("dcterms:date") or "")),
        ("I", "version", str(wdf.get("pav:version") or "")),
        ("I", "identifier", str(wdf.get("dcterms:identifier") or "")),
    ]
    return [f"{g}\t{k}\t{v}" for g, k, v in sorted(triples)]


def _artifact_code_from_lines(lines: List[str]) -> str:
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    b64 = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return f"RA{b64}"


def compute_trusty_uri(np: Dict[str, Any], base_prefix: str = "http://purl.org/np/") -> Tuple[str, str]:
    """Return (trusty_uri, artifact_code) for a nanopub dict."""
    code = _artifact_code_from_lines(_canonical_quads_from_nanopub(np))
    return f"{base_prefix}{code}", code


def verify_jsonld_trusty_uris(jsonld_path: Path) -> Dict[str, Any]:
    """Recompute every Trusty URI from an exported nanopubs.jsonld file to prove zero post-export tampering."""
    if not jsonld_path.exists():
        return {"ok": False, "verified": 0, "total": 0, "tampered": [], "error": f"Missing {jsonld_path}"}
    obj = read_json(jsonld_path)
    graph = obj.get("@graph") if isinstance(obj, dict) else None
    if not isinstance(graph, list):
        return {"ok": False, "verified": 0, "total": 0, "tampered": [], "error": "Missing @graph array"}

    verified = 0
    tampered: List[Dict[str, Any]] = []
    for idx, item in enumerate(graph):
        if not isinstance(item, dict):
            tampered.append({"index": idx, "reason": "non_dict_graph_item"})
            continue
        declared = str(item.get("@id") or "")
        declared_code = item.get("local:trustyArtifactCode")
        recomputed_code = _artifact_code_from_lines(_canonical_quads_from_jsonld_item(item))
        expected_uri = f"http://purl.org/np/{recomputed_code}"
        code_ok = (declared_code is None) or (str(declared_code) == recomputed_code)
        head = item.get("np:hasHead") if isinstance(item.get("np:hasHead"), dict) else {}
        asrt = item.get("np:hasAssertion") if isinstance(item.get("np:hasAssertion"), dict) else {}
        prov = item.get("np:hasProvenance") if isinstance(item.get("np:hasProvenance"), dict) else {}
        pubi = item.get("np:hasPublicationInfo") if isinstance(item.get("np:hasPublicationInfo"), dict) else {}
        subgraph_ids_ok = (
            str(head.get("@id") or "") == f"{expected_uri}#Head"
            and str(asrt.get("@id") or "") == f"{expected_uri}#assertion"
            and str(prov.get("@id") or "") == f"{expected_uri}#provenance"
            and str(pubi.get("@id") or "") == f"{expected_uri}#pubinfo"
        )
        if declared == expected_uri and code_ok and subgraph_ids_ok:
            verified += 1
        else:
            tampered.append(
                {
                    "index": idx,
                    "nanopub_id": item.get("local:nanopubId") or head.get("local:nanopubId"),
                    "declared_uri": declared,
                    "recomputed_uri": expected_uri,
                    "subgraph_ids_ok": subgraph_ids_ok,
                }
            )
    return {
        "ok": len(tampered) == 0,
        "verified": verified,
        "total": len(graph),
        "integrity_rate": round(verified / max(1, len(graph)), 4) if graph else 1.0,
        "tampered": tampered[:10],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify W3C Trusty URIs in an exported nanopubs.jsonld file")
    ap.add_argument("--verify", type=Path, required=True, help="Path to nanopubs.jsonld")
    args = ap.parse_args()
    report = verify_jsonld_trusty_uris(args.verify)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
