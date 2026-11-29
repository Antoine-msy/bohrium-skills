# translations.jsonl 记录示例（示意）

> 实际文件是 `work/translations.jsonl`：一行一条 `{"id":"P1","text":"…"}`。
> 段号必须与 `units.json` 一一对应，不合并、不拆分、不漏段。

```json
{"id":"P1","text":"# 介孔工程化碳电极：面向电容去离子"}
{"id":"P2","text":"电容去离子（CDI）通过在多孔碳电极的双电层中存储离子实现脱盐。盐吸附容量（SAC）同时取决于比表面积与介孔占比，而这两个参数在活化过程中通常一起变化。"}
{"id":"P5","text":"图 1. AC-600 与 AC-700 在 77 K 下的氮气吸附等温线。"}
{"id":"P6","text":"$$ \\mathrm{SAC} = \\frac{(C_0 - C_t)\\,V}{m} $$"}
```

字段：

| 字段 | 含义 |
|---|---|
| `id` | 段号，与 units.json 一致 |
| `text` | 译文；`formula`/`reference` 类段落原样复制 |
| `note` | 可选：译法依据、跨页接续说明 |
