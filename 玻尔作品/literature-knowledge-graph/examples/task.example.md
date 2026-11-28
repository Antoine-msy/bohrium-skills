# 任务说明（最小示例，非正式案例）

把两篇论文（primary / secondary）组织成一份可查询、带证据的知识图谱。

- 抽取实体（材料、方法、指标、结论），每条提及带 source_id + paragraph_id + 原文引用。
- 抽取有证据的关系（measures / outperforms / compares / supports 等），明确方向与适用条件。
- 跨篇对齐：同一对象合并为一个节点并记录依据；不同对象/不同取值记录 no_merge，不得合并。
- 执行至少 3 个查询并给出结果子图与证据。
- 输出 result.json（case_id + output_contract 全字段 + status/sources/uncertainty/changelog）。
