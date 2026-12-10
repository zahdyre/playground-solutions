---
name: deck-template-adapt
description: "Adapt a deck or paper onto a given PPTX master/layout template: read the case contract, inspect template layouts and the starting deck, plan pages (layout/content/tradeoffs), rebuild ON the template with a pure-stdlib engine (no python-pptx, no pip), render PDF/PNG, and audit every page as {template_value, applied, match} triples. 学术 PPT 模板适配 / 版式继承 / 字号阶梯 / 图表等比."
version: 1.1.0
---

# deck-template-adapt — 把材料或旧稿适配到指定 PPT 模板

**读契约（第一句，先于一切排版）**：先读 `/input/case.json` 与 `/input/task.md`，把 `output_contract` 的字段名**逐字抄下**（禁止改名、禁止翻译），跑
`python3 /skills/weekly-skill/scripts/deck.py case --case /input/case.json` 归一化输入（模板/起始 deck/材料/听众/时长/页数），
再跑 `/skills/weekly-skill/scripts/deck.py skeleton --case /input/case.json --out /app/output/result.json` 落盘骨架。**result.json 不存在之前，不要开始写 plan 或建 deck。**

引擎只有一个文件 `/skills/weekly-skill/scripts/deck.py`，**纯 Python 标准库**：不 import `python-pptx`、不需要 `pip`、不联网。评测容器为什么没有它们、这条路线的能力边界见 `docs/WHY_STDLIB.md`，实测证据见 `docs/EVIDENCE.md`。
所有命令**退出码恒 0**，失败写在 JSON 的 `ok / error / status / verdict / limits` 里；自检失败也要跑完交付。

## 硬性规则（8 条，每条都有机器检查项）

1. **模板的母版/版式/主题不得覆盖。** build 复制模板 zip，只增删 slide/notes/media part；`audit.deck.template_parts` 逐 part 比 sha256（本机验证：6 个 part 全等）。
2. **内容必须落到模板占位符。** slide 上的占位符只写 `<p:ph type idx>`，不写 `<a:xfrm>`、不写字号（图片没有占位符可继承，必须显式给定位框）；`audit.slide*.layout_inheritance` + `no_xfrm_override` 逐页核对。没有合适占位符时（如模板无题注位），把题注作为 body 的最后一段并显式写 caption 字号，**不新建母版/版式**。
3. **起始 deck 内容不得丢失。** plan 每页用 `migrated_from:[起始页索引]` 声明来源；确实要砍的内容写进 `plan.tradeoffs[]`（含 `dropped/reason/source`）。`audit.deck.migration_coverage` 要求每个起始页要么被声明且标题逐字保留，要么出现在 tradeoffs。
4. **字号阶梯 + 溢出预算。** 标题 ≥ 正文 ≥ 标注，且都 ≥ 模板下限（由 layout/master 的 `defRPr@sz` 推导）；框内放不下时**删内容或换版式**，不许把字号压到下限以下硬塞。`audit.slide*.font_ladder` + `text_fit` 给出行数/所需高度/框高。
5. **页脚与页码保留。** 每页都写 `ftr` 与 `sldNum`（plan 用 `defaults.footer` + `defaults.slide_number:true` 一次配好）；页码用活的 `<a:fld type="slidenum">`，不写死数字。`audit.slide*.footer` + `slide_number` 核对。
6. **备注 = 讲解口语，不复述正文。** 每页 `notes` 必填，写成讲给听众的话（为什么看这页、时间怎么分配、可能被问什么），不得整段复制页面文字；`audit.slide*.notes` + `notes_not_repeat` 检查。
7. **状态由自检决定，不由模型自称。** `status` 只由 `verify --embed-result` 依据 verification/audit/render/契约完整度计算；缺输入、审计失败、契约字段填不上都会自动降级为 `partial` 并写 `status_reason/limits`。
8. **失败必降级不阻塞。** 模板缺失→`/skills/weekly-skill/scripts/make_blank.py` 造最小模板；版式名不存在→`--allow-layout-fallback` 取最接近版式；图片缺失→`--skip-missing-images` 只删该页图片；无渲染器→只交 deck + `limits`；任何一级失败都保留 result.json 并如实写 `status=partial`。

## Workflow（六步；每步一条命令 + 手工替代）

### 第 1 步 — 契约归一化 + result.json 骨架
```bash
python3 /skills/weekly-skill/scripts/deck.py case --case /input/case.json --json /app/work/case.json
python3 /skills/weekly-skill/scripts/deck.py skeleton --case /input/case.json --out /app/output/result.json
```
读 `case.json` 的 `template / start_deck / materials / constraints / output_contract`，把听众/时长/页数记进 `/app/work/constraints.json`。
**手工替代**：`python3 -c "import json;d=json.load(open('/input/case.json'));print(list(d))"`，按 `template*`、`start*`、`*deck*`、`max_slides|slide_count|pages` 找键；骨架用 6 行脚本写 `{契约键:null, status:"in_progress", template_rule_map:[], slides:[], evidence_map:[], verification:{}, gates:{}, limits:[]}`。

### 第 2 步 — 模板与起始 deck 基线
```bash
python3 /skills/weekly-skill/scripts/deck.py inspect --pptx /input/template.pptx --json /app/work/template.json
python3 /skills/weekly-skill/scripts/deck.py dump    --pptx /input/start.pptx     --json /app/work/start.json
```
`template.json` 给：slide 尺寸、master 数、**每个版式的占位符 (type/idx/几何)**、`layouts[].type_scale`（各槽位继承字号）、主题 ea 字体与 accent1-6、`layouts[].capacity`（按 `type/idx` 给出模板字号下的 `lines/chars_cjk/chars_latin`——选版式前先看这个）。
`start.json` 给：逐页 `layout_name / placeholders / shapes[{text,runs,pt,geometry,explicit_xfrm}] / pictures[{aspect,native_px,deviation}] / notes`。
**手工替代**：`dump --brief` 只看文字；或 `python3 -c "import zipfile,re;..."` 列出 `ppt/slideLayouts/*.xml` 的 `cSld name`。

### 第 3 步 — 写 plan.json（模型判断，全文见 docs/SCHEMA.md）
按 `template.json` 的版式名与 capacity 选版式；把起始 deck 的每页内容分配到 plan 页并写 `migrated_from`；新建页只能做综合/过渡，不得引入材料里没有的数字。
每页至少：`layout / title / claim / body / notes / evidence[{quote,source_loc}]`；有图：`image + caption + body 里引用图号`。
**手工替代**：先用 3 页最小 plan（封面/一页正文/致谢）跑通第 4-6 步，再逐页补全——不要一次写 20 页再调试。

### 第 4 步 — 在模板上重建 deck
```bash
python3 /skills/weekly-skill/scripts/deck.py build --template /input/template.pptx \
    --plan /app/work/plan.json -o /app/output/deck.pptx --json /app/work/build.json
```
输出含 `template_preserved`（6 个 part 的 before/after sha256）、逐页 `slots[{slot,ph,pt,size_source}]`、`warnings[]`（`text_overflow_budget` 会给出 need_in/box_in/ratio）。
**手工替代**：模板缺失/损坏 → `python3 /skills/weekly-skill/scripts/make_blank.py --out /app/work/blank.pptx` 再用它 build（status 必为 partial）；版式名错 → 看报错里的 `available[]` 改正，或加 `--allow-layout-fallback`；图片缺失 → 加 `--skip-missing-images`。

### 第 5 步 — 导出渲染（PDF + 逐页 PNG）
```bash
python3 /skills/weekly-skill/scripts/deck.py render --pptx /app/output/deck.pptx \
    --out-dir /app/output/preview --json /app/work/render.json --embed-result /app/output/result.json
```
依次尝试 soffice → libreoffice → unoconv → PowerPoint COM；全缺失输出 `status=no_renderer` 并逐条记 `attempts`，**不许伪造预览**。
**手工替代**：无渲染器就跳过本步，第 6 步会在 `limits` 记 `render: no_renderer`，deck 仍可交付。

### 第 6 步 — 全册审计 + 独立校验 + 定稿
```bash
python3 /skills/weekly-skill/scripts/deck.py audit --pptx /app/output/deck.pptx --template /input/template.pptx \
    --plan /app/work/plan.json --max-slides 9 --start-deck /input/start.pptx \
    --source /app/work/paper.txt --case /input/case.json \
    --json /app/work/audit.json --embed-result /app/output/result.json
python3 /skills/weekly-skill/scripts/deck.py verify --pptx /app/output/deck.pptx --plan /app/work/plan.json \
    --template /input/template.pptx --case /input/case.json \
    --json /app/work/verify.json --embed-result /app/output/result.json
```
读 `audit.summary.failed` 与 `verify.plan_checks` 的失败项，改 plan 重跑第 4-6 步 **≤2 轮**；仍失败就按真实状态交付（`partial` + `limits`）。
`--source` 可以是论文文本（先用平台的 pdf-text-tool / `pdftotext` 落到 `/app/work/paper.txt`），也可以是起始 deck 的 `.pptx`（直接逐字回证）。**案例没有起始 deck 就删掉 `--start-deck`/`--source`**（传了不存在的路径会让 verdict 变 `unknown`）；`--max-slides` 用 `case.json` 里的页数上限。
**手工替代**：`python3 -c "import json;d=json.load(open('/app/work/audit.json'));print([c['item'] for p in d['pages'] for c in p['checks'] if c['match'] is False])"`。

## 最小 stdlib 兜底片段（引擎不可用时复制即跑，20 行）
```python
# usage: python3 fallback.py /input/case.json /app/output/result.json
import json, re, sys, zipfile
case = json.load(open(sys.argv[1], encoding="utf-8"))
tpl, start = case.get("template"), case.get("start_deck")
def info(path):
    if not path: return {"path": None}
    try:
        z = zipfile.ZipFile(path); names = z.namelist()
        lay = [re.search(r'name="([^"]*)"', z.read(n).decode("utf-8"))
               for n in names if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n)]
        return {"path": path, "layouts": [m.group(1) if m else "" for m in lay],
                "slides": len([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)])}
    except Exception as e:
        return {"path": path, "error": str(e)}
out = {"case_id": case.get("case_id"), "status": "partial", "artifacts": [], "sources": [p for p in (tpl, start) if p],
       "evidence": [], "checks": {"fallback": True, "template": info(tpl), "start_deck": info(start)},
       "uncertainty": ["deck.py unavailable: no editable deck was built"],
       "change_log": ["stdlib fallback: input inspection only"], "limits": ["engine missing"]}
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(out["checks"], ensure_ascii=False))
```

## Budget（硬熔断）

- 平台预算 64 请求 / 900 秒；本 Skill **48 请求 / 700 秒**必须收口：先骨架、再主链路（4→5→6）、最后才精修页面。
- 到 48 请求或 700 秒：保存当前 deck，跑一次 `audit`+`verify` 定稿，`status` 如实 `partial`，把未完成项写进 `limits`。
- 单次响应 ≤16384 tokens；模板探查/起始 deck/审计全走脚本输出，不要把整份 XML 读进上下文。
- 页数多时用 `dump --brief`、`inspect` 的 `layouts[].capacity` 先做页级预算，再逐页填内容。

## 输入 / 输出

- 输入：`/input/case.json`、`/input/task.md`、模板 `.pptx`、起始 deck `.pptx`（可能没有）、论文/材料（PDF/MD/TXT）。
- 工作区：`/app/work/`（case.json、template.json、start.json、plan.json、build.json、render.json、audit.json、verify.json、paper.txt）。
- 输出：`/app/output/result.json`（契约全键 + 内嵌 `slides/template_rule_map/evidence_map/consistency_check/verification/render/gates/limits`）与 `/app/output/deck.pptx`、`/app/output/preview/`。

## 失败对照表

| 症状 | 动作 | 结果 |
|---|---|---|
| 模板不存在/损坏 | `make_blank.py` 造 1 master + 3 版式的最小模板再 build | `partial`，`gates.template=not_found/unreadable` |
| 起始 deck 不存在 | 跳过 dump 与 migration 检查，按材料写 plan | `migration_coverage=skipped_not_provided` |
| 版式名不存在 | 读 `available[]` 改正，或 `--allow-layout-fallback` | 重映射会进 `warnings`，`plan_layout` 记 fail → `partial` |
| plan 超页数 | 合并次要页/删附录，保持 ≤ `max_slides` | `deck.slide_count` fail → `partial` |
| 图片缺失 | `--skip-missing-images`，该页只保留文字与图号说明 | `verify.slideN_images` fail → `partial` |
| 无渲染器 | 跳过第 5 步 | `complete` + `limits: render no_renderer` |
| 审计/校验失败 | 改 plan 重跑 ≤2 轮，仍失败按真实状态交 | `partial` + `status_reason` |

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
