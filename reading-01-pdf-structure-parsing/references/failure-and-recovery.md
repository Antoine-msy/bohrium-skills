# 异常与降级

| 现象 | 识别 | 处置 |
|---|---|---|
| 扫描件无文字层 | 退出码 4，`pages=[]`，`warnings` 含 OCR 提示 | 先 OCR；不要把图片内容猜成文字 |
| CID 字体乱码 | 文字层取出但是字形码 | 安装 poppler 用 `pdftotext` 重试；仍失败则标注不可读页 |
| 加密 PDF | 提取为空且无报错 | 报 `status=failed`，说明需解密 |
| 双栏仍串行 | `document.md` 一行含两栏内容 | 看 `pages[].gutter`；若为 null 说明栏缝未检出，调小 `--max-pages` 逐页排查 |
| 三栏版式 | 只检出 1 个栏缝 | 本版不支持；在 `warnings` 标注，人工处理 |
| 表格变正文 | `tables=[]` 但明显有表 | 空白未对齐或含合并单元格；改用专用表格工具，不猜结构 |
| 页眉页脚混入 | `footer` 规则未覆盖 | 在 `warnings` 标注，人工剔除；规则可扩展 `FOOTER` |
| 页数超上限 | `--max-pages` 截断 | `warnings` 记录"只解析前 N 页" |

## 失败时的最小交付

- `document.json`：`pages=[]` 或部分页 + `warnings`
- `run.log`：方法、页数、警告、退出码
- 明确的 `status: failed/partial` 与原因
