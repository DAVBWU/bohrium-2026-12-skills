# 提交说明 — 文献知识图谱构建（阅读15｜文献知识图谱构建）

## 好任务

学术文献知识图谱在实际科研阅读中长期面临六类落地瓶颈：一是纯文本抽取容易漏掉藏在表格、图注和公式里的关键对比数据，而“一物多名、一名多物”的实体消歧既容易产生孤岛重复节点，又容易把不同物理样品错误合并；二是 Schema 过严装不下理论与跨学科研究，过松则导致开放抽取谓词爆炸、无法推理；三是扁平三元组剥离了实验条件与引文态度，把背景凑数引用和实验证伪混为一谈；四是静态图谱难以追踪跨年代概念漂移、结论冲突与撤稿影响；五是密密麻麻的“毛线球”可视化和 SPARQL/Cypher 门槛让一线研究者用不起来；六是仅停留在作者/引文元数据层的图谱偏科研管理，缺乏深入到具体实验条件、样品与指标细节的微观核验价值，且手工录入成本过高。

围绕多篇真实科研论文构建“抽得准、连得对、对得齐、查得到、回得去、可增量演化”的离线图谱工作流，能直接把文献阅读中的跨篇核对与证据回溯变成可复用、可程序验证的过程。

## 好作品

本作品（`conditional-claim-nodes-gated-relations`）是一套完全基于 Python 3 标准库、离线运行的文献知识图谱构建、核验、查询、增量更新与多视图导出 Skill，核心设计直接对应上述六类痛点：

- **多模态解析与字符级溯源核验（`discover_input.py`、`segment_paragraphs.py`、`verify_provenance.py`）**：同步索引 `primary-material.json`、`secondary-material.json`、`material.json` 与 JATS XML（`secondary-publisher.xml` 中的 `<p>`、`<table-wrap>`、`<fig>`、`<disp-formula>`）及离线 PDF 文本，为每个索引单元记录 `modality` 标签；严格隔离第一篇论文的根 DOI/标题/作者元数据；`verify_provenance.py` 逐条校验 `(source_id, paragraph_id)` 归属、`quote` 落地度、`char_span` 字符偏移与 `reported` 数值，并分配三层 `trust_tier`。
- **自动缩写挖掘、实体消歧与概念漂移防护（`resolve_entities.py`）**：直接从原文段落提取全称-缩写定义对，统一化学式线性化空格（如 `LiClO 4` ↔ `LiClO4`）与连字符变体；同篇内且条件兼容的别名校验双处定位后记录 `merged`；跨篇同名但电极、电解液、协议、数据集或样品不同的对象记为 `not_merged`（`different_physical_instance`）；对跨度超过 5 年且研究范式发生迁移的同名概念自动标记 `temporal_concept_drift`，防止跨年代语义混叠。
- **两层混合 Schema 与开放谓词归一化（`vocab/*`、`assist_authoring.py`）**：实体词表在 6 类核心对象外扩展 `dataset_or_corpus` 与 `concept_or_theory`，辅以 `node_paradigm` 和开放扩展槽 `custom_attributes`；26 项受控关系谓词配套 `open_to_core_aliases` 归一化器，把自由抽取动词映射到受控主干并在 `raw_relation_label` 保留原始表达；同时提供 `--notes` 轻量阅读笔记扩展入口，降低细粒度内容图谱的录入门槛。
- **条件化可比性门禁与引文态度区分（`comparability_gate.py`、`validate_graph.py`）**：跨篇 `outperforms` / `true_contradiction` 等对比边按“边级 > 节点级 `claim_scope` > 论文级”优先级做多维度条件门禁校验（支持常见国际单位换算与化学式空格归一化），未通过门禁的非法边自动拦截进 `rejected_edges` 并保留双方原值；每条边标注 `citation_stance`（区分核心沿用、基线对比、背景提及、复现支持、批评局限与实验证伪）与 `epistemic_profile` 语气画像，并拦截共现充当直接边与无证据强行合并。
- **保留既有 ID 的增量更新、撤稿传播与加权冲突聚合（`incremental_update.py`）**：支持以既有图谱为基底增量并入新论文，100% 保留原有 `node_id` 与 `edge_id` 并记录 `incremental_update_log`；支持标记 `retraction_status="retracted"` 并沿依赖边自动向下游传播 `downstream_retraction_warning`；将门禁拦截边与冲突关系聚合成带证据权重的 `conflict_clusters`。
- **自然语言多跳查询与反毛线球多视图导出（`query_graph.py`、`export_graph.py`、`run_checks.py`）**：直接回答 `case.json` / `task.md` / `--queries-file` 中的自然语言问题（无预设问题时自动基于图谱生成 ≥3 个真实查询），输出证据子图、多跳路径 `supporting_paths` 与诚实的 `unknowable` 标记；`export_graph.py` 确定性导出 `graph_export.json`、带完整节点/边属性的 GraphML 1.0（`graph_export.graphml`）、W3C `graph_export.jsonld`、按论文分组控密度的 `kg_report.md` 以及可直接导入 Obsidian/Zotero 的 `kg_obsidian.md`；`run_checks.py` 单命令串联全流程以节省评测步数。

## 好效果

与基础 Agent 直接从论文生成松散节点列表相比，加载本 Skill 后在可核验性、跨篇严谨度与复用价值上均有确定性提升：

1. **防错合并与防幻觉可复现拦截**：`resolve_entities.py`、`verify_provenance.py` 与 `validate_graph.py` 自动拦截跨篇不同样品强行合并、主论文元数据污染第二篇论文、共现关系冒充直接证据、跨文档段号错配以及未出现在原文中的 `reported` 数值。
2. **条件门禁挡住伪优胜与伪矛盾**：`comparability_gate.py` 与 `incremental_update.py` 在电极、电解液、任务或指标不一致时拒绝生成跨篇 `outperforms` / `true_contradiction`，将其清晰区分为 `false_conflict` 或 `rejected_edges`，同时追踪撤稿对下游结论的影响。
3. **开箱可读、可查、可接入下游工具**：无需 SPARQL/Cypher 即可用自然语言查清别名归属、物理样品是否一致及跨篇对比能否成立；导出产物同时覆盖程序解析（JSON / JSON-LD）、图分析软件（带完整属性的 GraphML）和个人文献工作流（Markdown 审阅报告 + Obsidian/Zotero 笔记）。
4. **本地可复现验证**：仓库附带双篇 operando SEI 论文的完整示例及自动化回归测试套件 `scripts/self_test.py`，单条命令即可复现多模态 XML 解析、实体消歧、概念漂移、门禁拦截、撤稿传播、保留 ID 增量更新、轻量笔记展开、自然语言查询及五类导出校验。正式隐藏案例评测得分由平台运行生成。
