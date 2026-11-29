# 文献文档解析 · 使用说明

把研究论文 PDF 解析成**可回指原文**的结构化文档：双栏阅读顺序还原、页眉页脚剔除、
章节层级、表格与题注、公式位置。输出 `document.json`（带页码与块号）+ `document.md`。

## 1. 安装

```
<skills-root>/weekly-skill/
├── SKILL.md  README.md
├── scripts/parse_pdf.py
├── references/  templates/
├── src/reproduce.py
├── results/{run.log,document.json,document.md,tables/}
├── characterization.json  arm_manifest.json  trace/trace.jsonl
└── examples/make_demo_pdf.py
```

依赖：Python 3.8+（仅标准库）。PDF 优先 `pdftotext`（poppler），否则 `pypdf`/`PyMuPDF`，
都没有时用内置内容流解析（保留坐标，可还原双栏顺序）。

## 2. 快速开始

```bash
python3 scripts/parse_pdf.py --input paper.pdf --out results
# 或
python3 src/reproduce.py --input /input --out results
```

## 3. 输出

| 文件 | 内容 |
|---|---|
| `document.json` | `pages[].blocks[]`：`id/page/kind/order/text`；`sections[]`、`tables[]`、`warnings[]`、`method` |
| `document.md` | 按阅读顺序；标题 `##`，题注斜体，表格 Markdown；页眉页脚已剔除 |
| `tables/tN.md` | 每张表 |

`kind`：`heading` / `para` / `caption` / `table` / `formula` / `reference` / `footer`。

## 4. 三个可验证的点

1. **阅读顺序**：统计「大间距结束后有字」的列位置，取出现最多者为右栏起点；
   左侧顶到该列的算通栏，否则拆左右栏，顺序为 **通栏顶部 → 左栏 → 右栏 → 通栏底部**。
2. **页眉页脚**：页码/`Page n` 模式识别为 `footer`，不进正文。
3. **可回溯**：每块带 `page` 与 `order`，表格另带 `table` id。

## 5. 增益怎么验证（协议）

| 变量 | 要求 |
|---|---|
| PDF | 同一份文件 |
| 预算 | 相同解释器与依赖 |
| 评分 | 按"提得全/排得对/拆得清/核得回"四维人工核对 |

指标：页覆盖率、块数、双栏串行率（人工抽 3 页）、表格识别数、页眉页脚混入率。

## 6. 限制

- 不内置 OCR：扫描件返回空结果并警告；
- 表格仅识别空白对齐的简单表；合并单元格/跨页续表不处理；
- 三栏以上或栏宽不一致时可能失效（`pages[].gutter` 可复核）；
- 不判断内容语义，只还原结构与文字。

## 7. 示例

`examples/make_demo_pdf.py` 生成一份两栏演示 PDF（纯文本脚本，不含二进制），
`results/run.log` 与 `results/` 是该演示的真实运行产物。

## 8. 维护

版本 `1.0.0`。扩展：新增版式规则改 `scripts/parse_pdf.py` 的 `detect_gutter`/`classify`，
并在 `references/reading-order.md` 登记；新增输出字段同步 `document.json` 与 README。
