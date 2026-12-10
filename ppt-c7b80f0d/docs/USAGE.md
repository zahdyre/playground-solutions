# 使用说明（USAGE）

`paper-to-deck` 把论文/研究材料转换为学术汇报 PPT。全部脚本只依赖 Python 标准库：**不需要 python-pptx，不需要 pip，不需要 LibreOffice 也能生成可编辑 pptx**（预览渲染可选）。

## 1. 环境与安装

| 项 | 要求 |
|---|---|
| Python | 3.8+（开发与验证：3.12.4） |
| 第三方包 | **无**。`deck.py` 的模块级 import 全部来自标准库；`win32com` 只在 `render` 内按名懒加载，缺失时自动回退 PowerShell COM |
| 平台安装路径 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`docs/`、`example/` 整体复制过去即可） |
| 可选外部程序 | `soffice` / `libreoffice` / `unoconv` / PowerPoint（仅用于 PDF/PNG 预览）；PDF 文本用平台 `pdf-text-tool` 或 `pdftotext` |
| 字体 | 有模板时继承模板主题的 ea 字体；无模板时 `make_blank.py` 写入 `微软雅黑`，Linux 无此字体时由 PowerPoint/WPS 回退，不写死到 slide |

安装（平台已自动完成时跳过）：

```bash
mkdir -p /skills/weekly-skill
cp -r SKILL.md scripts docs example /skills/weekly-skill/
python3 /skills/weekly-skill/scripts/result.py --help
```

## 2. 输入约定

运行期固定读取：

- `/input/case.json`：案例契约。`output_contract` 可以是 JSON Schema（`required`/`properties`）、字段名数组或普通对象；三者都支持。
- `task.md`：题面。与 `case.json` 冲突时以 `case.json` 的 `output_contract` 为准。
- 材料：PDF/Word/Markdown/CSV 等。PDF 先用平台 `pdf-text-tool`；命令行兜底：

```bash
pdftotext -layout /input/paper.pdf /app/work/paper.txt
```

加密 PDF 或纯扫描件：用 `pdf-render-tool` 逐页渲染成 PNG，再用 `ocr-tool`；`source_loc` 写页码，并在 `uncertainty` 注明 OCR。

模板/起始 deck 的路径从 `case.json` 里找 `.pptx` 字段（`template`、`template_path`、`starting_deck`、`deck` 等），不要假设固定文件名。

## 3. 六步主链路

```bash
# 1) 契约 -> result.json 骨架（output_contract 全键 + case_id + status=in_progress）
python3 /skills/weekly-skill/scripts/result.py init \
    --case /input/case.json --out /app/output/result.json

# 2) 读模板/起始 deck；无模板时自动 make_blank
python3 /skills/weekly-skill/scripts/result.py inspect \
    --pptx "/input/template.pptx" \
    --out /app/work/template.json --blank /app/work/blank.pptx \
    --result /app/output/result.json

# 3) 写 plan.json 后过 PLAN 闸门（layout 容量、逐字 quote、数字回证、notes 不复述）
python3 /skills/weekly-skill/scripts/result.py lint \
    --plan /app/work/plan.json --inspect /app/work/template.json \
    --source /app/work/paper.txt --result /app/output/result.json

# 4) 构建可编辑 deck（模板母版/版式/主题不变）
python3 /skills/weekly-skill/scripts/result.py build \
    --template "/input/template.pptx" --plan /app/work/plan.json \
    -o /app/output/deck.pptx --report /app/work/build.json \
    --result /app/output/result.json

# 5) 渲染 PDF/PNG；无渲染器则记录 no_renderer，不阻塞
python3 /skills/weekly-skill/scripts/result.py render \
    --pptx /app/output/deck.pptx --out-dir /app/output/preview \
    --out /app/work/render.json --result /app/output/result.json

# 6) 自检 + 内嵌 slides/证据 + 计算 status
python3 /skills/weekly-skill/scripts/result.py finalize \
    --case /input/case.json --plan /app/work/plan.json \
    --deck /app/output/deck.pptx --template "/input/template.pptx" \
    --build /app/work/build.json --render /app/work/render.json \
    --inspect /app/work/template.json --lint /app/work/lint.json \
    --source /app/work/paper.txt --out /app/output/result.json
```

第 4 步没有模板时传 `--template /app/work/blank.pptx`（第 2 步已生成）。第 6 步没有模板时同样传 `blank.pptx`，这样 `template_fit` 会如实写 `source=generated_blank`。

## 4. 直接用引擎（不经 result.py）

```bash
python3 scripts/deck.py inspect --pptx T.pptx --json template.json
python3 scripts/deck.py build   --template T.pptx --plan plan.json -o deck.pptx
python3 scripts/deck.py edit    --start S.pptx --edits edits.json -o edited.pptx
python3 scripts/deck.py render  --pptx deck.pptx --out-dir preview/
python3 scripts/deck.py verify  --pptx deck.pptx --plan plan.json --template T.pptx --embed-result result.json
```

`edit` 是 **run 级**文字替换，不新增/删除 part，适合“起始 deck 必须保留原有页面，只改文字”的案例：`edits.json` 形如 `[{"slide_index":0,"old":"原文","new":"新文"}]`，任一 `old` 未命中则整单拒绝、不落盘。若案例允许重排页面，直接把起始 deck 当 `--template` 用 `build`（默认清空原页，按 plan 重建，版式/主题仍继承）。

## 5. 起始 deck 的两种策略

| 案例要求 | 做法 | 注意 |
|---|---|---|
| 只要求“基于该 deck 的版式/主题” | `build --template start.pptx`（默认清空原页） | verify 的 plan conformance 按 plan 页数对齐，最稳 |
| 明确要求保留原页，只改文字/加页 | `edit` 改原页；需要加页时 `build --keep-existing-slides` | 加页后 `verify` 不传 `--plan`（或 plan 覆盖总页数），`plan_gate` 记 `skipped_not_provided` |

## 6. 输出怎么读

`/app/output/result.json` 的关键块：

- `deliverable.slides`：每页 `title/claim/bullets/caption/notes/evidence/status`，全量内嵌，评审不开附件即可逐页核。
- `evidence_map`：每页 quotes + `source_loc` + `verbatim`（true/false/null）+ 数字回证。
- `evidence_coverage`：`quotes/quotes_verbatim`、`numbers/numbers_supported`。
- `template_fit`：`source`、母版数、版式与占位符、主题字体、`template_parts_unchanged`。
- `render`：`status`、`renderer`、`pdf`、`pdf_pages`、`png_count`、`attempts`。
- `verification`：与 `deck.py verify` 完全一致的 12 项检查 + 逐页 plan 子检查。
- `gates`：contract/template/plan/build/render/verify 六道闸门的四态。
- `limits` / `uncertainty` / `change_log`：降级、未知、改动记录。

`status` 由 `finalize` 计算：`complete`（全链通过或仅无渲染器）/ `partial`（有 deck 但任一降级）/ `failed`（无 deck）。不要手写。

## 7. 常见问题

| 现象 | 原因/处置 |
|---|---|
| `python: can't open file .../deck.py` | 路径不对。`find /skills /app -name deck.py 2>/dev/null \| head -1` 定位后用绝对路径 |
| `template_not_found` | 案例没给模板或路径写错。让 `result.py inspect` 自动生成 `blank.pptx`，或手工 `make_blank.py --out /app/work/blank.pptx` |
| `layout_not_found` | plan 的 layout 名与模板不一致。先看 `template.json.summary.layout_names`，逐字复制；`result.py build` 也会自动映射并记 `layout_remapped` |
| `image_not_found` | 图片没随材料提供。删掉该页 `image` 或改绝对路径；`result.py build` 会只删该页图片并记 `image_removed` |
| `no_renderer` | 容器没有 soffice/PowerPoint。保留 `deck.pptx`，`render.status=no_renderer`，`limits` 记录；不伪造 PDF |
| `verify fail` | 看 `checks[].detail`：常见是 plan 页数/文本与 deck 不一致、模板 part 哈希变化、图片 rel 断裂。按 detail 修 plan/重跑 |
| `status=partial` | 看 `status_reason` 与 `limits`。常见：plan 闸门 fail、quote 未逐字、模板不可读、渲染未跑、契约键缺失 |
| 中文变方框 | 模板主题没有 ea 字体且系统无微软雅黑。有模板时改模板主题；无模板时在 `make_blank.py` 的 `FONT_EA` 换成容器实存字体（如 `Noto Sans CJK SC`） |
| 页数超限 | 先砍方法细节页，保留结果页和局限页；`change_log` 记录取舍 |

## 8. 适用范围与限制

- 适用：单篇论文/研究报告 → 10–20 页学术汇报；有模板（master/layout）或起始 deck；需要页级证据映射、讲稿、可编辑文件与预览。
- 不适用：需要复杂表格/SmartArt/动画/图表对象（引擎只做文本占位符 + 图片）；需要从零设计视觉主题；需要生成论文结论本身。
- `deck.py edit` 只支持 run 级文字替换，不支持改备注/正则；`build` 不支持表格对象，图片按 PNG/JPEG/GIF/SVG 的 contain 适配。
- 渲染依赖外部程序；Linux 容器若无 `soffice`，只交 pptx，PDF/PNG 如实缺省。
- 版本：1.0.0。维护：改 `scripts/deck.py` 后必须重跑 `python3 scripts/result.py check` 与 `example/` 复现；不要改 `make_blank.py` 的 3 个版式名，plan/verify 依赖它们。
