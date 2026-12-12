# 使用说明 / Usage

**Skill 名称**：`two-level-alignment-conditional-consensus`

本文档说明该 Skill 的适用范围、工作流程、运行命令及输出结构。JSON 字段名统一采用英文。

---

## 中文说明

### 概述

该 Skill 面向多篇学术论文的对照与整合任务，适用于 2 篇及以上的文献集合。流程分为两个衔接阶段：先按统一字段字典逐篇抽取内容并绑定原文位置，再由脚本执行出处核验、单位换算、条件可比性检查与跨篇共识校验，最终生成结构化文件 `result.json` 以及可直接查阅复用的 `comparison_report.md`、`evidence_cards.md` 和 `comparison_matrix.csv`。

单篇论文摘要或无需字段对齐的综述写作不属于本 Skill 的使用范围。

### 工作流程与机制

1. **输入识别、段落切分与抽取前对齐雷达**  
   `discover_input.py` 扫描 `/input/`，读取 `comparison-workorder.json`（或 `case.json`）与 `task.md`，识别权威的 `source_document_id`、待比较问题、`output_contract` 字段以及环境中可用的 PDF 工具。随后 `segment_paragraphs.py` 生成 `/app/work/paragraph_map.json`、`doc_index.json`、`/app/work/indexed_docs/<doc_id>.txt`，并自动调用 `corpus_radar.py` 输出 `/app/work/alignment_radar.md`（<= 6 KB）与 `alignment_radar.json`：提前标出各篇的定量指标（`QUANT`）、阴性/不显著结果（`NULL/NEG`）、局限边界（`LIMIT`）、语料内缩写定义（`corpus_acronyms`）、跨篇单位差异以及语料内引文保真初筛（`citation_fidelity_audit`，检出局限抹除、极性反转与数值漂移）。

2. **分篇抽取（支持极简 Paper Card）与多实验组隔离**  
   对照 `alignment_radar.md` 与 `field_dictionary.yaml` 逐篇抽取研究对象、数据、方法、实验条件、评价指标、结论、局限，以及 `author_claim`、`evidence_backed_claim`、`claim_scope`、`claim_overbroad` 四个主张层字段，每篇单独写入 `/app/work/extractions/<source_document_id>.json`（同时支持传统单元格列表与极简 Paper Card 字典 `fields: {fp: [value, pid, quote]}`，减少约 55% 抽取输出开销）。同一论文包含多个指标、数据集或实验组时，通过 `arm_id` 或 `arms[]` 隔离记录，文档级公共字段自动继承。

3. **语料洁净、原文核验、可比子集团、LOO 敏感性、传话衰减审计与实验蓝图**  
   `corpus_hygiene.py` 在段落切分阶段自动检测同文多版本（如预印本与期刊版，5-gram 包含度与 DOI/标题/数值指纹）及疑似离题文献，预警直接写入 `doc_index.json`，并由 `validate_consensus.py` 阻断同一研究的两个版本被双计为独立 `true_agreement`。  
   `verify_provenance.py` 对照 `paragraph_map.json` 逐条检查段号归属、引文字符偏移（`char_span`）及 `reported` 数值（支持科学计数法、严格 p 值不等式上下界如 `p < 0.01` 对 `p = 0.003`、中文 `P < 0.01` 与同篇非参考文献段回溯提示）；`assemble_result.py` 自动回填真实 PDF 页码（无 PDF 时绝不伪造页码）、章节与证据模态（`table`/`figure_caption`/`formula`）。  
   `comparability_gate.py` 按默认 9 项维度并入工作单维度执行维度隔离缩写等价与 Unicode 物理单位换算（`0.1 g/L` ↔ `100 mg/L`、`100 μg/L` ↔ `0.1 mg/L`、`25 °C` ↔ `298.15 K`）；随后 `comparable_subsets.py` 基于 **Bron–Kerbosch 最大团算法**划定极大可比子集，自动拦截**同条件幅度矛盾**（即使方向同为正），在有效 `k ≥ 3` 子集团内计算 **LOO 留一法敏感性与小样本偏移**，附加**反事实对齐障碍**与 **Mermaid 可比拓扑图**，并输出 **4 级认识论校准与传话衰减审计（`epistemic_calibration`）**、**4 级可执行复现/桥接实验蓝图（`replication_blueprint`）**、五类冲突根因谱系与带 `char_span` 的分层抽样复核包（`sampling_audit`）。

4. **条件化共识校验与四视图零 token 交付**  
   `validate_consensus.py` 按每个问题的 `required_gate_dimensions` 审核五类跨篇判断：`true_agreement`、`false_conflict`、`true_contradiction`、`citation_distortion`、`unreported_or_unknowable`。  
   校验通过后，`assemble_result.py` 生成涵盖全部 `output_contract` 字段及 v5.0 审计对象的 `/app/output/result.json`，同时由 `render_report.py` 自动导出 `/app/output/comparison_report.md`、独立跨文档证据卡片 `/app/output/evidence_cards.md` 与含页码/章节/模态列的 `/app/output/comparison_matrix.csv`。若校验失败，`run_checks.py` 直接输出 `repair_hints` 辅助定点修复。

### 运行环境与命令

所有脚本仅依赖 Python 3 标准库，离线运行。正式评测环境中 Skill 位于 `/skills/weekly-skill`，输入在 `/input/`，工作目录为 `/app/work`，输出目录为 `/app/output`；本地调试可通过 `MULTIDOC_INPUT_DIR`、`MULTIDOC_WORK_DIR`、`MULTIDOC_OUTPUT_DIR` 指定路径。

```bash
# 第一步：扫描输入并生成段落映射
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# 扫描版 PDF 经环境 pdf-text / ocr 转为文本后，写入段落映射
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt

# 第二步：逐篇抽取结果写入 /app/work/extractions/<source_document_id>.json
# 第三步：跨篇判断草稿写入 /app/work/consensus_draft.json
#         若工作单 output_contract 包含自定义顶层字段，键值写入 /app/work/contract_fields.json

# 第四步：执行门禁、原文核验、共识校验、结果组装与报告导出
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --consensus /app/work/consensus_draft.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "基于已核验矩阵、门禁与共识的简要汇总"
```

`run_checks.py` 返回非零状态码时，按输出的诊断条目修正对应单元格或共识记录后重跑即可。`assemble_result.py --merge-existing` 会刷新系统生成的诊断项，已修正的条目不会残留在最终结果中。

### 异常状态规范

- **扫描 PDF 或图表无法读取**：经环境 `pdf-text`、`pdf-render` 或 `ocr` 处理后仍无法提取时，相关字段记为 `unreported`，在 `run_status.anomalies` 记录 `pdf_parse_failed` 或 `chart_unreadable`，在 `human_handoff` 写明待人工复核的文档位置，输出 `status="partial"` 的 `result.json`。
- **有效文献少于两篇**：将 `run_status.status` 置为 `refused` 或 `unknowable` 并注明原因，写出 `result.json` 后终止。
- **缺失条件**：保留 `unreported` 或 `both_unreported` 标记并同步记录于 `uncertainty`。

### 本地测试与示例

在 Skill 根目录执行回归测试：

```bash
python3 -B scripts/self_test.py
python3 -B scripts/eval_benchmark.py

# Incrementally add a new paper to an existing result.json without re-extracting prior papers
python3 -B scripts/incremental_update.py \
  --existing-result /app/output/result.json \
  --add-extractions /app/work/extractions/new_paper.json \
  --work-dir /app/work --output-dir /app/output
```

`examples/`（材料光催化）与 `examples/transfer_social/`（教育辅导研究）为合成示例及示意输出（`EXAMPLE_result.json`、`EXAMPLE_comparison_report.md`），用于展示接口格式与脚本复现。

---

## English

### Overview

This Skill compares and synthesizes two or more research papers. Extraction and verification are separated into two stages: papers are first extracted into a shared field schema with paragraph-level provenance, then Python scripts verify citations and reported values, convert compatible units, run comparability gates, and validate cross-document consensus before writing `result.json`, `comparison_report.md`, standalone `evidence_cards.md`, and `comparison_matrix.csv`.

Single-paper summaries and narrative reviews without field alignment are outside the scope of this Skill.

### Workflow

1. **Input Discovery, Paragraph Indexing & Pre-Extraction Alignment Radar**  
   `discover_input.py` inspects `/input/`, reads `comparison-workorder.json` (or `case.json`) and `task.md`, and extracts authoritative `source_document_id` values, comparison questions, `output_contract` keys, and local PDF tools. `segment_paragraphs.py` then builds `/app/work/paragraph_map.json`, `doc_index.json`, and `/app/work/indexed_docs/<doc_id>.txt`, and runs `corpus_radar.py` to produce `/app/work/alignment_radar.md` (<= 6 KB) and `alignment_radar.json` highlighting per-paper `QUANT`, `NULL/NEG`, `LIMIT`, and `COND/METH` cues, corpus-defined acronyms (`corpus_acronyms`), early unit divergences, workorder question evidence maps, and an automated in-corpus `citation_fidelity_audit` (flagging `caveat_erasure`, `polarity_flip`, and `numeric_drift`).

2. **Per-Paper Extraction (Ultra-Compact Paper Cards) and Multi-Arm Isolation**  
   Guided by `alignment_radar.md` and `field_dictionary.yaml`, each paper is extracted into `/app/work/extractions/<source_document_id>.json` using either compact Paper Cards (`fields: {fp: [value, pid, quote]}` + optional `arms[]`, cutting extraction tokens ~55%) or full cell lists. Multi-arm papers isolate arms via `arm_id` while inheriting shared document-level fields.

3. **Corpus Hygiene, Provenance Hydration, Comparable Cliques, LOO Sensitivity, Hedge-Decay & Resolution Blueprint**  
   `corpus_hygiene.py` flags multi-version duplicates and off-topic outliers; `verify_provenance.py` validates ownership, `char_span`, scientific notation, and strict p-value bounds (incl. Chinese `P < 0.01`); `assemble_result.py` hydrates real PDF `page` (never fabricating pages on non-PDF docs), `section`, and `evidence_modality`.  
   `comparability_gate.py` applies dimension-scoped acronym equivalence and Unicode unit conversions (`0.1 g/L` ↔ `100 mg/L`, `100 μg/L` ↔ `0.1 mg/L`, `25 °C` ↔ `298.15 K`); `comparable_subsets.py` enumerates arm-isolated Bron–Kerbosch cliques, guards against matched-condition magnitude contradictions, computes LOO sensitivity & small-study skew on `k >= 3` cliques, attaches counterfactual barriers and Mermaid topology, scores 4-level `epistemic_calibration` (intra-paper overclaim + cross-paper Telephone-Game Hedge Decay), and synthesizes a 4-priority `replication_blueprint`.

4. **Consensus Validation and Four-View Deliverables**  
   `validate_consensus.py` enforces gate legality across the five consensus classes. `assemble_result.py` and `render_report.py` emit `/app/output/result.json`, `/app/output/comparison_report.md`, standalone `/app/output/evidence_cards.md`, and `/app/output/comparison_matrix.csv`. On blocking errors, `run_checks.py` prints targeted `repair_hints` for single-pass remediation.

### Runtime and Commands

Scripts require Python 3 stdlib only and run offline. In evaluation, the Skill is installed at `/skills/weekly-skill`, reading from `/input/`, working in `/app/work`, and writing to `/app/output` (overridable locally via `MULTIDOC_INPUT_DIR`, `MULTIDOC_WORK_DIR`, and `MULTIDOC_OUTPUT_DIR`).

```bash
mkdir -p /app/work/extractions /app/output
python3 -B /skills/weekly-skill/scripts/discover_input.py --input-dir /input --work-dir /app/work
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py --input-dir /input --work-dir /app/work

# For scanned PDFs, ingest text produced by environment pdf-text / ocr:
python3 -B /skills/weekly-skill/scripts/segment_paragraphs.py \
  --work-dir /app/work --ingest-text <source_document_id> /app/work/<doc_id>.txt

# After writing /app/work/extractions/<source_document_id>.json and /app/work/consensus_draft.json
# (and optional /app/work/contract_fields.json for custom output_contract keys):
python3 -B /skills/weekly-skill/scripts/run_checks.py \
  --extractions /app/work/extractions \
  --consensus /app/work/consensus_draft.json \
  --work-dir /app/work --output-dir /app/output \
  --status success \
  --reason "completed_two_level_alignment" \
  --synthesis-notes "Concise summary derived from verified matrix, gates, and consensus"
```

When `run_checks.py` exits non-zero, resolve the flagged items and re-run; `--merge-existing` refreshes managed diagnostic entries cleanly.

### Exception Status Handling

- **Unreadable PDFs or figures**: After attempting environment `pdf-text`, `pdf-render`, or `ocr`, keep unread cells `unreported`, log `pdf_parse_failed` or `chart_unreadable` in `run_status.anomalies`, specify manual follow-up in `human_handoff`, and emit `result.json` with `status="partial"`.
- **Fewer than two documents**: Set `run_status.status` to `refused` or `unknowable` with a clear reason and write `result.json`.
- **Missing conditions**: Keep `unreported` or `both_unreported` statuses intact and surface them in `uncertainty`.

### Local Self-Test and Examples

```bash
python3 -B scripts/self_test.py
python3 -B scripts/eval_benchmark.py

# Incrementally add a new paper to an existing result.json without re-extracting prior papers
python3 -B scripts/incremental_update.py \
  --existing-result /app/output/result.json \
  --add-extractions /app/work/extractions/new_paper.json \
  --work-dir /app/work --output-dir /app/output
```

`examples/` (photocatalysis) and `examples/transfer_social/` (education studies) contain synthetic inputs and sample outputs (`EXAMPLE_result.json`, `EXAMPLE_comparison_report.md`) illustrating the interface and verification workflow.
