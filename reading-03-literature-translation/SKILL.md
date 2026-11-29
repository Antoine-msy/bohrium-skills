---
name: weekly-skill
description: Translate a research paper paragraph by paragraph into a bilingual, verifiable draft. Extract stable paragraph units, lock a glossary, translate with the glossary enforced, then check that numbers/units, citations, figure numbers, formulas, negation and paragraph numbering survived. 文献翻译：段落级双语对照、术语表锁定、数字与引用不丢、公式原样保留、逐段可回指原文。用于 翻译文献、论文翻译、双语对照、术语统一、译文核验。
---

# 文献翻译（Paragraph-level bilingual translation）

交付的是**段落级双语对照**，不是一段通顺的意译：

```text
bilingual.md     P1..Pn：原文 / 译文 逐段对应，可按段号回看
translation.md   仅译文（标题、正文、题注保留层级）
glossary.md      术语表：原文术语 → 锁定译名 → 禁用变体
issues.md        核验未通过项与需人工确认项
result.json      case_id / status / counts / 契约字段
```

四条标准对应四个可判定的问题：
**段落全**（每段恰好一条译文）、**术语稳**（锁定译名全篇生效）、
**关系准**（数字/单位/引用/图表编号/公式/否定不变）、**可核验**（段号可回指原文）。

## 何时使用

- 「翻译这篇文献」「把它译成中文」「双语对照」「逐段翻译」
- 「术语统一」「同一个词前后译法不一样」
- 「译文核验」「数字/引用有没有翻错」
- 长文跨页、跨栏、带公式与图注的论文

English triggers — **translate this paper, bilingual translation, paragraph alignment,
terminology consistency, check the translation against the source**.

**不适用**：纯语言润色（同一语言的改写）；需要联网查证术语的权威译法。

## 流程（4 步，预算内优先保证覆盖）

```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY=python3

# 1) 切段：P1..Pn + 术语候选（段落数会打印出来，>120 段时按下面"预算分配"处理）
$PY "$SKILL/scripts/extract.py" --input /input --work /app/work --scaffold

# 2) 建术语表 work/glossary.csv（source_term → target_term，variants 为禁用写法）
#    只收前 2 个章节里重复出现的名词短语；拿不准的留空

# 3) 逐段翻译，写入 work/translations.jsonl（一行 {id,text}）
#    批处理：每次调用翻 8–12 段，写一个块；全文 ≤60 段时 5–8 次调用即可覆盖
#    数字、单位、[n] 引用、Fig./图 编号、公式块原样保留；术语按 glossary 执行

# 4) 核验 + 装配
$PY "$SKILL/scripts/verify.py" --work /app/work
$PY "$SKILL/scripts/emit.py"  --work /app/work --out /app/output
$PY "$SKILL/scripts/verify.py" --work /app/work --out /app/output --final
```

### 预算分配（900 秒 / 64 次请求）

**覆盖率优先**：先把每一段都译出来，再谈打磨。顺序固定：

1. 标题 + 摘要 + 正文各段（按 P1..Pn 顺序，不漏）；
2. 图表题注；
3. 公式与参考文献原样搬移（几乎不花预算）；
4. 还有余量才回头润色前 3 段。

段落数 > 120 时：按 P1..Pn 连续翻，翻到预算用尽为止，剩下未译的段**必须**在
`manual_confirm.md` 列出段号区间，并在 `issues.md` 标注——"未译"要可见，不能静默截断。

## 输入契约

`/input/case.json` + `/input/task.md` + 原文（`.md/.txt/.tex/.pdf`）。

```jsonc
{
  "case_id": "…",
  "source_language": "en", "target_language": "zh",
  "output_contract": { "required_fields": [...], "required_files": [...] }
}
```

原文语言自动判定；英文原文译中文，中文原文译英文（可在 `case.json` 覆盖）。

**PDF 输入**：`pdftotext -layout`（保栏距）→ `pdfplumber`（版面文本）→ `pypdf` → 内置坐标解析；
双栏按栏缝还原「通栏 → 左栏 → 右栏」，行按句合并成段，页眉页脚剔除。每个段落带原文页码，
`bilingual.md` 里显示为「P12 ｜ 正文，原文 p.3」，可直接回原文核对。
（工具链选择参考 anthropics/skills 的 pdf 技能；本 Skill 自带实现，不依赖该技能被安装。）

## 输出契约

| 文件 | 内容 |
|---|---|
| `bilingual.md` | 段落级对照：`P12 ｜ 正文` + 原文 + 译文 |
| `translation.md` | 纯译文，保留标题/题注层级 |
| `glossary.md` | 术语表（含禁用变体） |
| `issues.md` | 核验未通过/待确认项 |
| `result.json` | `case_id`+`status`+`counts`+契约字段+`sources`/`uncertainty` |
| `GITHUB_URL.txt` | 若输入或工作区提供，则原样复制到输出根目录 |

## 四道门（脚本实际校验的）

**门 1 · 段落全**（`references/segmentation.md`）
`extract.py` 按空行切段，标题/题注/公式/参考文献各自成类，段号 `P1..Pn` 固定。
`verify.py` 要求每段**恰好一条**译文：缺段 `unit_missing`、多段 `tr_unknown_id`、
重复 `tr_dup`、空译 `empty_translation`、过短 `short_translation`（<原文 25%）。

**门 2 · 术语稳**（`references/glossary.md`）
`glossary.csv` 每行：`source_term → target_term`，`variants` 为**禁用写法**。
源词出现的每个段落，译文必须使用锁定译名（`term_not_applied`），禁用变体出现即 `term_variant`。
这比"提示里说一句统一术语"强：脚本逐段比对。

**门 3 · 关系准**（`references/verification.md`）
- 数字与单位：多重集必须一致（`number_mismatch`）；
- 引用标记 `[3]`、`(Smith, 2020)`：集合必须一致（`citation_mismatch`）；
- 图表/公式编号：只比数字（`Figure 1` ↔ `图 1` 合法，编号必须相同，`xref_mismatch`）；
- 公式块：必须**原样出现**在译文里（`formula_lost`）；
- 否定：原文有否定而译文没有 → `negation_maybe_lost`（警告，人工判断）。

**门 4 · 可核验**（`references/translation-style.md`）
`bilingual.md` 每段带段号，可直接回原文；`issues.md` 列出所有未通过项；
译文里出现 30+ 字符英文连续片段 → `untranslated_run`（漏译信号）。

## 自检

```bash
python3 "$SKILL/scripts/verify.py" --work /app/work --out /app/output --final
```

退出码 `0` 通过、`1` 有 error；`warn` 逐条判断并写进 `manual_confirm.md`。

## 异常处理

| 情形 | 处理 |
|---|---|
| PDF 无文字层（扫描件） | `extract.py` 报原文为空 → 先 OCR；仍失败则 `status=failed` |
| 公式/表格是图片 | 无法保留公式块 → 该段 `kind=para`，译文中插入 `[公式见图 X]` 并记确认项 |
| 跨页/跨栏断句 | 段号以空行为界；断句处保留原样，不擅自拼接 |
| 术语无权威译法 | 术语表留空该条，译文用「原文（译名）」并记 `manual_confirm` |
| 参考文献不译 | `reference` 类段落原样保留（数字/编号仍需一致） |
| 中英混排原文 | 按段判定语言，逐段翻译，不整篇机翻 |
| 时间不够 | 先保证 `bilingual.md` 覆盖全部段落，再补 `issues.md` |

## 依赖

Python 3.8+，仅标准库。PDF：`pdftotext` → `pypdf` → `PyMuPDF`。

## 文件

```
SKILL.md
README.md
references/   segmentation / glossary / verification / translation-style / failure-and-recovery
templates/    glossary.csv / translations.example.md / result.schema.json / case.example.json / prompts.md
scripts/      extract.py / pdf_layout.py / verify.py / emit.py
examples/     demo-case（虚构输入）/ format-sample.md / walkthrough.md
```

## 版本

`1.0.0`。
