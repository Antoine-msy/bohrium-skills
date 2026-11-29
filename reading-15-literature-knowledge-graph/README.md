# 文献知识图谱构建 · 使用说明

把两篇论文转成**带证据、可查询**的知识图谱：实体/关系每条都绑定到 `source paper + JATS 段落 ID + 原文片段`，
跨篇同名概念按显式证据决定 merge 或 distinct，最后给出 ≥3 条真实查询的结果。

## 1. 安装与依赖

```
<skills-root>/weekly-skill/
├── SKILL.md  README.md
├── scripts/{ingest,validate,build}.py
├── references/{entity-relation,alignment,queries}.md
├── templates/{entities.schema.json,relations.schema.json,prompts.md}
└── examples/{demo-corpus,format-sample.md,walkthrough.md}
```

依赖：Python 3.8+，仅标准库。

## 2. 快速开始

```bash
python3 scripts/ingest.py  --input /input --work /app/work
# 写 work/entities.jsonl、relations.jsonl、alignment.jsonl、queries.jsonl
python3 scripts/validate.py --work /app/work
python3 scripts/build.py    --work /app/work --out /app/output
```

## 3. 输入（本赛题修订版）

| 文件 | 内容 |
|---|---|
| `corpus-manifest.json` | 两篇论文的 DOI/作者/哈希/许可证 |
| `material.json` | 两篇正文段落索引 |
| `primary-material.json` | 第一篇论文正文 |
| `secondary-material.json` | 第二篇论文正文 |

**根 DOI/title/authors 只属于第一篇**；位置用 JATS 段落 ID，不是 PDF 页码。

## 4. 脚本各拦什么

| 脚本 | 拦住的问题 |
|---|---|
| `ingest.py` | 语料结构不统一、缺 manifest |
| `validate.py` | 无证据、段落 ID 不存在、quote 与原文不符、元数据串篇、跨篇乱合并、悬空关系、查询不足 3 条 |
| `build.py` | 装配 graph.json/graph.md/queries.md/result.json，透传 GITHUB_URL.txt |

## 5. 限制

- 实体/关系由模型抽取，脚本只保证**证据可回指**与结构正确，语义准确性需人工复核；
- 不内置 OCR / PDF 解析，依赖平台提供的文本（`*-material.json` 或 XML）；
- 行内公式/上下标线性化属正常，符号语义以 `secondary-publisher.xml` 为准。

## 6. 示例

`examples/demo-corpus/`：两篇虚构论文 + manifest，走完 ingest→validate→build 得到
7 实体 / 4 关系 / 2 对齐 / 4 查询。输出形状见 `examples/format-sample.md`。

## 7. 维护

版本 `1.0.0`，与 `result.json.runtime.skill_version` 一致。
