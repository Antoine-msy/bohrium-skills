# paper-to-academic-ppt — 论文转学术 PPT Skill（产品周赛·文献文档解析）

把固定论文或研究材料组织成**主线成立、页序可讲、证据可回溯、可编辑并符合模板要求**的学术汇报 PPT。核心是结构重写，不是把段落切成行贴进页面。

## 作品公开链接（GitHub）

- 仓库：https://github.com/Imbad0202/academic-research-skills
- 本作品入口：本提交目录根 `SKILL.md`（与 `GITHUB_URL.txt` 一致）

## 目录

| 路径 | 内容 |
|-|-|
| `SKILL.md` | Skill 本体（触发条件、六类要素工作流、异常处理、deck 计划结构） |
| `scripts/pdf_parse.py` | 原文解析引擎：词级 bbox、单/双栏阅读顺序、章节/题注/表格/公式/参考文献，全部带页码证据 |
| `scripts/extract_media.py` | 按题注定位并裁剪论文中的图/表区域为 PNG（heuristic，含置信标注） |
| `scripts/pptxgen.py` | **零依赖**可编辑 `.pptx` 生成器（zipfile + ElementTree），复用模板 master/layout/theme，含讲稿备注 |
| `scripts/render.py` | LibreOffice（office-renderer）渲染 PDF/PNG 预览 |
| `scripts/build_result.py` | 装配 `/app/output/result.json`（output_contract 全字段 + 证据映射 + 不确定性） |
| `scripts/selfcheck.py` | 交付前自检（pptx 完整性、页数上限、证据/备注完备、引用可回溯） |
| `src/reproduce.py` | 入口：`--self-test` 一键复现自表征全流程 |
| `examples/` | 合成样例论文、deck 计划示例、最小调用示例（均标注为示例） |
| `execution/` | 真实自表征运行日志与产物（非正式案例结果） |

## 依赖与版本

- Python ≥ 3.9，**生成器仅用标准库**（zipfile、xml.etree），无需 pip 安装。
- 必需外部工具（由平台运行时 `environment/resources.yaml` 提供）：`pdftotext`/`pdftoppm`（pdf-text-tool）、`soffice`（office-renderer，渲染预览用）、可选 `tesseract`（ocr-tool，扫描件兜底）。
- 版本：v1.0.0；运行记录见 `execution/run.log`。

## 调用方式

平台运行（Harbor 约定，Agent 按 SKILL.md 执行，材料在 `/input`、产物在 `/app/output`）：

```
python scripts/pdf_parse.py --pdf <材料PDF> --out /app/work/parse --case-id <case_id>
python scripts/extract_media.py --structured /app/work/parse/structured/<case_id>.json \
    --pdf <材料PDF> --out /app/work/media
# Agent 提炼主线、设计页结构，写 /app/work/deck_plan.json
python scripts/pptxgen.py --plan /app/work/deck_plan.json --out /app/output/deck.pptx [--template <模板.pptx>]
python scripts/render.py --pptx /app/output/deck.pptx --out /app/output/render
python scripts/selfcheck.py --pptx /app/output/deck.pptx --plan /app/work/deck_plan.json \
    --render /app/output/render/render_report.json --structured <structured json>
python scripts/build_result.py --case /input/case.json --task /input/task.md --plan ... \
    --pptx /app/output/deck.pptx --render ... --media ... --structured ... --out /app/output/result.json
```

本地复现自表征（评审一键验证）：

```
python src/reproduce.py --self-test
```

## 输入输出

- 输入：`case.json`（case_id + output_contract）、`task.md`（受众/时长/页数/模板约束）、材料 PDF、可选模板 `.pptx`。
- 输出：`deck.pptx`（可编辑演示）、`deck.pdf`+`deck-*.png`（真实渲染预览）、`result.json`（case_id + output_contract 全字段 + status/sources/uncertainty/changelog）、`evidence_map.json`（页级证据映射：每页 → 论文图/表/章节/页码 + 原文引用）。

## 方法要点

1. **证据骨架**：先做确定性解析（页码/bbox/栏位/类型），主线与页结构推理只建立在提取文本之上；每页引用必须能在提取文本中逐字找到。
2. **结构重写**：主线 = 问题→方法→关键证据→结论与限制；一页一主张，短语级要点，讲稿备注与页面文字分离（不重复）。
3. **模板适配**：优先复用模板 `slideMasters/slideLayouts/theme/media`；缺模板用内置学术主题；长标题/大表格/多图并列按 SKILL.md 的版面规则处理。
4. **渲染核验**：LibreOffice 渲染后逐页核对溢出/错位/缺字，改 `deck_plan.json` 重跑而非手改 pptx。
5. **诚实标注**：图/表裁剪为 heuristic（置信标注）；渲染失败、材料冲突、无法判断均如实写入，不猜补。

## 适用范围与限制

- 适用：带文字层的科研 PDF（中英文、单/双栏、含图/表/公式/参考文献）；目标是学术汇报 PPT，不负责论文精读结论生成、科研绘图美化或写作润色。
- 限制：三栏以上版式未完全支持；图表裁剪为启发式（可能含相邻文字）；扫描件依赖 OCR 兜底；加密 PDF 无法解析（报告原因）。

## 最小示例

见 `examples/README.md`：合成论文 → `deck_plan.json` → 12 页 `deck.pptx` + 讲稿 + 证据映射 + 图/表裁剪的完整流程；示意输出明确标注为示例，非正式案例答案。
