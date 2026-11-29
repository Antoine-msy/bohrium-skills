# Nanopublication Evidence Forge

面向玻尔产品周赛「阅读14｜Nanopublication」的独立 Agent Skill。它将科研材料转换为可机器读取的断言、最小充分证据、来源元数据和可复核位置，并重点支持定量测量断言。

## 安装

将本目录复制到 harness 的 Skill 目录，或把仓库中的 `nanopublication-evidence-forge/` 目录加入 Agent 的 skills 搜索路径。脚本仅依赖 Python 3.10+ 标准库；运行时如提供 `pdftotext`、`pypdf` 或 `tesseract`，会自动使用相应 PDF/OCR 能力。

## 快速调用

```bash
python scripts/nanopub.py init \
  --case /input/case.json \
  --task /input/task.md \
  --out /app/output/result.json

python scripts/nanopub.py index \
  --input-root /input \
  --out /app/work/source-index.json

python scripts/nanopub.py search \
  --index /app/work/source-index.json \
  --query "question or measurement" \
  --limit 10

python scripts/nanopub.py finalize \
  --index /app/work/source-index.json \
  --claims /app/work/claims-input.json \
  --case /input/case.json \
  --task /input/task.md \
  --out /app/output/result.json

python scripts/nanopub.py validate \
  --result /app/output/result.json \
  --case /input/case.json
```

## 输出

- `result.json`：遵循输入 `output_contract` 的主结果。
- `claims.jsonl`：全部断言。
- `assertions.jsonl`：同一断言的机器可读导出。
- `measured_claims.jsonl`：包含定量测量字段的断言。
- `nanopubs.trig`：保守的 RDF/TriG 辅助导出，不替代 `result.json`。

每条定量断言可记录测量值、单位、统计量、比较对象、样本量/分母、不确定性和条件。数字若不能在直接引文或显式推导前提中找到，会被标记为需复核，而不是静默接受。

## 验证

```bash
python scripts/nanopub.py selftest
```

该测试明确标记为 `EXAMPLE ONLY`，只验证索引、证据定位、契约合并、定量字段和导出，不包含正式案例答案。

## 限制

- 扫描件需要运行环境的 OCR 支持；OCR 文本不会被视为排版级精确原文。
- 图表中未打印的数值需要人工或视觉模型复核。
- Skill 只处理输入材料能够支持的内容；缺失、冲突和无法判断会显式记录。
- `nanopubs.trig` 是方便下游处理的辅助序列化，不作为正式 Nanopublication 网络发布。

## 许可

本目录随仓库使用 MIT License。
