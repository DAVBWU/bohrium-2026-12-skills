# Conditional Verifiable Assertions + Quality Checks (Nanopublication 3.0)

面向科研文献精细化阅读与可验证知识抽取的离线 Nanopublication Skill（Python 3 标准库零依赖，v3.0.0）。将单篇或多篇科研论文转化为条件化、可独立证伪的原子断言，串联预抽取候选挖掘、最小充分证据四槽证明与自动裁剪、零冗余九项质量核查、字符级原文溯源、摘要-正文夸大对照、论文论证骨架重构，以及基于 W3C Trusty-URI 加密哈希的五格式导出。

## 核心能力

- **合同先行与预抽取候选挖掘（`discover_input.py`, `segment_paragraphs.py`, `mine_candidates.py`）**：解析 `/input/case.json` 生成 `contract_checklist.json`；按阅读顺序切分双栏 PDF / JATS XML / Markdown / JSON，生成 `corpus_outline.md`、`document_sources.json` 与纯文本 `indexed_docs/`；同时自动扫描全文生成分层精简的 `claim_candidates.md`，标注 `QUANT`、`NULL/NEG`、`LIMIT`、`CITE` 与 `[SPLIT]` 复合句，减少长文漏抽负结果与边界条件。
- **最小充分证据四槽证明、自动裁剪与夸大对照（`evidence_prover.py`）**：逐条计算 `[S_subject, O_object, N_numerics, H_caveat_preserved]` 充分性证明（`sufficiency_proof`）；对超过 350 字符的臃肿引文在保留全部限定词与统计值的前提下自动裁剪并刷新 `char_span`；输出 `scope_shrinkage_audit`（主张收窄恢复的边界清单）、跨章节 `abstract_vs_results_audit`（摘要省略正文统计/模型局限的夸大告警）与分层抽检包 `sampling_audit`。
- **零冗余九项质量核查与字符级溯源（`quality_check.py`, `verify_provenance.py`, `assist_authoring.py`）**：独立复核 9 项质量旗标并仅保留活跃告警（附 `quality_checks_passed` 计数，显著压缩 JSON 体积）；支持 35 项跨学科受控谓词同义词规范化、科学计数法与 APA 小数落地校验、同文档 `method_anchors` 自动挂载及三层 `trust_tier` 分级。
- **近重复聚合、论证骨架与冲突簇（`dedup_merge.py`, `build_argument_graph.py`）**：保留所有近重复成员并标注主/副角色；重建论文 `argument_graph`（Mermaid 流程图、`orphan_inferences`、`unlinked_limitations`）与 `conflict_clusters`。
- **W3C Trusty-URI 防篡改导出与七项核验账本（`trusty_uri.py`, `assemble_result.py`, `export_nanopub.py`, `validate_result.py`）**：为每条断言编译真实内容寻址 URI（`http://purl.org/np/RA<43字符>`），导出后立即重算校验防止篡改；交付精简 `result.json`（7 项核验账本）、W3C 四图 `nanopubs.jsonld`、RDF `nanopubs.trig`、审阅报告 `nanopub_report.md`、Obsidian+Zotero 笔记 `nanopub_obsidian.md` 及 `nanopubs.csv`。

## 快速运行

```bash
# 1. 发现输入契约、分段大纲与候选断言索引
python3 -B scripts/discover_input.py --input-dir examples/input --work-dir /tmp/np_work
python3 -B scripts/segment_paragraphs.py --input-dir examples/input --work-dir /tmp/np_work

# 2. 单命令执行全链路核查、充分性证明、去重、论证图、Trusty-URI 组装导出与校验
python3 -B scripts/run_checks.py \
  --nanopubs examples/EXAMPLE_nanopubs_draft.json \
  --case examples/input/EXAMPLE_case.json \
  --work-dir /tmp/np_work \
  --output-dir /tmp/np_out \
  --status success --reason "local_example_run"

# 3. 单独校验已导出 JSON-LD 的 W3C Trusty-URI 防篡改完整性
python3 -B scripts/trusty_uri.py --verify /tmp/np_out/nanopubs.jsonld

# 4. 运行 19 项自动化回归测试与本地合成 Benchmark 消融 + 3.0 探针评测
python3 -B scripts/self_test.py
python3 -B scripts/eval_benchmark.py
```

## 目录结构

| 路径 | 用途 |
|---|---|
| `SKILL.md` | Agent 执行主流程（5 步工作流、候选挖掘导航、草案模板、35 项受控谓词与 7 项核验标准） |
| `SUBMISSION.md` | 赛事提交说明（好任务 / 好作品 / 好效果） |
| `USAGE.md` | 命令行参数、核心模块与导出格式参考（中英双语） |
| `field_dictionary.yaml` | 全字段定义、类型与必填规范 |
| `config/pipeline_config.yaml` | 流水线运行阈值、后端优先级与导出配置 |
| `vocab/relation_types.yaml` | 35 项跨学科受控关系词表与方向定义 |
| `rules/quality_checks.yaml` / `rules/dedup_merge.yaml` | 九项质量核查与近重复合并规则规范 |
| `schemas/output_schema.json` | `result.json` JSON Schema 校验定义 |
| `docs/decomposition_guide.md` | 跨学科断言拆解经验与防失真实践指南 |
| `benchmark/` | 20 条标注断言基准集（`benchmark_assertions_20.json`）与 10 题评测集（`evaluation_questions.json`） |
| `examples/` | 完整合成论文输入、草案、20 条断言样例与重新生成的 3.0 导出样本 |
| `scripts/` | 全离线 Python 3 标准库实现（含 `mine_candidates.py`、`evidence_prover.py`、`trusty_uri.py`、`self_test.py`、`eval_benchmark.py`） |

## 适用范围与限制

- **适用场景**：生物医学/临床试验、机器学习/工程实验、理论建模及人文社科单篇或多篇论文的原子断言抽取、证据充分性审计、溯源校验与 W3C 标准知识导出。
- **当前限制**：
  1. 离线零外部依赖环境下不联网解析外部本体（如 PubChem/DOID/Wikidata）URI；轻量笔记模式通过 `ontology_alignment` 诚实标注 `unmapped_novel_term`，标准抽取模式不写入空占位对象。
  2. 对纯扫描版无文本层 PDF 或仅存在于图像中的数据，需先调用运行环境 OCR / 视觉工具转写后再使用 `--ingest-text`；无法读取时如实输出 `parse_status="partial"` 与 `uncertainty`，绝不伪造数值。
  3. 本 Skill 聚焦单断言可核验拆解与防篡改导出，不替代跨多篇文献的统计 Meta 分析或定量效应量池化。

## 版本、许可与维护信息

- **版本**：`v3.0.0`（2026-12）
- **运行环境**：Python 3.10+（仅标准库），支持 Linux / macOS / Windows 离线运行
- **开源仓库**：见 `GITHUB_URL.txt`（`https://github.com/DAVBWU/bohrium-2026-12-skills`）
- **许可协议**：MIT License
- **维护说明**：变更词表、质量规则或导出格式后，请同步运行 `python3 -B scripts/self_test.py` 与 `python3 -B scripts/eval_benchmark.py` 确保全部回归与探针通过。
