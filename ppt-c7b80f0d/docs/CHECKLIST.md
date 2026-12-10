# 交付自检清单（CHECKLIST）

按顺序打勾；任何一项"未运行"都必须在 `result.json` 的 `gates`/`limits`/`uncertainty` 里显式登记，**未运行 ≠ 通过**。

## A. 契约与材料（构建前）

- [ ] 已逐条读 `/input/case.json` 与 `task.md` 的 `output_contract`，把**确切文件名/字段/页数上限/模板路径**抄进 `/app/work/contract_notes.md`。
- [ ] `result.json` 已存在且 JSON 合法；`case_id` 正确；`output_contract` 全键在根；`status=in_progress`。
- [ ] 已读实际材料，而不是凭文件名/领域标签猜内容；PDF 有实际提取文本；扫描件已 OCR 或逐页渲染。
- [ ] 模板/起始 deck 路径存在；`template.json` 记录了 `layout_names`、占位符 `type/idx`、主题 ea 字体、页脚/页码占位符。
- [ ] 页数上限已换算成内容页数（扣掉标题/Q&A）；取舍写进 `change_log`。

## B. 页级内容（plan.json）

- [ ] 页序按论文贡献组织：问题 → 设计/方法 → 结果 1..N → 局限 → 结论；不是按章节顺序搬运。
- [ ] 每页 `title` 是一个可陈述的断言；内容页有 `claim`（一句话）。
- [ ] 每页 bullets ≤5；单页可见文字 ≤700 字符；长句已改写成可讲述的短语。
- [ ] 每个 `layout` 名逐字存在于 `template.json.summary.layout_names`；`body2` 只用在两栏版式。
- [ ] 内容页至少 1 条 `evidence`；每条含非空逐字 `quote` + 非空 `source_loc`。
- [ ] 每条 quote 在原文中逐字命中（`lint` 的 `quotes_verbatim == quotes`）；没有改写、取整、翻译、拼接。
- [ ] 页面上的百分数/小数/单位数/3 位以上数字全部能在该页 quote 中逐字找到（`numbers_supported == numbers`）。
- [ ] 没有临场计算的派生百分比；没有把示意图当实验数据；示意图题注写明"示意"。
- [ ] 图/表编号与 `source_loc` 一致；图注保留编号、单位、`n`、误差线说明。
- [ ] 每页 `notes` 40–800 字，写讲法/过渡/追问/边界；不整句重复标题或 bullet。
- [ ] 图片路径存在；同页有图 + caption 时，`image_box` 放在右下方，避免 caption 占位符被图压住。
- [ ] 页数未超上限；超限时先砍方法细节页，结果页/局限页保留。

## C. 构建后（deck.pptx）

- [ ] `result.py build` 返回 `ok=true`；`degrade_chain` 为空或已逐条解释。
- [ ] `verify` 12 项全过（或非关键项 `skipped_not_provided` 且已登记）：
  - [ ] `zip_integrity`：OPC zip 可读，`testzip()=None`
  - [ ] `xml_wellformed`：所有 `.xml/.rels` 可解析
  - [ ] `content_types_cover_parts`：每个 part 有 Default/Override
  - [ ] `sldIdLst_count`：`sldIdLst` 数 == slide part 数
  - [ ] `no_orphan_rels`：无悬空/孤儿关系
  - [ ] `slide_layout_links`：每页 slide 指向存在的 layout
  - [ ] `placeholder_in_layout`：每个 `ph(type,idx)` 在 layout 中存在
  - [ ] `placeholder_no_xfrm`：slide 占位符无显式 `<a:xfrm>`
  - [ ] `image_embed_valid`：每个 `a:blip r:embed` 指向存在的 media part
  - [ ] `cjk_no_replacement_char`：无 U+FFFD
  - [ ] `plan_conformance`：逐页 layout/text/notes/images 与 plan 一致
  - [ ] `template_parts_unchanged`：母版/版式/主题逐 part sha256 不变
- [ ] 用 PowerPoint 打开无"修复"提示（本机 COM 证据：`open_ok=true`、`Slides` 正确、`Layouts` 名称正确）。
- [ ] python-pptx 回读：页数、标题、备注、图片数正确；所有 run `font.size=None`（继承版式）。

## D. 渲染（preview/）

- [ ] `render.status` 为 `rendered` 且 `pdf_pages == slide_count`；`png_count == slide_count`。
- [ ] PDF 非空、PNG 非空；抽检 3 页（标题/结果/结论）无溢出、无遮挡、页码正确。
- [ ] 无渲染器时：`render.status=no_renderer`，`attempts` 记录每个渲染器，`limits` 写明"预览缺失，deck 仍可编辑"；**不伪造 PDF**。
- [ ] 换机/换字体后版式不崩：模板主题 ea 字体存在；无模板时 blank 主题写微软雅黑或容器实存 CJK 字体。

## E. result.json 完整性

- [ ] `status` 不是 `in_progress`；`status_reason` 可解释。
- [ ] `contract_keys` 全部在根；`contract_unresolved` 为空（complete 时）。
- [ ] `deliverable.slides` 页数 == deck 页数；每页含 `title/claim/bullets/notes/evidence/status`。
- [ ] `evidence_map` 每页有 `quotes` + `source_loc` + `verbatim`；`evidence_coverage` 数字自洽。
- [ ] `template_fit` 有 `source/masters/layout_count/theme/template_parts_unchanged`。
- [ ] `render` 有 `status/pdf/pdf_pages/png_count/attempts`。
- [ ] `verification` 是机器输出，不是手写；`summary.total/matched/failed` 自洽。
- [ ] `gates` 六道闸门都有四态；`limits`/`uncertainty` 没有隐瞒降级。
- [ ] `artifacts` 列出 deck + PDF + PNG 的实际路径（存在才列）。
- [ ] `check` 命令 `errors=[]`。

## F. 四种状态的写法（每个闸门必须显式）

| 状态 | 何时用 | 例子 |
|---|---|---|
| `enforced` | 已执行并计入总账 | `template_fit.gate=enforced` |
| `skipped_not_provided` | 参数/材料未提供 | 未给模板、未给原文、未要求渲染 |
| `not_found` | 路径不存在 | `--source /app/work/nope.txt` |
| `unreadable` | 存在但解析失败 | 加密 PDF、损坏 pptx |

`gate=skipped_not_provided` 的结论只能写"未核对"，不能写"通过"。

## G. 负例（必须全部 exit 0，且 status/limits 如实降级）

| 负例 | 期望 |
|---|---|
| 模板缺失 | `inspect` 生成 blank；`template_fit.source=generated_blank`；build 成功；`limits` 写明无法对组织方母版断言合规 |
| 模板损坏 | `provided_unreadable=true`；blank 兜底；最终 `status=partial` |
| plan 缺 layout | build 自动映射到容量足够的版式；`layout_remapped` 入 limits；最终 partial |
| 图片不存在 | 只删该页图片；`image_removed` 入 limits；deck 仍可打开；最终 partial |
| plan 不可读 | 1 页保底 deck；`plan_unreadable` 入 limits；最终 partial/failed 但不空手 |
| 无渲染器 | `no_renderer` + attempts；deck 仍交付；允许 complete，但 limit 必写 |
| 契约缺失 | 默认键骨架 + `contract_unresolved`；`gates.contract=not_found`；最终 partial |
| deck 打不开 | `verify.verdict=fail`；`status=failed`；仍写全契约键、slides、limits |

## H. 最后 30 秒

```bash
python3 /skills/weekly-skill/scripts/result.py check --result /app/output/result.json --case /input/case.json
```

- [ ] `errors=[]`，`status` 已定稿。
- [ ] 文件清单：`result.json`、`deck.pptx`、`preview/deck.pdf`（或 no_renderer）、`preview/slideNN.png`（或 no_renderer）。
- [ ] 提交包内没有 `__pycache__`、`.pptx/.pdf/.png` 等二进制；全部 UTF-8 文本。
- [ ] `GITHUB_URL.txt` 第一行是公开链接。
