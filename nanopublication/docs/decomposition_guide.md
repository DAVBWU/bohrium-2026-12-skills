# 科研断言拆解经验与实践指南（Decomposition Guide）

本文档沉淀在不同学科与体裁论文中拆解原子化 Nanopublication 的操作准则、常见误区与核验清单，可直接作为人工标注指南或 Agent 提取提示补充。

## 1. 原子粒度判定准则（何时拆、何时不拆）

一条合格的 Nanopublication 必须满足**单一可证伪性**：针对它只能给出一个独立的真/假或支持/不支持判断。

### 必须拆分的四类复合句
1. **多结果并列**：*"Compound X lowered systolic blood pressure by 9 mmHg and reduced C-reactive protein by 18%."* → 拆成 2 条独立断言，各自绑定对应数值和统计量。
2. **因果链与外推**：*"Drug A inhibited Kinase B in HeLa cells, therefore offering a broad therapeutic cure."* → 拆成两条：① 实证发现（`own_finding` / `direct_evidence` / `in vitro`）；② 推论外推（`speculation` / `inferred`，标注 `claim_overbroad=yes`）。
3. **跨群体或对照转折**：*"Accuracy rose by 4.1% on balanced benchmarks, whereas performance degraded by 6.3% under domain shift."* → 拆成 2 条，分别保留各自的 `claim_scope`，避免丢失边界条件。
4. **前人引述与本研究混写**：*"Prior studies reported neutral effects [12], but our RCT found a 15% reduction."* → 拆为 `statement_type=citation_of_others` 与 `statement_type=own_finding` 两条，便于 `build_argument_graph.py` 自动识别 `prior_vs_current_finding` 冲突簇。

### 不应强行拆分的合法结构
1. **单指标多时间点或双臂对比**：*"Measured at 24 h and 48 h"* 或 *"The difference between treatment and placebo was 4.2 points (p = 0.01)"* 属于同一实验测量的条件描述，保留为单条断言。
2. **带限定词的单一结论**：*"In a single-center cohort of 48 adults, biomarker M was associated with progression (HR 1.4, p = 0.03), though the association did not survive FDR correction."* 应保留完整边界与未通过校正的说明，而不是拆成“显著相关”和“未通过校正”两条互相矛盾的孤立句子。

## 2. 跨学科适配模式

| 学科 / 文献类型 | 推荐 `assertion_paradigm` | 高频 `relation_type` | `claim_scope` 必填要素 |
|---|---|---|---|
| 生物医学 / 临床试验 | `empirical_triple` | `increases`, `decreases`, `improves`, `inhibits`, `associated_with`, `treats` | 物种/细胞系、样本量 `n`、剂量/疗程、终点指标、统计显著性 |
| 机器学习 / 工程评测 | `empirical_triple` / `methodological_claim` | `outperforms`, `underperforms`, `predicts`, `depends_on`, `demonstrates_limitation_of` | 数据集/划分、评测指标、基线模型、算力或分布边界 |
| 理论建模 / 综述评述 | `theoretical_proposition` | `argues_for`, `proposes_framework`, `supports`, `contradicts` | 核心前提假设（写入 `premise`）、适用理论域 |
| 人文社科 / 历史档案 | `interpretive_argument` | `reinterprets`, `critiques`, `contrasts_with`, `proposes_framework` | 史料/田野范围、时间与地域边界、诠释框架（写入 `interpretive_frame`） |

## 3. 保留语境与防失真核对表

1. **双栏写法（`author_claim` vs `evidence_backed_claim`）**：前者忠实反映作者原意（包括夸张表述），后者严格收窄到 `minimal_evidence` 真正支撑的范围。
2. **保留谨慎限定词与否定表达**：原句中的 `may`、`suggests`、`preliminary`、`pilot`、`did not survive FDR`、`no significant difference (p = 0.27)`、`in vitro`、`single-center` 必须同时保留在断言文本中，否则会触发 `hedge_or_context_lost` 或 `claim_evidence_conflict`。
3. **区分 `reported` 与 `inferred`**：凡由机制类推或讨论段引申得出的结论，必须设 `evidence_type="inferred"` 且 `confidence="inferred"`，禁止标为 `reported`。
4. **跨段方法溯源**：当样本量 `n` 或实验设计写在 Methods 段而结果数值写在 Results 段时，`locator.paragraph_id` 应指向直接承载 `minimal_evidence` 的 Results 段；`verify_provenance.py` 会自动扫描同文档 Methods 段生成 `method_anchors`，并将同文档其他段落出现的数字降级为非阻断提示（`numeric_from_other_paragraph`）。

## 4. 典型高风险陷阱与脚本防误报边界

- **常规医学术语不是过度宣称**：`wound healing`、`bone healing` 不触发 `overbroad`，只有 `completely heals`、`universal cure` 等全称化夸大表述才会触发。
- **队列计数不是全称泛化**：`All 48 patients completed follow-up` 或 `never-smokers` 描述的是具体人群定义，不触发全称量词告警。
- **双极性混合语境**：当原证据为 *"In patients with elevated baseline lactate, drug X decreased mortality"* 时，脚本会识别复合极性，避免仅因首词出现 `elevated` 就对 `decreases` 误报 `claim_evidence_conflict`。
- **缺失或不可读材料**：遇到扫描版 PDF（无文本层）或仅以模糊图表呈现的数值，严禁补造数字；应将 `confidence` 设为 `unreported` 或 `insufficient`，在 `uncertainty` 中说明缺口并在 `run_status.anomalies` 中登记标准异常码。
