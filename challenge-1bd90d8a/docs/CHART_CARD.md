# 数据图表规范卡（CHART CARD）

写 spec.json 前逐条对照；`sc_check.py verify` 对其中可机检的条目给出四元组
证据（`item` 前缀 `chart-card` 的为 advisory，pass/warn，不使案例失败；其余
条目为 enforced，fail 必改）。交付前过「图表三步自查」。

## 六条规范

| # | 规范点 | 要求 | spec 落点 | 机器检查 |
|---|---|---|---|---|
| 1 | 轴标签含单位 | x/y 轴标签含单位与量级（如 `Mean Signal (mV)`、`log2 fold change`）；无量纲（比值/计数）在 `note` 说明 | `xlabel`/`ylabel`/`note` | `panel X axis labels with units in SVG`（enforced）；`chart-card panel X y-axis unit stated`（advisory，识别括号单位与常见单位词） |
| 2 | 误差线类型标注 | `error_meaning` 写明 SD/SEM/95% CI 并与任务/材料口径一致；`error_quote` 逐字引用材料原文 | `error`/`error_meaning`/`error_quote` | `panel X error meaning stated`（enforced，图面/图注可见） |
| 3 | 显著性标注方式 | 只画任务已给结论：`label`+恰好两个目标+`quote` 逐字回源；任务没给就留空（gate 记 skipped_not_provided） | `significance: [{a,b,label,quote}]` | `panel X significance rendered and sourced`（enforced） |
| 4 | 图例双向一致 | 图例条目 == 数据系列：每条图例条目对应一个真实存在的系列，每个系列在图例出现 | `series.columns/order` | `panel X legend matches series one-to-one`（enforced）+ `chart-card panel X legend<->series bidirectional`（advisory） |
| 5 | 每系列 ≤8 个视觉元素 | 分组类图（bar/line 分类轴/box 分组）每系列类别 ≤8；超过拆面板或换图型。散点/折线逐点数据不受限 | 面板拆分/`filters` | `chart-card panel X series visual elements <=8`（advisory，超限 warn 提示拆面板） |
| 6 | 样本量可见 | n 列写进 `n`，箱线/聚合图面显示 n | `n`/`show_n` | `panel X box … sample size visible`（enforced） |

## 图表三步自查（交付前对 PNG 目检，结果写 `$W/visual.json`）

1. **轴单位**：每个面板 x/y 轴标签有单位与量级；刻度范围覆盖全部数据点
   （无裁切）。
2. **图例双向**：每条图例 ↔ 一个真实系列；误差线类型与显著性标记方式在
   图面/图注可见。
3. **每点回源**：任取 3 个图元，按 SVG 内嵌 `data-cell` 回到源表单元格，
   数值与单元格逐字一致。

## 与四态闸门的关系

- 规范条目的输入缺失（如任务没给显著性、面板无误差线）时，对应 enforced
  检查以 `gate: skipped_not_provided` 登记——**没跑≠通过**，但也不算失败。
- `chart-card` 三条 advisory 永远不给 fail：它们的作用是在机检报告里留下
  可读证据，由 Agent 在目检时决定是否拆面板/补单位。
- 任何 enforced 检查 `match=false` 即 `summary.failed` 加一，必须修复后重跑
  verify（≤3 轮，每轮记 change_log.jsonl）。
