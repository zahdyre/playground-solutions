# paper2slides — 提交前检查单（CHECKLIST）

## 包卫生（必须全过）

- [ ] 全部文件 UTF-8 文本；≤50 个文件；单个 ≤500KB；总量 ≤2MB；无符号链接。
- [ ] 无 .log/.docx/.pdf/.pptx/.png 等二进制文档混入提交包（题面只收文本）。
- [ ] SKILL.md 的 YAML frontmatter（name/description）可解析、描述有效。
- [ ] 所有 .py 可 `python3 -m py_compile` 通过。
- [ ] GITHUB_URL.txt 第一行为公开仓库链接；匿名（未登录）打开返回 200。
- [ ] README.md 含「评分维度 → 对应产出」对照表。
- [ ] 无任何账号凭证 / API Key 写入提交文件。

## 功能自测（example 全链路）

- [ ] pdf_extract.py：文本 + 页图 + 图裁切 + 题注扫描，meta 诚实记录工具链。
- [ ] template_inspect.py：母版/版式/占位符/主题哈希报告完整。
- [ ] plan_deck.py：页数 ≤ max_slides（硬上限）；一页一主张；备注与页面文字
      不重复；取舍记录完整。
- [ ] build_pptx.py：模板模式不改母版/主题；edit 模式原位改写并保留非文本
      形状；图有文件则插图+图注，无文件则占位注明；溢出全部记录。
- [ ] render_preview.py：PDF/PNG 存在或如实告警（无转换器时）。
- [ ] verify.py：0 fail（warn 逐条可解释）。
- [ ] compose_result.py：output_contract 字段全部镜像；status 与 verify 一致；
      coverage 六要素在 coverage 与结果根各一份；answer 块可取到主交付物。

## 每案例运行前的核对

- [ ] 逐条读 /input/case.json + task.md 的 output_contract（文件名/字段/导出
      格式/证据范围）与「具体输入修订」段；材料清单与实际文件一致。
- [ ] 论文 PDF 用实际提取文本（无预解析层）；扫描件才 OCR。
- [ ] 每个引用数字在 quote 里出现；图/表题注逐字；示意图标 kind=schematic。
- [ ] 听众/时长/页数约束写进 config.json；模板或起始 deck 路径写对。
- [ ] 运行超时/预算不足：交付已完成 partial，写明 limits，绝不标 success。
