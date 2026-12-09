# 交付前自查清单（每案例执行）

## A. 内容正确性（最重要）

- [ ] 摘要覆盖 Q（研究问题）/M（方法）/R（核心结果）/C（结论）四个面板，阅读顺序 Q→M→R→C
- [ ] 每面板 1-3 条要点，逐条有 evidence（材料原文逐字引用）+ source_loc
- [ ] 每面板要点过「叙事配方」红线：Q 是可检验问题（非背景介绍）；M 只画喂给 R 的主路径 ≤3 步；R 至少 1 个数字+单位；C 只放材料支持的结论、无新实体新数字
- [ ] 每条要点标证据强度四档 direct/indirect/inferred/unreported，强度与证据匹配；unreported 未上图面（只在 caption/uncertainty）；inferred 画虚线框
- [ ] 每个实体名称、数量、数值、单位都能在输入材料中找到原文依据
- [ ] 没有凭空补造的通路、参数、数值；缺料处已标「?」并进 uncertainty
- [ ] 每条箭头/因果方向与材料表述一致，不写反
- [ ] 图面出现的每个数字都有 encodings 条目（value/unit/source_loc/evidence）
- [ ] 编辑类任务：重绘前已写 redraw_inventory 原图元素清单（区室/实体/箭头/文字逐项：原图位置→重绘坐标→保真判定）；元素数量与 IR 一致、文字逐字一致、箭头方向一致（verify RI1-RI3）；edit_log 齐全
- [ ] 图表数值全部来自实际数据文件，来源行列齐全；无误差列不画误差棒

## B. 图面规范

- [ ] 单页：画布宽 ≤210 mm、高 ≤280 mm；无文字溢出画布
- [ ] 正文字号 ≥7pt；标题/面板题/标签三级字号层级；R 面板视觉权重最大
- [ ] 图例每种线型/颜色都在图内被使用；图内每种样式都能对上图例
- [ ] 数值编码的图例把样式→含义双向绑定，单位已标
- [ ] 色觉差异友好（蓝橙替代红绿）、灰度打印可区分（明度拉开）
- [ ] 无连线穿盒/重叠：同行边已错位、隔盒边已绕行、跨行边已走走廊（render.py v2 内置；模型直写时按 SCHEMA 布线约定）
- [ ] 图题与材料/任务一致；图注内容与图面不重复

## C. 交付物

- [ ] `diagram.svg`：分层组齐全（layer-*；图表为 layer-chart-*；graphical_abstract 加 data-zone 四分区 zone-question/methods/results/conclusion）、`<metadata>` 含完整可解析 IR、可被 Inkscape/浏览器打开、文字为真文字
- [ ] `diagram.png`：≥200 dpi、尺寸合理、中文无方框
- [ ] `diagram.pdf`：矢量、字体嵌入、文件头 %PDF 正常
- [ ] `ir.json` 与 SVG metadata 一致
- [ ] `render_report.json`、`verify_report.json/.md`、`change_log.md` 齐全
- [ ] verify.py 全部 PASS（或失败项已在 result.json 的 limits 说明）

## D. 溯源与记录

- [ ] 每个实体/关系/编码数值/面板要点都有 source_loc（文件:页码/段落/表格行列）与 strength
- [ ] result.json 题面三交付组已镜像到根：editable_sources / exports / provenance_records
- [ ] result.json 六要素 coverage 齐全，每项 {status, file, field, note} 指向具体文件与字段，且已镜像到根：scientific_entities / spatial_relations / data_encoding / legend_annotations / editable_sources / export_files（redraw 案例加 redraw_inventory_coverage）
- [ ] output_contract 其余字段全部带上；答不出写 missing_information
- [ ] 运行状态诚实：success / partial / failed 与实际情况一致
- [ ] uncertainty 与 limits 完整

## E. 复跑验证

- [ ] 用同一 ir.json 重跑 render.py，输出逐字节一致（SHA-256 相同）
- [ ] 他人可按 USAGE.md 从材料走到导出成图，无需作者手工介入

## F. 脚本失败降级检查

- [ ] 每个脚本调用失败后都走了 SKILL.md 的降级链（模型直出/手工核对），没有因脚本崩溃而停止交付
- [ ] 模型直写的 SVG 遵守 docs/SCHEMA.md「交付 SVG 约定」（层名、data-zone 四分区、metadata、真文字、mm+viewBox、CJK 回退、布线约定）
- [ ] 模型直写 redraw_inventory 时条目字段齐全（kind/src_label/src_pos/dst_pos/fidelity + 箭头 from/to）
- [ ] 缺 PNG/PDF 时已在 limits 如实说明，未伪造通过记录

## G. FORMULA-83 内嵌与闸门（交稿前逐项过）

- [ ] result.json 骨架先行：全部契约键原样抄录 + case_id + status=partial；此后每阶段增量回写，每次写盘前 JSON 自检
- [ ] svg_audit 七项机检整份内嵌 result.json.svg_audit（每项 {item, template_value, applied, match} + gate + summary）
- [ ] evidence_map 逐条内嵌（quote 逐字 + source_loc + strength，实体/关系/编码/面板要点全覆盖）
- [ ] numeric_unbacked 内嵌且为空或已登记 uncertainty（数字逐字命中其 quote）
- [ ] panels 内嵌 Q/M/R/C 要点与强度四档全量
- [ ] registry_evidence 内嵌 baseline vs skill 双跑指标 + reduction + efficiency
- [ ] SVG data-zone 四分区齐全且 svg_audit panel_zones match:true（每个面板要点落在对应分区）；无面板图 gate=skipped_not_provided + gate_note
- [ ] 每条 Validation/检查带 gate 四态（enforced/skipped_not_provided/not_found/unreadable）；没跑=登记≠通过，非 enforced 有 gate_note
- [ ] 全部脚本退出码恒 0；fail 冒泡进 status/exceptions，不伪造通过
- [ ] 预算熔断 48 请求/700 秒；触发即收尾写出全字段 result.json
