# 提交说明 — 多篇论文的对照与整合（阅读04｜多文档比较与整合）

## 好任务

科研综述、实验方案选型与文献核查都需要同时对照多篇论文。直接让通用模型汇总多篇文献时，常见问题包括：忽略数据集、染料/材料、评估指标或计算预算差异而强行取均值排名；把“条件不同导致的数值差异”误判为“研究结论矛盾”；仅凭摘要转述而遗漏原文段号与作者声明边界；或者在面对扫描件 PDF、同文多版本（预印本与期刊版）或离题文献时缺乏诚实降级与排重机制。

把跨篇对照拆解为“先统一共同字段与原文定位、再执行多维度可比性门禁、最后在门禁约束下给出条件化共识与归因”的离线工作流，能够把主观文字汇总转化为结构化、可复核的证据矩阵与对比报告。

## 好作品

本作品（`two-level-alignment-conditional-consensus`）完全基于 Python 3 标准库离线运行，无外部依赖，由以下模块协同完成从输入解析到最终交付的全流程：

- **输入解析与低开销原文索引（`discover_input.py`、`segment_paragraphs.py`）**：自动合并 `/input/case.json` 与 `/input/comparison-workorder.json`，提取 `case_id`、`output_contract` 字段清单、权威 `source_document_id` 与比较问题。原生保留 JATS XML、结构化 JSON、Markdown/纯文本及双栏 PDF（支持 60 页/超时保护与低文本密度扫描件告警）的段落编号，生成紧凑的 `doc_index.json` 与按篇切分的 `indexed_docs/<doc_id>.txt` 供模型逐篇阅读，同时支持 `--ingest-text` 注入 OCR/工具提取文本。
- **两级对齐与可比性门禁（`comparability_gate.py`、`field_dictionary.yaml`、`gate_and_consensus_rules.yaml`）**：第一级按共同字段字典提取对象、数据、方法、条件、指标、结论与声明边界，支持同一论文下多实验臂（`arm_id`）独立建档；第二级在默认 9 项门禁维度（`task`、`metric`、`units`、`material`、`pollutant`、`budget`、`sample_population`、`protocol`、`dataset_version`）基础上自动并入工作单自定义维度，支持常见 SI/科学单位与计算预算单位的确定性换算，输出每对文献的门禁状态、差异归因向量（`conflict_attributions`）与反非法池化检查。
- **条件化共识校验与原文回查（`validate_consensus.py`、`verify_provenance.py`）**：按每个问题的 `required_gate_dimensions` 严格核验五类条件化共识（`true_agreement`、`false_conflict`、`true_contradiction`、`citation_distortion`、`unreported_or_unknowable`），拦截不可比或双侧未报告条件下的越级结论，强制 `citation_distortion` 具备引文与原文双篇定位；同时逐条校验段号归属、跨篇错引、引文落地度与 `reported` 数值（含科学计数法与 APA 小数）是否在原文段落中出现。
- **紧凑组装、七项核验账本与报告渲染（`assemble_result.py`、`render_report.py`、`run_checks.py`）**：单命令 `run_checks.py` 串联门禁、原文校验、共识验证、结果组装与报告导出，自动补全并刷新 `output_contract` 顶层字段，在最终 `result.json` 中剔除冗余的 `both_unreported` 门禁行并按体积自动切换紧凑 JSON 序列化以控制输出体积，同步生成带七项核验账本的 `comparison_report.md` 与 `comparison_matrix.csv`。

## 好效果

| 维度 | 仅使用通用基础模型（Baseline） | 加载本 Skill 后 |
|---|---|---|
| 条件不可比时的处理 | 常将不同数据集、染料、单位或预算下的数值直接平均或排序 | `comparability_gate.py` 输出失败门禁与 `conflict_attributions`，阻断非法数值池化并保留双方原值 |
| 冲突分类准确性 | 易把条件差异写成“矛盾”，或把单篇过度宣称混入跨篇结论 | `validate_consensus.py` 按问题门禁拦截越级 `true_contradiction`，单篇越界宣称单独归入 `claim_overbroad_audit` |
| 原文溯源与数值保真 | 易出现段号张冠李戴、虚构数值或把换算值写成原文报告值 | `verify_provenance.py` 核验段号归属、引文重叠度与 `reported` 数值，换算值强制标为 `inferred` |
| 合同覆盖与异常降级 | 易漏填工作单自定义顶层键，扫描件或离题文献缺乏结构化记录 | `assemble_result.py` 核对 `output_contract` 覆盖率，记录 `parse_status`、`case_status`、`anomalies` 与 `human_handoff` |

**复用性与边界**：
- **跨领域复用**：随包提供自然科学（光催化材料对照）与社会科学/教育学（教学干预对照）两组合成端到端示例，以及覆盖 13 组回归测试的 `scripts/self_test.py`，本地运行 `python3 -B scripts/self_test.py` 即可验证核心脚本链。
- **适用边界**：本 Skill 不执行联网检索或外部 OCR 计算；遇到纯扫描 PDF 或图表内嵌数值时，依赖运行环境工具提取文本并通过 `--ingest-text` 注入，无法读取的字段诚实标为 `unreported` 并输出 `human_handoff` 提示。正式隐藏评测集的最终得分由平台评测环境运行生成。
