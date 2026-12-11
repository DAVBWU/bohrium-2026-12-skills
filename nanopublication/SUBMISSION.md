# 提交说明 — Nanopublication 3.0（阅读14｜微型出版物）

## 好任务

将科研论文中的结论转化为可机读、可核验的 Nanopublication，在真实阅读场景下普遍面临四类痛点：

1. **漏抽负结果与局限性**：单靠大模型通读长论文并自由抽取，注意力往往集中在摘要和显著阳性结果上，容易遗漏统计不显著（`p >= 0.05`）、未通过多重检验校正（`did not survive FDR`）、单中心或体外实验等边界条件，以及需要拆分的复合句。
2. **证据摘录臃肿且缺少充分性证明**：很多流程仅检查引号是否存在于段落中，却放任整段粘贴，也不验证摘录是否真正覆盖了断言的主语、客体、全部数值和原始限定词。
3. **跨章节夸大与语义漂移**：论文摘要常省略正文 Results/Limitations 中的样本局限或统计保留；传统输出又把大量 `hit: false` 占位项与空字段重复写入每条记录，既拉高生成 token 负担，又稀释审阅信噪比。
4. **缺少密码学防篡改校验与跨学科复用**：常见示例仅拼接本地 `urn:` 字符串而非真实内容寻址标识符，导出后一旦文本被误改无法自动发现；同时，纯 RDF 格式不便于日常阅读与文献管理软件消费。

围绕上述问题，本作品构建了**离线、零第三方依赖的 Nanopublication 3.0 Skill**，将“预抽取候选挖掘—最小充分证据证明—摘要/正文夸大对照—W3C Trusty-URI 加密校验”集成到一条确定性流水线中。

## 好作品

本作品（`conditional-verifiable-assertions-quality-checks`，v3.0.0）仅使用 Python 3 标准库，包含四个核心设计：

- **预抽取候选断言与复合句挖掘（`mine_candidates.py`、`segment_paragraphs.py`、`discover_input.py`）**：
  - 合同先行解析 `/input/case.json` 生成 `contract_checklist.json`，并对双栏 PDF / JATS XML / Markdown / JSON 按阅读顺序分段，输出精简大纲 `corpus_outline.md`、按文档隔离的 `document_sources.json` 与纯文本视图 `indexed_docs/`。
  - 在模型抽取之前，由 `mine_candidates.py` 扫描全文生成分层精简索引 `claim_candidates.md`（<= 5 KB），对高信息密度句子自动标注 `QUANT`（定量统计）、`NULL/NEG`（阴性/无显著差异）、`LIMIT`（局限与适用边界）、`CITE`（前人引述）与 `[SPLIT]`（需拆分的复合句），引导模型不遗漏关键负结果与限定条件。
- **最小充分证据四槽证明、自动裁剪与夸大对照（`evidence_prover.py`）**：
  - **四槽证明 `[S, O, #, ~]`**：逐条检查主语实体（`S_subject`）、客体/结局（`O_object`）、全部报告数值（`N_numerics`，支持科学计数法与同文档 Methods 段落锚定）以及原始限定/否定词保留（`H_caveat_preserved`），输出 `sufficiency_score`（0.0–1.0）与缺失槽位。
  - **超长引文自动裁剪**：对超过 350 字符的臃肿摘录，在严格保留所有原始限定词与统计值的前提下，自动裁剪为原段内最短的连续逐字句跨度并同步更新精确 `char_span`。
  - **主张收窄差值与摘要-正文夸大审计**：自动对比 `author_claim` 与 `evidence_backed_claim`，提炼恢复出的样本量、人群/模型、统计与剂量边界（`scope_shrinkage_audit`）；跨章节配对同文摘要与正文/局限断言，自动检出摘要省略正文 `p >= 0.05` / `in vitro` / `pilot` 限定条件的 `abstract_overclaim_vs_results` 风险，并生成分层抽检清单 `sampling_audit`（<= 15 条）。
- **零冗余九项质量核查与字符级溯源（`quality_check.py`、`verify_provenance.py`）**：
  - 独立复核 9 项质量旗标（`overbroad`、`insufficient_evidence`、`wrong_relation`、`subject_mixup`、`missing_source`、`compound_not_split`、`evidence_not_minimal`、`claim_evidence_conflict`、`hedge_or_context_lost`），仅在 `result.json` 中存储命中的告警条目并附带 `quality_checks_passed`（如 `9/9`），剔除每条记录中重复的 `hit: false` 样板，并结合 `write_json_smart` 按体量自适应紧凑序列化。
  - 逐条校验 `(source_document_id, paragraph_id)`、`char_span` 与科学计数法/APA 小数落地情况（跳过 References 误匹配），自动挂载同文档 `method_anchors` 并分配三层 `trust_tier`。
- **W3C Trusty-URI 内容寻址编译与防篡改校验（`trusty_uri.py`、`export_nanopub.py`、`assemble_result.py`、`validate_result.py`）**：
  - 对规范化排序后的 Assertion + Provenance + PublicationInfo 三图内容计算真实 SHA-256 Base64URL 构件码（`http://purl.org/np/RA<43字符>`），写入 `result.json`、W3C 四图 `nanopubs.jsonld`、RDF `nanopubs.trig` 与 `nanopubs.csv`。
  - 导出后由 `verify_jsonld_trusty_uris()` 与 `validate_result.py` 立即重算全部 Trusty URI，三图核心字段任何单字符篡改都会在 7 项核验账本与校验报告中直接报错。同步导出含论证 Mermaid 图、主张收窄表、摘要-正文审计表与分层抽检表的 `nanopub_report.md`，以及含双链与 BibTeX/CSL-JSON 的 `nanopub_obsidian.md`。

## 好效果

### 与基础 Agent 的能力对照

| 维度 | 基础 Agent（无 Skill） | 加载 Nanopublication 3.0 后 |
|---|---|---|
| 覆盖率与负结果保留 | 易偏重阳性结论，常漏抽 `p >= 0.05` 阴性结果与局限边界 | `mine_candidates.py` 预标 `QUANT`/`NULL/NEG`/`LIMIT`/`[SPLIT]`，提醒全面拆分与覆盖 |
| 证据最小性与充分性 | 常摘录整段文字或丢失限定词，缺少量化检验 | `evidence_prover.py` 自动裁剪 >350 字引文并给出 `[S/O/#/~]` 四槽充分性证明与 `scope_shrinkage_audit` |
| 跨章节一致性与溯源 | 摘要与正文口径差异、跨文档错引与编造数字难自动发现 | 自动检出 `abstract_overclaim_vs_results`，`verify_provenance.py` 核查原段 `char_span`、科学计数法与 `method_anchors` |
| 可验证交付与结构复用 | 缺少防篡改标识，JSON 冗余或格式不统一 | 真实 W3C Trusty URI (`http://purl.org/np/RA...`) 导出后自动校验防篡改；输出精简 `result.json` 与 5 类标准导出 |

### 本地可复现回归、三路合成消融与 3.0 能力探针（非平台官方隐藏集得分）

在仓库自带的回归套件与离线合成评测集（`benchmark/benchmark_assertions_20.json` 与 `benchmark/evaluation_questions.json`）上，执行 `python3 -B scripts/self_test.py` 与 `python3 -B scripts/eval_benchmark.py` 可直接复现以下结果：

| 本地合成评测条件 | 质量告警 Precision | 质量告警 Recall | 质量告警 F1 | 正常语料陷阱误报率 | 溯源异常拦截率 | `char_span` 原文定位率 | W3C Trusty-URI 防篡改校验 |
|---|---:|---:|---:|---:|---:|---:|:---:|
| 未核查基线（无规则/溯源） | `0.00` | `0.00` | `0.00` | `0.00` | `0.00` | `0.00` | 否 |
| 朴素无防误报规则基线 | `0.65` | `0.73` | `0.69` | `42.86%` | `0.00` | `0.00` | 否 |
| 本 Skill v3.0 全链路 | **`1.00`** | **`1.00`** | **`1.00`** | **`0.00%`** | **`1.00`** | **`1.00`** | **是（篡改 1 字符即拦截）** |

- **Nanopublication 3.0 四项实时探针（`eval_benchmark.py`）**：候选挖掘、超长引文自动裁剪并保持充分性、W3C Trusty-URI 导出校验与单字符篡改拦截、摘要-正文夸大检出四项全部通过。
- **自动化回归测试**：`scripts/self_test.py` 全部 **19/19** 用例通过（覆盖契约透传、JATS XML / 双栏 PDF 排序、纯中文去重与分句、9 项防误报质量核查、候选挖掘、两阶段裁剪与四槽充分性证明、主张收窄差值、摘要-正文夸大审计、Trusty-URI 防篡改校验及五类导出）。

> 正式隐藏案例的对比评测得分由平台统一运行官方 Harness 生成；仓库内另附 `README.md`、`USAGE.md`、`config/pipeline_config.yaml`、`docs/decomposition_guide.md`、`field_dictionary.yaml` 与完整 `examples/`，便于复现与扩展。
