# BUCT Playground 阅读赛作品集

本仓库收录「玻尔产品周赛 · 北化分站赛第一期」**阅读类**赛题（带 GitHub 5 分附加分）的参赛作品。
每个子目录都是一个**独立可用的 Skill**：把目录放进 Harness 的 skills 目录即可被 Agent 调用。

## 作品清单

| 赛题 | 目录 | 一句话说明 | 入口 |
|---|---|---|---|
| 阅读03｜文献翻译 | [`reading-03-literature-translation/`](reading-03-literature-translation/) | 段落级双语对照翻译：版面感知切段、术语表锁定、数字/引用/公式守恒核验 | `SKILL.md` |
| 阅读01｜文献文档解析 | [`reading-01-pdf-structure-parsing/`](reading-01-pdf-structure-parsing/) | PDF 结构化解析：双栏阅读顺序还原、页眉页脚剔除、章节/表格/题注识别 | `SKILL.md` |

> 阅读10 / 阅读14 / 阅读15 的作品暂未收录，后续补充。

## 怎么用

```bash
# 1) 把某个作品目录拷到 Harness 的 skills 目录（用户级为 ~/.dsh/skills）
cp -r reading-03-literature-translation ~/.dsh/skills/

# 2) 在会话里让它自己触发，或显式调用
#    例如「把这篇 PDF 翻成中文，输出双语对照」
```

每个作品目录内都有自己的 `README.md`（安装、依赖、调用、限制、维护）与 `SKILL.md`（Agent 入口）。

## 目录约定

```
reading-XX-name/
├── SKILL.md          # Agent 入口：YAML frontmatter(name/description) + 调用流程
├── README.md         # 人类使用说明：依赖、步骤、示例、限制
├── scripts/          # 确定性脚本（仅标准库）
├── references/       # 方法细则（判定规则、失败处理）
├── templates/        # 表头/schema/提示词
└── examples/         # 虚构示例输入与格式样例（不冒充正式案例结果）
```

`reading-01-pdf-structure-parsing/` 另有 `src/reproduce.py`、`execution/`、`characterization.json`、
`arm_manifest.json`、`trace/`：这是平台按 ARM 约定验收时需要的**运行产物**（一次真实运行的结果）。

## 设计原则

1. **可核验**：每个结论都能回到原文的页码/段号/引文，而不是"看起来像"。
2. **确定性优先**：切分、编号、守恒检查交给脚本；模型只做需要判断的部分。
3. **诚实降级**：读不出、译不出、不确定的内容显式标注，不猜、不补。

## 许可

MIT，见 [LICENSE](LICENSE)。示例材料均为虚构演示，不对应任何真实论文。
