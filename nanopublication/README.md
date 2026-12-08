# Conditional Verifiable Assertions + Quality Checks (Nanopublication Skill)

面向科研文献精细化阅读与结构化核验的离线 Nanopublication Skill（Python 3 标准库零依赖）。将单篇或多篇科研论文拆解为条件化、可独立证伪的原子断言，执行九项确定性质量核查、字符级原文回查与方法段锚定、近重复聚合、论文论证骨架与冲突簇构建，并导出 W3C 四图标准及科研阅读工具可直接消费的五类产物。

## 核心能力

- **合同先行与精简草案水合（`discover_input.py`, `assist_authoring.py`）**：解析 `/input/case.json` 契约字段生成 `contract_checklist.json`；抽取论文大纲 `corpus_outline.md` 与按文档隔离的文献元数据 `document_sources.json`；自动规范化 35 项受控关系同义词、回填元数据与页码。
- **九项确定性质量核查（`quality_check.py`, `rules/quality_checks.yaml`）**：独立复核 `overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict`、`hedge_or_context_lost`，并提取结构化 `epistemic_profile`（语气强度、限定词、样本量、任意 `p` 值、置信区间与效应量）。
- **字符级溯源与三层可信度分级（`verify_provenance.py`）**：核对 `(source_document_id, paragraph_id)` 归属、计算 `minimal_evidence` 在原段中的精确 `char_span`、核查 `reported` 数值落地（支持同文档 Methods 段落降级提示）、自动挂载同文档 `method_anchors`，分配 `tier1_verified_direct` / `tier2_scoped_or_inferred` / `tier3_flagged_review`。
- **近重复聚合、论证骨架与冲突簇（`dedup_merge.py`, `build_argument_graph.py`）**：保留所有成员并以主/副角色分组；自动构建论文 `argument_graph`（Mermaid 流程图、`orphan_inferences`、`unlinked_limitations`）与 `conflict_clusters`。
- **七项核验账本与五格式导出（`assemble_result.py`, `export_nanopub.py`, `validate_result.py`）**：输出 `result.json`（含 `verification` 7 项账本）、W3C 四图 `nanopubs.jsonld` 与 RDF `nanopubs.trig`、全层级可核验卡片报告 `nanopub_report.md`、Obsidian+Zotero 笔记 `nanopub_obsidian.md` 及 `nanopubs.csv`。

## 快速运行

```bash
# 1. 发现输入契约与分段大纲
python3 -B scripts/discover_input.py --input-dir examples/input --work-dir /tmp/np_work
python3 -B scripts/segment_paragraphs.py --input-dir examples/input --work-dir /tmp/np_work

# 2. 单命令执行全链路质量核查、溯源验证、去重、论证图、组装与五格式导出
python3 -B scripts/run_checks.py \
  --nanopubs examples/EXAMPLE_nanopubs_draft.json \
  --case examples/input/EXAMPLE_case.json \
  --work-dir /tmp/np_work \
  --output-dir /tmp/np_out \
  --status success --reason "local_example_run"

# 3. 运行回归测试与本地合成 Benchmark 消融评测
python3 -B scripts/self_test.py
python3 -B scripts/eval_benchmark.py
```

## 目录结构

| 路径 | 用途 |
|---|---|
| `SKILL.md` | Agent 执行主流程（5 步工作流、精简草案格式、内置 35 项受控关系词表、7 项核验标准） |
| `SUBMISSION.md` | 赛事提交说明（好任务 / 好作品 / 好效果） |
| `USAGE.md` | 命令行参数与环境变量参考 |
| `field_dictionary.yaml` | 全字段定义、类型与必填规范 |
| `config/pipeline_config.yaml` | 流水线运行阈值、后端优先级与导出配置 |
| `vocab/relation_types.yaml` | 35 项跨学科受控关系词表与方向定义 |
| `rules/quality_checks.yaml` / `rules/dedup_merge.yaml` | 九项质量核查与近重复合并规则规范 |
| `schemas/output_schema.json` | `result.json` JSON Schema 校验定义 |
| `docs/decomposition_guide.md` | 跨学科断言拆解经验与防失真实践指南 |
| `benchmark/` | 20 条标注断言基准集（`benchmark_assertions_20.json`）与 10 题评测集（`evaluation_questions.json`） |
| `examples/` | 完整合成论文输入、草案、20 条断言样例与示意输出 |
| `scripts/` | 全离线 Python 3 标准库实现、`self_test.py` 与 `eval_benchmark.py` |

## 适用范围与限制

- **适用场景**：生物医学/临床试验、机器学习/工程实验、理论建模及人文社科单篇或多篇论文的原子断言抽取、证据回查、质量审计与结构化知识导出。
- **当前限制**：
  1. 离线零外部依赖环境下不联网解析外部本体（如 PubChem/DOID/Wikidata）URI，前沿或未映射术语通过 `ontology_alignment` 诚实标注为 `unmapped_novel_term`。
  2. 对纯扫描版无文本层 PDF 或未提供原始数据的图像型图表，需结合运行环境 OCR / 视觉工具转写后再调用 `--ingest-text`；无法读取时如实输出 `parse_status="partial"` 与 `uncertainty`，绝不补造数字。
  3. 本 Skill 聚焦单断言可核验拆解与审计，不替代跨多篇文献的统计 Meta 分析或定量效应量池化。

## 版本、许可与维护信息

- **版本**：`v2.1.0`（2026-12）
- **运行环境**：Python 3.10+（仅标准库），支持 Linux / macOS / Windows 离线运行
- **开源仓库**：见 `GITHUB_URL.txt`（`https://github.com/DAVBWU/bohrium-2026-12-skills`）
- **许可协议**：MIT License
- **维护说明**：变更词表或质量规则后，请同步运行 `python3 -B scripts/self_test.py` 与 `python3 -B scripts/eval_benchmark.py` 确保全部断言与消融指标通过。
