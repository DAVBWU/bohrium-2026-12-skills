# 提交说明 — 多篇论文的对照与整合 4.0（阅读04｜多文档比较与整合）

## 好任务

跨论文比较与整合是科研综述、方法选型与同行复核中的核心任务。直接将多篇论文交给通用模型汇总时，容易出现五类问题：一是在抽取前缺乏跨篇线索导览，易遗漏阴性结果（`p >= 0.05`）、实验局限与关键单位；二是跨篇引用失真难以察觉（例如后文把前文的体外/试点/单染料结论泛化引用成普适结论，甚至改写数值）；三是无视染料、数据集、协议或预算差异强行合并均值，或反过来因缩写/单位写法不同（如 `Methylene blue (MB)` vs `MB`、`0.1 g/L` vs `100 mg/L`）把本可比的研究错判为不可比；四是将同研究的预印本与期刊版双计为独立一致；五是后续新增论文时需要推倒重做整张对照表。

围绕上述痛点，本作品构建了**离线、零第三方依赖的 Multidoc 4.0 Skill**，将“前置跨篇对齐雷达与引用保真审计 → 单轮轻量化抽取 → 缩写/单位等价门禁与最大可比子集团 → 反事实对齐壁垒与 Mermaid 拓扑可视化 → 分层抽检与增量更新”整合成一条高速、可核验的确定性工作流。

## 好作品

本作品（`two-level-alignment-conditional-consensus`，v4.0.0）仅依赖 Python 3 标准库，核心脚本通过单次 `run_checks.py` 串联执行，包含五项原创能力：

1. **前置跨篇对齐雷达与跨篇引用保真审计（`corpus_radar.py`，集成于 `segment_paragraphs.py`）**
   - 在模型开始抽表之前自动扫描全部论文，生成一份 `<= 6 KB` 的紧凑导航 `alignment_radar.md`：按论文提炼 `QUANT` / `NULL/NEG` / `LIMIT` / `COND/METH` 高信号段落、早期跨篇单位/条件分歧提示、语料内定义缩略词表（`corpus_acronyms`），以及任务问题到各篇候选段落的直接映射，大幅降低长文漏抽率与读写轮次。
   - **自动跨篇引用失真审计（`citation_fidelity_audit`）**：识别同语料内“论文 B 引用论文 A”的句段，自动配对原论文最相关结果/局限段，确定性检测三类失真信号——`caveat_erasure`（省略原文 `p >= 0.05` / `in vitro` / `pilot` 等限定）、`polarity_flip`（极性反转）与 `numeric_drift`（引用数值偏离原文），并直接带双定位写入 `result.json` 与报告。
2. **语料缩略词/科学等价归一化与可比子集团划分（`comparability_gate.py`、`comparable_subsets.py`）**
   - 结合语料学到的括号缩略词定义（如 `Methylene blue (MB)` ↔ `MB`）、保守科学术语别名及任意数值+单位维度的物理换算（如 `0.1 g/L` ↔ `100 mg/L`、`1 h` ↔ `60 min`），透明标注 `match_basis`，避免因书写差异导致可比团错误碎裂，同时严格阻断真正不同染料/数据集的跨条件池化。
   - 基于 **Bron–Kerbosch 最大团算法**自动发现极大可比子集（`comparable_subsets`），仅在全门禁通过且无真矛盾的子集团内计算单位对齐后的 `min` / `median` / `max` 与方向一致性。
3. **反事实对齐壁垒分析与 Mermaid 可比性拓扑图（`comparable_subsets.py`、`render_report.py`）**
   - 不止输出“不可比”，还对每个被排除出可比团的研究计算**反事实对齐壁垒**：明确区分 `resolvable_by_unit_conversion`（仅需单位换算）、`resolvable_by_author_reporting`（仅缺作者披露字段，补齐即可将可比团从 k 篇扩至 k+1 篇）与 `irreducible_experimental_divergence`（底层实验条件不同，必须新做匹配实验）。
   - 自动渲染语法安全的 `mermaid_comparability_graph`（`flowchart LR`），在 `comparison_report.md` 中直观呈现可比子集团、单因素障碍虚线边与条件匹配下的红线真矛盾。
4. **离线语料洁净门禁与五类冲突根因谱系（`corpus_hygiene.py`、`validate_consensus.py`、`verify_provenance.py`）**
   - 自动检测预印本/期刊版重复与 TF-IDF 离题文献，硬阻断将同研究双版本计为 `true_agreement`；输出 5 类冲突根因谱系与方向强度校准；`verify_provenance.py` 校验 `char_span`、科学计数法、APA 小数及 `p < 0.01` 对 `p = 0.003` 的显著性不等式容错，减少非致命误阻断与无效返工。
5. **单轮快检工作流、增量加论文与分层抽样核对（`run_checks.py`、`incremental_update.py`）**
   - `SKILL.md` 收拢为 4 步单轮快检流，去除冗余中间校验与多 JSON 反复读写，失败时在 stdout 直接给出紧凑 `repair_hints`；支持通过 `incremental_update.py` 直接向既有 `result.json` 合入新论文并输出 `incremental_diff` 与含 `char_span` 的 `sampling_audit`。

## 好效果

| 维度 | 仅使用通用基础模型（Baseline） | 加载 Multidoc 4.0 后 |
|---|---|---|
| 前置阅读效率与覆盖率 | 需逐篇通读多份长文，易漏抽负结果、局限或单位 | `alignment_radar.md` 在抽取前一步标出定量/负结果/局限/问题定位与早期分歧，单轮快检减少读写与返工 |
| 跨篇引用失真发现 | 极易放过“后文夸大引用前文”的隐蔽失真 | `corpus_radar.py` 自动配对同语料 `citing §pid -> cited §pid`，直接检出 `caveat_erasure`、`polarity_flip`、`numeric_drift` |
| 可比子集团与反事实解释 | 要么非法跨条件求均值，要么因缩写/单位不同错失可比性且仅给二元判定 | 缩略词与单位等价归一化 + Bron–Kerbosch 极大可比子集 + 反事实对齐壁垒分类 + Mermaid 拓扑图 |
| 可核验与增量复用 | 难抽检复算，新增论文需重跑全表 | 7 项核验账本 + 带 `char_span` 的 `sampling_audit` + `incremental_update.py` 免重跑增量更新 |

**可复现离线验证与边界说明**：
- **本地回归与三路离线消融 + 4.0 实时探针**：随包提供 **15 组**端到端回归测试（`python3 -B scripts/self_test.py`）及 **8 组**合成陷阱三路离线消融 + **4 项** 4.0 实时探针脚本（`python3 -B scripts/eval_benchmark.py`，动态运行无门禁基线、朴素成对规则与完整 Skill 4.0，并实测跨篇引用失真检出、缩略词/单位等价、反事实壁垒与 Mermaid 图、`p < 0.01` vs `p = 0.003` 数值校验）。上述基准仅用于离线回归与方法对照，正式隐藏案例评分由平台统一运行官方 Harness 生成。
- **跨领域复用与限制**：随包附带材料光催化与教育学干预两组合成示例；本 Skill 完全离线运行，不执行联网检索或内置 OCR，遇纯扫描 PDF 或图表内嵌数值时依赖环境工具提取后通过 `--ingest-text` 注入，缺失字段如实记为 `unreported` 并给出 `human_handoff` 说明。
