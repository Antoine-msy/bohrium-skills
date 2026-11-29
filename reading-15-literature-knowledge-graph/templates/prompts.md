# 阶段提示词

## P0 读语料

```
读 /input/corpus-manifest.json、material.json、primary-material.json、secondary-material.json。
回答：1) 两篇论文各自的 DOI/标题/作者（根元数据只属于第一篇）；
2) 每篇的段落数与段落 ID 范围；3) 主题；4) 可能的实体/关系类型；5) 哪些数值在文中直接给出。
```

## P1 抽取实体

```
逐段写 work/entities.jsonl。每行 {id,paper,type,label,aliases,mentions:[{paragraph_id,quote}]}。
- 只抽论文真实出现的对象；type 用白名单；label 用原文写法；
- quote 必须逐字抄原文（去空白后比对），paragraph_id 是 JATS 段落 ID；
- 同一论文内的同义写法收进 aliases，不另开节点。
```

## P2 抽取关系

```
写 work/relations.jsonl。每行 {id,paper,source,target,type,condition,evidence:[{paragraph_id,quote}]}。
- 关系要有直接证据，不写"都提到过"这类共现；
- 方向与适用条件写清；不确定用 related_to 并在 condition 写"未报告/推测"。
```

## P3 对齐

```
写 work/alignment.jsonl。跨论文的同名候选逐对判定 merge / distinct。
- merge 需同类型 + reason + evidence（显式共享标识）；
- 具体样品/数据集/数值不同 → distinct；
- 同论文内别名已进 aliases，不需要在 alignment 里重复。
```

## P4 查询 + 校验

```
写 work/queries.jsonl（≥3 条，含答案与证据）。
跑 validate.py，按 code 修：bad_para/quote_mismatch → 改正段落与原文；
meta_leak → 去掉 secondary 节点里误带的 primary DOI；
align_no_cross_evidence → 补共享标识证据或改 distinct。
最后跑 build.py 产出 /app/output。
```
