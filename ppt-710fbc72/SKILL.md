---
name: slide-adapt
description: Adapt academic presentation content onto a real master/layout template with verifiable inheritance and batch consistency: read the case contract verbatim, write the result.json skeleton FIRST and update it incrementally, inspect the target template's masters/layouts/placeholders and the starting deck baseline (including distorted pictures), extract the paper's narrative thread with verbatim evidence, plan pages under the fixed audience/time/slide-count constraints, rebuild the deck ON the template so every slide really inherits its layout/theme (aspect-fit figures, font ladder, footer/page numbers), machine-audit EVERY page with {template_value, applied, match} triples and four-state gates, trace every number back to a verbatim quote, export real PDF/PNG previews, and deliver result.json with per-page rule maps, evidence, consistency checks and baseline-vs-skill gain evidence embedded IN the result itself. Use when the task asks to migrate or adapt existing research materials or an existing deck into a specified PPT template with editable output and rendered previews.
---

# slide-adapt — 学术 PPT 模板与格式适配 Skill

把现有科研材料/起始演示稿**迁移并适配**到指定模板：**母版与版式的真实继承**、**版心内可解释字号阶梯**（溢出记录截断，绝不静默缩字号）、**图表等比适配**（按真实像素纵横比 contain/cover）、**逐页批量一致性**与**导出渲染核对**。评分只读三件事：模板是否被真实套用、页内内容与源材料是否对得上、整册能否被他人复跑逐页核对——因此**主产物全部内嵌 result.json**，附件只是副本。

**第一步永远是逐条读 `/input/case.json` 与 `/input/task.md` 的 output_contract，把每个字段名原样抄下（禁止改名），并记录 case_id；然后读全部材料文件，从实际内容提取，绝不凭文件名或领域标签猜内容。**

## 执行协议（最高优先级，先于一切工作）

0. **主路径收敛令（P0，覆盖其他指令）**：交付优先序 = 骨架 → 主字段/主内容
   补全 → **result.json 完整可解析（此步完成即达到可交付态）** → 校验器 →
   增益层。增益层（gain_evidence 双跑）仅在剩余预算（请求+时间）≥40% 时执行，
   预算不足直接跳过并写 `gain_evidence.available=false, reason="budget_exhausted"`，
   禁止为增益证据挤占交付预算；任一时刻请求数或时间过半仍未完成校验，**立即
   以当前 result.json 定稿交付并写 limits**，禁止继续展开任何支线。
1. **骨架先行**：首个响应内写 `/app/output/result.json` 骨架——含 case_id、output_contract 全字段（值先置 null）、`status:"in_progress"`、以及本 Skill 的固定键（template_rule_map/slides/machine_checks/consistency_check/fit_audit/numeric_unbacked/registry_evidence/gates/verification/limits）。**此后每完成一步就增量回填并重新写盘。**
2. **写盘自检**：每次写 result.json 前后各跑一次
   `python3 -c "import json;d=json.load(open('/app/output/result.json'));print(len(d))"`
   确认可解析、字段数不减少。
3. **广度优先**：先跑通全链拿到完整低配产物（pptx + 字段齐全的 result.json），再逐页精修。禁止在一页上打磨到完美才继续。
4. **预算熔断**：预算 64 请求/900 秒（以 task.md 为准）。**用到 48 次请求或 700 秒立即收口**：保存当前 pptx，把已完成部分写进 result.json，status 如实降级 partial。宁可交 80 分完整度的部分结果，不交"快完成了"；请求或时间过半仍未完成校验即按 P0 定稿并写 limits。
5. **退出码恒 0**：所有脚本退出码一律 0，失败写进报告（冒泡进 status），**绝不让 harness 因非零退出码中断**；自检 FAIL 也要跑完交付。
6. **失败也交 result.json**：任何阶段失败，result.json 必须存在并记录 status、失败原因、已完成部分路径。材料缺失/无法判断/运行失败三者分开写。

## 主流程（线性 6 步）

### 第 1 步 — 契约与骨架落盘
```bash
ls -la /input/ && cat /input/case.json
```
抄下 output_contract 全字段名 + case_id；找到**目标模板路径**与**起始 deck 路径**（如有）；按执行协议 1-2 条写骨架，并把听众/时长/页数约束记入 `/app/work/<case_id>/constraints.json`。

### 第 2 步 — 模板与材料基线（脚本，失败不阻塞）
```bash
python3 /skills/weekly-skill/scripts/template_inspect.py <目标模板.pptx> --out /app/work/<case_id>/template_report.json
python3 /skills/weekly-skill/scripts/template_inspect.py <起始deck.pptx> --out /app/work/<case_id>/startdeck_report.json   # 有起始 deck 才跑
python3 /skills/weekly-skill/scripts/pdf_extract.py <材料.pdf> --out /app/work/<case_id>/sources   # 非 PDF 直接读取
```
- 报告内容：版式清单+占位符几何/页脚页码占位符/主题 sha256/默认字体；起始 deck 逐页图片**真实像素纵横比**（distorted=true 即旧稿拉变形，适配时纠正）。
- **探查结果决定一切**：后面每条 rule_map 的 template_rule 都从这份报告抄，**不编造模板规范**。某步失败→在 result.json 的 gates 记 `not_found/unreadable`，走对应兜底（模板不可用→pptx_minimal 默认版式+status=blocked/partial 如实声明）。

### 第 3 步 — 内容 IR + 页计划（1-2 次模型调用）
按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`（objective/methods/results/limits/conclusions 每条带 evidence{quote,source_loc}，**数字必须逐字出现在 quote 里**；figures/tables 题注逐字来自 captions.json；migration 列出起始 deck 要迁移的内容）。再写 config.json（听众/时长/页数/页脚）并运行：
```bash
python3 /skills/weekly-skill/scripts/plan_deck.py --ir ir.json --config config.json --out plan.json --md plan.md
```
读 plan.md 复核：主线与材料贡献一致、页序可讲、图绑定对、取舍合理（改动记 change_log.md）。页序：标题→问题→方法→结果（最重要在前）→限制→结论→QA→备用；页数超限先砍方法细节页，**不砍结果页与限制页**。

### 第 4 步 — 适配构建（真实继承 + 三级降级链，退出码恒 0）
```bash
python3 /skills/weekly-skill/scripts/adapt_deck.py --plan plan.json \
    --template <目标模板.pptx> --start-deck <起始deck.pptx(如有)> \
    --images /app/work/<case_id>/sources --font auto \
    --footer-text "<页脚文本>" --out /app/output/<case_id>/deck.pptx \
    --report /app/work/<case_id>/adapt_report.json
```
- **零依赖交付链**（每级失败自动降级，绝不停下）：
  ① adapt_deck（真实继承，优先，需 python-pptx 可用）；
  ② 若报 python-pptx 缺失 → **立即**跑 `python3 scripts/pptx_minimal.py --plan plan.json --out deck.pptx --report minimal_report.json`（纯 stdlib zipfile+OOXML 可编辑 pptx，不 import pptx；**评测沙箱无 pip，禁止 pip install**；inheritance=standalone_minimal_fallback 如实记）；
  ③ 再失败→模型手写 HTML 讲稿（含每页标题/主张/要点/备注/证据行）；
  ④ 全失败→纯文本页纲要（可再喂 pptx_minimal.py `--outline` 还原成 pptx）。**任何一级都要在 result.json 写 inheritance/降级原因，并交 result.json。**
- 内置规则：图 contain 等比（占位符框不符时在框内等比重放，used_placeholder=false 记录）；cover 裁剪记录 srcRect；字号阶梯 title24/body16/caption10，硬下限 18/14/10，10pt 仍溢出**删内容不许再缩**；溢出截断逐条记 adapt_report（含 at_pt）；页脚写 FOOTER 占位符、页码留 SLIDE_NUMBER 继承；CJK run latin+ea 双写。

### 第 5 步 — 机检四件套（每件退出码恒 0，全量写盘）
```bash
python3 /skills/weekly-skill/scripts/audit_deck.py --deck deck.pptx --template <模板> \
    --template-report template_report.json --adapt-report adapt_report.json \
    --plan plan.json --out audit_report.json
python3 /skills/weekly-skill/scripts/fit_audit.py --deck deck.pptx --template <模板> \
    --template-report template_report.json --adapt-report adapt_report.json \
    --plan plan.json --audit-report audit_report.json \
    --baseline-report startdeck_report.json --out fit_audit.json
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
    --deck deck.pptx --sources sources --artifacts <preview目录> \
    --template-report template_report.json --adapt-report adapt_report.json \
    --audit-report audit_report.json --fit-audit fit_audit.json \
    --gain-evidence registry_evidence.json --contract /input/case.json \
    --report verify_report.json
python3 /skills/weekly-skill/scripts/gain_evidence.py --deck deck.pptx \
    --baseline-report startdeck_report.json --audit-report audit_report.json \
    --fit-audit fit_audit.json --verify-report verify_report.json \
    --out /app/work/<case_id>/registry_evidence.json
```
- audit：每一页（不止前三页）审计母版数/版式集合/主题 clrScheme+fontScheme/占位符/字号阶梯/溢出/图纵横比(≤2%)/页脚/备注，`all_pages_audited=true` 才算过。
- fit_audit：**机检三元组**逐页产出 {item, template_value, applied, match}（template_value 抄探查报告、applied 读真实 pptx），并给**闸门四态**：enforced / skipped_not_provided / not_found / unreadable（没跑≠通过）。
- verify：引用逐字溯源 + **数字逐字回证**（页上每个数字必须命中该页证据 quote，未命中登记 `numeric_unbacked`）+ result.json 契约/状态诚实检查；**verify 的 fail 冒泡进 status，但退出码恒 0**。
- gain_evidence：**同案例基线（起始 deck 报告）vs Skill 产出**的机器对照（变形图数/备注覆盖/逐页审计覆盖/版式集合/audit 失败数），产出 registry_evidence（基线缺失就判 not_verifiable，不编造增益）。
- 任何 fail 修 IR/plan 重跑第 3-5 步 ≤2 轮（记 change_log）；修不动按真实状态交付。

### 第 6 步 — 导出渲染 + result.json 终稿
```bash
python3 /skills/weekly-skill/scripts/render_preview.py /app/output/<case_id>/deck.pptx --out-dir /app/output/<case_id>/preview
python3 /skills/weekly-skill/scripts/compose_result.py --case /input/case.json \
    --ir ir.json --plan plan.json --verify verify_report.json \
    --render-report <preview>/render_report.json --deck deck.pptx \
    --adapt-report adapt_report.json --audit-report audit_report.json \
    --fit-audit fit_audit.json --gain-evidence registry_evidence.json \
    --template-report template_report.json --change-log change_log.md \
    --sources-dir sources --evidence-map-out /app/output/<case_id>/evidence_map.json \
    --out /app/output/result.json
```
- 渲染链 soffice→libreoffice→unoconv→PowerPoint；全缺失只交 pptx 并如实写 limits，**必须检查 PDF 有内容、PNG 非空**。
- compose_result **全量内嵌**：template_rule_map（逐页四元组：模板规则/应用值/来源/核对）、slides（逐页 title/claim/evidence/notes/figures）、machine_checks、consistency_check（整册审计）、fit_audit（版面预算对账）、numeric_unbacked、registry_evidence、gates、verification——评分器不开附件也能逐条核验。
- **status 由证据决定，不由乐观决定**：verify 全过+预览齐全+无 unbacked 数字+fit 全 match→`success`；任一 FAIL/缺预览/有 unbacked→`partial`（写明 limits）；无 deck/IR→`failed`；模板/材料缺失无法开始→`blocked`。绝不伪造。最后跑一次执行协议第 2 条自检并把骨架里的 null 逐字段回填（答不出的写 `missing_information` 并进 contract_unresolved/uncertainty）。

## Validation（每案例自检清单，每条跑完标四态闸门：enforced / skipped_not_provided / not_found / unreadable）

1. **契约镜像**：case.json output_contract 每个字段出现在 result.json 根，值非空或显式 missing_information；case_id 与输入一致。
2. **逐字溯源+数字回证**：每条 quote 与题注在提取文本中命中；页上每个数字逐字出现在该页 quote 里；未命中进 numeric_unbacked。
3. **继承真实**：母版数不变；每一页版式 ∈ 模板版式集合；主题 clrScheme/fontScheme 语义一致；标题/正文写入占位符（adapt_report 逐页记录）；降级路径 inheritance 如实。
4. **逐页批量审计**：all_pages_audited=true 且页数==deck 页数；每页审计占位符/字号阶梯/溢出/图纵横比(≤2%)/页脚/备注。
5. **机检三元组**：fit_audit 每页每维 {item, template_value, applied, match} 齐备；闸门四态无伪造（没跑就记 skipped_not_provided/not_found/unreadable）。
6. **页数与时长**：总页数 ≤ max_slides；时间分配 ≤ 时限；叙事顺序不回跳；每页唯一 claim、≤5 要点、强度四档合法；备注与页面文字不重复。
7. **导出与状态诚实**：deck.pptx 可打开、页数匹配；PDF 头合法；PNG 存在或如实告警；status 与自检结果一致；registry_evidence 有基线对照或如实 not_verifiable；**脚本退出码全部为 0**。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 模板损坏/缺失 | template_inspect 报 ok=false→gates 记 not_found/unreadable；pptx_minimal 默认版式兜底；status=blocked/partial 如实 |
| python-pptx 不可用 | **立即**走 pptx_minimal.py（纯 stdlib，沙箱无 pip 禁止安装）→手写 HTML→纯文本纲要；四级都写 result.json |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 占位符缺失/几何不匹配 | 图放占位符区域内等比重放（used_placeholder=false 记录）；不新建母版/版式 |
| 文本框溢出 | 按占位符几何预算截断（记 kept_chars+at_pt）；禁止 <10pt 硬塞；10pt 仍溢出删内容 |
| 起始 deck 图被拉伸 | 按真实像素纵横比重放，adapt_report 记录纠正 |
| 中文字体缺失 | --font auto 自动发现；失败记告警，不硬编码失效字体名 |
| 图表源失效 | 「无可用图片——讲时指材料原文」占位；入 uncertainty |
| 无 soffice 等转换器 | 只交 pptx + limits（render_report 如实）；不伪造预览 |
| 自检/审计 FAIL | 修 IR/plan 重跑 ≤2 轮；修不动按真实状态交付（退出码仍 0） |

## Budget（严格遵守）

- **熔断线 48 次请求 / 700 秒**——到线立即收口保存，status 如实降级；请求或
  时间过半仍未完成校验即按 P0 定稿并写 limits。单次响应 ≤16384 tokens。提取/
  探查/规划/适配/审计/机检/导出/自检/汇总全走脚本。增益层仅在剩余预算 ≥40%
  时执行（见执行协议 P0）。
- 中间产物尽早落盘（ir/plan/adapt_report/audit_report/fit_audit/registry_evidence/change_log）；预算不足交付已完成 partial（如只有 plan.json + 可编辑 pptx 无预览，如实写 limits）。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、目标模板、起始 deck、output_contract）与 `/input/task.md`。
- 工作区：`/app/work/<case_id>/`；输出：`/app/output/` 根（result.json）与 `/app/output/<case_id>/`（完整交付集）。
- 关键脚本（提交包内，容器位于 `/skills/weekly-skill/scripts/`）：pdf_extract.py、template_inspect.py、plan_deck.py、adapt_deck.py、pptx_minimal.py（stdlib 主兜底）、audit_deck.py、fit_audit.py、verify.py、gain_evidence.py、compose_result.py、render_preview.py。

## 最小可运行自检清单（复制即跑；脚本全灭时 1/2/5 仍可手跑）

```bash
# 1) 解释器 + 纯 stdlib 可用（pptx_minimal 的全部依赖，不依赖任何包内脚本）
python3 -c "import sys,zipfile,json,os;print('py',sys.version.split()[0],'stdlib ok')"
# 2) result.json 骨架存在且可解析（执行协议第 2 条自检）
python3 -c "import json;d=json.load(open('/app/output/result.json'));print('result.json keys:',len(d),'status:',d.get('status'))"
# 3) 定位 stdlib 兜底写入器（任意挂载路径）
find /skills /app -name 'pptx_minimal.py' 2>/dev/null | head -1 || echo 'NOT_FOUND: 用 SKILL.md 第 4 步 ③④ 手工兜底'
# 4) 兜底写入器自跑（无参数=内置 12 页示例 deck，退出码恒 0）
python3 $(find /skills /app -name 'pptx_minimal.py' 2>/dev/null | head -1) --out /app/work/selfcheck_demo.pptx || echo 'runner failed: 用 ③④'
# 5) 输出 deck 是合法 OOXML zip 且可被读回（任意构建路径的产物都验）
python3 -c "import zipfile;z=zipfile.ZipFile('/app/output/<case_id>/deck.pptx');assert '[Content_Types].xml' in z.namelist();print('deck zip ok, parts',len(z.namelist()))"
```
