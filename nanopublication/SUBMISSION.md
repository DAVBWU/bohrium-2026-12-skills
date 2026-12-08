# 提交说明 — Nanopublication（阅读14｜微型出版物）

## 好任务

在真实科研阅读中，把论文结论转化为可机读、可核验的 Nanopublication 面临两类交织的难题：

1. **抽取与语义失真**：论文结论常把多个实证结果、前人引述、实验条件与作者外推压缩在同一段中。直接用大模型摘要或松散三元组输出，容易出现复合句未拆细、丢失统计边界（如 `did not survive FDR`、`p = 0.34`、`in vitro`）、过度泛化（将局部样本发现写成普适结论），或编造不存在的段落编号与数字。
2. **阅读与复用摩擦**：把论文切碎成孤立三元组会破坏整体论证结构；粗粒度定位迫使读者翻回原文核对实验设计；边读边查外部本体 URI 会打断心流；纯 RDF/TriG 对人类审阅不够友好，且传统生物医学模板难以适配方法论、理论建模与人文社科研究。

因此，本作品聚焦构建一套**离线、零第三方依赖、全链路确定性核验**的 Nanopublication 抽取、质量审计与多格式导出 Skill，让每条断言做到“拆得细、对得上、追得回、读得懂”。

## 好作品

本作品（`conditional-verifiable-assertions-quality-checks`，v2.1.0）仅依赖 Python 3 标准库，核心结构与工作流如下：

- **合同先行与精简草案自动水合（`discover_input.py`、`segment_paragraphs.py`、`assist_authoring.py`）**：
  - 自动解析 `/input/case.json` 生成 `contract_checklist.json`，保障所有 `output_contract` 必填键可追踪且不空缺。
  - 按阅读顺序切分多栏 PDF / JATS XML / Markdown / JSON，自动生成阅读导航 `corpus_outline.md` 与按 `source_document_id` 严格隔离的文献元数据 `document_sources.json`。
  - 写作阶段仅需输出 11 个核心字段（或使用 `--notes` 轻量阅读笔记），由 `assist_authoring.py` 自动水合来源元数据、页码、35 项受控关系同义词映射（保留 `raw_relation_type`）、话语角色与语气画像，大幅降低长文输出 token 消耗与 Schema 校验返工。
- **九项确定性质量核查与防误报边界（`quality_check.py`、`rules/quality_checks.yaml`）**：
  - 独立复核 `overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict` 及 `hedge_or_context_lost`。
  - 针对真实科研语料做了精细化防误报约束：区分常规医学术语（如 `wound healing`）与夸大宣称（`completely heals`），区分队列计数（`All 48 patients`、`never-smokers`）与全称泛化，区分药物类别名词（`inhibitors`/`blockers`）与极性动词，并支持任意数值 `p > 0.05`、同单位剂量冲突（如 `50 mg` vs `10 mg`）及 `in vitro` 混作临床人群检测。
- **字符级原文溯源、方法段锚定与三层可信度分级（`verify_provenance.py`）**：
  - 逐条校验 `(source_document_id, paragraph_id)` 归属与 `minimal_evidence` 原文精确字符偏移（`char_span`），自动挂载同文档方法/样本段落作为 `method_anchors`，对来自同文档 Methods 段的样本量数字给出非降级提示（`numeric_from_other_paragraph`），对跨文档错引或编造数字则直接报错并降级至 `tier3_flagged_review`。
- **论证骨架、冲突簇与七项核验账本（`dedup_merge.py`、`build_argument_graph.py`、`assemble_result.py`、`export_nanopub.py`）**：
  - 近重复断言保留全部成员并标注主/副角色；自动重建论文 `argument_graph`（Mermaid 流程图、`orphan_inferences`、`unlinked_limitations`）与去噪后的 `conflict_clusters`。
  - `result.json` 顶部嵌入 7 项确定性核验账本（`verification`），并同步导出 W3C 四图 `nanopubs.jsonld`、RDF `nanopubs.trig`、含全层级可核验卡片的 `nanopub_report.md`、可直接导入 Obsidian/Zotero 的 `nanopub_obsidian.md` 以及 `nanopubs.csv`。

## 好效果

### 与基础 Agent 的能力对照

| 维度 | 基础 Agent（无 Skill） | 加载本 Skill 后 |
|---|---|---|
| 断言粒度与边界保留 | 易合并多个结论，常丢失 `in vitro` / 未通过 FDR 等限定词 | 强制单断言拆分，双栏区分 `author_claim` 与 `evidence_backed_claim`，9 项质量核查自动标出失真 |
| 溯源与防幻觉 | 段落号与数值无程序复核，易出现跨文档错引或数字漂移 | `verify_provenance.py` 核对原段 `char_span`、数值落地与 `method_anchors`，输出三层 `trust_tier` |
| 结构化与下游复用 | 字段命名与关系词不统一，难直接入库或导入阅读软件 | 35 项跨学科受控词表 + `validate_result.py` 校验 + 5 类标准导出（W3C JSON-LD / TriG / Markdown / Obsidian+Zotero / CSV） |
| 异常与边界处理 | 遇扫描版 PDF 或缺失数据时易推测补全 | 显式记录 `parse_status`、`case_status`、标准异常码与 `uncertainty`，绝不伪造缺失数值 |

### 本地可复现回归与三路合成消融对照（非平台官方隐藏集得分）

在仓库自带的回归套件与离线合成评测集（`benchmark/benchmark_assertions_20.json` 与 `benchmark/evaluation_questions.json`，含 6 条真实语料防误报陷阱 + 14 条覆盖全部九类质量缺陷与溯源幻觉的标注样例）上，执行 `python3 -B scripts/self_test.py` 与 `python3 -B scripts/eval_benchmark.py` 可直接复现以下三路消融指标：

| 本地合成评测条件 | 质量告警 Precision | 质量告警 Recall | 质量告警 F1 | 正常语料陷阱误报率 | 溯源异常拦截率 | `char_span` 原文定位率 | W3C 四图导出 |
|---|---:|---:|---:|---:|---:|---:|:---:|
| 未核查基线（无规则/溯源） | `0.00` | `0.00` | `0.00` | `0.00` | `0.00` | `0.00` | 否 |
| 朴素无防误报规则基线 | `0.65` | `0.73` | `0.69` | `42.86%` | `0.00` | `0.00` | 否 |
| 本 Skill v2.1 全链路 | **`1.00`** | **`1.00`** | **`1.00`** | **`0.00%`** | **`1.00`** | **`1.00`** | **是** |

- **自动化回归测试**：`scripts/self_test.py` 全部 **17/17** 用例通过（覆盖 Schema 契约透传与重跑刷新、JATS XML / 双栏 PDF 排序与断行 `char_span`、APA `.001` 小数与生物医学编号识别、9 项质量核查与防误报陷阱、精简草案与 `--notes` 自动水合、去重、论证图、跨学科人文范式与五类导出）。

> 正式隐藏案例的对比评测得分由平台统一运行官方 Harness 生成；仓库内另提供 `README.md`、`config/pipeline_config.yaml`、`docs/decomposition_guide.md`、`field_dictionary.yaml`、`benchmark/` 题集与脚本，便于直接复用与二次扩展。
