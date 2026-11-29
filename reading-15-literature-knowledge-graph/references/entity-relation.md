# 实体与关系：抽得准、连得对

## 实体

`work/entities.jsonl` 一行一条：

```json
{"id":"E1","paper":"primary","type":"material","label":"AC-700 electrode",
 "aliases":["AC-700"],"mentions":[{"paragraph_id":"p1-s3-1","quote":"AC-700 reached 12.3 mg/g at 1.2 V"}]}
```

| 字段 | 规则 |
|---|---|
| `id` | 唯一，`E1..En` |
| `paper` | `primary` 或 `secondary`，**必须与 mention 的段落所属论文一致** |
| `type` | `researcher/material/method/task/metric/conclusion/dataset` |
| `label` | 论文里真实出现的写法 |
| `aliases` | 同论文内的缩写/全称/大小写变体 |
| `mentions[].paragraph_id` | 组织方 **JATS 段落 ID**，不是 PDF 页码 |
| `mentions[].quote` | 原文片段，须与段落原文一致（脚本按去空白比对） |

**只抽论文里真实出现的对象**：不要因为"做脱盐通常用活性炭"就补一个论文没提的活性炭节点。

## 关系

`work/relations.jsonl`：

```json
{"id":"R1","paper":"primary","source":"E1","target":"E3","type":"measures",
 "condition":"在 1.2 V 下测得 SAC","evidence":[{"paragraph_id":"p1-s3-1","quote":"AC-700 reached 12.3 mg/g at 1.2 V"}]}
```

| `type` | 含义 |
|---|---|
| `uses` | A 使用 B（方法用材料/软件/数据集） |
| `compares` | A 与 B 比较 |
| `outperforms` | A 优于 B（有数值/结论支撑） |
| `supports` | A 支持 B 的结论 |
| `contradicts` | A 与 B 矛盾 |
| `measures` | A 测得了 B（指标） |
| `produces` | A 产出 B |
| `related_to` | 兜底：关系存在但类型/方向不确定，`condition` 必须写明 |

`condition` 写**适用条件与方向**（如"仅在 1.2 V、77 K 下"）；没有条件时写"未报告"。
关系是**有证据的直接关系**，不是"两篇都提到过"的共现。
