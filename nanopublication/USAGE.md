# 使用说明 / Usage

**Skill 名称**：`conditional-verifiable-assertions-quality-checks`

本文档说明该 Skill 的适用范围、处理流程、运行命令与导出格式。JSON 字段名统一采用英文。

---

## 中文说明

### 概述

该 Skill 用于将科研论文中的结论拆解为可独立核验的原子级 Nanopublication（微型出版物）。处理流程分为抽取、核验与导出三个阶段：先将复合结论按条件拆细并绑定最小充分证据片段与原文位置，再通过脚本完成八项质量检查、原文出处回查与近重复分组，最后输出结构化文件 `result.json`，并同步导出 W3C 四图格式的 `nanopubs.jsonld`、`nanopubs.trig` 以及便于人工复核的 `nanopub_report.md`、`nanopubs.csv`。

跨论文条件对齐与数值汇总结论由多文档比较类工具处理，不在本 Skill 范围内。

### 工作流程与机制

1. **输入识别与段落切分**  
   `discover_input.py` 扫描 `/input/`，读取 `case.json` 与 `task.md`，识别权威的 `source_document_id`、`output_contract` 字段及环境内可用的 PDF 工具。`segment_paragraphs.py` 生成 `/app/work/paragraph_map.json`：对 JATS XML 保留原生 `<p id>`、`<table-wrap id>` 与 `<fig id>`，对嵌套多章节或打包 JSON 递归保留原生 `paragraph_id`，对 Markdown 与纯文本按段编号，对 PDF 优先调用环境离线工具按页提取文本。

2. **原子拆解与双层主张记录**  
   对照 `field_dictionary.yaml` 与受控关系词表 `vocab/relation_types.yaml`，将每个独立可判断真假的发现写为一条 Nanopublication，保留实验条件、否定词与限定范围，并区分 `statement_type`（`own_finding`、`citation_of_others`、`speculation`）与 `evidence_type`（`direct_evidence`、`inferred`）。每条记录同时保留 `author_claim`（作者原始表述）与 `evidence_backed_claim`（证据实际支撑范围）。较长论文可按章节分片写入 `/app/work/nanopubs/*.json`，避免单次输出过长。

3. **质量检查、原文回查与近重复分组**  
   - `quality_check.py` 独立重评八项质量旗标：`overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict`，并为每条断言计算确定性 SHA-256 `content_hash`。其中统计显著性冲突通过数值解析识别所有 `p > 0.05` 的非显著结果，关系极性检查独立评估 `minimal_evidence` 的动词极性，主体混淆检查涵盖对立实验/临床场景（如 `inpatient`/`outpatient`、`in vitro`/`in vivo`）与局部否定词判断，复合句检测自动屏蔽置信区间、四分位距与同单位剂量列表。
   - `verify_provenance.py` 对照 `paragraph_map.json` 核验每条断言的 `source_document_id` 与 `paragraph_id` 归属、`minimal_evidence` 在原文段落中的落地程度，以及标记为 `confidence="reported"` 的数值是否在证据或原文段落中出现。
   - `dedup_merge.py` 剥离样本量与自由度等统计元数据后识别摘要与正文的近重复断言，在拒绝合并相反极性与复合/原子混配的前提下分组并标出 `primary` 与 `duplicate_merged`，所有成员均予保留。

4. **结果组装与多格式导出**  
   `assemble_result.py` 生成覆盖全部 `output_contract` 字段的 `/app/output/result.json`，同时自动汇总 `sources`、`uncertainty` 与 `quality_summary`。随后 `export_nanopub.py` 基于 `result.json` 确定性导出：
   - `/app/output/nanopubs.jsonld`：W3C JSON-LD 1.1 格式，包含 `np:hasHead`、`np:hasAssertion`、`np:hasProvenance`、`np:hasPublicationInfo` 四图结构与 `content_hash` URI；
   - `/app/output/nanopubs.trig`：W3C RDF 1.1 TriG 命名图序列化文件，可直接导入图谱或语义网工具；
   - `/app/output/nanopub_report.md` 与 `/app/output/nanopubs.csv`：便于人工审阅与表格复用的导出文件。  
   最后 `validate_result.py` 校验 `result.json` 结构、词表合规性、重复 ID 与 `nanopubs.jsonld` 完整性。

### 运行环境与命令

所有脚本仅依赖 Python 3 标准库，离线运行。正式环境中 Skill 位于 `/skills/weekly-skill`，输入在 `/input/`，工作目录为 `/app/work`，交付目录为 `/app/output`（本地调试可通过 `NANOPUB_INPUT_DIR`、`NANOPUB_WORK_DIR`、`NANOPUB_OUTPUT_DIR` 覆盖）。

```bash
# 第一步：扫描输入并生成段落映射
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# 扫描版 PDF 经环境 pdf-text / ocr 提取文本后，写入段落映射
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt

# 第二步：将原子断言写入 /app/work/nanopubs/*.json（或 /app/work/nanopubs_draft.json）
#         若 case.json 的 output_contract 包含自定义顶层字段，键值写入 /app/work/contract_fields.json

# 第三步：运行质量检查、原文回查、去重分组、结果组装、W3C 导出与结构校验
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"
```

### 异常状态规范

- **扫描 PDF 或图表无法读取**：调用环境 `pdf-text`、`pdf-render` 或 `ocr` 后仍无法提取时，相关断言置信度记为 `unreported` 或 `insufficient`，在 `run_status.anomalies` 记录 `pdf_parse_failed`、`pdf_no_text_layer` 或 `chart_unreadable`，在 `human_handoff` 注明待复核位置，输出 `status="partial"` 的 `result.json`。
- **证据不足或冲突**：保留对应记录并由 `quality_check.py` 标注 `insufficient_evidence` 或 `claim_evidence_conflict`，不删除冲突条目。

### 本地测试与示例

在 Skill 根目录运行回归测试：

```bash
python3 -B scripts/self_test.py
```

`examples/` 包含一组合成论文示例、20 条断言样例（`EXAMPLE_assertions_sample20.json`）及对应的示意导出文件（`EXAMPLE_result.json`、`EXAMPLE_nanopubs.jsonld`、`EXAMPLE_nanopubs.trig`、`EXAMPLE_nanopub_report.md`）。

---

## English

### Overview

This Skill decomposes scientific paper conclusions into atomic, independently verifiable Nanopublications. Extraction, verification, and serialization run in sequence: conclusions are split while retaining experimental conditions and bound to minimal evidence with exact paragraph locators; scripts then run eight text-level quality checks, verify provenance against the segmented corpus, group near-duplicates, and export `result.json`, W3C 4-graph `nanopubs.jsonld`, RDF 1.1 `nanopubs.trig`, `nanopub_report.md`, and `nanopubs.csv`.

Cross-paper consensus pooling belongs to multi-document comparison workflows and is outside this Skill's scope.

### Workflow

1. **Input Discovery and Paragraph Indexing**  
   `discover_input.py` inspects `/input/`, reads `case.json` and `task.md`, and extracts authoritative `source_document_id` values, `output_contract` keys, and local PDF tools. `segment_paragraphs.py` generates `/app/work/paragraph_map.json`, preserving native IDs from JATS XML (`<p id>`, `<table-wrap id>`, `<fig id>`) and nested/multi-document JSON, segmenting Markdown/text files, and extracting PDF text when offline extractors are available.

2. **Atomic Decomposition and Dual Claim Layers**  
   Using `field_dictionary.yaml` and `vocab/relation_types.yaml`, each verifiable finding is written as one nanopub keeping conditions, qualifiers, and negations, distinguishing `statement_type` (`own_finding`, `citation_of_others`, `speculation`) and `evidence_type` (`direct_evidence`, `inferred`), and separating `author_claim` from `evidence_backed_claim`. Long papers can be extracted into per-section shards under `/app/work/nanopubs/*.json`.

3. **Quality Checks, Provenance Verification, and Deduplication**  
   - `quality_check.py` independently evaluates eight flags (`overbroad`, `insufficient_evidence`, `wrong_relation`, `subject_mixup`, `missing_source`, `compound_not_split`, `evidence_not_minimal`, `claim_evidence_conflict`) and computes a deterministic SHA-256 `content_hash`. Significance conflict detection parses arbitrary numeric `p > 0.05` values; relation polarity evaluates `minimal_evidence` independently; subject checks handle contrasting experimental/clinical settings with local negation; compound detection masks statistical intervals and same-unit dose lists.
   - `verify_provenance.py` verifies `source_document_id` and `paragraph_id` ownership against `paragraph_map.json`, checks `minimal_evidence` grounding in the cited paragraph, and verifies numbers in `evidence_backed_claim` when `confidence="reported"`.
   - `dedup_merge.py` strips sample-size and degrees-of-freedom metadata before grouping near-duplicate findings, preserving all members as `primary` or `duplicate_merged` while blocking merges across opposite polarities or compound/atomic pairs.

4. **Assembly and W3C Export**  
   `assemble_result.py` writes `/app/output/result.json` covering all `output_contract` fields and auto-collects `sources`, `uncertainty`, and `quality_summary`. `export_nanopub.py` renders W3C JSON-LD 1.1 (`nanopubs.jsonld`), RDF 1.1 TriG (`nanopubs.trig`), `nanopub_report.md`, and `nanopubs.csv`. `validate_result.py` validates `result.json`, relation vocabulary, unique IDs, and the JSON-LD export.

### Runtime Commands

Scripts require Python 3 stdlib only and run offline. Runtime paths default to `/skills/weekly-skill`, `/input/`, `/app/work`, and `/app/output` (overridable via `NANOPUB_*` environment variables).

```bash
mkdir -p /app/work/nanopubs /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# For scanned PDFs, ingest extracted text after calling environment pdf-text / ocr:
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt

# After writing /app/work/nanopubs/*.json (and optional /app/work/contract_fields.json):
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --nanopubs /app/work/nanopubs \
  --case /input/case.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_conditional_verifiable_assertions"
```

### Local Self-Test and Examples

```bash
python3 -B scripts/self_test.py
```

`examples/` includes a synthetic paper case, a 20-assertion reference sample (`EXAMPLE_assertions_sample20.json`), and sample exports (`EXAMPLE_result.json`, `EXAMPLE_nanopubs.jsonld`, `EXAMPLE_nanopubs.trig`, `EXAMPLE_nanopub_report.md`).
