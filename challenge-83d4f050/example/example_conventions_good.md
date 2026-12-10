# 示例 4：生物图规范卡对照（正例）（示例，非正式案例答案）

- 输入材料：`example/sources.md`（合成示例材料，材料 4 规范卡示范通路）。
- 任务：把「ProtA 抑制 GeneZ 的表达；GeneZ mRNA 翻译为蛋白 ProtZ；ProtZ 与
  分子伴侣 ChapC 结合后进入细胞核」按 SKILL.md R8 生物图规范卡画成区室通路图：
  抑制=T-bar ⊣、基因/mRNA 斜体、蛋白正体、区室封闭曲线、图例放图外不遮通路、
  字号梯度（图题>实体>边标签）。四条边全部逐字回源，箭头只画材料给出实验证据
  的因果。
- 产出：`example_conventions_good_ir.json`（gene/mrna 带 `style.italic=true`，
  每条实体/关系带逐字 evidence + source_loc；4 条边：inhibition/conversion/
  binding/transport）。

```bash
python3 scripts/render.py --ir example/example_conventions_good_ir.json \
  --out-dir /tmp/ex4 --result-update /tmp/ex4/result.json
python3 scripts/verify.py --ir example/example_conventions_good_ir.json \
  --sources example --artifacts /tmp/ex4 --result-update /tmp/ex4/result.json
python3 scripts/gain_evidence.py --result /tmp/ex4/result.json --source example --write
```

全链路 0 fail：verify summary.fail=0、RT 4 行全 match、numeric_unbacked 为空、
registry_evidence 写入成功。对照反例见 `example_conventions_bad.md`。
