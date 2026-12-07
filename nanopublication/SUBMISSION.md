# 提交说明 — Nanopublication（阅读14｜微型出版物）

## 好任务

传统 Nanopublication 在学术阅读中落地时，常常同时遇到两类问题：一类来自论文结论本身的抽取失真——复合句混杂了实验条件、前人引述与作者外推，原子化后极易丢失统计边界与谨慎限定词（hedging），让人看到“貌似确定、实则被过度泛化”的断言；另一类来自传统形态本身的阅读摩擦——把整篇论文拆碎成孤立三元组会割裂论证逻辑，只给 DOI 或段号的粗糙溯源迫使读者翻回 PDF 核对实验设计，边读边找本体 URI 严重打断阅读心流，底层 RDF/TriG 对人类阅读不友好，而且难以覆盖生物医学之外的理论、方法与人文社科文献，遇到彼此矛盾的结论也缺乏直观聚合。

因此，真正可用的微型出版物工作流既要保证原子级断言可独立核验、符合 W3C 四图标准，也要在离线环境下补齐语境保留、论证骨架、方法溯源、轻量录入、阅读工具衔接与冲突聚合能力。

## 好作品

本作品（`conditional-verifiable-assertions-quality-checks`）是一套完全基于 Python 3 标准库、离线运行的 Nanopublication 抽取、核验与多格式导出 Skill，直接针对上述六类痛点做了工具化实现：

- **保留语境与语气细微差别（`quality_check.py`、`rules/quality_checks.yaml`）**：每条断言分开记录 `author_claim`、`evidence_backed_claim`、`claim_scope` 与结构化 `epistemic_profile`（语气强度、限定词、样本量、`p` 值、置信区间与效应量）。在原有八项质量检查的基础上新增第九项 `hedge_or_context_lost`，当证据中的谨慎措辞（如 `may`、`preliminary`）、未通过多重检验校正说明（如 `did not survive FDR`）或窄场景限定（`in vitro`、`single-center`）在断言中被删去时自动标记，同时支持任意数值 `p > 0.05` 解析、剂量冲突与对立实验场景检测。
- **重建论文论证链条（`build_argument_graph.py`）**：为每条断言标注 `discourse_role`（研究空白、前人主张、假设、方法设计、实证发现、推论、局限），结合显式 `links` 与保守的同文档语义关联自动重建论文级 `argument_graph` 与 Mermaid 流程图，并自动识别缺少实证支撑的孤立推论（`orphan_inferences`）与未关联局限（`unlinked_limitations`），把碎片断言重新串成全局骨架。
- **细粒度溯源与可信度分层（`verify_provenance.py`）**：除校验 `(source_document_id, paragraph_id)` 归属、`minimal_evidence` 原文匹配及 `reported` 数值落地外，自动计算证据在原段落中的 `char_span` 字符偏移，并关联同文档内的方法/样本/对照组段落作为 `method_anchors`，审阅断言时即可同步看到实验设计要点；据此为每条断言分配 `tier1_verified_direct`、`tier2_scoped_or_inferred` 或 `tier3_flagged_review` 三个可信度层级。
- **降低起草认知负荷（`assist_authoring.py`）**：除完整 JSON 分片抽取外，提供 `--notes` 轻量阅读笔记入口，只需写下 `claim`、`evidence` 与位置信息即可自动展开为规范断言并推断受控关系、方向、话语角色与语气画像；对缺乏标准本体的前沿或新造术语，在 `ontology_alignment` 中如实标记 `unmapped_novel_term`，不再要求读者打断阅读去翻查外部 URI。
- **兼顾机器标准与人类阅读工作流（`export_nanopub.py`）**：由 `result.json` 确定性导出五类文件——W3C 四图标准 `nanopubs.jsonld` 与 RDF 1.1 `nanopubs.trig`、带论证流程图与待复核队列的 `nanopub_report.md`、可直接放进 Obsidian/Logseq 的 `nanopub_obsidian.md`（含 YAML frontmatter、`[[概念双链]]`、分级 Callout 卡片以及可直接导入 Zotero 的 BibTeX / CSL-JSON 文献块）以及 `nanopubs.csv`。
- **冲突聚合与跨学科适配（`build_argument_graph.py`、`vocab/relation_types.yaml`）**：自动识别内部主张-证据矛盾、当前发现与前人引述冲突、边界条件分歧与方法论批判并汇总为 `conflict_clusters`；受控关系词表扩展至 35 项，加入 `argues_for`、`critiques`、`proposes_framework`、`reinterprets`、`demonstrates_limitation_of`、`contrasts_with`，配合四种 `assertion_paradigm`（`empirical_triple`、`theoretical_proposition`、`methodological_claim`、`interpretive_argument`）及 `premise` / `interpretive_frame`，覆盖理论、设计、方法论与人文社科研究。

## 好效果

与基础 Agent 直接输出论文摘要或松散三元组相比，加载本 Skill 后可获得四方面可核验收益：

1. **语境不失真、过度外推可拦截**：`quality_check.py` 独立复核 9 类质量问题并输出逐条理由，拦截非显著结果误报（如 `p = 0.27` / `p = 0.34`）、剂量错配、主体场景混淆以及被悄悄删掉的谨慎限定词与校正失败说明。
2. **核验路径大幅缩短**：`verify_provenance.py` 拦截不存在的段号、跨文档错引与未落地数字，同时把 `char_span` 精确偏移和同文档 `method_anchors` 直接附在断言旁，结合三层 `trust_tier` 让读者先看 `Tier 3` 告警项再按需核对 `Tier 1` 结论。
3. **既见树木又见森林，且无缝接入现有工具**：`argument_graph` 与 `conflict_clusters` 把原子断言重新还原为可读的论文论证骨架与争议视图，`nanopubs.jsonld` / `nanopubs.trig` 满足语义网消费需求，`nanopub_obsidian.md` 则直接衔接到 Obsidian 与 Zotero。
4. **全链路离线可复现**：通过 `run_checks.py` 单命令串联全部环节，附带合成论文示例、20 条断言参考样例及自动化回归测试套件 `scripts/self_test.py`，本地运行即可验证所有九项质量检查、论证图、冲突簇、字符溯源、轻笔记展开、跨学科范式与五类导出产物。正式隐藏案例评测得分由平台运行生成。
