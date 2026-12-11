# 使用说明 / Usage

**Skill 名称**：`conditional-verifiable-assertions-quality-checks`

本文档说明该 Skill 的适用范围、工作机制、运行命令与导出格式。JSON 字段名统一采用英文。

---

## 中文说明

### 概述

该 Skill 用于将科研与学术论文中的结论拆解为带条件、可独立核验的 Nanopublication（微型出版物）。处理流程覆盖轻量起草或完整抽取、九项独立质量检查、字符级原文回查与方法锚定、论文论证骨架重构、冲突观点聚合以及多格式导出，最终交付结构化文件 `result.json`，并同步生成 W3C 四图格式的 `nanopubs.jsonld`、`nanopubs.trig`，以及面向阅读与文献管理工具的 `nanopub_report.md`、`nanopub_obsidian.md` 和 `nanopubs.csv`。

跨论文定量荟萃或系统综述共识汇总属于多文档比较类任务，不在本 Skill 范围内。

### 核心能力与处理流程

1. **输入识别、原生段号保留与候选断言预挖掘（`discover_input.py`、`segment_paragraphs.py`、`mine_candidates.py`）**  
   `discover_input.py` 扫描 `/input/`，读取 `case.json` 与 `task.md`，识别权威 `source_document_id`、`output_contract` 字段及环境离线 PDF 工具。`segment_paragraphs.py` 生成 `/app/work/paragraph_map.json`、`corpus_outline.md`、`document_sources.json` 与纯文本 `indexed_docs/`（保留 JATS XML `<p id>`、嵌套 JSON 原生段号与双栏 PDF 阅读顺序），并调用 `mine_candidates.py` 生成分层精简的 `/app/work/claim_candidates.md`，自动标记 `QUANT`、`NULL/NEG`、`LIMIT`、`CITE` 与 `[SPLIT]` 复合句。

2. **两种录入路径与跨学科范式支持（`assist_authoring.py`、`vocab/relation_types.yaml`）**  
   - **完整抽取**：对照 `field_dictionary.yaml` 将原子断言写入 `/app/work/nanopubs/*.json`（按章节分片）或 `/app/work/nanopubs_draft.json`，分开记录 `author_claim` 与 `evidence_backed_claim`。
   - **低门槛笔记扩展**：阅读时只需在 `/app/work/reading_notes.json` 记下最核心的 `claim`、`evidence`、`source_document_id`、`paragraph_id` 与共享 `source` 元数据，交由 `assist_authoring.py` 自动展开为完整格式，推断受控关系、方向、话语角色与语气画像。对尚未被标准本体收录的前沿或跨学科术语，在 `ontology_alignment` 中标记为 `unmapped_novel_term`，避免强行套用不匹配的外部 URI。
   - **跨学科表达**：词表包含 35 项领域无关关系谓词，除实证实验关系外，同时提供 `argues_for`、`critiques`、`proposes_framework`、`reinterprets`、`demonstrates_limitation_of`、`contrasts_with` 等谓词，配合 `assertion_paradigm`（`empirical_triple`、`theoretical_proposition`、`methodological_claim`、`interpretive_argument`）及可选 `premise`、`interpretive_frame` 字段，适配理论推演、方法论分析与人文社科文献。

3. **零冗余九项质量检查与语境/语气保留（`quality_check.py`、`rules/quality_checks.yaml`）**  
   脚本独立评估九项质量旗标：`overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict` 与 `hedge_or_context_lost`，并在输出中仅保留命中的活跃告警与 `quality_checks_passed` 计数（剔除重复的 `hit: false` 样板），同时生成 `epistemic_profile` 与 SHA-256 `content_hash`。  
   当原文证据包含谨慎限定（如 `may`、`preliminary`）、未通过多重检验校正说明（如 `did not survive FDR`）或窄场景边界（如 `in vitro`、`single-center`），而断言将其抹去写成绝对结论时，`hedge_or_context_lost` 会自动告警。

4. **字符级溯源、最小充分四槽证明与摘要-正文夸大审计（`verify_provenance.py`、`evidence_prover.py`）**  
   - `verify_provenance.py` 对照 `paragraph_map.json` 逐条校验 `source_document_id`、`paragraph_id`、`minimal_evidence` 落地度与 `reported` 数值（支持科学计数法与 APA 小数，跳过 References 误匹配），写入精确 `char_span`、同文档 `method_anchors` 与三层 `trust_tier`。
   - `evidence_prover.py` 为每条断言生成 `[S_subject, O_object, N_numerics, H_caveat_preserved]` 四槽充分性证明（`sufficiency_proof`），在保留原始限定词的前提下自动裁剪超过 350 字符的臃肿引文并刷新 `char_span`，同时输出 `scope_shrinkage_audit`、跨章节 `abstract_vs_results_audit` 与分层抽检清单 `sampling_audit`。

5. **论证骨架重构、去重分组与冲突聚合（`dedup_merge.py`、`build_argument_graph.py`）**  
   - `dedup_merge.py` 剥离样本量与自由度元数据后识别摘要与正文间的近重复条目，在拒绝合并相反极性的前提下标注 `primary` 与 `duplicate_merged`，保留全部成员。
   - `build_argument_graph.py` 依据 `discourse_role`（`research_gap`、`prior_claim`、`hypothesis`、`method_design`、`empirical_finding`、`inference`、`limitation`）结合显式 `links` 与保守同文档语义连接，重建论文级 `argument_graph` 与 Mermaid 流程图，并自动检出缺乏实证支撑的孤立推论（`orphan_inferences`）与未关联局限（`unlinked_limitations`）。
   - 同时生成 `conflict_clusters`，将内部主张-证据冲突、当前发现与前人引述的矛盾、不同边界条件下的结论分歧及方法论批判聚合展示，保留双方 `claim_scope` 与 `trust_tier`。

6. **结果组装、W3C Trusty-URI 防篡改导出与校验（`trusty_uri.py`、`assemble_result.py`、`export_nanopub.py`、`validate_result.py`）**  
   `assemble_result.py` 为每条断言编译规范化内容寻址 W3C Trusty URI（`http://purl.org/np/RA<43字符>`），生成覆盖全部 `output_contract` 字段的 `/app/output/result.json` 并调用 `export_nanopub.py` 导出五份产物，随后由 `trusty_uri.py` 与 `validate_result.py` 对导出的 `nanopubs.jsonld` 重算全部 Trusty URI 验证零篡改：
   - `/app/output/nanopubs.jsonld`：W3C JSON-LD 1.1 四图格式（以 Trusty URI 为 `@id`），包含 `trustyArtifactCode`、`sufficiencyProof`、`epistemicProfile`、`charSpan`、`methodAnchors`、`trustTier`、`argumentGraphEdges` 与 `conflictClusters`；
   - `/app/output/nanopubs.trig`：W3C RDF 1.1 TriG 命名图文件（基于 Trusty URI）；
   - `/app/output/nanopub_report.md`：分层审阅报告，内嵌 Trusty-URI 完整性徽章、7 项核验账本、Mermaid 论证骨架、主张收窄表、摘要-正文夸大审计表、分层抽检表与断言卡片；
   - `/app/output/nanopub_obsidian.md`：面向 Obsidian / Logseq 与 Zotero 的阅读笔记，带 YAML frontmatter、Mermaid 骨架、`[[概念双链]]`、分级 Callout 卡片以及 BibTeX 与 CSL-JSON 文献元数据；
   - `/app/output/nanopubs.csv`：带 `trusty_uri`、`sufficiency_score`、字符偏移、方法锚点与可信度分层的结构化表格。

### 运行环境与命令

所有脚本仅依赖 Python 3 标准库，离线运行。正式环境中 Skill 位于 `/skills/weekly-skill`，输入在 `/input/`，工作目录为 `/app/work`，输出目录为 `/app/output`（本地运行可通过 `NANOPUB_INPUT_DIR`、`NANOPUB_WORK_DIR`、`NANOPUB_OUTPUT_DIR` 指定）。

```bash
# 1. 扫描输入并生成段落映射
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# 扫描版 PDF 经环境 pdf-text / ocr 提取文本后，写入段落映射
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt

# 2A. 完整抽取后串联全部检查、论证图构建、五类导出与校验
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"

# 2B. 或直接基于轻量阅读笔记自动展开并执行全流程
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --notes /app/work/reading_notes.json \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_from_reading_notes"
```

### 异常状态说明

- **扫描 PDF 或图表无法读取**：调用环境 `pdf-text`、`pdf-render` 或 `ocr` 后仍无法解析时，相关断言置信度记为 `unreported` 或 `insufficient`，在 `run_status.anomalies` 记录 `pdf_parse_failed`、`pdf_no_text_layer` 或 `chart_unreadable`，在 `human_handoff` 标出待核对位置，输出 `status="partial"` 的 `result.json`。
- **证据不足或结论冲突**：保留对应记录并由 `quality_check.py` 与 `build_argument_graph.py` 标记旗标与冲突簇，不删除冲突条目。

### 本地测试与示例

在 Skill 根目录执行回归测试：

```bash
python3 -B scripts/self_test.py
```

`examples/` 提供了一组合成论文示例、20 条断言样例（`EXAMPLE_assertions_sample20.json`）以及对应的导出样本（`EXAMPLE_result.json`、`EXAMPLE_nanopubs_jsonld.json`、`EXAMPLE_nanopubs_trig.txt`、`EXAMPLE_nanopub_report.md`、`EXAMPLE_nanopub_obsidian.md`）。

---

## English

### Overview

This Skill decomposes scientific and scholarly paper conclusions into conditional, independently verifiable Nanopublications. It supports both full schema extraction and compact reading-note expansion, runs nine deterministic quality checks, performs character-span and Methods-anchor provenance verification, reconstructs the paper's argumentation graph, clusters conflicting claims, and exports `result.json` alongside W3C 4-graph `nanopubs.jsonld`, RDF 1.1 `nanopubs.trig`, `nanopub_report.md`, Obsidian + Zotero `nanopub_obsidian.md`, and `nanopubs.csv`.

Cross-paper quantitative pooling belongs to multi-document comparison workflows and sits outside this Skill's scope.

### Capabilities and Pipeline

1. **Input Discovery, Native Paragraph Indexing, and Candidate Mining (`discover_input.py`, `segment_paragraphs.py`, `mine_candidates.py`)**  
   Reads `case.json` and `task.md`, identifies authoritative `source_document_id` values and `output_contract` keys, builds `/app/work/paragraph_map.json`, `corpus_outline.md`, `document_sources.json`, and `indexed_docs/`, and emits a stratified `/app/work/claim_candidates.md` tagging `QUANT`, `NULL/NEG`, `LIMIT`, `CITE`, and `[SPLIT]` multi-clause sentences.

2. **Dual Authoring Paths and Cross-Disciplinary Paradigms (`assist_authoring.py`, `vocab/relation_types.yaml`)**  
   Write full nanopubs directly (sharded under `/app/work/nanopubs/*.json`) or record compact reading notes (`{claim, evidence, source_document_id, paragraph_id}` plus shared `source` metadata) and pass `--notes` so `assist_authoring.py` expands them into schema-ready assertions. Novel concepts without standard ontology entries are explicitly marked `unmapped_novel_term` in `ontology_alignment`. The 35-predicate vocabulary supports empirical studies as well as theoretical, methodological, and humanities scholarship (`argues_for`, `critiques`, `proposes_framework`, `reinterprets`, `demonstrates_limitation_of`, `contrasts_with`) via `assertion_paradigm`.

3. **Compact Nine Quality Checks and Epistemic Nuance Preservation (`quality_check.py`)**  
   Independently evaluates `overbroad`, `insufficient_evidence`, `wrong_relation`, `subject_mixup`, `missing_source`, `compound_not_split`, `evidence_not_minimal`, `claim_evidence_conflict`, and `hedge_or_context_lost`, storing only active hits (`hit == true`) plus `quality_checks_passed` alongside `epistemic_profile` and SHA-256 `content_hash`.

4. **Character-Span Provenance, Minimal-Sufficiency Proof, and Abstract-vs-Results Audit (`verify_provenance.py`, `evidence_prover.py`)**  
   Verifies `(source_document_id, paragraph_id)` ownership, `minimal_evidence` grounding, and reported numerics (including scientific notation), attaches `char_span`, `method_anchors`, and `trust_tier`, proves 4-slot `[S, O, #, ~]` minimal sufficiency, auto-slices bloated quotes (>350 chars) while preserving caveats, and outputs `scope_shrinkage_audit`, `abstract_vs_results_audit`, and `sampling_audit`.

5. **Argumentation Graph, Deduplication, and Conflict Clusters (`dedup_merge.py`, `build_argument_graph.py`)**  
   Groups Abstract/Results near-duplicates while retaining all members, reconstructs the paper-level `argument_graph` with Mermaid `flowchart TD`, flags `orphan_inferences` and `unlinked_limitations`, and aggregates internal or cross-claim contradictions into `conflict_clusters`.

6. **Assembly, W3C Trusty-URI Exports, and Tamper Verification (`trusty_uri.py`, `assemble_result.py`, `export_nanopub.py`, `validate_result.py`)**  
   Compiles canonical content-addressable W3C Trusty URIs (`http://purl.org/np/RA...`), writes compact `/app/output/result.json` covering all `output_contract` keys, exports `nanopubs.jsonld`, `nanopubs.trig`, `nanopub_report.md`, `nanopub_obsidian.md`, and `nanopubs.csv`, and immediately recomputes all exported Trusty URIs to prove zero post-export tampering.

### Runtime Commands

All scripts use Python 3 stdlib only and run offline. Default paths are `/skills/weekly-skill`, `/input/`, `/app/work`, and `/app/output` (overridable via `NANOPUB_*` environment variables).

```bash
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# Full extraction pipeline
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"

# Or expand compact reading notes directly
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --notes /app/work/reading_notes.json \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_from_reading_notes"
```

### Local Self-Test and Examples

```bash
python3 -B scripts/self_test.py
```

`examples/` contains a synthetic paper case, a 20-assertion reference sample (`EXAMPLE_assertions_sample20.json`), and regenerated exports (`EXAMPLE_result.json`, `EXAMPLE_nanopubs_jsonld.json`, `EXAMPLE_nanopubs_trig.txt`, `EXAMPLE_nanopub_report.md`, `EXAMPLE_nanopub_obsidian.md`).
