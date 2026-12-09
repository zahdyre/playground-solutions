# 交付前自查清单（每案例执行）

## A. 内容正确性（最重要）

- [ ] 摘要覆盖 Q（研究问题）/M（方法）/R（核心结果）/C（结论）四个面板，阅读顺序 Q→M→R→C
- [ ] 每面板 1-3 条要点，逐条有 evidence（材料原文逐字引用）+ source_loc
- [ ] 每个实体名称、数量、数值、单位都能在输入材料中找到原文依据
- [ ] 没有凭空补造的通路、参数、数值；缺料处已标「?」并进 uncertainty
- [ ] 每条箭头/因果方向与材料表述一致，不写反
- [ ] 结论面板只放材料支持的结论，无推断
- [ ] 图面出现的每个数字都有 encodings 条目（value/unit/source_loc/evidence）
- [ ] 编辑类任务：原图元素全部保留，仅做任务要求的改动，edit_log 齐全（生物原图按原布局重绘）
- [ ] 图表数值全部来自实际数据文件，来源行列齐全；无误差列不画误差棒

## B. 图面规范

- [ ] 单页：画布宽 ≤210 mm、高 ≤280 mm；无文字溢出画布
- [ ] 正文字号 ≥7pt；标题/面板题/标签三级字号层级
- [ ] 图例每种线型/颜色都在图内被使用；图内每种样式都能对上图例
- [ ] 数值编码的图例把样式→含义双向绑定，单位已标
- [ ] 色觉差异友好（蓝橙替代红绿）、灰度打印可区分（明度拉开）
- [ ] 图题与材料/任务一致；图注内容与图面不重复

## C. 交付物

- [ ] `diagram.svg`：分层组齐全（layer-*；图表为 layer-chart-*）、`<metadata>` 含完整可解析 IR、可被 Inkscape/浏览器打开、文字为真文字
- [ ] `diagram.png`：≥200 dpi、尺寸合理、中文无方框
- [ ] `diagram.pdf`：矢量、字体嵌入、文件头 %PDF 正常
- [ ] `ir.json` 与 SVG metadata 一致
- [ ] `render_report.json`、`verify_report.json/.md`、`change_log.md` 齐全
- [ ] verify.py 全部 PASS（或失败项已在 result.json 的 limits 说明）

## D. 溯源与记录

- [ ] 每个实体/关系/编码数值都有 source_loc（文件:页码/段落/表格行列）
- [ ] result.json 题面三交付组已镜像到根：editable_sources / exports / provenance_records
- [ ] result.json 六要素 coverage 齐全且已镜像到根：scientific_entities / spatial_relations / data_encoding / legend_annotations / editable_sources / export_files
- [ ] output_contract 其余字段全部带上；答不出写 missing_information
- [ ] 运行状态诚实：success / partial / failed 与实际情况一致
- [ ] uncertainty 与 limits 完整

## E. 复跑验证

- [ ] 用同一 ir.json 重跑 render.py，输出逐字节一致（SHA-256 相同）
- [ ] 他人可按 USAGE.md 从材料走到导出成图，无需作者手工介入

## F. 脚本失败降级检查

- [ ] 每个脚本调用失败后都走了 SKILL.md 的降级链（模型直出/手工核对），没有因脚本崩溃而停止交付
- [ ] 模型直写的 SVG 遵守 docs/SCHEMA.md「交付 SVG 约定」（层名、metadata、真文字、mm+viewBox、CJK 回退）
- [ ] 缺 PNG/PDF 时已在 limits 如实说明，未伪造通过记录
