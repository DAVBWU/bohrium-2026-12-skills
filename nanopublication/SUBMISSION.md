# 提交说明 — Nanopublication（阅读14｜微型出版物）

## 好任务

科研论文中的结论往往以复合句形式出现，混杂了实验条件、统计结果、前人引述与作者的外推判断。下游知识库建设、系统综述或文献核查时，直接截取整段摘要既无法逐条验证真伪，也难以在脱离上下文后判断某条结论的适用范围。将论文拆解为带条件、带最小充分证据片段、带原文定位与来源元数据的原子级 Nanopublication，并导出为机器可直接解析的标准结构，是文献知识化链条中的基础环节。

## 好作品

本作品（`conditional-verifiable-assertions-quality-checks`）围绕“原子拆解、证据绑定、原文核验、质量审计与标准导出”组织了一套离线可运行的 Skill，全部脚本基于 Python 3 标准库，无外网依赖：

- **无损输入解析（`discover_input.py`、`segment_paragraphs.py`）**：读取 `case.json` 中的权威 `source_document_id` 与 `output_contract` 字段，原生解析 JATS XML（保留 `<p id>`、`<table-wrap id>`、`<fig id>`）、多章节嵌套 JSON、Markdown/纯文本及 PDF，支持扫描 PDF 文本注入（`--ingest-text`）。
- **原子断言与双层主张规范（`field_dictionary.yaml`、`vocab/relation_types.yaml`）**：支持按章节分片写入（`/app/work/nanopubs/*.json`），将 `author_claim` 与 `evidence_backed_claim` 分开记录，使用 29 项受控关系词表映射三元组，并保留实验条件与否定词。
- **八项独立质量检查与近重复分组（`quality_check.py`、`dedup_merge.py`）**：独立检测 `overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict`（支持任意 `p > 0.05` 数值解析、剂量显著性冲突与临床/实验场景对立检测），计算 SHA-256 `content_hash`，并在保留全部成员的前提下将摘要与正文近重复条目分组标注 `primary` / `duplicate_merged`。
- **确定性原文回查（`verify_provenance.py`）**：逐条核对 `(source_document_id, paragraph_id)` 归属、`minimal_evidence` 原文匹配度及 `reported` 数值落地情况，定位跨篇错引或数字偏差。
- **W3C 四图标准导出与人工审阅视图（`export_nanopub.py`、`run_checks.py`）**：除覆盖全部 `output_contract` 的 `result.json` 外，确定性生成 W3C JSON-LD 1.1（`nanopubs.jsonld`）、RDF 1.1 TriG（`nanopubs.trig`）四图序列化文件以及 `nanopub_report.md`、`nanopubs.csv`；提供 `run_checks.py` 单命令串联全流程以节省运行步数。

## 好效果

与直接让基础 Agent 从论文生成 JSON 摘要相比，加载本 Skill 后每条断言均经过四道确定性校验：

1. **避免复合句堆砌与关系错配**：`quality_check.py` 独立复核 8 类质量问题并保留逐条判定依据，避免模型遗漏过宽主张、非显著结果误报（如 `p = 0.27` / `p = 0.34`）、剂量张冠李戴或主体场景混淆。
2. **拦截幻觉定位与数值偏差**：`verify_provenance.py` 对照 `paragraph_map.json` 校验段号与原文引文，自动拦截不存在的段号、跨文档错引以及未出现在原文中的 `reported` 数值。
3. **直接产出标准语义网与表格产物**：导出的 `nanopubs.jsonld` 和 `nanopubs.trig` 严格遵循 Head / assertion / provenance / pubinfo 四图规范并附带 `content_hash`，`validate_result.py` 自动验证结构完整性。
4. **本地可复现验证**：仓库附带合成论文示例、20 条断言参考样例（`examples/EXAMPLE_assertions_sample20.json`）及回归测试套件 `scripts/self_test.py`，本地单条命令可复现全流程及各项边界拦截。正式隐藏案例的对照组评测得分由平台运行生成。
