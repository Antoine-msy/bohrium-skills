# 文献翻译 · 使用说明

一个**逐段可核对**的文献翻译 Skill：把原文切成 `P1..Pn`，用术语表锁定译名，
逐段产出译文，再用脚本核验数字、单位、引用、图表编号、公式与段号是否原样保留。

**为什么不是"整篇丢给模型翻"**：整篇翻译最常见的失败不是文笔，而是漏段、术语漂移、
数字被顺手改写、公式没搬过来。这些错误人眼很难逐条查，脚本一遍就能定位到段号。

---

## 1. 安装与放置

```
<skills-root>/weekly-skill/
├── SKILL.md
├── README.md
├── references/
├── templates/
├── scripts/
└── examples/
```

评测环境会装到 `/skills/weekly-skill`；其他环境放到 skills 目录或给出 `SKILL_DIR`。

**依赖**：Python 3.8+，仅标准库。PDF 需要 `pdftotext`（poppler）或 `pypdf`。
不联网、不调模型 API——翻译由 Agent 完成，脚本只负责切分与核验。

---

## 2. 快速开始

```bash
SKILL=/skills/weekly-skill
PY=python3

$PY "$SKILL/scripts/extract.py" --input /input --work /app/work --scaffold
# 建 work/glossary.csv；把译文逐段写进 work/translations.jsonl
$PY "$SKILL/scripts/verify.py" --work /app/work
$PY "$SKILL/scripts/emit.py"   --work /app/work --out /app/output
$PY "$SKILL/scripts/verify.py" --work /app/work --out /app/output --final
```

---

## 3. 文件

| 路径 | 作用 |
|---|---|
| `references/segmentation.md` | 切段规则、跨页跨栏、不译内容 |
| `references/glossary.md` | 术语表格式与执行机制 |
| `references/verification.md` | 数字/引用/公式/否定/漏译的判定 |
| `references/translation-style.md` | 学术译文风格与常见错误 |
| `references/failure-and-recovery.md` | 异常与降级 |
| `templates/glossary.csv` | 术语表表头 |
| `templates/translations.example.md` | 译文记录示例 |
| `templates/result.schema.json` | `result.json` schema |
| `templates/prompts.md` | 阶段提示词 |
| `scripts/extract.py` | 切段 + 术语候选 + 生成骨架 |
| `scripts/verify.py` | 段落/术语/数字/引用/公式/漏译核验 |
| `scripts/emit.py` | 双语对照、纯译文、术语表、问题清单、result.json |

---

## 4. 三个脚本各自拦什么

| 脚本 | 拦住的问题 |
|---|---|
| `extract.py` | 段落错位、公式被当正文、扫描件无文字层 |
| `verify.py` | 漏段、空译、术语未按表执行、数字/单位变化、引用丢失、公式丢失、否定丢失、整段未译 |
| `emit.py` | 双语对照片段缺段号、`result.json` 未镜像契约、`GITHUB_URL.txt` 未透传 |

核心不变式：**段落数 = 译文数；数字多重集一致；引用与图表编号一致；公式逐字存在。**

---

## 5. 增益怎么验证（协议，不是结论）

| 变量 | 要求 |
|---|---|
| 原文 | 同一篇、同一切分 |
| 术语表 | 同一份 glossary.csv |
| 预算 | 相同模型与轮次 |
| 评分 | 盲评 + 逐段核对 |

可统计：

- **段覆盖**：已译段 / 总段（应为 100%）；
- **术语一致率**：按术语表逐段检查的通过率；
- **事实保真**：数字/引用/图表编号一致率；
- **人工返修段数**：作者收到后仍需改的段数；
- **耗时**：从拿到原文到双语对照成品的时间。

---

## 6. 适用范围与限制

**语言**：英→中、中→英（按原文自动判定）。**学科**：不限，术语靠 `glossary.csv` 注入。
**格式**：`.md/.txt/.tex`；PDF 走 `pdftotext`/`pypdf`。

限制：

- 不联网查证术语权威译法；
- 公式只搬移不解析，符号语义需人工确认；
- 表格若为图片，表头无法翻译，会标注；
- 译文是否地道由模型决定，脚本只保证"可判定项"不错。

---

## 7. 示例（虚构）

`examples/demo-case/`：一篇英文摘要（标题 + 3 段 + 图注 + 公式 + 2 条参考文献），
输出形状见 `examples/format-sample.md`，走查见 `examples/walkthrough.md`。

---

## 8. 维护

- 版本 `1.0.0`，与 `result.json.runtime.skill_version` 一致。
- 扩展：新增检查改 `verify.py` 的 `check_*`，并在 `references/verification.md` 登记 code；
  新增语种改 `extract.py` 的 `lang_of` 与术语表格式。
