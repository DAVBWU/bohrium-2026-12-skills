# 提交说明 — 文献知识图谱构建（阅读15｜文献知识图谱构建）

## 好任务

科研人员从多篇论文构建可核验的知识图谱时，常见四类失效点：一是把通用术语当成同一实体跨篇强行合并，或遗漏同篇全称/缩写造成重复节点；二是把句内共现、背景引文或推测性表述当成直接实验关系，缺失方向、条件与引文态度；三是第一篇论文的根 DOI/作者污染后续新增论文、把线性化公式/上下标读错或把无 PDF 页码的 JATS 段落编成“第 1 页”；四是图谱缺少可执行的多跳证据查询与保号增量更新记录，交付后既难复核也难在加入新论文时复用。

本 Skill（`conditional-claim-nodes-gated-relations`）面向上述真实阅读与核验场景，覆盖实体识别、消歧对齐、条件门禁关系、多模态溯源、自然语言多跳查询、保号增量更新与多视图导出全链路。

## 好作品

整套 Skill 仅依赖 **Python 3 标准库**，完全离线运行，核心工作流分为 5 步：

1. **合同先行与多模态阅读提纲（`discover_input.py`、`segment_paragraphs.py`）**：
   - 首轮解析 `case.json` 的 `output_contract` 与 `task.md`，输出 `/app/work/contract_checklist.json`；
   - 同步索引 `primary-material.json`、`secondary-material.json`、`material.json`（按每段自身 `source_id` 归属）、`secondary-publisher.xml`（保留 `<p>`、`<table-wrap>`、`<fig>`、`<disp-formula>` 与 `<sub>`/`<sup>`/`<inline-formula>` 原始标记并生成 `xml_crosscheck.json`）及 PDF（有真实 PDF 时保留 1-based 页码，无 PDF 时强制 `page="unreported"`）；
   - 自动输出紧凑阅读索引 `/app/work/corpus_outline.md`，帮助 Agent 在 1–2 轮内通览多篇全文并定位所有表/图/公式与缩写。
2. **实体消歧、元数据严格隔离与谓词归一（`resolve_entities.py`）**：
   - 仅按节点自身精确 `source_id` 从 `corpus-manifest.json` 回填 `source_metadata`，根 DOI/标题/作者绝不污染副论文；
   - 自动挖掘文中全称-缩写定义，支持同篇可验证别名合并（`merged` + 边重连），将跨篇不同样品/条件标为 `not_merged`，将跨度 ≥5 年的范式迁移概念标为 `temporal_concept_drift`；将开放谓词归一至 26 项受控关系并保留 `raw_relation_label`，标注 `citation_stance`。
3. **条件可比性门禁与保号增量更新（`comparability_gate.py`、`incremental_update.py`、`validate_graph.py`）**：
   - 按“边级 > 节点 `claim_scope` > 论文级”优先级校验跨篇 `outperforms` / `true_contradiction` 等对比边（兼容化学式空格如 `LiClO 4`↔`LiClO4` 及 SI 单位换算），未过门禁的非法边自动拦截进 `rejected_edges` 并聚合成加权 `conflict_clusters`；
   - 多篇场景下自动输出 `incremental_update_log`，明确列出原论文保留的 `node_id`/`edge_id` 与新增论文并入的节点、对齐与冲突处置，并支持撤稿沿依赖边传播告警。
4. **字符级原文核验与多跳 BFS 查询（`verify_provenance.py`、`query_graph.py`）**：
   - 逐条校验 `(source_id, paragraph_id)` 跨篇归属、`quote` 原文 `char_span` 偏移与 `reported` 数值落地，输出三层 `trust_tier`；
   - `query_graph.py`（中英文双语、完全领域无关）校验 Agent 亲写查询的子图 ID 合法性，通过真实 BFS 构建 2–3 跳证据路径 `supporting_paths`，并结合 `templates/query_templates.json` 保证至少 3 个含 `unknowable` 边界的真实查询。
5. **合同镜像、8 项自动核验账本与 5 视图导出（`assemble_result.py`、`export_graph.py`、`validate_result.py`）**：
   - 自动加载 `contract_fields.json` 并对常见官方合同别名（`entities`、`relations`、`query_results`、`alignments`、`summary`、`status`、`verification` 等）做非空镜像；
   - 拆分 `parse_status` 与 `case_status`，在 `result.json` 顶层与 `kg_report.md` 首页输出 **8 项自动核验账本 (`verification`)**；同步导出 `graph_export.json`、完整属性 GraphML 1.0、W3C JSON-LD、完整审阅报告 `kg_report.md` 及 Obsidian/Zotero 笔记 `kg_obsidian.md`。

## 好效果

与不加载 Skill 的基础 Agent 直接抽取松散三元组相比，本 Skill 在本地可复现基准与回归测试（`scripts/self_test.py`，**14/14 全部通过**）中可验证以下增益与边界：

| 对比维度 | 基础 Agent（无 Skill 约束） | 加载本 Skill（确定性脚本 + 门禁） | 本地可复现验证方式 |
|---|---|---|---|
| 跨篇同名防误合与概念漂移 | 常把不同样品/年代的同名对象合并 | 门禁拦截条件不一致的跨篇强合，自动标记 `not_merged` / `temporal_concept_drift` | `self_test.py` `test_03` / `test_06` |
| 非法跨篇优胜 / 共现伪边 | 易凭共现或不同条件下数值差下结论 | `comparability_gate.py` + `validate_graph.py` 100% 拦截进 `rejected_edges` | `test_04` / `test_06` / `test_12` |
| 元数据隔离与页码防造假 | 易把主论文 DOI 套到副论文或虚构第 1 页 | `validate_graph.py` 零容忍主元数据泄漏；无 PDF 强制 `page="unreported"` | `test_06` / `test_13` |
| 原文溯源与 XML 公式核对 | 难以提供字符偏移与线性化公式核对 | `char_span` 精确定位 + `xml_crosscheck.json` 保留 `<sub>`/`<sup>`/`<disp-formula>` | `test_02` / `test_05` |
| 保号增量更新与多跳查询 | 重跑易破坏既有编号，路径多为单跳拼接 | 自动生成 `incremental_update_log` + 真实 BFS 多跳 `supporting_paths` | `test_07` / `test_14` |
| 合同完整性与自证 | 状态与必填字段常不一致 | `contract_checklist.json` + 别名镜像 + 8 项 `verification` 账本 | `test_01` / `test_13` |

**已知边界**：对无文本层的纯扫描 PDF 依赖运行环境的 `ocr`/`pdf-render` 工具（失败时诚实降级 `partial` 并留 `human_handoff`）；不推断未提供的图像像素、补充附件与底层实验原始数据；正式隐藏案例成绩由平台评测生成。
