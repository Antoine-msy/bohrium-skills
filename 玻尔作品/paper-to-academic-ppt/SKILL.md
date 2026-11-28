---
name: paper-to-academic-ppt
description: "把一篇科研论文组织成可编辑、可核验、可讲解的学术 PPT。提取论文主线（问题/方法/结果/限制），设计页级主张与图表引用，按模板生成 .pptx（含讲稿/备注、页级证据映射），并用 LibreOffice 渲染真实 PDF/PNG 预览。触发：把论文转成 PPT / 学术汇报 / paper to slides / 论文转演示 / 组会汇报 / 答辩 PPT / make slides from this paper。"
---

# paper-to-academic-ppt — 论文转学术 PPT Skill

把固定论文或研究材料转成「主线成立、页序可讲、证据可回溯、可编辑并符合模板要求」的学术汇报 PPT。核心是**结构重写**，不是把段落切成行贴进页面。

六类要素（对应评分）：主线提取、页结构与信息分层、图表引用与证据保留、讲解逻辑与备注、模板约束与版面适配、导出渲染与可编辑性。

## 输入 / 输出

- 输入：`/input/case.json`（含 case_id 与 output_contract）、`/input/task.md`（受众、时长、页数上限、模板与交付约束）、材料 PDF（真实原文，无预提取答案层）、可选的模板 `.pptx` 或起始 deck。工具路径见 `environment/resources.yaml`。
- 输出（全部放 `/app/output/`）：
  - `deck.pptx`（可编辑演示文件，套用模板 master/layout/配色/页脚，逐页可改）
  - `deck.pdf` + `deck-*.png`（真实渲染预览，供复核与自检）
  - `result.json`（case_id + output_contract 全字段 + status/sources/uncertainty/changelog）
  - `evidence_map.json`（页级证据映射：每页 → 论文图/表/章节/页码 + 原文引用）

## 执行流程（按顺序，脚本优先以节省预算）

1. **读题**：读 `/input/case.json`、`/input/task.md`、`environment/resources.yaml`。确认受众、时长、页数上限、模板路径、交付字段。不要按文件名猜测内容。
2. **解析原文**（确定性、可复核）：
   ```
   python scripts/pdf_parse.py --pdf <材料PDF> --out /app/work/parse --case-id <case_id>
   ```
   得到带页码/bbox/栏位/类型的块树、表格 CSV、参考文献与页眉页脚分离结果。这是全部证据的来源。
3. **抽取图表图像**（best-effort，供页面引用）：
   ```
   python scripts/extract_media.py --structured /app/work/parse/structured/<case_id>.json \
       --pdf <材料PDF> --out /app/work/media
   ```
   得到 `media_map.json`（每张图/表：页码、bbox、题注、裁剪 PNG、`heuristic_crop` 置信标注）。
4. **提取主线并设计页结构**（本 Skill 的核心推理步骤，由 Agent 完成）：
   - 从块树读摘要、章节标题、方法/结果/讨论段落，提炼「研究问题 → 核心做法 → 关键证据 → 结论与限制」的叙事主线；**主线要忠于论文自身贡献，不按段落顺序搬运**。
   - 把主线切成页级主张：一页一个主张；每页 3–5 条短语级要点（不是长句）；控制信息密度。
   - 为每页绑定证据：论文里的图/表/公式/章节/页码 + 原文短引用（必须来自第 2 步的提取文本，不得改写事实、不得编造编号）。
   - 为每页写讲稿备注：过渡句、强调点、被提问时的补充证据；**不重复页面文字**。
   - 遵守 task.md 的页数上限；超出时合并弱相关页或降级为备注。
   - 把结果写成 `deck_plan.json`（结构见下）。
5. **生成可编辑演示**：
   ```
   python scripts/pptxgen.py --plan /app/work/deck_plan.json --out /app/output/deck.pptx \
       [--template <模板.pptx>]
   ```
   有模板时复用其 `slideMasters/slideLayouts/theme/media`（配色、字体、页脚不丢）；无模板时用内置学术主题。幻灯片上的长标题、大表格、多图并列按下面「版面规则」处理。
6. **渲染并自检**：
   ```
   python scripts/render.py --pptx /app/output/deck.pptx --out /app/output/render
   python scripts/selfcheck.py --pptx /app/output/deck.pptx --plan /app/work/deck_plan.json \
       --render /app/output/render/render_report.json --structured <structured json>
   ```
   用 `pdf-render-tool` 查看 `deck-*.png`，逐页核对：文字是否溢出、图片是否错位、页脚是否保留、字号是否可读；发现问题改 `deck_plan.json` 重跑，**不要手改 pptx**。
7. **装配结果**：
   ```
   python scripts/build_result.py --case /input/case.json --task /input/task.md \
       --plan /app/work/deck_plan.json --pptx /app/output/deck.pptx \
       --render /app/output/render/render_report.json --media /app/work/media/media_map.json \
       --structured <structured json> --out /app/output/result.json
   ```
   build_result.py 已填机械可答字段；`not_answered` 中留空的 output_contract 字段由 Agent 依据已生成产物补齐；仍无法判断的写入 `uncertainty`，说明原因。**先保存部分成果，再增量改进**。

## deck_plan.json 结构

```json
{
  "meta": {
    "title": "论文题目", "author": "作者", "source": "paper.pdf",
    "audience": "组会 12 分钟", "duration_min": 12, "max_slides": 12,
    "mainline": ["问题：...", "方法：...", "关键结果：...", "限制：..."]
  },
  "slides": [
    {
      "kind": "title|section|content|two_content|conclusion",
      "title": "一页一个主张",
      "bullets": ["短语要点，不是整句", "..."],
      "image": "media/media_01.png",          // 可选，指向 extract_media 产物
      "image_caption": "Fig. 3 (page 6)",
      "notes": ["过渡/强调/备用证据，不重复页面文字"],
      "evidence": [
        {"page": 6, "kind": "figure", "ref": "Fig. 3", "label": "Fig. 3 caption...", "quote": "原文短引用"}
      ]
    }
  ]
}
```

- `kind=title` 用封面；`kind=section` 用章节过渡页；正文页用 `content`；双栏对比用 `two_content`（`right_bullets`）；`conclusion` 用结论页。
- 每页 `evidence` 至少一条（封面/章节页除外）；`quote` 必须能在第 2 步提取文本中逐字找到。

## 版面规则（模板约束与适配）

- 套模板：优先 `--template`；模板缺 title/content 版式时退到内置主题并在 `uncertainty` 说明。
- 长标题：截断到 90 字符内，完整标题放备注；不自动缩字号到 14pt 以下。
- 大表格：优先放 `image`（extract_media 裁剪图）而不是逐格贴文本；表格来源页写进 evidence。
- 多图并列：用 `two_content` 或拆成多页，单页最多 2 张图，图下标注原编号。
- 字体：优先用 `font-discovery` 查可用 CJK 字体；备注里记录所用字体，渲染后核对无缺字。

## 证据与诚实红线

- 关键结论回到原文：每页 evidence 带页码 + block ref + 引用；数值、单位、方法名、图编号不得改写。
- 示意图当示意图、实验数据当实验数据：不得把示意图说成实验数据、把他人结果说成本文结果。
- 读不出/不确定/材料冲突 → 写入 `uncertainty` 或 `not_answered` 并说明，**不猜补**。
- 渲染失败 → 在 result.json 的 render 与 uncertainty 中写明真实原因，仍交付源文件与 evidence_map。
- 预算 64 次模型请求 / 900 秒：机械工作全部走脚本，模型只做主线与页结构推理；先存再改。

## 异常处理阶梯

- 扫描件无文字层：先用 `ocr-tool`（tesseract，chi_sim+eng）出文字层，再走第 2 步；OCR 结果在 evidence.method 标注 `ocr`。
- 加密 PDF：`pdf_parse.py` 退出码 2/3 时报告原因，不强行生成；交付 `not_answered` + 说明。
- 无模板：用内置学术主题；无 `office-renderer`：跳过渲染，result.json 明确 `render: 未产生`，源文件仍交付。
- 公式为图片 / 图表无法提取：页面上用文字引用其编号与页码，不伪造图像；`extract_media` 失败时 `media_map` 标注 `crop_failed`。
- 页数超限：优先合并/降级，其次在 `uncertainty` 记录未纳入页。
- 重复运行确定性：解析与生成脚本是确定性算法；主线推理由 Agent 完成，`deck_plan.json` 随结果保留以便复现。

## 最小示例

见 `examples/README.md`（合成论文 → deck_plan.json → deck.pptx + evidence_map + 渲染预览的完整调用；示例产物明确标注为示例，非正式案例答案）。
