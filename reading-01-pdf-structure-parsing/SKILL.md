---
name: weekly-skill
description: Parse a research PDF into a verifiable structured document. Recovers multi-column reading order (gutter detection), removes running headers/footers, rebuilds section hierarchy, detects tables and captions, and keeps page + block ids so every extracted line can be traced back. 文献文档解析：双栏阅读顺序还原、页眉页脚剔除、章节层级、表格与题注、公式与引用保真，输出带页码与块号的结构化 JSON 与 Markdown。用于 解析PDF、PDF解析、双栏、表格识别、章节结构。
---

# 文献文档解析（PDF → 结构化文档）

交付物是**可回指原文的结构化结果**，不是一段"看起来像全文"的文本：

```text
document.json   每页 blocks：id / page / kind / order / text（table 另带 markdown）
document.md     按阅读顺序的 Markdown（标题、正文、表格、题注）
tables/tN.md    每张表一个文件
run.log         本次运行的参数、页数、块数、表格数、警告
```

四条标准：**提得全**（正文/题注/脚注/参考文献逐行提取，页眉页脚不混入）、
**排得对**（双栏按栏缝还原左右顺序，不串栏）、**拆得清**（章节层级、表格行列、公式位置）、
**核得回**（每块带页码与块号，读不出的页如实标注）。

## 何时使用

- 「解析这个 PDF」「把论文转成 Markdown/JSON」「双栏论文串行了」
- 「提取章节结构」「表格识别」「页眉页脚混进正文」
- 「扫描件没文字层」→ 本 Skill 会识别并给出 OCR 建议，不猜内容

English triggers — **parse this PDF, extract text/structure from a paper, fix two-column reading order,
convert PDF to Markdown, table extraction, section hierarchy**.

## 流程（3 步）

```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY=python3

# 1) 解析（单文件或目录）
$PY "$SKILL/scripts/parse_pdf.py" --input /input --out results

# 2) 看质量：页数/块数/表格数/警告；警告非空则按 references/failure-and-recovery.md 处理
cat results/document.json | head -40

# 3) 交付：document.json + document.md + tables/ 直接可用
```

## 输入契约

`/input/case.json` + `/input/task.md` + PDF（可多份，取目录中第一份或 `materials` 指定）。

```jsonc
{ "case_id": "…", "task": "解析这份 PDF", "output_contract": { "required_files": [...] } }
```

## 输出契约

| 文件 | 内容 |
|---|---|
| `document.json` | `pages[].blocks[]`（id/page/kind/order/text），`sections[]`，`tables[]`，`warnings[]` |
| `document.md` | 阅读顺序的 Markdown；页眉页脚已剔除 |
| `tables/*.md` | 表格转 Markdown（行列对齐） |
| `run.log` | 运行参数与统计（页数、块数、表格数、方法、警告） |

`kind` 取值：`heading` / `para` / `caption` / `table` / `formula` / `reference` / `footer`。

## 方法（三个可验证的点）

1. **文字层提取**：`pdftotext -layout` → `pypdf` → `PyMuPDF` → 内置内容流解析（保留坐标）。
   方法记录在 `document.json.method`，便于判断保真度。
2. **双栏阅读顺序**：统计「大间距结束后紧接着有字」的列位置，出现最多的那一列即右栏起点；
   左侧顶到该列的算通栏（标题/页眉），否则按左右栏拆开，输出顺序为
   **通栏顶部 → 左栏 → 右栏 → 通栏底部**。
3. **结构识别**：编号标题/常见章节名 → `heading`；`Fig./Table/图/表` 开头 → `caption`；
   连续多行、列数一致的空白分隔 → `table`；页码/页眉 → `footer`（不进正文）。

## 自检

```bash
$PY "$SKILL/scripts/parse_pdf.py" --input <pdf> --out results
# 退出码：0 成功；3 没有 PDF；4 没有文字层（需 OCR）
```

看三件事：`pages` 是否等于 PDF 页数、`warnings` 是否为空、`document.md` 里左右栏是否成段。

## 异常处理

| 情形 | 识别 | 处置 |
|---|---|---|
| 扫描件无文字层 | 退出码 4，`warnings` 提示 | 先 OCR 再解析；不要用猜测补文字 |
| 双栏仍串行 | `document.md` 里一行出现两栏内容 | 检查 `pages[].gutter`；把 `--max-pages` 调小逐页看 |
| 表格变正文 | `tables` 为空但明显有表 | 表格用空白对齐时才能识别；可先转 HTML/CSV |
| 页眉页脚混入 | `footer` 块出现在正文 | 规则未覆盖时在 `warnings` 标注并手工剔除 |
| 加密/损坏 PDF | 提取为空 | 报告 `status=failed`，说明原因 |

## 依赖

Python 3.8+，仅标准库；PDF 优先 `pdftotext`（poppler），否则 `pypdf`/`PyMuPDF`，
都没有时用内置内容流解析（只对未加密、非 CID 字体有效）。

## 文件

```
SKILL.md  README.md
scripts/parse_pdf.py
references/reading-order.md  references/structure.md  references/failure-and-recovery.md
templates/result.schema.json  templates/case.example.json  templates/prompts.md
src/reproduce.py            # 评测入口：/input → execution/results
execution/run.log           # 一次真实运行的日志
execution/results/          # 该次运行的产物（document.json / document.md / tables）
characterization.json       # 与"理想解析"的偏差、失效模式、敏感性
arm_manifest.json           # ARM 清单
trace/trace.jsonl           # 运行轨迹（typed steps）
examples/make_demo_pdf.py   # 生成双栏演示 PDF（文本脚本，不含二进制）
```

## 版本

`1.0.0`。
