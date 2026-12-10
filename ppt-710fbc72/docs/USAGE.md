# USAGE — 从材料 + 模板到可编辑 deck 的完整流程

适用：给定一个真实 PPTX 模板（master/layout/theme），把论文或旧 deck 的内容迁进去，交付可编辑 `.pptx`、PDF/PNG 预览、逐页模板三元组与 `result.json`。
运行环境：Windows / Linux / macOS，Python ≥ 3.8，**只用标准库**（无 python-pptx、无 pip、无网络）。

## 0. 安装与目录

平台会把本包装到 `/skills/weekly-skill`；本地直接把整个目录放到任意位置即可。

```
/skills/weekly-skill/
  SKILL.md
  scripts/deck.py          # 引擎：case skeleton inspect dump build render audit verify edit
  scripts/make_blank.py    # 无模板时生成 1 master + 3 layouts 的最小合法模板
  docs/USAGE.md | SCHEMA.md | CHECKLIST.md
  example/                 # 示例（非正式案例答案）
```

自检：

```bash
python3 /skills/weekly-skill/scripts/deck.py --help          # JSON，commands 9 个
python3 /skills/weekly-skill/scripts/deck.py inspect --pptx /input/template.pptx | head -40
```

> 所有命令退出码恒 0；判断成败看 JSON 的 `ok` / `verdict` / `status`。

## 1. 运行时输入

| 路径 | 必需 | 说明 |
|---|---|---|
| `/input/case.json` | 是 | `case_id`、`template`、`start_deck`、`materials`、`constraints{audience,minutes,max_slides}`、`output_contract` |
| `/input/task.md` | 是 | 题面；页数/时长也可能只写在正文里 |
| 模板 `.pptx` | 通常有 | 真实母版/版式/主题；缺失时用 `make_blank.py` 降级 |
| 起始 deck `.pptx` | 可能有 | 需要迁移内容的旧稿；没有就跳过 dump/migration |
| 论文/材料 | 通常有 | PDF/MD/TXT；PDF 先用平台 pdf-text-tool 或 `pdftotext` 落到 `/app/work/paper.txt` |

`case.json` 的键名各案例可能不同，先归一化：

```bash
python3 /skills/weekly-skill/scripts/deck.py case --case /input/case.json --json /app/work/case.json
```

输出含 `template / start_deck / materials / constraints / contract_keys / status_enum / inferred`；`inferred` 是从题面正文里猜出的页数/时长，只作参考。

## 2. 六步主链路

```bash
S=/skills/weekly-skill/scripts/deck.py

# 1) 契约骨架（先落盘，之后每步都在它上面增量回填）
python3 $S skeleton --case /input/case.json --out /app/output/result.json

# 2) 模板 + 起始 deck 基线
python3 $S inspect --pptx /input/template.pptx --json /app/work/template.json
python3 $S dump    --pptx /input/start.pptx     --json /app/work/start.json

# 3) 写 /app/work/plan.json（结构见 docs/SCHEMA.md）

# 4) 在模板上重建
python3 $S build --template /input/template.pptx --plan /app/work/plan.json \
    -o /app/output/deck.pptx --json /app/work/build.json

# 5) 渲染 + 内嵌渲染记录
python3 $S render --pptx /app/output/deck.pptx --out-dir /app/output/preview \
    --json /app/work/render.json --embed-result /app/output/result.json

# 6) 全册审计 + 独立校验（定稿）
python3 $S audit --pptx /app/output/deck.pptx --template /input/template.pptx \
    --plan /app/work/plan.json --max-slides 9 --start-deck /input/start.pptx \
    --source /app/work/paper.txt --case /input/case.json \
    --json /app/work/audit.json --embed-result /app/output/result.json
python3 $S verify --pptx /app/output/deck.pptx --plan /app/work/plan.json \
    --template /input/template.pptx --case /input/case.json \
    --json /app/work/verify.json --embed-result /app/output/result.json
```

`--source` 可以是文本文件、目录（合并所有 .txt/.md/.json/.csv/.tex）或 `.pptx`（把起始 deck 当逐字回证语料）。

## 3. 读懂输出

| 文件 | 关键字段 |
|---|---|
| `template.json` | `slide_size`、`layouts[].placeholders[].{type,idx,geom_in}`、`layouts[].capacity`（按 `type/idx` 给出模板字号下的 `pt/lines/chars_cjk/chars_latin`）、`layouts[].type_scale`、`theme.{major,minor,accents}` |
| `start.json` | `slides[].{layout_name,shapes[].{kind,text,runs,pt,geometry_source},pictures[].{aspect,native_px,deviation},notes}`、`summary.distorted_pictures` |
| `build.json` | `pages`、`template_preserved`、`slides[].slots[]`、`warnings[]`（`text_overflow_budget` 带 need_in/box_in/ratio） |
| `render.json` | `status/renderer/pages/pdf/pngs/png_count/attempts` |
| `audit.json` | `verdict`、`summary{enforced,matched,failed,skipped,not_found,unreadable}`、`checks[]`（册级）、`pages[].checks[]`（页级三元组）、`limits[]` |
| `verify.json` | `verdict`、12 项结构检查、`plan_checks[]`（逐页文本/版式/备注/图数） |
| `result.json` | 契约全键 + `deliverable/slides/evidence_map/template_rule_map/consistency_check/verification/render/gates/limits` |

**失败项定位**：

```bash
python3 -c "import json;d=json.load(open('/app/work/audit.json'));\
print([ (p['index']+1,c['item'],c['detail']) for p in d['pages'] for c in p['checks'] if c['match'] is False])"
```

## 4. 降级开关（失败不阻塞）

| 场景 | 命令 | 结果 |
|---|---|---|
| 模板缺失/损坏 | `python3 scripts/make_blank.py --out /app/work/blank.pptx`，再 `build --template /app/work/blank.pptx` | 1 master + 3 layouts，主题 ea 微软雅黑；`status=partial` |
| 版式名写错 | `build ... --allow-layout-fallback` | 选占位符最接近的版式，`warnings[].warning=layout_remapped`；audit 的 `plan_layout` 记 fail |
| 图片缺失 | `build ... --skip-missing-images` | 只删该页图片，文字/图号保留；`verify.slideN_images` fail |
| 无渲染器 | 跳过第 5 步 | `complete` + `limits: render no_renderer` |
| plan 超页数 | 合并次要页 | `deck.slide_count` fail → `partial` |
| 起始 deck 缺失 | 不传 `--start-deck` | `deck.migration_coverage=skipped_not_provided` |

## 5. 常见问题

**Q：模板版式名是中文/带空格怎么办？**
`inspect` 的 `layouts[].name` 就是权威名称，plan 里逐字使用（大小写不敏感匹配）。不要自己翻译成 "Title Slide"。

**Q：标题太长，audit 说 text_fit 不过？**
看 `applied.worst` 的 `lines / need_in / box_in`：要么把标题压到一行（本机 16:9 模板 44pt 下约 19 个汉字），要么拆成「短标题 + 副标题」，要么换更宽的版式。**不要**把字号改到模板下限以下。

**Q：题注放哪里？**
模板有 subTitle 或第二个 body 占位符 → 自动单独成形状；否则自动作为 body 最后一段（14pt、无项目符号），正文里必须出现「图 N」引用。

**Q：`status=partial` 但不知道哪一项？**
看 `status_reason`（如 `audit_failed=2` / `template_gate=not_found` / `contract_unresolved=summary`），再看 `limits[]` 的逐条说明。

**Q：能改模板吗？**
不能。build 只复制模板 zip 并增删 slide/notes/media；`audit.deck.template_parts` 会逐 part 比 sha256，改了必 fail。

## 6. 已知边界

- 只处理文本占位符 + 图片（PNG/JPEG/GIF/BMP/SVG）；表格、图表对象、SmartArt、动画不在引擎内。
- 渲染依赖外部程序：soffice / libreoffice / unoconv / PowerPoint COM；Linux 容器若无 soffice 则只交 deck。
- 字号溢算是**字符数 × 字号**的几何预算（CJK 1.0 em、拉丁 0.5–0.7 em、行高 1.22），不是真实字体度量；它偏保守，用于拦截明显溢出。
- `edit` 子命令是 run 级文字替换，不支持改备注；适配场景请用 `build` 重建而不是 `edit` 旧稿。
- 模板没有页脚/页码占位符时，对应审计项是 `not_found`（模板限制），不是 deck 失败。
