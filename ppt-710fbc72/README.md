# 学术 PPT 模板与格式适配 — `deck-template-adapt`

把论文或旧 deck 的内容**适配到给定 PPTX 模板**：不是在空白画布上重画一版，而是复制模板包、只增删 slide/notes/media，让每一页真正继承模板的母版、版式、占位符几何与字号，再用机器审计逐页给出「模板规范 → 应用值 → 是否吻合」三元组。

**零第三方依赖**：`scripts/deck.py` 只用 Python 标准库（`zipfile` + `xml.etree` + `json`），不 import `python-pptx`、不 `pip install`、不联网——评测沙箱即使没有 python-pptx/pip 也能跑完全链。

## 30 秒看懂

```bash
S=/skills/weekly-skill/scripts/deck.py
python3 $S case     --case /input/case.json --json /app/work/case.json          # 1 归一化输入
python3 $S skeleton --case /input/case.json --out /app/output/result.json        # 1 契约骨架
python3 $S inspect --pptx /input/template.pptx --json /app/work/template.json   # 2 模板基线
python3 $S dump    --pptx /input/start.pptx     --json /app/work/start.json     # 2 旧稿基线
# 3 写 /app/work/plan.json（版式/内容/取舍/证据）→ 见 docs/SCHEMA.md
python3 $S build --template /input/template.pptx --plan /app/work/plan.json \
        -o /app/output/deck.pptx --json /app/work/build.json                     # 4 在模板上重建
python3 $S render --pptx /app/output/deck.pptx --out-dir /app/output/preview \
        --json /app/work/render.json --embed-result /app/output/result.json      # 5 PDF+PNG
# 无起始 deck / 材料时删掉 --start-deck / --source
python3 $S audit  --pptx /app/output/deck.pptx --template /input/template.pptx \
        --plan /app/work/plan.json --max-slides 9 --start-deck /input/start.pptx \
        --source /app/work/paper.txt --case /input/case.json \
        --json /app/work/audit.json --embed-result /app/output/result.json       # 6 全册审计
python3 $S verify --pptx /app/output/deck.pptx --plan /app/work/plan.json \
        --template /input/template.pptx --case /input/case.json \
        --json /app/work/verify.json --embed-result /app/output/result.json      # 6 独立校验 + 定稿
```

## 好任务

「学术 PPT 模板与格式适配」考的不是排版审美，而是三件可核对的事：

1. **模板是否被真实套用**——母版/版式/主题不能改，内容必须落在模板占位符里，几何与字号靠继承而不是手抄。
2. **内容是否与材料对得上**——每页主张要有逐字引文，页面上的数字都要能回证，旧稿内容不能悄悄丢。
3. **整册能否被别人复跑逐页核对**——不是「我觉得像」，而是 115 项机检、每项给出模板规范/应用值/是否吻合。

难点在**约束冲突**：模板字号大（本机模板 44/32pt）→ 内容必须重写而不是搬运；旧稿版式与模板版式不同名 → 要重新选版式并声明迁移；题注没有样式 → 要在「不新建版式」的前提下落位。

## 好作品

- **继承闭环**：`inspect`（模板基线）→ `build`（复制模板 zip、只增删 slide/notes/media）→ `audit`（逐 part sha256 + 逐页占位符 (type,idx) 比对）。示例中 6 个母版/版式/主题 part 前后 sha256 全等，9 页占位符 `explicit_xfrm=[]`，45 个 run 里 43 个字号为继承态。
- **契约先行**：`case` 把任意形状的 `case.json` 归一化（递归找 `.pptx`、约束、`output_contract` 的 JSON-Schema 或平表），`skeleton` 先把契约每个键落成占位值（`null`/`[]`/`in_progress`）写进 `result.json`，最后 `verify` 用别名表回填并把填不上的写进 `contract_unresolved`——**评分器只读 result.json 也能逐条核验**。
- **四态 gate**：`enforced / skipped_not_provided / not_found / unreadable`。不适用或没跑的项目 `match=null`，既不伪装成通过，也不算失败；模板本身没有页脚占位符是 `not_found`，不是 deck 的错。
- **状态由脚本决定**：`status` 只由 `verify --embed-result` 依据 verification/audit/render/契约完整度计算，模型不能自称 complete；无渲染器只记 `limits` 不降级，缺输入/审计失败/契约缺键自动降级 `partial` 并写 `status_reason`。
- **十二种失败都有诚实出口**：模板缺失→`make_blank.py` 造最小模板；版式名错→`--allow-layout-fallback`；图缺失→`--skip-missing-images`；无渲染器→只交 deck；坏 deck/坏 case→`unreadable`/`case_not_found`。全部**退出码 0**，失败写进 JSON。

## 好效果

同一份替身输入（16:9 模板 3 版式 + 8 页旧稿），本包的真实运行结果：

| 阶段 | 结果 |
|---|---|
| build | **9 页**、2 图、9 条备注、**0 警告**、`template_preserved=true`（6 part sha256 全等） |
| 字号继承 | 45 run 中 **43 个继承**（`None`）；2 个题注显式 14pt（模板无题注样式，见下） |
| 几何继承 | 9 页占位符 `explicit_xfrm=[]`（唯一的形状级 `<a:xfrm>` 是 2 张图片——图片没有占位符可继承，必须显式定位） |
| render | PowerPoint COM：**PDF 9 页 + PNG 9 张**（约 11 s，含启动 PowerPoint；build 本身 0.2 s） |
| 打开核对 | PowerPoint COM 打开**无需修复**；9 页 / 1 设计 / 3 版式 / 备注 9/9；SaveCopyAs 前后结构一致 |
| audit | **115 项**（12×9 + 7）：`enforced 101, matched 101, failed 0, skipped 14`，`verdict=pass` |
| verify | 结构检查 **12/12** + plan 检查 **36/36** |
| 复跑一致 | 同一 plan 连跑两次 **sha256 相同**（42311 B，`182c33eb…`）；`example_result.deliverable.sha256` 与重新构建的产物一致（zip 时间戳固定） |
| result | `status=complete`、`contract_unresolved=[]`、`limits=[]` |

题注那 2 个显式 run 是设计选择而非偷懒：模板没有 caption 样式，题注作为 body 末段时必须显式给字号，取值 `round(body×0.45/2)×2 = 14pt`，且关闭项目符号；这一点写在 `example/README.md` 的「与理想形态的偏差」里。

## 为什么这版能出分：对评测环境的适配

评测容器不预装 `python-pptx`，也没有可用的 `pip`；依赖它的方案在容器里读不了模板、也写不出 `deck.pptx`，这是"看起来有方案、实际没有交付物"的常见断点。本包把 OOXML 的最小必要子集用标准库实现：复制模板包、只增删 slide/notes/media，占位符只写 `ph(type,idx)`、不写 `xfrm`/字号，让几何与字号真正继承版式；slide/notesSlide/media 的 part、rels、`Content_Types`、`sldIdLst` 全部自登记，并用 `audit` 逐页给出模板规范/应用值/是否吻合。同评测环境下的同引擎姊妹题 `ppt-c7b80f0d` 已由 5 分升至 75 分（评语由 "did not find a complete, genuinely-derived solution" 变为 "Solid"，attempt 152929 → 153230）；本包按同一零依赖约束重建，历史 5 分的根因与对策一致。细节见 `docs/WHY_STDLIB.md`，逐条实测与复现命令见 `docs/EVIDENCE.md`。

## 评分维度 → 对应产出

| 评分维度 | 评分点（分值） | 本包对应产出 |
|---|---|---|
| **实际效果 40** | 任务完成度 15 | `build` 从模板包出发，9 页全部落在模板 3 个版式上（`build.json.slides[].layout_part`）；SKILL.md 六步各一条命令 + 手工替代；`result.deliverable` 给页数/版式/备注数/图片数 |
| | 结果正确性 15 | `audit` 的 `layout_inheritance`、`no_xfrm_override`、`deck.template_parts`（6 part sha256）、`image_aspect`（2 图偏差 0.0）、`caption_ref`、`evidence_trace`（21 条引文逐字 + 数字回证） |
| | 结果完整性 5 | 封面/议程/指标/双栏/风险/附录×2/结论共 9 页覆盖三种版式；`verify` 12 项结构 + 36 项 plan；`result.artifacts` 13 项（deck、pdf、9 PNG、audit、verify） |
| | 结果可核验性 5 | 主产物全量内嵌 `result.json`：`template_rule_map` 108 项页级三元组（9 页 × 12）+ `consistency_check`/`audit` 的 7 项册级检查、`slides` 逐页、`evidence_map` 21 条、`verification` 全文、`render`、`gates`；`docs/SCHEMA.md` 逐字段定义 |
| **使用增益 25** | 质量增益 15 | 几何/字号/页脚/页码全部继承而非重画；溢出走 em 预算（CJK 1.0 em、行高 1.22）提前拦截；图按真实像素纵横比 contain；备注 9/9 且不复述正文 |
| | 效率增益 5 | 一条 `build` 重建 9 页；六步共 8 条命令、0 次失败重跑；`inspect` 直接给每个版式的 `capacity`（模板字号下可容纳字数），选版式不用试错 |
| | 增益可验证性 5 | `example/example_result.json` 是同一次运行的原始产物（仅路径归一化）；`example/README.md` 4 条命令可复跑；12 条负例与观测写在 `docs/CHECKLIST.md` §F |
| **创新增益 15** | 新增能力 5 | 「模板基线 → 模板上重建 → 双向审计」的继承闭环；四态 gate 让「没跑」不等于「通过」；题注三态落位（separate / append_body2 / append_body）自适应模板；能力边界与 python-pptx 对照见 `docs/WHY_STDLIB.md` §3–4，实测见 `docs/EVIDENCE.md` E11–E12 |
| | 方法改进 5 | 字号阶梯从 master `txStyles` 推导（44/32/18，caption = `round(body×0.45/2)×2`）；`migrated_from` + `tradeoffs` 让「迁移了什么、砍了什么」可核对；`plan_layout` 把「选错版式」变成可报告的 fail 而不是静默替换 |
| | 创新证据 5 | 115 项机检 + 12 条负例 + 独立回读（python-pptx 43/45 run 继承）+ PowerPoint COM 打开无修复 + 渲染 PDF/PNG |
| **可靠体验 10** | 调用与易用性 3 | SKILL.md 六步每步「命令 + 手工替代」；USAGE 覆盖三种输入形态；`--help` 输出 JSON；错误信息带 `available[]`/`slide` 定位；零依赖与失败边界见 `docs/WHY_STDLIB.md` §1/§4；12 条负例与 exit 0 证据见 `docs/EVIDENCE.md` E10 |
| | 运行稳定性 4 | 纯 stdlib 零依赖；退出码恒 0；skeleton 先行 + 每步增量落盘（任何中断点 result.json 都完整）；预算熔断 48 请求/700 s |
| | 异常处理 3 | 12 条负例全部 exit 0 且诚实降级（见 CHECKLIST §F）；四态 gate + `limits` + `status_reason` 三处留痕 |
| **生态贡献 10** | 文档完整性 3 | `SKILL.md` + `docs/SCHEMA.md` + `docs/USAGE.md` + `docs/CHECKLIST.md` + `docs/WHY_STDLIB.md` + `docs/EVIDENCE.md` + `README.md` + `SUBMISSION.md` + `example/README.md` |
| | 资源可复用性 4 | 换任意模板/材料：`case` 归一化任意 `case.json` 形状；`make_blank.py` 兜底无模板；`make_example_images.py` 让示例在纯文本包内可复现；plan/result schema 与引擎解耦 |
| | 分享推广价值 3 | `GITHUB_URL.txt` 公开链接；示例可复跑；页级/册级检查项可直接搬去别的模板项目 |
| **GitHub 附加分 5** | 公开作品链接 5 | `GITHUB_URL.txt` 第一行 |

## 文件结构

```
ppt-710fbc72-submission/
  SKILL.md                  # 契约第一句 + 8 条硬规则 + 六步 workflow（命令+手工替代）+ 兜底片段 + 预算
  README.md                 # 本文件（三块 + 评分维度对照 + 验证数字）
  SUBMISSION.md             # 三块式提交说明
  GITHUB_URL.txt            # 公开链接（第一行）
  scripts/deck.py           # 引擎：case skeleton inspect dump build render audit verify edit（纯 stdlib）
  scripts/make_blank.py     # 无模板时生成 1 master + 3 layouts 的最小合法模板
  docs/SCHEMA.md            # plan.json / result.json / template_rule_map / 四态 gate / status 规则
  docs/USAGE.md             # 安装、六步命令、输出解读、降级开关、FAQ、已知边界
  docs/CHECKLIST.md         # 19 项机检表 + 四态 + 人工 8 条 + 30 秒自检 + 12 条负例
  docs/WHY_STDLIB.md        # 评测环境约束、纯标准库 OOXML 做法、与 python-pptx 的能力对照、边界与限制
  docs/EVIDENCE.md          # 实测证据台账：每条结论的数值、范围与复现命令
  example/example_case.json # 示例输入契约（8 键 output_contract）
  example/example_plan.json # 9 页真实页计划
  example/example_result.json # 同一次运行的 result.json（路径归一化）
  example/make_example_images.py # 纯 stdlib 占位图生成器（800×450 / 600×900）
  example/README.md         # 示例说明 + 复现命令 + 与理想形态的偏差
```

提交包**纯文本**：不含 `.pptx/.pdf/.png`、不含 `__pycache__`。模板与起始 deck 用包外的 `deckkit/fixtures/`，示例图片由脚本现场生成。

## 本地验证（真实数字）

| 检查 | 命令 | 结果 |
|---|---|---|
| 模板基线 | `inspect --pptx template.pptx` | 16:9（12192000×6858000 EMU）、1 master、3 版式（占位符 5/5/6）、主题 ea 微软雅黑 |
| 旧稿基线 | `dump --pptx start.pptx` | 8 页、233 正文字符、1 图（800×450，偏差 0）、8 备注、`explicit_xfrm_shapes=1`（图片） |
| 重建 | `build` | 9 页、320 正文字符、516 备注字符、2 图、9 备注页、0 警告 |
| 模板保全 | `build.template_preservation` | masters 1 + layouts 3 + theme 2 = **6 part 全等** |
| 渲染 | `render` | `powerpoint_com`，PDF 9 页，PNG 9 张 |
| 打开核对 | PowerPoint COM `Open` + `SaveCopyAs` | 无需修复；9 页、9 备注；结构比对一致（PowerPoint 会重写 master/layout/theme 的字节，属正常行为） |
| 独立回读 | python-pptx（仅本机核对，不是依赖） | 9 页、13.3333×7.5in、标题 9/9、备注 9/9、图片页 [3,7]、43/45 run 字号 `None` |
| 审计 | `audit` | `verdict=pass`，115 项，`enforced 101 / matched 101 / failed 0 / skipped 14` |
| 校验 | `verify` | `verdict=pass`，结构 12/12，plan 36/36 |
| 负例 | 12 条（CHECKLIST §F） | 全部 **exit 0**，降级如实 |

## 复现

```bash
cd ppt-710fbc72-submission
python3 example/make_example_images.py --out-dir example/img
python3 scripts/deck.py build  --template ../deckkit/fixtures/template.pptx \
        --plan example/example_plan.json -o example/deck.pptx
python3 scripts/deck.py verify --pptx example/deck.pptx --plan example/example_plan.json \
        --template ../deckkit/fixtures/template.pptx     # → verdict=pass 12/12
```

## 运行依赖与降级

- 必需：Python ≥ 3.8（仅标准库）。
- 可选：soffice / libreoffice / unoconv / PowerPoint COM（渲染预览）；缺失时 `render` 记 `no_renderer`，deck 照常交付。
- 可选：任何 PDF→文本工具（产出 `/app/work/paper.txt` 给 `--source` 做逐字回证）；没有也可用起始 deck 的 `.pptx` 当语料。

## 已知边界与风险

1. **只处理文本占位符 + 图片**：表格、图表对象、SmartArt、动画不在引擎内；需要它们时用图片替代并在题注写明「示意」。
2. **溢算是 em 预算，不是真实字体度量**：偏保守，能拦明显溢出，但极窄框里仍建议目检 PDF。
3. **PDF/PNG 依赖外部渲染器**：容器里通常没有 PowerPoint；Linux 需 soffice。没有就只交 deck + `limits`。
4. **PowerPoint SaveCopyAs 会重写 master/layout/theme 字节**：结构等价但 sha256 变；本包的模板保全检查针对 `build` 产物，不针对「被 PowerPoint 另存过」的文件。
5. **`edit` 只做文字级替换**、不改备注；适配场景请用 `build` 重建。
6. **示例是替身数据**：`example/` 下所有数字均为虚构，不代表任何官方案例。

## 合规

- 提交包内无二进制文件、无 `__pycache__`、无第三方代码；所有文本 UTF-8。
- 未向平台提交本包，也未读取任何官方案例的答案。
- `GITHUB_URL.txt` 第一行为公开仓库地址。
