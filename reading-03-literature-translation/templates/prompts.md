# 阶段提示词（Stage prompts）

翻译任务的关键是"逐段、可核对"。一步一个产物，立刻落盘。

---

## P0 · 读契约

```
读 {{/input/case.json}} 与 {{/input/task.md}}，回答 5 行：
1) 原文语言与目标语言；2) 需要翻译的范围（全文/指定章节/摘要）；3) 术语与格式要求；
4) output_contract 字段与文件；5) 不译的内容（公式、参考文献、变量名）。
缺失项给默认值并说明。
```

## P1 · 切段核对

```
运行 extract.py --scaffold，读 units.json：
- 段落数、各类别数量（heading/para/caption/formula/reference）
- 抽查 P1、中间一段、最后一段，确认切分没有把一句话拆断或把两段合并
- 若 PDF 有跨页断句，记下段号，译文中补全语义并在 note 标注
不要在切分没确认前开始翻译。
```

## P2 · 术语表

```
写 work/glossary.csv：term_id, source_term, target_term, variants, note
- 只收会重复出现、且有译法分歧的名词短语与缩写；
- target_term 是锁定译名，译文必须使用；
- variants 是禁用写法（分号分隔），用来抓另一种译法；
- 拿不准的译名留空，译文中写「原文（试译：…）」并记 manual_confirm。
```

## P3 · 逐段翻译

```
逐段写 work/translations.jsonl，一行 {"id":"P12","text":"…"}。规则：
- 段落数、段号与 units.json 完全一致，不合并、不拆分、不漏；
- 数字、单位、[n] 引用、Fig./图 编号、公式块原样保留；
- 术语严格按 glossary.csv；缩写首次出现给全称；
- 否定、限定、因果、让步关系照原文译出；
- reference 类段落原样复制，不译。
```

## P4 · 核验与定点修

```
运行 verify.py，按 code 处理：
- unit_missing / empty_translation：补译该段；
- number_mismatch / citation_mismatch / formula_lost：改译文，别改原文；
- term_not_applied / term_variant：用锁定译名替换；
- negation_maybe_lost：回原文重读该句；
- untranslated_run：确认是漏译还是专名。
每修一类重跑一次，只报告 error 数变化。
```

## P5 · 装配与终检

```
运行 emit.py --out /app/output，再跑 verify.py --final。
检查 bilingual.md：随机挑 3 段，只看段号能否在原文里找到对应段落。
检查 result.json：status 是否与实际相符；未译段落是否写进 uncertainties。
```

---

## 反提示（明确禁止）

```
不要：漏段、合并段落、改写数字/单位/引用编号、翻译公式、
      把"可能"译成"必然"、把否定译丢、在未译处留空白不标注、
      用"概述"代替逐段翻译。
```
