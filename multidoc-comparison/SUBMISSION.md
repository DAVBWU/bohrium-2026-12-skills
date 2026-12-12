# 提交说明 — 多篇论文的对照与整合 5.0（阅读04｜多文档比较与整合）

## 好任务

跨论文比较与整合是科研综述、方法选型与同行复核中的核心任务。直接将多篇论文交给通用模型汇总时，容易出现六类问题：一是在抽取前缺乏跨篇线索导览，易遗漏阴性结果（`p >= 0.05`）、实验局限、XML 表格行结构与公式上下标；二是跨篇引用中的“传话失真 / 限缩词衰减（Hedge Decay）”难以察觉（例如后文把前文的体外/试点/单染料结论夸大成普适结论或改写数值）；三是无视染料、数据集、协议或预算差异强行合并均值，或因缩写/单位写法不同（如 `Methylene blue (MB)` vs `MB`、`0.1 g/L` vs `100 mg/L`）误拆可比团，甚至在“结论方向同为正、但数值幅度严重背离（如 `95%` vs `41%`）”时误池化；四是缺乏可比子集团内的敏感性诊断，容易被单个离群或小样本试点研究拉偏结论；五是将同研究的预印本与期刊版双计为独立一致；六是只给“不可比”标签而不指出下一步最小补实验/补披露方案，且新增论文时需重做全表。

围绕上述痛点，本作品构建了**离线、零第三方依赖的 Multidoc 5.0 Skill**，覆盖“XML 多模态解析与前置对齐雷达 → 极简论文抽取卡单轮抽取 → 缩写/单位等价门禁与最大可比团 → 同条件幅度矛盾与留一法敏感性审计 → 主张-证据校准与传话衰减审计 → 4 级可执行复现/桥接实验蓝图 → 独立跨文档证据卡片与增量更新”。

## 好作品

本作品（`two-level-alignment-conditional-consensus`，v5.0.0）仅依赖 Python 3 标准库，核心脚本通过单次 `run_checks.py` 串联执行，包含七项原创能力：

1. **多模态 XML 表格/公式保真与前置跨篇对齐雷达（`segment_paragraphs.py`、`corpus_radar.py`）**
   - 解析 JATS XML 时将 `<table-wrap>` 还原为带 `|` 分隔的 Markdown 表格行，保留 `<sup>` 科学指数（`10^-4`、`cm^-2`）、紧凑 `<sub>` 化学式（`TiO2`）与 `<disp-formula>` 公式段；并为 `.md`/`.txt`/`.pdf` 追踪章节标题以排除参考文献段干扰；`assemble_result.py` 自动回填真实 PDF 页码（无 PDF 时绝不伪造页码）、章节与证据模态（`table`/`figure_caption`/`formula`）。
   - 抽取前自动输出严格 `<= 6 KB`（UTF-8 字节硬上限）的 `alignment_radar.md`，提供 `QUANT`/`NULL/NEG`/`LIMIT`/`COND/METH` 高信号线索、工单问题证据映射、语料无歧义缩略词表及中英文跨篇引用保真初筛（`citation_fidelity_audit`）。
2. **极简“论文抽取卡（Paper Card）”输入协议（`common.py`、`SKILL.md`）**
   - `common.load_extractions()` 同时兼容传统单元格数组与极简 Paper Card 字典/短数组格式（`field_path -> [value, pid, quote]` 及多实验组 `arms[]`），在保证字段完整与强校验的前提下减少约 55–60% 抽取输出开销，让模型把预算集中在深度阅读与精确核对上。
3. **语料缩略词/物理单位等价门禁与 Bron–Kerbosch 极大可比子集团（`comparability_gate.py`、`comparable_subsets.py`）**
   - 按维度隔离科学别名、严格尊重显式全称与 `comparable_key` 优先级，并支持 Unicode 科学单位（`μg/L`、`°C`/`K`、`0.1 g/L` ↔ `100 mg/L`）确定性换算；基于 **Bron–Kerbosch 最大团算法**划定极大可比子集，多实验组（`arm_id`）真矛盾严格隔离不串扰。
4. **同条件幅度矛盾检测 + 留一法（LOO）敏感性与小样本偏移审计（`comparable_subsets.py`）**
   - 在全门禁通过的子集团内自动计算成对差值与比值（带双段号溯源），即使两篇论文结论方向均为 `positive`，若幅度严重冲突（如百分制差 ≥ 25 pp 或正值比 ≥ 2.0×）也会自动触发 `candidate_magnitude_contradiction` 并阻断盲目求均值。
   - 在无矛盾的 `k >= 3` 可比子集团内自动计算 `IQR`、`CV%`、**留一法（Leave-One-Out）中位数漂移**（标出移除后使中位数偏移 ≥ 15% 的杠杆研究 `influential_study`），并在具备 `sample_size` 时对比未加权中位数与样本量加权均值（`small_study_skew_alert`）。
5. **跨篇主张-证据校准与“传话限缩词衰减（Hedge Decay）”审计（`comparable_subsets.py`）**
   - 以确定性 4 级认识论强度标尺（`L0` 阴性/无显著 → `L1` 边界/探索性 → `L2` 条件化实证 → `L3` 普适/因果强断）同时审计篇内“作者主张 vs 证据支撑主张”的自夸大差值（`self_inflation_delta`）与跨篇引用链中的“被引原文 → 施引句”传话衰减差值（`telephone_game_delta`），将隐蔽的学术夸大与引用失真量化呈现。
6. **反事实对齐壁垒、Mermaid 拓扑图与 4 级可执行实验/裁决蓝图（`comparable_subsets.py`、`render_report.py`）**
   - 对被排除研究区分三类反事实壁垒（`resolvable_by_unit_conversion` / `resolvable_by_author_reporting` / `irreducible_experimental_divergence`），自动渲染无重复节点、语法安全的 `mermaid_comparability_graph`（`flowchart LR`）；
   - 进一步生成 **4 级可执行复现与桥接实验蓝图（`replication_blueprint`）**：P1 匹配条件矛盾裁决、P2 零实验成本作者补披露扩团、P3 单因素最小桥接实验设计、P4 引用失真核校勘误。
7. **四视图零 token 交付、7 项自动核验账本与增量加论文（`render_report.py`、`incremental_update.py`）**
   - 单次运行自动导出 `/app/output/result.json`、`comparison_report.md`、独立可复用跨文档证据卡片 `evidence_cards.md` 与含页码/章节/模态列的 `comparison_matrix.csv`；内嵌 7 项确定性核验账本、带 `char_span` 的 `sampling_audit` 与免重跑增量更新。

## 好效果

| 维度 | 仅使用通用基础模型（Baseline） | 加载 Multidoc 5.0 后 |
|---|---|---|
| 多模态阅读与抽取效率 | 长文逐篇手写冗长表格易漏 XML 表格列/公式上下标、负结果与页码 | XML 表格行/公式上下标保真 + `alignment_radar.md` 导览 + Paper Card 极简抽取 + 自动页码/模态回填 |
| 跨篇引用与夸大审计 | 难察觉“篇内夸大”与“后文夸大引用前文”的传话衰减 | 确定性 `citation_fidelity_audit` + 4 级认识论 `epistemic_calibration`（量化自夸大与传话衰减 `ΔL`） |
| 可比子集团与稳健性 | 易非法跨条件池化，或对同向幅度矛盾（`95%` vs `41%`）与小样本离群研究盲目求均值 | 缩略词/单位等价 + Bron–Kerbosch 最大团 + 同条件幅度矛盾拦截 + LOO 敏感性与样本量加权偏移检验 |
| 可解释性与科研决策 | 停留在“存在差异/不可比”的文字描述，难复用 | 反事实壁垒 + Mermaid 拓扑图 + 4 级可执行复现/桥接实验蓝图 + 独立 `evidence_cards.md` + 增量更新 |

**可复现离线验证与边界说明**：
- **本地回归与三路离线消融 + 5.0 实时探针**：随包提供 **18 组**端到端回归测试（`python3 -B scripts/self_test.py`）及 **8 组**合成陷阱三路离线消融 + **7 项** 4.0/5.0 实时探针脚本（`python3 -B scripts/eval_benchmark.py`，动态运行无门禁基线、朴素成对规则与完整 Skill 5.0，并实测引用保真、缩略词/单位等价、反事实壁垒与 Mermaid、严格 p 值上下界、同条件幅度矛盾拦截、LOO 敏感性与小样本偏移、传话衰减与实验蓝图及 Paper Card/证据卡片导出）。上述基准仅用于离线回归与方法对照，正式隐藏案例评分由平台统一运行官方 Harness 生成。
- **跨领域复用与限制**：随包附带材料光催化与教育学干预两组合成示例；本 Skill 完全离线运行，不执行联网检索或内置 OCR，遇纯扫描 PDF 或图表内嵌数值时依赖环境工具提取后通过 `--ingest-text` 注入，缺失字段如实记为 `unreported` 并给出 `human_handoff` 说明。
