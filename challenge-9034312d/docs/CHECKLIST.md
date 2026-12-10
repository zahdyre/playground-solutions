# 交付前自查清单（每案例执行）

## A. 内容正确性（最重要）

- [ ] 每个实体名称、数量、数值都能在输入材料中找到原文依据（evidence 逐字）
- [ ] 没有凭空补造的部件、管路、参数；缺料处已标「?」并进 uncertainty
- [ ] 每条连线方向与材料表述一致（物料/能量/信息流向不反）
- [ ] 来源未明示的连接一律虚线（evidence_quality=inferred）且已登记 uncertainty
- [ ] 回流/循环箭头指向编号更小的步骤
- [ ] 步骤编号与正文顺序逐条对应；并行支路关系正确
- [ ] 废料出口、分流/合流与材料一致
- [ ] 编辑类任务：原图元素全部保留，仅做任务要求的改动，edit_log 齐全 +
      edit_diff 逐元素 changed=false 为保留证据
- [ ] 图表数值全部来自实际数据文件，来源行列齐全
- [ ] 图中每个数字/编号/图例逐字命中 evidence 或材料（N01）；未命中已进
      numeric_unbacked

## B. 图面规范（含装置图规范卡，逐条过）

- [ ] **图元编号顺序**：编号按左上→右下排列，同图唯一；正文与图例引用同一编号
- [ ] **箭头只在流向或指示方向时使用**：无流向的连接用无箭头线；无装饰箭头
- [ ] **图例不遮数据区**：图例放图区外或空白角，不压实体/连线/图表数据
- [ ] **同一实体只画一次**：复用处以编号引用（如「同①」），不重复绘制
- [ ] **文字不压线**：标注文字与连线/边框保持间距，必要时挪位或加引线
- [ ] 图例每种线型/颜色都在图内被使用；图内每种样式都能对上图例
- [ ] 同类部件用编号/数量区分，不合并成模糊的「泵」
- [ ] 关键参数（温度、时间、浓度、流量等）标注值与材料一致
- [ ] 图题与材料/任务一致

### B1. 图稿三步自查（规范卡配套，三步任一步不过 → 改 IR 重来 ≤2 轮）

1. [ ] **实体可回源**：content_map 每条元素（element_id ↔ SVG id）都能指回
       材料原文（quote 逐字 + source_loc）
2. [ ] **方向可回源**：每条箭头 from→to 有依据；未明示的一律虚线并登记
       uncertainty（含关系 id）
3. [ ] **编号与图例双向一致**：图内编号/样式 ↔ 图例/正文一一对应，无孤儿
       图例、无未入图例样式

## C. 交付物

- [ ] `diagram.svg`：分层组齐全（layer-*；图表为 layer-chart-*）、
      `<metadata>` 含完整可解析 IR、可被 Inkscape/浏览器打开、文字为真文字、
      每个实体/关系/系列带语义 id 分组
- [ ] `diagram.png`：≥200 dpi、尺寸合理、中文无方框
- [ ] `diagram.pdf`：矢量、字体嵌入、文件头 %PDF 正常
- [ ] `ir.json` 与 SVG metadata 一致；`content_map.json` 与 SVG id 双向一致
- [ ] `render_report.json`、`outputs_manifest.json`（路径+尺寸+sha256）、
      `verify_report.json/.md`、`change_log.md` 齐全
- [ ] verify.py 全部 PASS（或失败项已在 result.json 的 limits 说明）
- [ ] 脚本退出码恒 0；任何失败都从报告 JSON 读状态，不靠退出码判断

## D. 溯源与记录（FORMULA-83 全量内嵌 result.json）

- [ ] result.json 骨架先行：case_id + output_contract 全键 + status=partial，
      之后每步增量回填
- [ ] 内嵌齐全：`content_map`（每条 ≤30 字逐字 evidence + source_loc）、
      `svg_verify`（机检三元组整份）、`edit_diff`（编辑工单整份）、
      `verification`（逐条四态）、`numeric_unbacked`、`outputs_manifest`、
      `registry_evidence`（基线 vs Skill 双跑；**预算 ≥40% 可跳过并写明**）、
      `render_evidence`
- [ ] 每个实体/关系/步骤都有 source_loc（文件:页码/段落）
- [ ] result.json 六要素 coverage 齐全且已镜像到根：scientific_entities /
      spatial_relations / data_encoding / legend_annotations /
      editable_sources / export_files
- [ ] Validation 每条都有四态 state，没跑 ≠ 通过
- [ ] output_contract 其余字段全部带上；答不出的写 missing_information
- [ ] 运行状态诚实：success / partial / failed 由机检结果决定
- [ ] uncertainty 与 limits 完整

### D1. 机检三元组与闸门四态细则

- **机检三元组**（svg_verify.py，整份内嵌 result.json.svg_verify）：
  每项检查报告 `{item, template_value, applied, match, state}`——
  item=检查项名；template_value=规范要求的模板值（如层名列表/语义 id 前缀）；
  applied=图稿实际值；match=是否一致；state=四态之一。
  覆盖：layer_groups（分层）、named_elements（语义 id 与 IR id 对应）、
  text_editable（真文字、无描边路径化）、legend_present（图例存在且样式
  被使用）、map_consistency（content_map ↔ SVG 双向差集逐条列出）。
- **闸门四态**（verify.py 每条检查 + 手工核对，写进 result.json.verification）：
  `enforced`=真跑了且有数据可查；`skipped_not_provided`=输入未提供该节
  （如装置图无步骤、无图表数据）；`not_found`=所需文件不存在；
  `unreadable`=文件在但解析不了。只有 enforced 且 pass 才算通过；
  fail 必须冒泡进 result.json.status（verify.py --embed-result 自动把
  success 降为 partial）。

## E. 复跑验证

- [ ] 用同一 ir.json 重跑 render.py，输出逐字节一致（sha256 相同）
- [ ] 他人可按 USAGE.md 从材料走到导出成图，无需作者手工介入
- [ ] gain_evidence --baseline 与 --write 两遍真实跑过（预算 ≥40% 可跳过），
      registry_evidence 为机器数字而非文字自述

## F. 脚本失败降级检查

- [ ] 每个脚本调用失败后都走了 SKILL.md 的降级链（模型直出/手工核对），
      没有因脚本崩溃而停止交付
- [ ] 模型直写的 SVG 遵守 docs/SCHEMA.md「交付 SVG 约定」（层名、metadata、
      语义 id、真文字、mm+viewBox、CJK 回退）
- [ ] 缺 PNG/PDF 时已在 limits 如实说明，未伪造通过记录
- [ ] 预算熔断生效：>48 模型请求或 >700 秒即收尾交 partial，未无限续跑
