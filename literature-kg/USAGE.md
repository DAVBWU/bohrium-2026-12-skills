# 使用说明 / Usage

**Skill 名称**：`conditional-claim-nodes-gated-relations`

本文档说明该 Skill 的适用范围、核心机制、运行命令与导出产物。JSON 字段名统一采用英文。

---

## 中文说明

### 概述

该 Skill 用于从多篇科研论文中构建可核验、可查询、可增量演化的文献知识图谱。与只抽裸实体字符串或把词共现直接连边的传统做法不同，这里的每个节点都携带作者原表述、证据支撑范围、成立条件与原文出处，每条边都绑定关系方向、适用条件、引文态度（`citation_stance`）和可比性门禁结果，并同步输出机器标准文件与面向科研阅读的分层视图。

### 核心机制

1. **多模态输入索引与原生定位保留（`discover_input.py`、`segment_paragraphs.py`）**  
   自动读取 `case.json`、`task.md`、`corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`、`secondary-publisher.xml` 及 PDF。对 JATS XML 同步提取正文段落 `<p>`、表格 `<table-wrap>`、图注 `<fig>` 与公式 `<disp-formula>`，在 `paragraph_map.json` 中为每条单元打上 `modality` 标签（`text`、`table`、`figure_caption`、`formula`）。根目录 DOI、标题与作者严格限定为第一篇论文元数据，不会混入第二篇；无 PDF 页码时统一记为 `page="unreported"`。

2. **两层混合 Schema 与轻量录入（`assist_authoring.py`、`vocab/*`）**  
   - **混合 Schema**：实体词表保留 6 类基础科研对象（`researcher`、`material`、`method`、`task`、`metric`、`conclusion`），同时补充 `dataset_or_corpus` 与 `concept_or_theory`，配合 `node_paradigm` 和开放扩展槽 `custom_attributes`，兼容实证实验、理论推演、方法论分析与综述文献。关系词表包含 26 项核心受控谓词，同时内置 `open_to_core_aliases` 映射表，可将自由抽取产生的同义动词（如 `beats`、`surpasses`、`builds_on`、`challenges`）归一化到受控主干，并在 `raw_relation_label` 中保留原始措辞。
   - **两种起草方式**：既支持按论文分片直接写入 `/app/work/nodes/*.json` 与 `/app/work/edges/*.json`，也支持在阅读时用轻量笔记 `/app/work/reading_notes.json` 记下核心概念、引文与关系，经 `assist_authoring.py`（`--notes`）展开为完整格式。

3. **实体消歧、缩写挖掘与概念漂移审计（`resolve_entities.py`）**  
   直接从 `paragraph_map.json` 挖掘文中显式定义的全称-缩写对（如 `solid-electrolyte interphase (SEI)`），同时处理化学式线性化空格（`LiClO 4` ↔ `LiClO4`）与连字符差异。对同篇内且条件兼容的别名记录 `merged` 与双处原文定位；对跨篇同名但电极、电解液、数据集、协议或样品实例不同的对象阻止合并，自动记为 `not_merged`（`different_physical_instance`）；若两篇论文跨度超过 5 年且任务/范式发生变化，则标记 `temporal_concept_drift`，避免不同时代的概念被揉成同一个节点。

4. **条件化关系、引文态度与可比性门禁（`comparability_gate.py`、`verify_provenance.py`、`validate_graph.py`）**  
   - 每条跨篇 `outperforms`、`true_contradiction` 或对比边都经过 `comparability_gate.py` 校验，条件优先级为：边级 `left/right` > 节点级 `claim_scope` > 论文级默认画像，并支持化学式空格与常见国际单位换算（如 `100 nm` ↔ `0.1 um`）。条件不匹配或缺失时拦截非法 `outperforms` / `true_contradiction`，移入 `rejected_edges` 并保留双方原始数值。
   - 每条边自动标注 `citation_stance`（区分核心沿用 `extends_core`、基线对比 `uses_as_baseline`、背景提及 `background_mention`、复现支持 `supports_or_replicates`、批评局限 `critiques_or_limits` 与实验证伪 `refutes_or_contradicts`），并附带 `epistemic_profile` 语气画像。
   - `verify_provenance.py` 逐条回查节点和边的 `(source_id, paragraph_id)` 归属、`quote` 落地度、`char_span` 精确字符偏移、多模态类型及 `reported` 数值，为每个节点与每条边分配三层 `trust_tier`。

5. **增量更新、撤稿传播与加权冲突聚合（`incremental_update.py`）**  
   加入新论文时（`--base-graph` + `--delta-nodes`/`--delta-edges`），严格保留既有图谱的全部 `node_id` 与 `edge_id`，自动对新旧节点做别名与概念漂移核查并写入 `incremental_update_log.json`。当某篇论文或节点标记为 `retraction_status="retracted"`（或通过 `--retracted-source` 指定）时，自动沿依赖边向下游传播 `downstream_retraction_warning` 并降级为 `tier3_flagged_review`。同时汇总 `conflict_clusters`，区分条件差异导致的 `false_conflict` 与可比条件下的 `true_contradiction`，按可信度与证据强度给出权重。

6. **自然语言图谱查询与反毛线球多视图导出（`query_graph.py`、`export_graph.py`）**  
   - `query_graph.py` 直接读取 `case.json`（`queries_suggested`）、`task.md` 或 `--queries-file` 中的自然语言问题；若输入未附问题，自动基于当前图谱生成至少 3 个真实查询（别名判定、物理样品/条件一致性、跨篇方法对比）。每个回答均返回证据子图、多跳推理路径 `supporting_paths` 以及无法判定时的 `unknowable` 说明，无需手写 SPARQL 或 Cypher。
   - `export_graph.py` 在 `/app/output` 同步导出五类文件：`graph_export.json`、带完整节点/边属性的 GraphML 1.0（`graph_export.graphml`，可直接导入 Gephi/Cytoscape）、W3C 语义网格式 `graph_export.jsonld`、按论文分组控密度的反毛线球审阅报告 `kg_report.md`，以及带 `[[概念双链]]`、分级 Callout 与 Zotero BibTeX/CSL-JSON 的 `kg_obsidian.md`。

### 运行命令

所有脚本仅依赖 Python 3 标准库，离线运行。正式环境路径为 `/skills/weekly-skill`、`/input/`、`/app/work`、`/app/output`（本地可通过 `KG_INPUT_DIR`、`KG_WORK_DIR`、`KG_OUTPUT_DIR` 覆盖）。

```bash
# 1. 扫描输入、生成阅读大纲与 XML 化学式/公式核对表
mkdir -p /app/work /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# 2. 写入 nodes_draft.json、edges_draft.json、alignment_log.json（或按论文分片写入 /app/work/nodes/*.json 与 /app/work/edges/*.json，或使用轻量 reading_notes.json）后，单命令运行全流程
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json \
  --status success --reason "graph_built_with_queries"

# 若使用轻量阅读笔记入口：
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --notes /app/work/reading_notes.json \
  --input-dir /input --work-dir /app/work --output-dir /app/output \
  --case /input/case.json

# 增量并入新论文（保留既有 ID）：
python3 -B /skills/weekly-skill/scripts/incremental_update.py \
  --base-graph /app/output/result.json \
  --delta-nodes /app/work/delta_nodes.json \
  --delta-edges /app/work/delta_edges.json \
  --work-dir /app/work
```

### 本地测试与示例

在 Skill 根目录运行回归测试：

```bash
python3 -B scripts/self_test.py
```

`examples/` 提供了一组双篇 operando SEI 论文的示例输入、草稿与重新生成的五类导出产物（仅作流程演示）；`templates/query_templates.json` 提供 7 类可复用图谱查询模板。

### 标注经验与使用边界

- **同篇归并 vs 跨篇分立**：同一篇论文内的缩写全称（如 `solid-electrolyte interphase` ↔ `SEI`）及空格线性化化学式（`LiClO 4` ↔ `LiClO4`）应合并并保留双处定位；跨论文出现同名材料或方法时，只要电极体系、电解液、数据集或实验协议不同，必须拆成独立节点并在 `alignment_log` 登记 `not_merged`（`different_physical_instance`）。
- **可比性门禁前置条件**：撰写 `outperforms` 或 `true_contradiction` 边前，应核对两端节点的 `claim_scope` / `conditions`；条件不一致或未报告时应改用 `false_conflict` 或 `unreported_or_unknowable`，避免跨条件误判优劣。
- **区分作者实证与背景引述**：引用前人结论时标记 `statement_type="citation_of_others"` 并记录 `citation_stance`，避免将论文自身发现与文献综述混作“源内冲突”。
- **适用边界与版本信息**：v2.1.0（2026-12），Python 3.10+ 标准库零依赖离线运行，MIT License，源码仓库见 `GITHUB_URL.txt`。纯扫描版无文本层 PDF 或未给出原始数值的纯图片曲线需先经环境 OCR/视觉转写后再 `--ingest-text`，缺失数据一律如实记为 `unreported` / `unknowable`。

---

## English

### Overview

This Skill builds verifiable, queryable, and incrementally updatable literature knowledge graphs from scientific papers. Nodes carry `author_claim` vs `evidence_backed_claim`, `claim_scope`, `epistemic_profile`, and multimodal provenance (`text`, `table`, `figure_caption`, `formula`); edges carry typed relations, `citation_stance`, applicable conditions, and comparability gate status.

### Key Capabilities

1. **Multimodal Ingestion (`discover_input.py`, `segment_paragraphs.py`)**: Indexes `primary-material.json`, `secondary-material.json`, `material.json`, JATS XML (`<p>`, `<table-wrap>`, `<fig>`, `<disp-formula>`), Markdown/text, and offline PDFs (`--ingest-text`), isolating primary-only root metadata and recording `page="unreported"` when no PDF pages exist.
2. **Hybrid Schema & Low-Friction Authoring (`assist_authoring.py`, `vocab/*`)**: Combines an 8-type entity spine + 26-predicate relation spine with `custom_attributes` and deterministic OpenIE-to-Core normalization (`raw_relation_label` preserved). Supports both full sharded drafts and compact `--notes` expansion.
3. **Entity Resolution & Concept Drift (`resolve_entities.py`)**: Mines inline abbreviations (`Full (ABBR)`), normalizes linearized chemical formula spacing (`LiClO 4` ↔ `LiClO4`), verifies within-paper alias merges, blocks cross-paper merges when setups differ (`different_physical_instance`), and detects `temporal_concept_drift` across multi-year paradigm shifts.
4. **Comparability Gates, Citation Stance & Provenance Audit (`comparability_gate.py`, `verify_provenance.py`, `validate_graph.py`)**: Evaluates cross-paper edges with node-level scope precedence and SI unit equivalence, tracks `citation_stance`, verifies `(source_id, paragraph_id)` ownership, quote `char_span`, and reported numerics, and assigns 3-level `trust_tier`.
5. **Incremental Updates, Retraction Propagation & Conflict Weighting (`incremental_update.py`)**: Appends new papers while strictly preserving existing `node_id`s and `edge_id`s, propagates retraction warnings along dependent edges, and aggregates evidence-weighted `conflict_clusters`.
6. **Natural-Language Queries & Anti-Hairball Exports (`query_graph.py`, `export_graph.py`)**: Answers reader queries with multi-hop `supporting_paths` (synthesizing ≥3 grounded fallback queries if a case supplies none) and exports `graph_export.json`, attribute-rich GraphML 1.0, W3C `graph_export.jsonld`, scoped `kg_report.md`, and Obsidian+Zotero `kg_obsidian.md`.

### Run Locally

```bash
python3 -B scripts/self_test.py
```
