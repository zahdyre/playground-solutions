# 提交前检查单（CHECKLIST）

## 包结构

- [ ] `SKILL.md` 在包根，YAML frontmatter 含有效 name/description（引号包裹）。
- [ ] 只含 UTF-8 文本：SKILL.md、scripts/*.py、docs/*.md、example/*、
      README.md、GITHUB_URL.txt；无 .log/.pdf/.png/.docx 混入。
- [ ] 文件数 ≤ 50；单个 ≤ 500KB；总量 ≤ 2MB；无符号链接。
- [ ] `GITHUB_URL.txt` 第一行为公开链接（未登录浏览器已验证 200）。

## 功能（本地对 example/ 全链路跑通）

- [ ] `sc_ingest.py` 完成清单/表 profile/工具探测/**source_table 全量嵌入**
      并写骨架 result.json（status=partial、六要素占位）。
- [ ] `sc_render.py render --repro` 产出 figure.svg（文字可编辑、图元带
      data-cell）/figure.png（宽×dpi）/figure.pdf + figure.map.json +
      figure.render.json（含真实 xticks/yticks）+ reproducibility.json
      （conclusion=identical、随机种子、版本）。
- [ ] `sc_verify.py` summary.failed=0（退出码恒 0，不看退出码）：数值重算、
      几何重算（柱顶/误差端点/箱统计/点位）、六类标注、quote、entity、PNG/PDF
      导出检查全过；每条检查含 {item,template_value,applied,match}+gate 四态。
- [ ] 双向印证：图→表与表→图四元组全 match=true；result.json 内嵌
      source_table 与实读文件逐字一致。
- [ ] 数字逐字回证：SVG 内每个数字命中 source_table/刻度/统计/n/spec 标签/
      材料 quote；numeric_unbacked 为空（或逐条已进 limits）。
- [ ] `gain_evidence.py` 基线+Skill 双跑：registry_evidence 含 baseline_run/
      skill_run 与 baseline_comparison.reduction。
- [ ] 无数据表案例（diagram/edit）跑 verify 不因缺表误 fail（gate 记
      skipped_not_provided/not_found）。
- [ ] `sc_verify.py --exports-only` 对编辑件 0 fail；`sc_edit.py apply` 只改
      指定对象、结构 diff 为空、未命中即 rejected（退出码仍 0）。
- [ ] `sc_result.py` 装配的 result.json：case_id/status/artifacts/sources/
      checks/uncertainty 全有值，output_contract 字段根镜像，status 与
      checks 一致；六要素（source_table/machine_checks/numeric_unbacked/
      gates/reproducibility/registry_evidence）整份内嵌；warn 项进 uncertainty。
- [ ] 所有脚本退出码恒 0（失败信号只在 JSON/status）。

## 案例运行时（按 SKILL.md Workflow 逐条执行）

- [ ] 先读 output_contract，抠出确切文件名与字段（写 contract.json）。
- [ ] spec 里没有手抄数值；quote 逐字来自材料；error_meaning 与任务口径一致。
- [ ] 每面板轴标签含单位；图例与系列一一对应；显著性只画任务已给的结论。
- [ ] 每个图元 data-cell 可回到源表单元格（文件!表!列字母行号）。
- [ ] PNG 300 dpi 尺寸正确、不透明、无豆腐块；PDF 页尺寸正确、文本层含标签。
- [ ] 任何脚本崩溃都按 SKILL.md 降级链继续，不因工具失败空手。
- [ ] 目检 PNG 后写 visual.json；发现的问题回 spec 修并记 change_log。
- [ ] result.json 的 status 由 checks 决定；未完成项如实进 limits；
      模型请求 ≥48 或运行 ≥700 秒立即收尾（partial+limits）。
- [ ] Validation 7 条每条的闸门四态落进 result.json.gates（没跑≠通过）。

## 提交

- [ ] trace.jsonl 真实记录本次工作（含 decision/error/fix/验证），
      `playground trace validate` 通过。
- [ ] `playground submit --challenge-id challenge-1bd90d8a --outputs <目录>
      --trace <trace>` 返回 submitted + attempt_id。
