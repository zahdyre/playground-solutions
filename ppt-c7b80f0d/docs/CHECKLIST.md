# paper2slides — 提交前检查单（CHECKLIST）

## 包卫生（必须全过）

- [ ] 全部文件 UTF-8 文本；≤50 个文件；单个 ≤500KB；总量 ≤2MB；无符号链接。
- [ ] 无 .log/.docx/.pdf/.pptx/.png 等二进制文档混入提交包（题面只收文本）。
- [ ] SKILL.md 的 YAML frontmatter（name/description）可解析、描述有效。
- [ ] 所有 .py 可 `python3 -m py_compile` 通过。
- [ ] GITHUB_URL.txt 第一行为公开仓库链接；匿名（未登录）打开返回 200。
- [ ] README.md 含「评分维度 → 对应产出」对照表。
- [ ] 无任何账号凭证 / API Key 写入提交文件。

## 功能自测（example 全链路，正例 + 负例）

- [ ] pdf_extract.py：文本 + 页图 + 图裁切 + 题注扫描，meta 诚实记录工具链。
- [ ] template_inspect.py：母版/版式/占位符几何/主题哈希 + 主题字体（major/
      minor latin+ea）/accent 配色报告完整；无 python-pptx 时仍输出主题部分
      （ok:false）且退出码 0。
- [ ] plan_deck.py：页数 ≤ max_slides（硬上限）；限制页在主线（不在备用）；
      一页一主张；备注与页面文字不重复；取舍记录完整。
- [ ] verify.py PLAN 闸门：quote 逐字回证（改一个 quote → quote_not_found_in_paper
      fail）；数字回证（删 quote → numeric_unbacked 登记）；证据覆盖（内容页无
      证据 → coverage_fail）；缺 --paper → skipped_not_provided；缺 plan →
      inputs.plan=not_found；**所有情形退出码恒 0**。
- [ ] build_pptx.py：模板模式不改母版/主题；edit 模式原位改写并保留非文本形状；
      图有文件则插图+图注，无文件则占位注明；溢出全部记录；font_mode 记录
      theme_inherit / cjk_explicit；python-pptx 缺失/模板缺失 → ok:false 报告 +
      退出码 0。
- [ ] render_preview.py：PDF/PNG 存在或如实告警（无转换器时）。
- [ ] verify.py 构建后：0 fail（warn 逐条可解释）；template_fit 三元组 match_all。
- [ ] pptx_minimal.py：--plan/--outline 生成 pptx 可被 python-pptx 重新打开
      （页数/标题/备注齐全）；无参数自检跑通（12 页示例）。
- [ ] compose_result.py：deliverable.slides 全量内嵌（每页 title/claim/bullets/
      figures/notes/evidence）；gates 四态；numeric_unbacked；template_fit；
      registry_evidence（基线 vs Skill 双跑指标+削减率）；degrade_chain；
      output_contract 字段全部镜像；status 与 verify 一致；coverage 六要素在
      coverage 与结果根各一份；answer 块可取到主交付物。
- [ ] gain_evidence.py：--baseline 与 --write 双跑均可执行、退出码 0。

## 每案例运行前的核对

- [ ] 逐条读 /input/case.json + task.md 的 output_contract（文件名/字段/导出
      格式/证据范围）与「具体输入修订」段；材料清单与实际文件一致。
- [ ] 论文 PDF 用实际提取文本（无预解析层）；扫描件才 OCR。
- [ ] 每个引用数字在 quote 里出现；图/表题注逐字；示意图标 kind=schematic。
- [ ] 听众/时长/页数约束写进 config.json；模板或起始 deck 路径写对。
- [ ] 熔断：48 次模型请求 / 700 秒即定稿交付；status 由自检证据决定，绝不
      乐观标 success；运行超时/预算不足交付 partial 并写明 limits。
