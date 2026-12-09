# 示例 1：生物机制通路图（示例，非正式案例答案）

- 输入材料：`example/sources.md`（合成示例材料，材料 1 通路描述）。
- 任务：把「LigX 结合 RecR → 激活 KinK → 募集 AdaptA 并磷酸化 TFN → 入核激活
  GeneG；AdaptA 负反馈抑制 KinK」画成带区室（细胞外/膜/胞质/胞核）的机制通路图，
  箭头按语义区分（结合=圆点、激活=开放箭头、募集=虚线箭头、磷酸化=酶端圆圈+P
  徽标、入核=实心箭头、负反馈=回环 T-bar）。
- 产出：`example_pathway_ir.json`（模型直写的 IR，每条实体/关系带逐字
  evidence + source_loc）。

```bash
python3 scripts/render.py --ir example/example_pathway_ir.json --out-dir /tmp/ex1 --title "图1 示例通路"
python3 scripts/verify.py --ir example/example_pathway_ir.json --sources example --artifacts /tmp/ex1
```
