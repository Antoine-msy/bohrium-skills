# 走一遍示例（虚构）

## 输入

`examples/demo-corpus/`：两篇虚构论文（电容去离子 vs 氮掺杂碳），含 manifest 与正文段落。

## 命令

```bash
python3 scripts/ingest.py  --input examples/demo-corpus --work ./work
# 写入 work/entities.jsonl 等 4 个文件（见 SKILL.md 规则）
python3 scripts/validate.py --work ./work
python3 scripts/build.py    --work ./work --out ./out
```

## 本次运行形状

```
ingest:  primary 4 段 · secondary 3 段
validate: error=0 warn=1（R4 缺 condition）=> PASS
build:    7 实体 · 4 关系 · 2 对齐 · 4 查询 => success
```

## 演示了哪四道门

1. **抽得准**：7 个实体都带 `paragraph_id + quote`，quote 与原文逐字一致。
2. **连得对**：`E1→outperforms→E4` 有 p1-s3-1 证据与条件"在 1.2 V 下"。
3. **对得齐**：`E2↔E6`（两文的 CDI）判 merge；`E1↔E5`（不同材料）判 distinct——没把不同样品硬合并。
4. **查得到**：4 条查询都回指原文；其中"两文是否同方法"跨两篇各取一节点。

## 自己试

把 `relations.jsonl` 里 R2 的 `quote` 改一个词，重跑 validate：
```
→ rel_quote_mismatch：R2 的 quote 与段落 p1-s3-1 不一致
```
这条防线保证图谱里的每句话都能回到论文原文，而不是模型脑补。
