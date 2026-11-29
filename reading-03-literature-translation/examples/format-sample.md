# 输出格式样例（示意）

> **这不是运行结果，也不是正式案例答案。** 仅示意 `emit.py` 产出文件的结构；
> 材料来自 `examples/demo-case/` 的虚构输入，真实运行请按 `walkthrough.md` 执行。

## `bilingual.md`（段落级对照）

```markdown
# 双语对照（段落级）

> 段号 P1..Pn 与原文一一对应；可据段号回到原文核对。

### P2 ｜ 正文

**原文**：Capacitive deionization (CDI) stores ions in the electrical double layer of porous carbon electrodes. …

**译文**：电容去离子（CDI）通过在多孔碳电极的双电层中存储离子实现脱盐。…

### P5 ｜ 题注

**原文**：Figure 1. Nitrogen adsorption isotherms of AC-600 and AC-700 at 77 K.

**译文**：图 1. AC-600 与 AC-700 在 77 K 下的氮气吸附等温线。
```

## `translation.md`（纯译文）

```markdown
## 介孔工程化碳电极：面向电容去离子

电容去离子（CDI）通过在多孔碳电极的双电层中存储离子实现脱盐。……

$$ \mathrm{SAC} = \frac{(C_0 - C_t)\,V}{m} $$
```

## `glossary.md`

| 编号 | 原文术语 | 锁定译名 | 禁用变体 | 备注 |
|---|---|---|---|---|
| T1 | Capacitive deionization (CDI) | 电容去离子（CDI） | 电容去盐 | 首次出现给全称与缩写 |

## `issues.md`

```text
# 核验问题与需人工确认项

## 自动核验未通过/待判断
- [negation_maybe_lost] P4 原文含否定，译文未见否定词

## 作者确认
- 表 1 在原文中为图片，表头未译
```

## `result.json`（骨架）

```json
{
  "case_id": "<与输入一致>",
  "status": "success | partial | failed",
  "deliverables": { "bilingual": "bilingual.md", "translation": "translation.md" },
  "counts": { "units": 0, "translated": 0, "headings": 0, "captions": 0, "formulas": 0 },
  "checks": { "errors": 0, "warnings": 0, "passed": true, "report": "issues.md" }
}
```

`checks` 的数值只来自本次运行的 `verify_report.json`；本样例不承诺任何具体分数。
