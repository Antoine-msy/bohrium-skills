# literature-knowledge-graph — 文献知识图谱构建 Skill（产品周赛·阅读15）

从一组科研论文构建**可查询、可复核**的知识图谱：节点是论文里真实出现的科研对象（研究者、材料、方法、任务、指标、结论），边是有证据的关系；每个节点和每条边都能回到 `source_id` + `paragraph_id` + 原文片段。

## 作品公开链接（GitHub）

- 仓库：https://github.com/Imbad0202/academic-research-skills
- 本作品入口：提交目录根 `SKILL.md`（与 `GITHUB_URL.txt` 一致）

## 目录

| 路径 | 内容 |
|-|-|
| `SKILL.md` | Skill 本体（触发条件、工作流、实体/关系词表、对齐规则、异常处理） |
| `scripts/parse_materials.py` | 读 corpus-manifest/material/primary/secondary → 段落块索引（source_id + paragraph_id + text） |
| `scripts/build_graph.py` | 校验 kg_plan（端点/谓词/引用逐字命中）并**应用跨篇合并**、重定向边、输出 graph.json + evidence_map |
| `scripts/query.py` | 执行计划中声明的查询，返回结果子图与证据 |
| `scripts/export.py` | 导出 GraphML + Mermaid + 图谱概览 |
| `scripts/build_result.py` | 装配 result.json（output_contract 全字段 + status/sources/uncertainty/changelog） |
| `scripts/selfcheck.py` | 交付前自检 |
| `src/reproduce.py` | `--self-test` 一键复现全流程 |
| `examples/` | 两篇合成论文语料 + kg_plan 示例 + 最小示例说明（均标注为示例） |
| `execution/` | 真实自表征运行日志与产物 |

## 依赖与版本

- Python ≥ 3.9，全部脚本只用标准库（json/os/re/subprocess），无需 pip 安装。
- 输入是 JATS 段落 JSON，**不依赖 PDF 工具**；平台运行时的 `pdftotext`/`soffice` 等对本 Skill 非必需。
- 版本 v1.0.0；运行记录见 `execution/run.log`。

## 调用方式

平台运行（Agent 按 SKILL.md 执行，输入 `/input`、产物 `/app/output`）：

```
python scripts/parse_materials.py --input-dir /input --out /app/work/parse
# Agent 读 blocks 抽取实体/关系/对齐，写 /app/work/kg_plan.json
python scripts/build_graph.py --blocks /app/work/parse/blocks.jsonl --plan /app/work/kg_plan.json --out /app/work/graph
python scripts/query.py --graph /app/work/graph/graph.json --out /app/work/graph
python scripts/export.py --graph /app/work/graph/graph.json --out /app/output
python scripts/build_result.py --case /input/case.json --task /input/task.md \
    --corpus /app/work/parse/corpus.json --graph /app/work/graph/graph.json \
    --queries /app/work/graph/query_results.json --evidence /app/work/graph/evidence_map.json \
    --summary /app/output/graph_summary.json --out /app/output
python scripts/selfcheck.py --out /app/output
```

本地复现自表征：

```
python src/reproduce.py --self-test
```

## 输入输出

- 输入：`case.json`（case_id + output_contract）、`task.md`、`corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`、可选 `secondary-publisher.xml`。
- 输出：`graph.json`、`evidence_map.json`、`query_results.json`（≥3 查询）、`graph.graphml` + `graph.mermaid.md`、`graph_summary.json`、`result.json`。

## 方法要点

1. **证据先行**：先确定性解析出段落块，再让 Agent 写 kg_plan；每条节点提及与每条边的证据都经过 `build_graph.py` 的逐字引用校验，不命中即失败。
2. **受控词表**：实体 7 类、关系 6 类、证据强度 3 级；无法判断写 `unresolved`，不强行定型。
3. **跨篇对齐可审计**：`merge`（合并为一个节点，含依据与证据）与 `no_merge`（同名不同对象/不同取值，不得合并）分别记录，不强迫每个别名合并。
4. **确定性脚本 + Agent 推理分离**：解析/校验/查询/导出可复现；实体/关系/对齐由 Agent 完成并随 `kg_plan.json` 保留。

## 适用范围与限制

- 适用：带 JATS 段落 JSON 的科研论文（两篇及以上），聚焦实体抽取 + 关系抽取 + 跨篇对齐 + 证据绑定 + 查询。
- 限制：不处理图像像素/补充附件/底层数据；行内公式按线性化文本处理；三篇以上大规模语料未专门优化；实体/关系抽取质量依赖 Agent 推理，脚本负责**校验与可回溯**而非自动抽取。

## 最小示例

见 `examples/README.md`：两篇合成论文 → `kg_plan.example.json` → graph.json + evidence_map + 4 个查询 + GraphML 导出的完整调用；示例产物明确标注为示例，非正式案例答案。
