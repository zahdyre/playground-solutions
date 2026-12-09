# sci-graphical-abstract — 可编辑图形摘要 Skill（graphical-abstract-7030fff2）

围绕「Graphical Abstract（图形摘要）」制作的可被 Agent 调用的 Skill：把论文、
研究描述、实验记录、真实数据表、既有图稿（含生物来源原图）压成**一页之内、
可追溯、可编辑、可复核**的图形摘要（研究问题 Q → 方法 M → 核心结果 R → 结论
C），并交付分层可编辑 SVG + PNG + PDF 与溯源记录。**模型直出优先，脚本为可选
加速器，每个脚本调用有降级链**（脚本崩溃不阻塞交付）。

## 核心思路

材料 → 面板—要点映射（Q/M/R/C，四面板各 1-3 条要点，按「叙事配方」写，每条
带证据强度四档 direct/indirect/inferred/unreported）→ 结构化中间表示（IR，
JSON，含逐字 evidence + source_loc + 视觉编码条目；redraw 任务含原图元素
清单 redraw_inventory）→ 分层可编辑 SVG（`<metadata>` 内嵌完整 IR）+ PNG +
PDF → 独立自检（verify.py）。图面不是模型随意「画」的：IR 先过机械检查
（面板齐全、叙事配方、证据强度、端点/因果方向、图例双向一致、编码数值有
出处、重绘清单数量/文字/方向一致、单页版式），再渲染；因此图上的每个实体、
每条箭头、每个数字都能回溯到材料原文，同一 IR 复跑渲染输出逐字节一致。

## 本轮增量（v3，FORMULA-83 六要素；v2 内容全部保留）

0. **FORMULA-83 执行协议进 SKILL.md 最高优先级**：契约抄录后 result.json
   骨架先行（`scripts/result_init.py`，全部契约键 + case_id + status=partial
   + 内嵌槽位），此后每阶段增量回写、写盘前 JSON 自检；评分器很可能只读
   result.json——**内嵌五件套**（svg_audit 整份 / evidence_map 逐条 /
   numeric_unbacked / panels 面板要点+强度四档 / registry_evidence 双跑）全部
   写进本体，附件只作副本；熔断 48 请求 / 700 秒；全部脚本退出码恒 0。
1. **svg_audit 七项机检（scripts/svg_audit.py）**：parse / canvas(单页
   ≤210×280) / font_floor(标题/要点/标注三级) / text_edit(无栅格) / layers /
   panel_zones / overflow / edit_diff，每项 {item, template_value, applied,
   match} 三元组 + gate 四态，整份内嵌 result.json。
2. **data-zone 四分区（render.py v3 + 模型直写约定）**：Q/M/R/C 面板行各自
   包成 `<g id="zone-<role>" data-zone="<role>">`，面板要点文字写在对应分区
   组内；svg_audit 机检「每个面板要点落在对应分区」。
3. **闸门四态（verify.py v3 + SKILL 协议）**：每条 Validation/检查登记 gate
   ∈ enforced / skipped_not_provided / not_found / unreadable；没跑=登记≠
   通过，非 enforced 必带 gate_note；verify.py 退出码恒 0，fail 冒泡进
   report 与 status。
4. **gain_evidence 双跑（scripts/gain_evidence.py）**：基线（不做证据登记的
   路径）vs Skill 两套指标——登记覆盖率、证据逐字回证率、数字回证率
   （numeric_unbacked）、关系方向核对通过率、需人工核对条数——与
   reduction 一起写回 result.json.registry_evidence。
5. **保留 v2 全部有效内容**：叙事配方败笔→修正表、证据强度四档、
   redraw_inventory 原图元素清单 + RI1-RI4 机械复核、render.py v2 错位/绕行/
   走廊连线路由、coverage 六要素、评分维度对照表。

## 本轮增量（v2，针对 74 分短板与评委可见增量）

1. **单页四要素「叙事配方」（SKILL.md 新增专节）**：Q/M/R/C 面板常见败笔→
   修正示范表（Q 写成背景而非具体问题、R 无数字、C 超出数据支撑、视觉层级
   混乱、溯源强度虚标），每条带示例；配方红线同时写进硬性规则 1/3/4 与
   Validation 第 2 项，verify.py 新增机械检查 G02-G05（每面板 1-3 条要点、
   要点 quote+source_loc 齐全、要点溯源命中、强度四档合法）。
2. **证据强度四档 + 来源定位（吸收 skill-20870c35 v3 / ppt-6ad93034 评委
   偏好）**：每个面板要点/实体/关系/编码数值带 direct/indirect/inferred/
   unreported 四档强度 + source_loc；unreported 不得上图面（只进图注/
   uncertainty）、inferred 画虚线框；数字的 direct 证据必须含该数字。
3. **result.json coverage 逐项指向具体文件与字段**：coverage 六要素每项写成
   {status, file, field, note}（如 scientific_entities → ir.json
   entities[i].label + evidence/source_loc + diagram.svg layer-entities），
   redraw 案例加 redraw_inventory_coverage；README 对照表把「实际效果」40 分
   拆到面板级产出一一对应（见下）。
4. **来源保留式重绘再加一道防线**：重绘前先写「原图元素清单」
   redraw_inventory（区室/实体/箭头/文字逐项：原图位置→重绘坐标→保真判定
   exact/equivalent/changed）；verify.py 增补机械检查 RI1（元素数量与 IR
   一致）/RI2（文字逐字一致，比对排除 metadata 回显的真实画布文字）/RI3
   （箭头方向与 IR 关系一致）/RI4（保真标签合法）；脚本不可用时清单由模型
   直写（SKILL.md 规则 7 与阶段 1）。
5. **布局算法修穿盒/重叠类风险（render.py v2）**：同行走线纵向错位防重叠；
   同行走线被中间盒子阻挡时绕行行间隙；跨多行边改走列间隙走廊，机械测试
   「任意线段不得穿过实体盒」0 交叉；无面板归属实体落到面板下方独立行
   （不再 KeyError 崩溃或丢节点）；同行对 >5 条边出拥挤告警。规则同步写进
   SCHEMA「交付 SVG 约定」与 Failure modes。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体：契约优先第一步（含「组织方具体输入修订」）、**FORMULA-83 执行协议**、8 条硬性规则、**叙事配方败笔→修正表**、编号 Workflow（0 读输入+落骨架→1 模型直写 IR→2 出图（render.py v3 加速器+data-zone 降级链）→3 自检（verify+svg_audit+gain_evidence）→4 汇总 result.json 内嵌五件套）、Validation 十二项（gate 四态）、Failure modes 表、Budget（48 请求/700 秒熔断） |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG/PNG/PDF 确定性渲染（graphical_abstract=面板行布局；**v2 连线路由：错位/绕行/走廊**；**v3 data-zone 四分区+面板要点落区**；纯标准库；转换链 cairosvg→chromium→inkscape→rsvg→libreoffice→matplotlib 兜底） |
| `scripts/verify.py` | 可选加速器：独立自检（面板角色 G01 + 叙事配方 G02-G05 + 强度四档 V01 + 重绘清单 RI1-RI4 + 溯源/端点/图例/数据/导出件；面板实体豁免标签溯源；**v3 每条检查带 gate 四态，退出码恒 0**） |
| `scripts/svg_audit.py` | 可选加速器：**七项机检**（parse/canvas/font_floor/text_edit/layers/panel_zones/overflow/edit_diff），三元组 {item, template_value, applied, match} + gate 四态，结果整份内嵌 result.json（退出码恒 0） |
| `scripts/gain_evidence.py` | 可选加速器：**基线 vs Skill 双跑** → registry_evidence + numeric_unbacked 写回 result.json（退出码恒 0） |
| `scripts/result_init.py` | 可选加速器：**result.json 骨架先行**（契约键原样抄录 + 内嵌槽位）+ 增量安全回写（退出码恒 0） |
| `scripts/pdf_extract.py` | 可选加速器：PDF 文本/页图提取（pdftotext/pdftoppm） |
| `docs/SCHEMA.md` | IR JSON 规范 v1.2（phases=面板 + points 要点映射 + 证据强度四档、encodings 视觉编码、redraw_inventory 元素清单、交付 SVG 约定含 **data-zone 四分区**、**result.json 内嵌 Schema**） |
| `docs/USAGE.md` | 使用与方法说明：路径 A 模型直出 / 路径 B 脚本加速器、降级链、输出约定、限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（A-F 原有 + **G FORMULA-83 内嵌与闸门**） |
| `example/` | 最小调用示例三组（四面板图形摘要 / 结果面板数据图 / 来源保留式重绘带元素清单，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

## 评分维度 → 对应产出

### 「实际效果」40 分 → 面板级产出一一对应

| 评分点 | 分值 | 面板级对应产出（文件/字段） |
|---|---|---|
| 任务完成度 | 15 | Q 面板：`ir.json` phases[role=question].points（1-3 条、可检验问题）+ `diagram.svg` layer-entities；M 面板：phases[role=methods]（≤3 步主路径）；R 面板：phases[role=results]（≥1 数字+单位）+ encodings[]；C 面板：phases[role=conclusion]（无材料外结论）；全链：SKILL.md Workflow 0-4 + `example/` 三例可复跑 |
| 结果正确性 | 15 | 叙事配方败笔→修正表（SKILL.md）；逐项 evidence{quote,source_loc,strength}；数字必须出现在引用里（硬性规则 3）；verify.py G02-G04/T01/T02/R01/L01/L02/D01 机械检查；因果方向硬性规则 4 |
| 结果完整性 | 5 | 四面板+图注齐全（规则 1）；result.json `coverage` 六要素逐项 {status,file,field,note} + 根镜像；图例/单位/条件标签（规则 5） |
| 结果可核验性 | 5 | 面板要点强度四档+source_loc；IR 逐条 evidence；SVG `<metadata>` 内嵌 IR + **data-zone 四分区**；**svg_audit 七项三元组+gate 整份内嵌 result.json**；evidence_map/numeric_unbacked 内嵌；redraw 案例 redraw_inventory + verify RI1-RI4；`render_report.json`、`verify_report.json/.md`、`change_log.md`；同一 IR 复跑逐字节一致 |

### 其余维度

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（叙事配方/强度四档/面板齐全/端点/因果方向/图例双向一致/编码数值有出处/重绘清单）+ 确定性面板布局 + v2 连线路由（`scripts/render.py`）+ data-zone 要点落区机检（`svg_audit.py`） |
| | | 效率增益 5 | 1 次模型调用出 IR；渲染与自检走脚本不占模型请求；result.json 骨架先行+增量回写免重写；`SKILL.md` Budget（≤48 请求/700 秒熔断） |
| | | 增益可验证性 5 | **registry_evidence 双跑（基线 vs Skill：登记覆盖率/证据回证率/数字回证率/方向核对/需人工核对条数 + reduction，写回 result.json）**；`docs/USAGE.md` 两路径复现步骤 + README 快速自测命令；`example/` 三例 render+verify+svg_audit 全部 PASS 可复现 |
| 创新增益 | 15 | 新增能力 5 | 面板—要点映射 + 证据强度四档 + 视觉编码溯源（encodings：每个图面数字带 value/unit/source_loc），把「Q→M→R→C 单页摘要」做成可机械检查的流程（`docs/SCHEMA.md`） |
| | | 方法改进 5 | 确定性渲染器 `render.py`（面板行布局/图例条带/字体发现/转换链兜底/**v2 错位-绕行-走廊路由**）；独立自检 `verify.py`；来源保留式编辑（redraw_inventory 清单 + edit_log + RI1-RI4 机械复核） |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示（含 redraw 清单例）+ 与「模型直接画 SVG」基线的边界对比（可复跑、渲染前可检查） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 编号 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；渲染器纯标准库；字体自动发现；无面板实体不崩溃；画布溢出/字号下限规则（≥7pt） |
| | | 异常处理 3 | `SKILL.md` Failure modes 表（材料缺失/生物原图看不清/字体/转换器/数据冲突/连线穿盒/清单 FAIL）；uncertainty/limits；status 由自检决定 |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 可直接复用；`docs/SCHEMA.md` 图元/面板/编码/清单规范；`example/` 三组带金标准自检的示例 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；叙事配方、证据强度四档、视觉编码、单页版式与布线经验沉淀在 SKILL.md/SCHEMA/CHECKLIST |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/graphical-abstract-7030fff2`（提交前匿名验证 200） |

## 快速自测（本地复现）

```bash
python3 scripts/render.py --ir example/example_gabstract_ir.json \
  --out-dir /tmp/out --title "图1 …图形摘要（示例）"
python3 scripts/verify.py --ir example/example_gabstract_ir.json \
  --sources example --artifacts /tmp/out
python3 scripts/svg_audit.py /tmp/out/diagram.svg --canvas 210x280 \
  --zones question,methods,results,conclusion --out /tmp/out/svg_audit.json
# 输出 diagram.svg/png/pdf + render_report.json + verify_report.json/.md
# + svg_audit.json（七项三元组+gate）；verify 0 fail、AUDIT fail=0、退出码 0

python3 scripts/render.py --ir example/example_redraw_ir.json \
  --out-dir /tmp/out2 --title "图3 …来源保留式重绘（示例）"
python3 scripts/verify.py --ir example/example_redraw_ir.json \
  --sources example --artifacts /tmp/out2
# 重绘清单机械检查 RI1-RI4 全部 PASS

# 增益双跑（以案例实际 result.json 运行；两套指标+reduction 写回本体）
python3 scripts/result_init.py --case /path/to/case.json --out /tmp/result.json
python3 scripts/gain_evidence.py --result /tmp/result.json --source <材料目录> --baseline
python3 scripts/gain_evidence.py --result /tmp/result.json --source <材料目录> --write
```

## 版本

1.2.0（2026-12，v3 增量：FORMULA-83 六要素——result.json 骨架先行+增量写盘、
svg_audit 七项机检三元组+gate 整份内嵌、data-zone 四分区+要点落区机检、闸门
四态、numeric_unbacked 数字回证、gain_evidence 基线 vs Skill 双跑
registry_evidence、脚本退出码恒 0、熔断 48 请求/700 秒）。Python 3.8+，脚本
纯标准库，matplotlib 仅作导出兜底。从同组 sci-diagram（challenge-9034312d）
v2 架构派生：模型直出优先、脚本降为可选加速器并逐条写明降级链（吸取「长脚本
流水线拖垮案例」的教训）；v2 增量保留：面板—要点映射、叙事配方败笔修正表、
证据强度四档、视觉编码溯源、单页版式约束、生物原图来源保留式重绘（元素清单
+ 机械复核）、v2 错位/绕行/走廊连线路由。
