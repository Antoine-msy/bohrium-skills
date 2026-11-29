---
name: weekly-skill
description: Build a literature knowledge graph from two research papers: extract entities (researcher/material/method/task/metric/conclusion/dataset) and relations, bind every node and edge to a source paper and a JATS paragraph id plus an exact quote, align cross-paper synonyms with explicit justification (and keep distinct objects distinct), then answer at least three real queries. 文献知识图谱：实体关系抽取、证据绑定到论文段落原文、别名归一与跨篇对齐、关系类型与方向、图谱导出与查询。用于 知识图谱、实体关系抽取、图谱构建、证据回指。
---

# 文献知识图谱构建（Literature Knowledge Graph）

把两篇论文转成**带证据、可查询**的图谱，而不是一堆没有来源的三元组。

```text
graph.json    nodes[] / edges[]，每条带 source paper + paragraph_id + quote
graph.md      mermaid 图 + 节点/关系表 + 对齐决策
queries.md    ≥3 条实际执行的查询，结果 + 支撑证据
result.json   case_id / status / counts / 契约字段
```

四条标准 → 四道脚本可判定的门：

| 标准 | 脚本判定 |
|---|---|
| 抽得准 | 实体 type 白名单；每个 mention 的 `paragraph_id` 必须存在，`quote` 与原文逐字一致（忽略空白） |
| 连得对 | 关系 type 白名单；source/target 必须是实体；至少一条 evidence；条件必填 |
| 对得齐 | 合并需同类型 + 理由 + 证据；**跨篇合并必须有显式共享标识**，否则报错 |
| 查得到 | 查询 ≥3 条，引用的 node/edge id 必须存在；每条有 answer 与 evidence |

## 何时使用

- 「把这些论文做成知识图谱」「抽取实体和关系」「建一个可查询的图谱」
- 「哪些材料/方法/指标出现在论文里」「A 和 B 是什么关系、谁支持谁」
- 「对齐不同论文里的同一种材料/方法」「增量加入一篇新论文」

**输入约定（本赛题修订版）**：提供 `corpus-manifest.json`（两篇论文 DOI/作者/哈希/许可证）、
`material.json`（段落索引）、`primary-material.json`（第一篇）、`secondary-material.json`（第二篇）。
**根 DOI/title/authors 只属于第一篇，不得套到第二篇**。位置用**组织方 JATS 段落 ID**，不是 PDF 页码；
没有页码就不要编页码。

## 流程（4 步）

```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY=python3

# 1) 读语料 → work/papers.json（统一 paper/paragraphs 结构）
$PY "$SKILL/scripts/ingest.py" --input /input --work /app/work

# 2) 抽取：逐段写 work/entities.jsonl / relations.jsonl（规则见 references/entity-relation.md）
#    每个实体必须有 mentions[{paragraph_id,quote}]，每条关系必须有 evidence[{paragraph_id,quote}]

# 3) 对齐：work/alignment.jsonl 写跨篇候选（merge 或 distinct + reason + evidence）

# 4) 校验 + 装配
$PY "$SKILL/scripts/validate.py" --work /app/work
$PY "$SKILL/scripts/build.py"    --work /app/work --out /app/output
```

第 4 步 `exit 0` 才算完成。

## 硬规则（脚本会报 error）

1. **证据必须回指**：每条实体/关系的 `paragraph_id` 必须在 `papers.json` 里，`quote` 与段落原文一致（忽略空白）。
2. **元数据不串**：secondary 的实体若复用了 primary 的 DOI，报 `meta_leak`。
3. **跨篇不随便合并**：不同论文里的同名方法/材料，除非有显式共享标识（同一 DOI/数据集/登记号），否则保持 distinct。
4. **不自环、不悬空**：关系两端必须存在，source≠target。
5. **不补造**：原文未报告的数值不写进图谱；不确定的关系标 `related_to` 并在 condition 写明"未报告/推测"。

## 异常处理

| 情形 | 处置 |
|---|---|
| 缺 corpus-manifest.json | ingest 尽量用 material 兜底，缺哪篇就空哪篇并记 warning |
| PDF 无文字层 / 只有 XML | 用 `secondary-publisher.xml` 等文本源；行内公式线性化属正常 |
| 同名实体 | 不同论文 → distinct（除非共享标识）；同论文 → 用 aliases 归并 |
| 查询无结果 | 明确写「未找到」，不算失败；但至少 3 条查询里要有能命中的 |
| 时间不足 | 先保证实体 + 证据齐全，再补关系和查询；`status=partial` |

## 文件

```
SKILL.md  README.md
scripts/      ingest.py / validate.py / build.py
references/   entity-relation.md / alignment.md / queries.md
templates/    entities.schema.json / relations.schema.json / prompts.md
examples/     demo-corpus（两篇虚构论文）/ format-sample.md / walkthrough.md
```

## 版本

`1.0.0`。
