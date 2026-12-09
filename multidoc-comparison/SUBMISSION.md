# 提交说明 — 多篇论文的对照与整合（阅读04｜多文档比较与整合）

## 好任务

跨论文比较与整合是科研综述、实验选型与同行核查中的高频工作。直接将多篇论文交给通用模型汇总时，常见失效包括：无视数据集、染料/材料、指标口径或计算预算差异强行合并均值；把多变量混杂导致的条件差异写成“研究结论矛盾”；将同一研究的预印本与期刊版双计为“独立一致”；在结论方向中忽略原文 `p > 0.05` 或 `in vitro` 等边界限定；以及后续新增论文时不得不从头重做整张对照表。

将多篇论文对照拆解为“统一字段与原生定位 → 语料洁净筛查 → 多维门禁与可比子集团划分 → 冲突根因谱系与条件化共识 → 抽样复核与增量更新”的离线工作流，能够把主观文字汇总转化为可核验、可抽检、可增量维护的科研证据资产。

## 好作品

本作品（`two-level-alignment-conditional-consensus`）完全基于 Python 3 标准库离线运行，无外部依赖，由 12 个运行/辅助脚本与 2 个离线验证脚本组成，核心核验与整合阶段（门禁、原文核验、共识校验、可比子集团/冲突谱系/抽样核对、结果组装与渲染）通过单命令 `run_checks.py` 串联执行，包含 4 项面向多文档科研整合的独创机制：

1. **可比子集团划分与子集内安全量化整合（`comparable_subsets.py`）**
   - 打破“要么非法全量平均、要么全盘拒绝定量整合”的二元困境：以跨篇实体为节点、门禁全通过（含 SI/温标/算力单位确定性换算）为边构造可比性图，通过精确 **Bron–Kerbosch 最大团算法**自动发现所有极大可比子集（`comparable_subsets`）。
   - 仅在已验证的可比子集团内部计算单位对齐后的描述统计（`min`、`median`、`max`、范围跨度、方向一致性），换算数值保留原值并标为 `inferred`；对团外论文输出最小割排除证人（`excluded_entities`），跨团严格禁止池化并标明所需桥接维度（`cross_subset_bridges`）。
2. **离线语料洁净门禁（`corpus_hygiene.py` + `validate_consensus.py`）**
   - 在段落索引阶段自动执行 5-gram 包含度 + DOI/标题/数值指纹比对与 TF-IDF 余弦离群检测，于 `doc_index.json` 中即时提示同文多版本（如预印本 vs 期刊版）与疑似离题文献。
   - 校验阶段自动阻断将同一研究的两个版本双计为独立 `true_agreement`（`duplicate_version_pseudo_agreement`）。
3. **五类冲突根因谱系与结论方向/强度校准（`comparable_subsets.py`、`verify_provenance.py`）**
   - 将跨篇分歧归类为 `unit_scale_artifact`（单位换算可消解）、`single_reporting_gap`（单一缺失字段可定向补查）、`single_factor_design_divergence`（单因素设计分歧）、`multi_factor_confounded`（多维度同时变动，显式声明无法单一归因）与 `matched_condition_true_contradiction`（条件匹配下的真矛盾）；多维缺失与完全对齐分别记为 `multi_reporting_gap` 与 `comparable_aligned`。
   - 同步核验 `conclusion_direction` 与 `evidence_backed_claim` 是否丢弃原文 `p > 0.05`、`did not survive FDR`、`in vitro`、`pilot` 等统计与范围限定；`verify_provenance.py` 核对跨篇错引、引文 `char_span` 字符偏移与 `reported` 数值（支持同文档 Methods/Table 跨段回溯提示，精准拦截虚构数字）。
4. **增量加论文免重跑与分层抽样复核包（`incremental_update.py`、`render_report.py`）**
   - `incremental_update.py` 支持在已有 `result.json` 上直接合入新论文分片并输出 `incremental_diff`（新增单元、扩展后的可比子集团、变动配对与需重审问题），无需重抽旧论文。
   - 自动生成含精确 `char_span` 的分层抽样核对清单（`sampling_audit`）与七项核验账本，并在 `result.json` 中对门禁行与归因列表实施体积上限与紧凑 JSON 自动切换（>80 KB），保障多篇长论文场景下稳定快速交付。

## 好效果

| 维度 | 仅使用通用基础模型（Baseline） | 加载本 Skill 后 |
|---|---|---|
| 条件不可比与局部可比 | 常跨数据集/染料/单位强行求均值，或简单拒绝一切定量汇总 | `comparability_gate.py` 阻断跨条件非法池化；`comparable_subsets.py` 自动划出极大可比子集并在子集内输出单位对齐范围与排除证人 |
| 冲突解释与方向强度 | 易把多因子混杂写成单一归因，或忽略 `p > 0.05` / `in vitro` 限定 | 输出五类 `conflict_taxonomy` 与 `direction_strength_audit`，区分假冲突、多因子不可归因与真矛盾，单篇过度宣称隔离至 `claim_overbroad_audit` |
| 异常语料处置 | 易把预印本+期刊版双计为一致，或耗尽轮次抽取离题论文 | `corpus_hygiene.py` 自动预警同文多版本与离题文献，`validate_consensus.py` 硬拦截伪独立一致 |
| 可复核与可复用性 | 难以抽检复算，新增论文需从头重做整表 | 输出带 `char_span` 的 `sampling_audit` 抽检卡与 `incremental_update.py` 增量更新流程 |

**可复现验证与适用边界**：
- **本地回归与三路离线对照**：随包提供 14 组端到端回归测试（`python3 -B scripts/self_test.py`）以及 8 组纯合成陷阱用例的三路离线对照脚本（`python3 -B scripts/eval_benchmark.py`，对比无门禁基线、朴素成对规则与完整 Skill 在最大团子集划分、单位换算、双侧未报告拦截、预印本排重、离题预警、多因子归因、方向/数值核验及增量第 5 篇论文更新上的通过率）。上述基准仅用于离线回归与能力对照，正式隐藏案例评测结果由平台评测环境运行生成。
- **跨领域复用与边界**：随包附带材料光催化与教育学干预两组合成示例；本 Skill 完全离线运行，不执行联网检索或内置 OCR，遇到纯扫描 PDF 或图表内嵌数值时依赖运行环境工具提取文本并通过 `--ingest-text` 注入，无法读取的字段诚实标为 `unreported` 并给出 `human_handoff` 人工接管说明。
