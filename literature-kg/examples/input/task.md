# EXAMPLE ONLY — task brief (not official)

Build a literature knowledge graph from the two independent papers listed in `corpus-manifest.json`.

Hard constraints:
- Root DOI / title / authors in case.json belong to the **primary** paper only.
- Reuse provided paragraph_id values (JATS-like); page is `unreported` (no PDF pages in this package).
- Do not invent figure/table numeric values not present in the excerpted text.
- Nodes must be real research objects from the text; edges need evidence; co-occurrence is not an edge.
- Cross-paper quantitative / outperforms claims must pass comparability gates.
- Execute at least 3 reader-like queries and retain unknowable results.
