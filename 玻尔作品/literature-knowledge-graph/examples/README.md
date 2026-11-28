# 最小调用示例（示意输出，明确为示例）

`examples/corpus/` 是**确定性生成的两篇合成论文**，仅用于自表征与接口演示；
正式测试案例与白板由平台提供，此处内容不是任何正式案例的答案。

## 输入

- `examples/corpus/corpus-manifest.json`：两篇论文的 DOI/作者/哈希/许可证。
- `examples/corpus/material.json`：两篇正文段落的汇总索引。
- `examples/corpus/primary-material.json`、`secondary-material.json`：第一篇/第二篇段落。
- 生成：`python scripts/generate_sample_corpus.py`。
- `examples/kg_plan.example.json`：实体/关系/对齐/查询示例计划。

## 完整调用（一键）

```bash
python src/reproduce.py --self-test
```

等价于依次执行：生成语料 → `parse_materials.py`（10 个段落块）→ `build_graph.py`
（15 个候选节点经 4 次跨篇合并为 11 个节点、6 条边、5 条对齐记录、4 个查询）
→ `query.py` → `export.py` → `build_result.py` → `selfcheck.py`。

## 示意输出（真实运行产物见 execution/results/）

- `graph.json`：11 个节点（MAPbI3 / CsPbI3 / DFT / PBE / HSE06 / band gap / 各结论）、6 条边、5 条对齐记录。
- `evidence_map.json`：每个节点/每条边 → 证据（source_id + paragraph_id + 原文引用）。
- `query_results.json`：4 个实际执行的查询（Q1 哪些方法衡量 band gap → 3 条；Q2 HSE06 优于 PBE；Q3 列出全部材料；Q4 涉及 MAPbI3 的结论）。
- `graph.graphml` + `graph.mermaid.md`：可读、可复用的图导出。
- `result.json`：case_id + output_contract 全字段 + status/sources/uncertainty/changelog。

## 自检结果（本合成样例，真实运行）

```
selfcheck: PASS — 14 pass, 0 warn, 0 fail
```

关键核对点：每个节点 ≥1 条提及、每条边 ≥1 条证据、两篇论文都出现在节点中、
≥1 条 merge 与 ≥1 条 no_merge 对齐记录、≥3 个查询且 ≥1 个查询有结果。
