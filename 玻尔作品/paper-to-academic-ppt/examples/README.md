# 最小调用示例（示意输出，明确为示例）

本目录的 `sample_paper.pdf` 是**确定性生成的合成单栏论文**，仅用于自表征与接口演示；
正式测试案例、白板与评测结果由平台提供，此处内容不是任何正式案例的答案。

## 输入

- `examples/sample_paper.pdf`：合成论文（3 页，含标题/摘要/关键词/引言/图/方法/表/结果/结论/参考文献）。
- 生成：`python scripts/generate_sample_paper.py`（同时写出 `sample_paper_gt.json`）。
- `examples/deck_plan.example.json`：12 页 deck 计划示例（主线 + 页级主张 + 图表引用 + 讲稿 + 证据）。

## 完整调用（一键）

```bash
python src/reproduce.py --self-test
```

等价于依次执行：生成样例 → `pdf_parse.py`（30+ 块、页码/bbox 证据）→ `extract_media.py`（图/表裁剪 PNG）→ `pptxgen.py`（12 页 deck.pptx，含讲稿与图片）→ `render.py`（LibreOffice 渲染，本地无 soffice 时如实跳过）→ `build_result.py`（result.json）→ `selfcheck.py`。

## 示意输出（真实运行产物见 execution/results/）

- `execution/results/deck.pptx`：12 页可编辑演示（封面 / 章节过渡 / 内容页 / 结论页）。
- `execution/results/media/media_01.png`：Figure 1 裁剪（`heuristic_crop`）。
- `execution/results/media/media_02.png`：Table 1 裁剪（`heuristic_crop`）。
- `execution/results/media/media_map.json`：每张裁剪的页码、bbox、题注与置信标注。
- `execution/results/result.json`：case_id + output_contract 全字段 + 证据映射 + 不确定性 + changelog。

## 自检结果（本合成样例，真实运行）

```
selfcheck: PASS — 5 pass, 1 warn, 0 fail
  ok: pptx opens (zip/xml/rels valid)
  ok: slide count 12 within budget 12
  ok: every content slide carries evidence
  ok: every slide has speaker notes
  ok: evidence quotes trace to extracted text
  warn: render not produced: office-renderer (soffice) not available   # 平台运行时提供
```

渲染预览在平台 `office-renderer`（LibreOffice）可用时自动产生，本地无 soffice 时如实标注并跳过。
