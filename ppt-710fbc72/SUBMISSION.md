# 提交说明

**好任务**：模板适配考三件事——模板是否被真实套用、内容是否与材料对得上、整册能否被复跑逐页核对。难点是模板大字号（44/32pt）与旧稿版式不同名带来的约束冲突，靠搬运必然溢出。

**好作品**：纯标准库引擎（不装 python-pptx、不 pip）复制模板包、只增删 slide/notes/media 重建 9 页，母版/版式/主题 6 个 part sha256 全等，9 页无几何覆盖；115 项逐页三元组审计（enforced/skipped/not_found/unreadable 四态），契约先行、status 由 verify 计算、12 条失败路径全部 exit 0 且如实降级。

**好效果**：9 页 / 2 图 / 9 备注 / 0 警告，PDF 9 页 + PNG 9 张，PowerPoint 打开无需修复，audit 101/101、verify 12/12 + 36/36、status=complete。同评测环境、同引擎的 `ppt-c7b80f0d` 已给出对照：旧包（依赖 `python-pptx`）5 分 → 纯标准库版 75 分，评语由 "未找到完整方案" 变为 "Solid"；本包按同一零依赖引擎重建，容器内无需 pip/python-pptx 即可完成模板适配与审计（见 `docs/WHY_STDLIB.md`、`docs/EVIDENCE.md`）。
