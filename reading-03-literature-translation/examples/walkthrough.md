# 走一遍示例（虚构案例）

> **完全虚构**：这篇英文摘要与其中数值为演示而写，不对应任何真实研究。

## 1. 输入

```
examples/demo-case/
├── case.json                 # 英→中、要求术语统一、数字引用守恒
└── materials/
    └── paper.md              # 标题 + 3 段正文 + 图注 + 公式 + 2 条参考文献
```

## 2. 调用

```bash
python3 scripts/extract.py --input examples/demo-case --work ./work --scaffold
# 写 work/glossary.csv 与 work/translations.jsonl
python3 scripts/verify.py --work ./work
python3 scripts/emit.py   --work ./work --out ./out
python3 scripts/verify.py --work ./work --out ./out --final
```

本次运行的形状：

```
extract: units=8（heading 1 / para 3 / caption 1 / formula 1 / reference 2），en→zh
verify:  error=0 warn=0 => PASS
emit:    8/8 段已译，产出 bilingual.md / translation.md / glossary.md / issues.md / result.json
```

## 3. 输出片段

`out/bilingual.md`：

> ### P4 ｜ 正文
>
> **原文**：The SAC reached 12.3 mg/g at 1.2 V for AC-700, compared with 8.1 mg/g for AC-600 [3]. The difference was not significant at 1.4 V [4].
>
> **译文**：AC-700 在 1.2 V 下的 SAC 达到 12.3 mg/g，而 AC-600 为 8.1 mg/g [3]。在 1.4 V 下该差异不显著 [4]。

`12.3 mg/g`、`1.2 V`、`8.1 mg/g`、`1.4 V`、`[3]`、`[4]` 全部原样；否定 `not significant` 译成「不显著」。

`out/glossary.md` 四行术语，`variants` 列写明禁用写法（如「电容去盐」「介孔比例」）。

## 4. 示例演示了哪四道门

1. **段落全**：8 段对应 8 条译文，标题/图注/公式/参考文献各自成段。
2. **术语稳**：`Capacitive deionization (CDI)` → 「电容去离子（CDI）」，写别的译法会被 `term_variant` 拦住。
3. **关系准**：数字多重集一致、引用 `[3][4]` 保留、`Figure 1` ↔ `图 1` 编号一致、公式块逐字存在。
4. **可核验**：每段带 `P#`，`issues.md` 汇总所有待判断项。

## 5. 想自己试一下

把 `examples/demo-case/` 复制一份，故意把 P4 译文里的 `12.3 mg/g` 改成 `12 mg/g`，再跑：

```bash
python3 scripts/extract.py --input /tmp/demo --work /tmp/work --scaffold
python3 scripts/verify.py --work /tmp/work
# → number_mismatch：P4 数字/单位不一致：原文 [...]，译文丢失 12.3 mg/g
```

这条防线就是本 Skill 的立身之本：**译得顺不顺是模型的事，数字不许变是脚本的事。**
