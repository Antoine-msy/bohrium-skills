---
name: literature-knowledge-graph
description: "从科研论文构建可查询、带证据的文献知识图谱。读取 JATS 段落 JSON（corpus-manifest.json、material.json、primary-material.json、secondary-material.json），抽取实体与关系、跨篇实体对齐、绑定 source_id/paragraph_id/原文引用，导出图文件并执行至少 3 个查询。触发：文献知识图谱 / 实体关系抽取 / 实体对齐 / knowledge graph from papers / 论文知识图谱 / 图谱构建 / 实体归一。不触发：单纯论文翻译、摘要生成、PPT 制作、代码生成。"
---

# literature-knowledge-graph — 文献知识图谱构建 Skill

把一组科研论文组织成**可查询、可复核、可增量更新**的知识图谱：节点是论文里真实出现的科研对象（研究者、材料、方法、任务、指标、结论），边是**有证据支持**的关系，每个节点与每条边都能回到论文的 `source_id` + `paragraph_id` + 原文片段。

核心是「证据先行」：先做确定性解析，再让 Agent 做实体/关系/对齐推理，最后用确定性脚本校验每一条引用是否逐字可回溯。**不把模型凭常识补全的概念当实体，不把共现、综述转述或推测当成直接证据。**

## 输入 / 输出

- 输入（`/input/`）：
  - `case.json`（case_id + output_contract）、`task.md`（任务要求、约束、交付字段）
  - `corpus-manifest.json`（每篇的 DOI、作者、来源哈希、许可证）
  - `material.json`（两篇正文段落的汇总索引）
  - `primary-material.json`（第一篇原文段落）、`secondary-material.json`（第二篇原文段落）
  - `secondary-publisher.xml`（供行内公式/上下标核对，可选）
  - `environment/resources.yaml`（资源入口，工具路径以此为准）
- 输出（`/app/output/`）：
  - `graph.json`（节点 + 边 + 对齐记录 + 查询）
  - `evidence_map.json`（每个节点/每条边 → 证据列表）
  - `query_results.json`（≥3 个实际执行的查询及结果子图与证据）
  - `graph.graphml` + `graph.mermaid.md`（可读、可复用的图导出）
  - `result.json`（case_id + output_contract 全字段 + status/sources/uncertainty/changelog）

## 关键约定（先读，防错）

1. **根 DOI/title/authors 只属于第一篇。** 第二篇有自己的元数据，不得把第一篇的字段套到第二篇。
2. **位置是 JATS `paragraph_id`，不是 PDF 页码。** 本包无 PDF 页码，禁止自建"页 1"。
3. **同篇多种文件格式不算跨篇证据**（material.json / primary-material.json 只是同一篇的不同表示）。
4. **相同通用术语 ≠ 相同物理对象。** 两篇都写 "DFT"、"sample"、"perovskite" 不代表用了同一功能泛函、同一样品、同一数据集或同一实验条件。
5. **正文行内公式/上下标已被线性化**，以 `secondary-publisher.xml` 为准核对；不提供图像像素、补充附件或底层数据，不推断其中数值。
6. **未报告与源内冲突要保留**，不抹平、不合成跨篇结论。

## 执行流程（按顺序，脚本优先以省预算）

1. **读题**：读 `/input/case.json`、`/input/task.md`、`environment/resources.yaml`，确认要交付的 output_contract 字段与实体/关系/查询要求。
2. **解析语料**（确定性）：
   ```
   python scripts/parse_materials.py --input-dir /input --out /app/work/parse
   ```
   得到 `blocks.jsonl`（每段：source_id, paragraph_id, section, text）与 `corpus.json`（各篇元数据）。
3. **抽取实体与关系**（Agent 推理，写 `kg_plan.json`）：
   - 从 blocks 中抽取实体，每个实体给出类型、规范名、别名，以及**逐条提及**（source_id + paragraph_id + 原文短引）。区分作者自述与他人转述（mention.role）。
   - 只建立有证据的关系：明确关系类型、方向、适用条件、证据强度（direct/inferred/unsupported）。无法判断的记为 `unresolved`，不强行定型。
   - 跨篇对齐：同一对象合并成**一个节点**（aliases 收纳另一篇的写法），写 `alignments` 记录合并依据；明确「不得合并」的冲突/不同对象写 `no_merge` 记录。相同通用术语不自动合并。
   - 设计 ≥3 个真实查询（pattern 见下），并预期结果。
4. **校验并物化**（确定性）：
   ```
   python scripts/build_graph.py --blocks /app/work/parse/blocks.jsonl \
       --plan /app/work/kg_plan.json --out /app/work/graph
   ```
   硬校验：节点/边 id 唯一、端点存在、类型/谓词在词表内、每条引用逐字命中对应段落。失败则改 `kg_plan.json` 重跑，**不要手改 graph.json**。
5. **执行查询与导出**：
   ```
   python scripts/query.py --graph /app/work/graph/graph.json --out /app/work/graph
   python scripts/export.py --graph /app/work/graph/graph.json --out /app/output
   ```
6. **装配结果**：
   ```
   python scripts/build_result.py --case /input/case.json --task /input/task.md \
       --corpus /app/work/parse/corpus.json --graph /app/work/graph/graph.json \
       --queries /app/work/graph/query_results.json \
       --evidence /app/work/graph/evidence_map.json \
       --summary /app/output/graph_summary.json --out /app/output
   ```
   `not_answered` 中留空的 output_contract 字段由 Agent 依据已生成产物补齐；仍无法判断写入 `uncertainty`。
7. **自检**：
   ```
   python scripts/selfcheck.py --out /app/output
   ```
   逐项核对后再交付；发现缺证、漏对齐、查询无结果，回第 3 步改计划。

## kg_plan.json 结构

```json
{
  "meta": {"focus": "entity+relation+alignment+query", "notes": "..."},
  "nodes": [
    {"id": "N1", "type": "material", "canonical": "methylammonium lead iodide",
     "aliases": ["MAPbI3"],
     "mentions": [
       {"source_id": "primary", "paragraph_id": "P1", "quote": "methylammonium lead iodide (MAPbI3)", "role": "self_reported"}
     ]}
  ],
  "edges": [
    {"id": "E1", "subject": "N2", "predicate": "uses", "object": "N1", "direction": "out",
     "conditions": ["at 300 K"], "evidence_strength": "direct",
     "evidence": [
       {"source_id": "primary", "paragraph_id": "P3", "quote": "we performed DFT calculations with the PBE functional"}
     ]}
  ],
  "alignments": [
    {"id": "A1", "kind": "merge", "node_ids": ["N1", "N4"],
     "rationale": "identical chemical formula and name in both papers",
     "evidence": [{"source_id": "secondary", "paragraph_id": "S1", "quote": "MAPbI3"}]},
    {"id": "A2", "kind": "no_merge", "node_ids": ["N5", "N6"],
     "rationale": "same generic term 'device' but different materials (MAPbI3 vs CsPbI3)"}
  ],
  "queries": [
    {"id": "Q1", "question": "Which methods are applied to which materials?",
     "pattern": {"subject_type": "method", "predicate": "uses", "object_type": "material"}}
  ]
}
```

- 实体类型（`type`）：`researcher`、`material`、`method`、`task`、`metric`、`conclusion`、`other`。
- 关系类型（`predicate`，受控词表）：`uses`(使用)、`compares`(比较)、`outperforms`(优于)、`supports`(支持)、`contradicts`(矛盾)、`measures`(衡量)。方向为 subject→object。
- 证据强度（`evidence_strength`）：`direct`(原文直接陈述)、`inferred`(由原文推导，需在 conditions/notes 说明)、`unsupported`(无法获得直接证据，必须写入 unresolved 而非当作事实)。
- 查询 pattern 两种：边模式 `{"subject_type","predicate","object_type"}`；节点模式 `{"node_type","name_contains"}`。

## 抽取与对齐规则

- **抽得准**：实体必须在原文逐字出现（quote 命中）。作者自述与他人转述分别标记；综述里的"X 用了 Y"若为转述，不得作为 X-Y 的直接边。
- **连得对**：关系必须回到原文证据；方向与适用条件（材料、温度、泛函、数据集）写清。共现（同句出现）不构成关系。
- **对得齐**：合并要有依据（相同 DOI、化学式、唯一标识符、原文明确同指）；缩写/大小写/全称简称归并到 canonical + aliases。**不强迫每个别名都合并**；同名不同对象、不同样品/条件写 `no_merge`。
- **查得到、回得去**：每个节点/边 → evidence_map；查询结果带端点节点与证据；查询无结果写 `unresolved`。

## 异常处理阶梯

- 语料缺文件/空段落：`parse_materials.py` 退出 2/3 并说明，不强行生成；result.json 写 `not_answered` + 原因。
- 引用不命中：`build_graph.py` 退出 2，列出每处失败引用，改 quote 或补 mention。
- 实体同名冲突：默认不合并，写 `no_merge` 记录；除非有明确同指证据。
- 查询无结果：如实记录 `unresolved`，不编造边来凑结果。
- 重复运行确定性：解析/校验/查询/导出是确定性脚本；实体/关系/对齐由 Agent 推理，`kg_plan.json` 随结果保留以便复现。

## 最小示例

见 `examples/README.md`：两篇合成论文（corpus/）→ `kg_plan.example.json` → graph.json + evidence_map + 3 个查询 + GraphML 导出的完整调用；示例产物明确标注为示例，非正式案例答案。
