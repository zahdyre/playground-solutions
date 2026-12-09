# 提交前检查单（CHECKLIST）

## 包结构

- [ ] `SKILL.md` 在包根，YAML frontmatter 含有效 name/description（引号包裹）。
- [ ] 只含 UTF-8 文本：SKILL.md、scripts/*.py、docs/*.md、example/*、
      README.md、GITHUB_URL.txt；无 .log/.pdf/.png/.docx 混入。
- [ ] 文件数 ≤ 50；单个 ≤ 500KB；总量 ≤ 2MB；无符号链接。
- [ ] `GITHUB_URL.txt` 第一行为公开链接（未登录浏览器已验证 200）。

## 功能（本地对 example/ 全链路跑通）

- [ ] `sc_ingest.py` 完成清单/表 profile/工具探测并写骨架 result.json。
- [ ] `sc_render.py render` 产出 figure.svg（文字可编辑、图元带 data-cell）/
      figure.png（宽×dpi）/figure.pdf + figure.map.json + figure.render.json。
- [ ] `sc_verify.py` exit=0（0 fail）：数值重算、几何重算（柱顶/误差端点/
      箱统计/点位）、六类标注、quote、entity、PNG/PDF 导出检查全过。
- [ ] 无数据表案例（diagram/edit）跑 verify 不因缺表误 fail。
- [ ] `sc_verify.py --exports-only` 对编辑件 0 fail。
- [ ] `sc_edit.py apply` 只改指定对象，结构 diff 为空，未命中即拒绝。
- [ ] `sc_result.py` 装配的 result.json：case_id/status/artifacts/sources/
      checks/uncertainty 全有值，output_contract 字段根镜像，status 与
      checks 一致；warn 项进 uncertainty。

## 案例运行时（按 SKILL.md Workflow 逐条执行）

- [ ] 先读 output_contract，抠出确切文件名与字段（写 contract.json）。
- [ ] spec 里没有手抄数值；quote 逐字来自材料；error_meaning 与任务口径一致。
- [ ] 每面板轴标签含单位；图例与系列一一对应；显著性只画任务已给的结论。
- [ ] 每个图元 data-cell 可回到源表单元格（文件!表!列字母行号）。
- [ ] PNG 300 dpi 尺寸正确、不透明、无豆腐块；PDF 页尺寸正确、文本层含标签。
- [ ] 任何脚本崩溃都按 SKILL.md 降级链继续，不因工具失败空手。
- [ ] 目检 PNG 后写 visual.json；发现的问题回 spec 修并记 change_log。
- [ ] result.json 的 status 由 checks 决定；未完成项如实进 limits。

## 提交

- [ ] trace.jsonl 真实记录本次工作（含 decision/error/fix/验证），
      `playground trace validate` 通过。
- [ ] `playground submit --challenge-id challenge-1bd90d8a --outputs <目录>
      --trace <trace>` 返回 submitted + attempt_id。
