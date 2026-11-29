# 输出格式样例（示意）

> 以下为 `examples/demo-corpus/` 运行产物的结构示意，**非正式案例结果**。

## graph.json（骨架）

```json
{
  "schema": "litkg/graph/v1",
  "nodes": [
    {"id": "E1", "paper": "primary", "type": "material", "label": "AC-700 electrode",
     "aliases": ["AC-700"],
     "mentions": [{"paragraph_id": "p1-s2-1", "quote": "AC-700"}]}
  ],
  "edges": [
    {"id": "R2", "paper": "primary", "source": "E1", "target": "E4", "type": "outperforms",
     "condition": "在 1.2 V 下",
     "evidence": [{"paragraph_id": "p1-s3-1", "quote": "12.3 mg/g at 1.2 V for AC-700, compared with 8.1 mg/g for AC-600"}]}
  ],
  "alignment": [
    {"a": "E2", "b": "E6", "decision": "merge", "reason": "同一通用方法名", "evidence": "…"},
    {"a": "E1", "b": "E5", "decision": "distinct", "reason": "不同物理样品"}
  ]
}
```

## graph.md（片段）

```mermaid
flowchart LR
  E1["AC-700 electrode (material·primary)"]
  E4["AC-600 electrode (material·primary)"]
  E1 -->|outperforms| E4
```

## queries.md（片段）

> **查询 1：哪种电极的盐吸附容量更高？**
> **答案**：AC-700（12.3 mg/g）高于 AC-600（8.1 mg/g）。
> **涉及节点**：E1, E4, E3　**涉及关系**：R2
> - `p1-s3-1`：12.3 mg/g at 1.2 V for AC-700, compared with 8.1 mg/g for AC-600
