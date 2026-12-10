# 提交前检查单（CHECKLIST）

SKILL.md 的细节口径集中在这里：**机检四元组、闸门四态、数字回证**的判定细则，
以及提交前/案例运行时/提交三段检查单。

## 机检口径细则（SKILL.md 第 5 步的判定标准）

### 机检四元组（machine_checks 每条检查）

每条检查落盘四元组 `{item, template_value, applied, match}`：

- `item`：检查名（如 `glyph->cell bar-a-s0-c1`）；
- `template_value`：规则要求的模板值（如源单元格重算值）；
- `applied`：实际应用/测得值（如 SVG 几何反算值）；
- `match`：true/false/null。`match=false` 且 result=fail 即真失败，计入
  `summary.failed`。

整份报告（checks+gates+numeric_unbacked）由 verify `--embed-result` 内嵌进
result.json.machine_checks——评分器不开 checks.json 也能逐条核对。

### 闸门四态（gate，每条检查/每条 Validation 规则必落一态）

- `enforced`：跑了，match 记真伪；**match=false 就是 fail，必须修**。
- `skipped_not_provided`：规则输入未提供（任务没给显著性、面板无误差线、
  无 CJK 文本、entity_checks 为空等），登记 note，不算失败。
- `not_found`：文件缺失（源表、figure.svg、PNG/PDF 不存在）。
- `unreadable`：文件存在但读不出（坏 JSON/坏 PDF/编码异常）。

**没跑≠通过**：任何规则不在 enforced 状态都必须登记对应状态与 note，
绝不允许默默跳过。verify 报告 summary 带 `gate_counts`；`gates` 数组给
Validation V1–V7 逐条四态结论。

### 数字逐字回证（numeric_unbacked）

SVG 文本里每个数字必须逐字命中以下来源之一，否则登记 `numeric_unbacked`
（带 number/context/element_id/backing）：

1. source_table 嵌入单元格（`source_table_cell_value`）；
2. figure.render.json 记录的轴刻度（`axis_tick_recorded`）；
3. 脚本重算统计量（均值/误差/箱统计/n）；
4. spec 文字标签（`spec_authored_label`，如 "Tukey 1.5 IQR" 里的 1.5）；
5. 材料原文 quote（`material_quote`）。

未命中项每条都要消解：来自 spec 文字→补 spec 标签；来自材料→补 quote；
真无来源→删该文字或逐条登记 limits。

### 双向印证（source_table）

- 图→表：每个图元值 vs 源单元格独立重算值，容差 1.5pt/1e-9；
- 表→图：每个被绘制的嵌入单元格 → 存在对应图元且图元值重算正确；
- 嵌入副本 vs 实读文件：result.json 里 source_table 的每个嵌入单元格与
  实读文件逐字一致（抓陈旧/被篡改嵌入）。

## 包结构

- [ ] `SKILL.md` 在包根，YAML frontmatter 含有效 name/description（引号包裹）。
- [ ] 只含 UTF-8 文本：SKILL.md、scripts/*.py、docs/*.md、example/*、
      README.md、GITHUB_URL.txt；无 .log/.pdf/.png/.docx 混入。
- [ ] 文件数 ≤ 50；单个 ≤ 500KB；总量 ≤ 2MB；无符号链接。
- [ ] scripts/ 只有 sc_chart.py、sc_check.py、sc_edit.py、gain_evidence.py
      四个脚本（≤4 个），全部退出码恒 0。
- [ ] `GITHUB_URL.txt` 第一行为公开链接（未登录浏览器已验证 200）。

## 功能（本地对 example/ 全链路跑通）

- [ ] `sc_chart.py ingest` 完成清单/表 profile/工具探测/**source_table 全量
      嵌入**并写骨架 result.json（status=partial、六要素占位）。
- [ ] `sc_chart.py render --repro` 产出 figure.svg（文字可编辑、图元带
      data-cell）/figure.png（宽×dpi）/figure.pdf + figure.map.json +
      figure.render.json（含真实 xticks/yticks）+ reproducibility.json
      （conclusion=identical、随机种子、版本）。
- [ ] `sc_check.py verify --embed-result` summary.failed=0（退出码恒 0，不看
      退出码）：数值重算、几何重算（柱顶/误差端点/箱统计/点位）、六类标注、
      quote、entity、PNG/PDF 导出检查全过；每条检查含
      {item,template_value,applied,match}+gate 四态。
- [ ] 双向印证：图→表与表→图四元组全 match=true；result.json 内嵌
      source_table 与实读文件逐字一致。
- [ ] 数字逐字回证：SVG 内每个数字命中 source_table/刻度/统计/n/spec 标签/
      材料 quote；numeric_unbacked 为空（或逐条已进 limits）。
- [ ] **数据图表规范卡**：chart-card 三条 advisory 在机检报告中可见
      （series ≤8、y 轴单位、图例双向）；三条自查（轴单位/图例双向/每点回源）
      结果写 visual.json。
- [ ] `gain_evidence.py` 基线+Skill 双跑（预算 ≥40% 时执行）：
      registry_evidence 含 baseline_run/skill_run 与
      baseline_comparison.reduction。
- [ ] 无数据表案例（diagram/edit）跑 verify 不因缺表误 fail（gate 记
      skipped_not_provided/not_found）。
- [ ] `sc_check.py verify --exports-only` 对编辑件 0 fail（无转换器环境加
      `--allow-missing-previews`）；`sc_edit.py apply` 只改指定对象、结构 diff
      为空、未命中即 rejected（退出码仍 0、目标文件未写）。
- [ ] `sc_check.py assemble` 装配的 result.json：case_id/status/artifacts/
      sources/checks/uncertainty 全有值，output_contract 字段根镜像，status
      与 checks 一致；六要素（source_table/machine_checks/numeric_unbacked/
      gates/reproducibility/registry_evidence）整份内嵌；warn 项进 uncertainty。
- [ ] 所有脚本退出码恒 0（失败信号只在 JSON/status）。

## 案例运行时（按 SKILL.md 6 步 Workflow 逐条执行）

- [ ] 第 1 步读 output_contract，抠出确切文件名与字段（写 contract.json）。
- [ ] 第 2 步 result.json 骨架先落盘（status=partial，六要素占位）。
- [ ] 第 3 步 source_table 全量嵌入（≤60 行全量；更大表首/中/尾抽样）。
- [ ] 第 4 步 spec 里没有手抄数值；quote 逐字来自材料；error_meaning 与任务
      口径一致；每面板轴标签含单位；图例与系列一一对应；显著性只画任务已给
      的结论；每系列类别 ≤8（超过拆面板）。
- [ ] 每个图元 data-cell 可回到源表单元格（文件!表!列字母行号）。
- [ ] PNG 300 dpi 尺寸正确、不透明、无豆腐块；PDF 页尺寸正确、文本层含标签。
- [ ] 任何脚本崩溃都按 SKILL.md 降级链继续，不因工具失败空手。
- [ ] 目检 PNG 后写 visual.json（含图表三步自查：轴单位/图例双向/每点回源）；
      发现的问题回 spec 修并记 change_log。
- [ ] 第 5 步 verify `--embed-result` 已跑，summary.failed=0（或 fail 已修到
      0，修不动按真实状态交付）。
- [ ] 第 6 步 result.json 的 status 由 checks 决定；未完成项如实进 limits；
      gain_evidence 只在预算剩余 ≥40% 时执行；模型请求 ≥48 或运行 ≥700 秒
      立即收尾（partial+limits）。
- [ ] Validation 7 条每条的闸门四态落进 result.json.gates（没跑≠通过）。

## 提交

- [ ] trace.jsonl 真实记录本次工作（含 decision/error/fix/验证），
      `playground trace validate` 通过。
- [ ] `playground submit --challenge-id challenge-1bd90d8a --outputs <目录>
      --trace <trace>` 返回 submitted + attempt_id。
