# 提交说明 — 多文档比较与整合（阅读04｜多文档比较与整合）

## 好任务

跨论文比较与整合是科研综述、实验方案选型与文献核查中的高频工作。直接将多篇论文交给通用模型汇总时，容易把不同数据集、不同染料/材料、不同评估指标或不同实验条件下的数值强行合并成单一均值，同时遗漏原文定位与样本边界，导致整合结论失真且难以复核。建立一套先对齐研究对象与条件、再执行可比性门禁、最后按条件分级形成共识与差异矩阵的离线工作流，能够把跨篇比较变成可验证、可追溯的过程。

## 好作品

本作品（`two-level-alignment-conditional-consensus`）完全基于 Python 3 标准库离线运行，围绕输入解析、两级对齐、可比性门禁、原文核验与报告生成组织了完整脚本链：

- **输入与原生段号索引（`discover_input.py`、`segment_paragraphs.py`）**：自动识别 `/input/comparison-workorder.json`（或 `case.json`）、权威 `source_document_id` 与 `output_contract` 字段，原生保留 JATS XML、嵌套 JSON、Markdown/纯文本及 PDF 段落编号，支持扫描 PDF 文本注入（`--ingest-text`）。
- **两级对齐与可比性门禁（`comparability_gate.py`、`gate_and_consensus_rules.yaml`）**：第一级统一对象、方法、指标、样本、单位与边界条件；第二级在定量汇总前执行多维度可比性门禁（自动合并工作单自定义维度，支持常见单位换算），将跨篇配对划分为 `comparable`、`comparable_in_subset`、`not_comparable` 或 `unreported`，阻止不可比数值的非法合并。
- **条件化共识校验与原文溯源（`validate_consensus.py`、`verify_provenance.py`）**：独立核验共识草稿是否违背门禁结论、是否混淆 `reported` 与 `inferred` 置信度，并对每条抽取单元格逐一核对 `(source_document_id, paragraph_id)` 归属、引文落地度与数值真实性。
- **结构化组装与对比报告（`assemble_result.py`、`render_report.py`、`run_checks.py`）**：通过单命令 `run_checks.py` 串联门禁、共识校验、原文回查、结果组装与 Markdown 对比报告渲染，覆盖全部 `output_contract` 字段并诚实记录异常状态与不确定项。

## 好效果

与基础 Agent 直接输出文字综述相比，加载本 Skill 后可获得可复现的质量提升：

1. **拦截不可比强行合并**：`comparability_gate.py` 与 `validate_consensus.py` 在实验条件、指标或数据集不一致时拒绝定量池化，保留双方原值与差异归因。
2. **定位幻觉可检出**：`verify_provenance.py` 逐条校验段号归属、原文引文与 `reported` 数值，拦截跨篇错引与虚构数字。
3. **跨领域可复用**：随包提供自然科学与社会科学两组合成示例以及自动化回归测试套件 `scripts/self_test.py`，本地单条命令即可复现全流程验证。正式隐藏案例评测得分由平台运行生成。
