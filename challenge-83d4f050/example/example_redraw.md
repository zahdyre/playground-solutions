# 示例 3：来源保留式修订（示例，非正式案例答案）

- 输入材料：`example/sources.md`（合成示例材料，材料 3 修订任务：figure03 中
  KinK→TFN 画成激活箭头，正文写明为抑制，需改箭头；其余保持原布局）。
- 任务：来源保留式编辑——先看原图记下全部元素，按原布局重绘，只做任务要求的
  改动，每项改动记 edit_log（before/after/reason/evidence）。
- 产出：`example_redraw_ir.json`（edit_log 2 条：1 处改箭头 + 1 处保持原样）。

```bash
python3 scripts/render.py --ir example/example_redraw_ir.json --out-dir /tmp/ex3 --title "图3 示例修订"
python3 scripts/verify.py --ir example/example_redraw_ir.json --sources example --artifacts /tmp/ex3
```
