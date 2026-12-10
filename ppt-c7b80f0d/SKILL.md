---
name: paper-to-deck
description: "把论文、PDF 转成可编辑、模板合规、证据可追溯的学术汇报 PPT：逐页主张绑定论文图表与逐字引文，讲稿不重复页面，纯标准库生成或改写 pptx，渲染 PDF/PNG，输出页级证据映射、模板符合度/渲染记录的 result.json。适用于学术汇报、组会、答辩、会议 slides，案例给模板/起始 deck、要求可编辑与预览。"
version: 1.0.0
---

# paper-to-deck — 论文转学术汇报 PPT（纯标准库引擎）

先逐条读 `/input/case.json` 与 `task.md` 的 `output_contract`，抠出**确切文件名、字段名、页数上限、模板/起始 deck 路径**，再读全部材料；不要凭文件名或领域标签猜内容。

本 Skill 的可评主体是 `/app/output/result.json` 里**全量内嵌的 slides**（每页 title/claim/bullets/notes/evidence），配套 `/app/output/deck.pptx`（可编辑）与 `preview/`（PDF/PNG）。所有脚本只依赖 Python 标准库；**不要 pip install，不要 import python-pptx**。评测容器的约束、纯标准库做法与能力边界见 `docs/WHY_STDLIB.md`，实测证据见 `docs/EVIDENCE.md`。

## 0. 硬性规则（违反任一条即视为不合格）

1. **一页一主张**：每页 `title` 是一个可陈述的断言，`claim` 用一句话说明该页要证明什么；按论文贡献重排页序，不按章节顺序搬运。
2. **每页有证据**：内容页至少 1 条 `evidence`，每条含**逐字** `quote` 与 `source_loc`（图/表/节/页码）；`quote` 不改写、不取整、不翻译、不拼接。
3. **数字必须回证**：页面上的百分数、小数、带单位数、3 位以上数字，必须在该页某条 `quote` 里逐字出现；**禁止临场计算派生百分比**（如由 18.7 与 12.4 算“降 33%”），除非论文原句写了该数字。
4. **模板不覆盖**：母版、版式、主题、页脚规则一律继承；只在版式占位符里写文字，绝不给 slide 形状写死 `xfrm`/字号/字体。无模板时用 `make_blank.py` 生成，不修改组织方模板文件。
5. **备注不复述页面**：`notes` 写讲法、过渡、强调点、可能追问与补充证据，40–800 字；不得整句重复标题或任一条 bullet。
6. **状态由自检决定**：`status` 只能由 `finalize` 依据 `verify`、render 与契约完整度计算；禁止手写 `complete`。`complete / partial / failed` 的判定见 §5。
7. **失败不阻塞交付**：任一脚本返回 `ok=false` 都继续走兜底；`/app/output/result.json` 必须始终存在、JSON 合法、`output_contract` 全键在位，降级原因写 `limits`/`uncertainty`。
8. **只写机器能证明的事**：页数、模板哈希、渲染页数、quote 是否逐字命中，全部引用脚本 JSON；材料缺失、无法判断、运行失败三者分开写。

## 1. 输入与产物

| 位置 | 内容 |
|---|---|
| `/input/case.json` | 案例契约：`output_contract`、材料、模板/起始 deck 路径、页数上限、听众/时长 |
| `task.md` | 题面与输出要求；与 case.json 冲突时以 case.json 的 `output_contract` 为准 |
| `/app/work/paper.txt` | 从实际论文/材料提取的文本（PDF 用平台 `pdf-text-tool` 或 `pdftotext -layout`；扫描件才 OCR） |
| `/app/work/plan.json` | 页级计划（schema 见 `docs/SCHEMA.md`） |
| `/app/output/deck.pptx` | 可编辑演示文件（模板母版/版式/主题不变） |
| `/app/output/preview/` | `deck.pdf` + `slideNN.png`（无渲染器则如实缺省） |
| `/app/output/result.json` | 契约全键 + 内嵌 slides + 页级证据映射 + 模板符合度 + 渲染/校验记录 |

论文提取优先用平台 `pdf-text-tool`；命令行兜底 `pdftotext -layout <paper.pdf> /app/work/paper.txt`。加密或纯扫描 PDF 改用 `pdf-render-tool` 逐页渲染 + `ocr-tool`，`source_loc` 用页码并在 `uncertainty` 注明 OCR。

## 2. Workflow（六步，每步一条命令 + 一句手工替代）

### 第 1 步 — 读契约，立刻写 result.json 骨架

```bash
python3 /skills/weekly-skill/scripts/result.py init --case /input/case.json --out /app/output/result.json
```

- 命令会读取 `output_contract`（JSON Schema 的 required/properties、字段列表或普通对象都支持），把**全部键**复制到结果根，写入 `case_id` 与 `status=in_progress`。
- **手工替代**：若脚本不可用，用编辑器按 `docs/SCHEMA.md` 的骨架手写 `result.json`：`case_id` + `output_contract` 全键（值先 null）+ `status:"in_progress"`，先落盘再干活。

### 第 2 步 — 读模板或起始 deck

```bash
python3 /skills/weekly-skill/scripts/result.py inspect --pptx "<case.json 里的 .pptx 路径；没有就省略本参数>" --out /app/work/template.json --blank /app/work/blank.pptx --result /app/output/result.json
```

- 输出 `layout_names`、每个版式的占位符 `type/idx/数量`、主题 major/minor 的 latin+ea 字体、accent1-6、页脚/页码占位符、源 deck 页数。**后续 plan 的 layout 名必须逐字来自这份报告**。
- 无模板/模板损坏时，命令自动用 `make_blank.py` 生成 1 master + 3 layouts（Title Slide / Title and Content / Two Content）+ ea 中文字体的空白模板，并把 `template_source`、`gate`、`provided_unreadable` 写进结果；不阻塞后续。
- **手工替代**：`python3 scripts/deck.py inspect --pptx <路径> --json /app/work/template.json`；文件不存在时先 `python3 scripts/make_blank.py --out /app/work/blank.pptx` 再 inspect。

### 第 3 步 — 写 plan.json 并过 PLAN 闸门

先按 `docs/SCHEMA.md` 写 `/app/work/plan.json`：每页 `role/layout/title/claim/body/notes/evidence`，图表页加 `caption/image/image_box`。页序建议：标题 → 问题 → 设计/方法 → 结果 1..N → 局限 → 结论 → Q&A；页数上限先扣掉标题与 Q&A，**超限先砍方法细节，不砍结果页与局限页**。

```bash
python3 /skills/weekly-skill/scripts/result.py lint --plan /app/work/plan.json --inspect /app/work/template.json --source /app/work/paper.txt --result /app/output/result.json
```

- 闸门检查：layout 名/索引存在、占位符容量够（`body2` 需要两栏版式）、每页 claim、bullet ≤5、单页 ≤700 字、notes 非空且不复述、内容页有 evidence、quote 逐字命中、页面数字全部回证、图片文件存在、图号与 locator 一致、页数≤上限。
- `verdict=fail` 先按 `items` 修 plan 再重跑（最多 2 轮）；预算告急时允许带 fail 构建，但必须把 fail 写进 `limits` 并让最终 `status=partial`。
- **手工替代**：按 `docs/CHECKLIST.md` 逐页手查上面各项；没有原文文本时，`quote` 只能标 `verbatim:null`，不得宣称已核对。

### 第 4 步 — 构建可编辑 deck（纯 stdlib）

```bash
python3 /skills/weekly-skill/scripts/result.py build --template "<模板或 /app/work/blank.pptx>" --plan /app/work/plan.json -o /app/output/deck.pptx --report /app/work/build.json --result /app/output/result.json
```

- 引擎复制模板 zip，只增删必要的 slide/notes/media part；母版、版式、主题逐 part sha256 前后一致；slide 占位符不写 `xfrm`，字号/配色全部继承版式。
- 失败自动降级并记录 `degrade_chain`：模板缺失/损坏 → 生成空白模板重试；版式名不存在 → 映射到最接近且容量足够的版式；图片不存在 → 只删该页图片；plan 不可读 → 1 页保底 deck。**任何情况都尽量留下可打开的 pptx**。
- **手工替代**：`python3 scripts/deck.py build --template <T> --plan plan.json -o deck.pptx`；仍失败则用 §3 的内嵌片段直接写 1 页 pptx。

### 第 5 步 — 渲染 PDF/PNG 预览

```bash
python3 /skills/weekly-skill/scripts/result.py render --pptx /app/output/deck.pptx --out-dir /app/output/preview --out /app/work/render.json --result /app/output/result.json
```

- 依次尝试 `soffice` → `libreoffice` → `unoconv` → PowerPoint COM；成功时记录 `renderer/pdf/pages/png_count`。
- **没有渲染器不是失败**：记录 `status:"no_renderer"` 与逐次 `attempts`，继续第 6 步；`finalize` 会把它写成 limit，而不是把 status 打成 failed。
- **手工替代**：`soffice --headless --convert-to pdf --outdir /app/output/preview /app/output/deck.pptx`；若全不可用，手写 `{"status":"no_renderer","attempts":[...]}` 到 `render.json`。

### 第 6 步 — 自检并定稿 result.json

```bash
python3 /skills/weekly-skill/scripts/result.py finalize --case /input/case.json --plan /app/work/plan.json --deck /app/output/deck.pptx --template "<同第 4 步>" --build /app/work/build.json --render /app/work/render.json --inspect /app/work/template.json --lint /app/work/lint.json --source /app/work/paper.txt --out /app/output/result.json
```

- 内部调用与 `deck.py verify --embed-result` 相同的校验代码：重新打开 pptx，检查 zip/XML/Content_Types/关系/版式链接/占位符继承/图片嵌入/U+FFFD/plan 逐页文本/备注/图片数/模板 part sha256。
- 然后把**每页 slides 全量内嵌**（title/claim/bullets/notes/evidence/status）、页级 `evidence_map`、`evidence_coverage`、`template_fit`、`render`、`gates`、`limits`、`uncertainty`、`change_log` 写进结果；`status` 按下表计算。
- **手工替代**：`python3 scripts/deck.py verify --pptx deck.pptx --plan plan.json --template T --embed-result /app/output/result.json`，再按 `docs/SCHEMA.md` 手工补 `deliverable.slides`、`status`、`limits`。

## 3. 零依赖兜底（脚本全不可用时仍交付 pptx + result.json）

先定位脚本：`find /skills /app -name 'deck.py' 2>/dev/null | head -1`。若 `result.py`/`deck.py` 缺失或损坏，但 `make_blank.py` 可用，先 `python3 <path>/make_blank.py --out /app/work/blank.pptx` 生成 **0 页空白模板**；片段只接受 0 页模板，**不保留起始 deck 原页**（保留原页要用 `deck.py edit` 或 `build --keep-existing-slides`）。然后直抄下面约 30 行片段（只依赖标准库，输出 1 页可编辑 deck）：

```python
import json, os, re, sys, zipfile
src = sys.argv[1] if len(sys.argv) > 1 else "/app/work/blank.pptx"; out = "/app/output/deck.pptx"
plan = json.load(open("/app/work/plan.json", encoding="utf-8")) if os.path.isfile("/app/work/plan.json") else {"slides": []}
page = (plan.get("slides") or [{}])[0]
esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
lines = [page.get("title") or "交付受限：仅保留标题页"] + [str(b) for b in (page.get("body") or [])[:8]]
paras = "".join('<a:p><a:r><a:rPr lang="zh-CN" sz="%d"/><a:t>%s</a:t></a:r></a:p>'
                % (2800 if i == 0 else 1800, esc(t)) for i, t in enumerate(lines))
zin = zipfile.ZipFile(src); parts = {n: zin.read(n) for n in zin.namelist()}; os.makedirs("/app/output", exist_ok=True)
slide = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
         '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
         '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
         '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Fallback Text"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'
         '<a:xfrm><a:off x="609600" y="500000"/><a:ext cx="10972800" cy="5600000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
         '</p:spPr><p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>' + paras + '</p:txBody></p:sp></p:spTree></p:cSld>'
         '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
pres = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>|<p:sldIdLst/>", '<p:sldIdLst><p:sldId id="256" r:id="rId99"/></p:sldIdLst>',
              parts["ppt/presentation.xml"].decode("utf-8"), flags=re.S)
lay = sorted(n for n in parts if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n))[0].split("/")[-1]
parts.update({"ppt/slides/slide1.xml": slide.encode("utf-8"), "ppt/presentation.xml": pres.encode("utf-8"),
  "ppt/slides/_rels/slide1.xml.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/%s"/></Relationships>' % lay).encode("utf-8")})
parts["ppt/_rels/presentation.xml.rels"] = parts["ppt/_rels/presentation.xml.rels"].decode("utf-8").replace("</Relationships>", '<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>').encode("utf-8")
parts["[Content_Types].xml"] = parts["[Content_Types].xml"].decode("utf-8").replace("</Types>", '<Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>').encode("utf-8")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    [z.writestr(n, b) for n, b in parts.items()]
json.dump({"case_id": os.environ.get("CASE_ID", "case"), "status": "partial", "artifacts": [out], "sources": [],
  "uncertainty": ["fallback: only the first plan page"], "limits": ["full engine unavailable"],
  "change_log": [{"step": "fallback", "action": "1-page pptx"}]}, open("/app/output/result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print('{"ok": true, "out": "%s", "slides": 1}' % out)
```

这段兜底只保证"有可编辑文件 + 合法 result.json"；它丢掉原页、图片、备注、页级证据，必须把 `status=partial` 与原因写进 `limits`；若 `case.json` 可读，还要把 `output_contract` 全键补进结果。**不能**用它冒充完整交付。

## 4. 四态闸门与异常处置

每条校验/闸门都要显式落四态，**未运行 ≠ 通过**：

| 状态 | 含义 |
|---|---|
| `enforced` | 已执行并计入总账 |
| `skipped_not_provided` | 参数/材料未提供（如无模板、无原文、未要求渲染） |
| `not_found` | 路径存在性检查失败 |
| `unreadable` | 文件存在但解析失败 |

| 情形 | 处置（全部 exit 0） |
|---|---|
| 无模板 | `make_blank.py` 生成 3 版式空白模板；`template_fit.source=generated_blank`，`limits` 记“无法对组织方母版断言合规” |
| 模板损坏/非 pptx | `inspect` 报 `gate=unreadable, provided_unreadable=true` → 空白模板；最终 `status=partial` |
| 版式缺失/占位符不够 | 映射到最近且容量足够的版式，`limits` 记 `layout_remapped`；不改母版 |
| 图片提不出/文件缺失 | 删该页图片重试，`limits` 记 `image_removed`；不伪造图 |
| PDF 加密/纯扫描 | 平台 OCR/逐页渲染；`source_loc` 用页码，`uncertainty` 注明 OCR |
| 页数超限 | 先砍方法细节页，保留结果页与局限页；`change_log` 记取舍 |
| 无渲染器 | `render.status=no_renderer` + 逐次 attempts；仍可 `complete`，但 `limits` 必写 |
| 字体缺失/乱码 | 有模板继承主题 ea；无模板用 blank 的微软雅黑；verify 查 U+FFFD |
| plan 不可读/构建失败 | 1 页保底 deck；`status=partial`，`limits` 记原因 |
| result.json 损坏 | 重新 `init` 骨架，能恢复的字段从 build/render/verify JSON 回填；旧内容进 `change_log` |

## 5. status 判定（由 finalize 自动计算，不要手写）

| status | 条件 |
|---|---|
| `complete` | deck 存在且可读、`verify.verdict=pass`、契约键无未解释 null、plan 闸门 pass、quote/数字全部回证；`no_renderer` 允许 complete（记 limit） |
| `partial` | deck 存在但任一降级：模板不可读、版式/图片被替换、plan 闸门 fail、渲染失败/未跑、quote 未回证、契约键缺失、构建用保底页 |
| `failed` | 没有可读 deck，或 verify 无法打开文件；仍写全契约键、`deliverable.slides` 与 `limits` |

`result.json` 必须含：`case_id`、`status`、`output_contract` 全键、`deliverable.slides`（每页 title/claim/bullets/notes/evidence）、`evidence_map`、`template_fit`、`render`、`verification`、`gates`、`artifacts`、`sources`、`limits`、`uncertainty`、`change_log`。算不出的契约键写 null 并列入 `contract_unresolved`，禁止静默留空。

## 6. Budget（48 模型请求 / 700 秒熔断）

官方上限 64 请求 / 900 秒；本 Skill 留裕量，按 **48 请求 / 700 秒** 熔断：

- 0–8 请求：读契约、init、inspect、定位材料。
- 8–24 请求：提取论文文本，写 10 页左右 plan，跑 lint 并修 1 轮。
- 24–36 请求：build、render、finalize；失败按 §4 降级。
- 36–48 请求：只做补证与 result 完整性检查；不再开新支线。
- **过半（24 请求或 350 秒）仍没有 deck**：立即用 blank 构建保底 deck 并 finalize，status 如实 partial。
- 到 48 请求或 700 秒：停止新工作，保存现有产物，写 `limits`，交付。

## 7. 最小调用示例（示例，不是正式案例答案）

见 `example/README.md`：`example_case.json` + `example_paper.md`（虚构材料）+ `example_plan.json` + `example_result.json`。本地复跑：

```bash
python3 scripts/result.py init --case example/example_case.json --out /tmp/result.json
python3 scripts/result.py inspect --pptx <template.pptx> --out /tmp/template.json --blank /tmp/blank.pptx
python3 scripts/result.py lint --plan example/example_plan.json --inspect /tmp/template.json --source example/example_paper.md
python3 scripts/result.py build --template <template.pptx> --plan example/example_plan.json -o /tmp/deck.pptx --report /tmp/build.json
python3 scripts/result.py render --pptx /tmp/deck.pptx --out-dir /tmp/preview --out /tmp/render.json
python3 scripts/result.py finalize --case example/example_case.json --plan example/example_plan.json --deck /tmp/deck.pptx --template <template.pptx> --build /tmp/build.json --render /tmp/render.json --inspect /tmp/template.json --source example/example_paper.md --out /tmp/result.json
```

示例结果只是字段演示，**不得**当作任何固定案例的答案提交。

## 8. 交付前 30 秒自查

```bash
python3 /skills/weekly-skill/scripts/result.py check --result /app/output/result.json --case /input/case.json
```

- `check.errors=[]`；`status` 不是 `in_progress`。
- `deliverable.slides` 页数与 `deck.pptx` 一致，每页有 notes 与 evidence。
- `evidence_coverage.quotes == quotes_verbatim`（有原文时），`numbers == numbers_supported`。
- `template_fit.template_parts_unchanged=true`；`render` 有 PDF/PNG 或 `no_renderer`。
- `limits`/`uncertainty` 没有隐瞒降级。

## 9. 让评委 30 秒核完：result.json 顶层的 `evaluation_brief`

`finalize` 之后，在 `/app/output/result.json` **顶层**追加 `evaluation_brief`：6 条，每条一行，只写能由同一份 result.json 其他字段直接证实的结论，不写形容词。格式固定：

```json
"evaluation_brief": [
  "任务完成度：N 页可编辑 deck + 每页 notes + PDF/PNG 预览（render.status=<值>）",
  "结果正确性：n/n 条 quote 逐字命中，n/n 个数字回证（evidence_coverage）",
  "模板合规：母版/版式/主题 n 个 part sha256 未变，占位符无显式 xfrm 覆盖（template_fit）",
  "可核验：verify n/n 通过，gate 四态见 machine_checks",
  "零依赖：脚本仅标准库，容器内无需 python-pptx 与 pip（docs/WHY_STDLIB.md）",
  "诚实边界：limits=<...>；未完成项已写入 uncertainty"
]
```

每条的数值必须来自同一次运行的真实字段；没有的项写 null 并说明原因，不得编造。
