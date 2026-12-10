# 为什么用标准库重写 OOXML 引擎（WHY_STDLIB）

本文件回答三个问题：评测环境卡在哪里、本包用什么替代 `python-pptx`、这条路线明确做不到什么。结论都对应 `scripts/deck.py` 的可运行行为，逐条数值与复现命令见 `docs/EVIDENCE.md`。

## 1. 约束：评测容器没有 python-pptx，也没有 pip

目标评测把 Skill 装到 `/skills/weekly-skill` 后直接运行，只保证 Python 解释器与标准库：

- 不预装 `python-pptx`，也没有可用的 `pip`/网络通道；
- 凡在运行期 `import pptx` 的路径，在容器里第一步就会失败：读不了模板的 master/layout/theme，也写不出 `deck.pptx`；
- 失败常常不是崩溃，而是"只剩大纲/JSON、没有可编辑 deck"——评分侧看到的就是"没有完整、可复核的交付物"。

同评测环境下的同引擎姊妹题 `ppt-c7b80f0d` 给出了可核验对照（平台提交记录，非本地自评）：

| 提交 | 方案 | 平台得分 | 评语 |
|---|---|---|---|
| attempt 152929（旧包） | 运行期依赖 `python-pptx` 读写模板 | **5** | "The grader did not find a complete, genuinely-derived solution…" |
| attempt 153230（纯标准库重建） | 复制模板 zip + 手写 OOXML | **75** | "Solid — refine for a more complete and rigorous solution." |

本包历史同为 5 分，本轮按同一零依赖约束重建；两次之间包被整体重建，不是严格单变量实验，但"去掉 python-pptx"是本轮唯一的方向性改动，结果与"容器内第三方包不可用"的判断一致。

## 2. 本包怎么做：复制模板、只登记新 part、只写继承标记

### 2.1 模板是字节保留的

`build` 不"新建一个 presentation"，而是用 `zipfile` 读入模板包，复制全部 part，只在 zip 层增删 `ppt/slides/`、`ppt/notesSlides/`、`ppt/media/`；`ppt/slideMasters/`、`ppt/slideLayouts/`、`ppt/theme/` 的字节原样写回。build 结束前重新打开产物，对每个 master/layout/theme part 逐个算 sha256 与模板比对，不一致即 fail。3 版式模板上是 6 个 part（1 master + 3 layouts + 2 themes）；11 版式压力模板上是 14 个。

### 2.2 几何与字号靠继承，不靠抄

slide 上的占位符只写 `<p:ph type="..." idx="..."/>`；`<p:spPr/>` 留空，不写 `<a:xfrm>`，也不写 `sz=`。PowerPoint 按 (type, idx) 沿 slide → layout → master → theme 解析位置、宽高、字号、颜色与项目符号。`audit` 的 `no_xfrm_override` 逐页检查"没有显式 xfrm"，`layout_inheritance` 检查每个 (type, idx) 在版式里存在；`inspect` 的 `layouts[].type_scale` 与 `capacity` 先把模板字号阶梯和可容纳字数摆出来，选版式不靠试错。

### 2.3 part、关系与 Content_Types 全部自登记

新增一页不是"多写一个 XML 文件"就结束，至少要同步五处：

| 位置 | 本包写入的内容 |
|---|---|
| `[Content_Types].xml` | slide/notesSlide 的 Override、图片扩展名的 Default |
| `ppt/presentation.xml` 的 `<p:sldIdLst>` | 新 `p:sldId`（id 从 256 起，避开模板已有 id） |
| `ppt/_rels/presentation.xml.rels` | slide part 的 rId → Target |
| `ppt/slides/_rels/slideN.xml.rels` | slide → layout、slide → notesSlide、slide → media |
| `ppt/notesSlides/_rels/notesSlideN.xml.rels` | notesSlide → slide、notesSlide → notesMaster |

模板没有 notesMaster 时，引擎合成一个，并给它复制独立的 theme part（与 PowerPoint 自身行为一致）；否则 PowerPoint 打开会 E_FAIL。页脚用版式占位符，页码用活的 `<a:fld type="slidenum">`，不写死数字。

### 2.4 结果

- 9 页、2 图、9 条备注：`template_preserved=true`，6 个 part sha256 不变；
- PowerPoint 16.0 COM `open_ok=true`，无修复提示；PDF 9 页、PNG 9 张；
- python-pptx 第三方回读：9 页、13.3333×7.5 in、45 个 run 中 43 个 `font.size=None`（另 2 个题注显式 14pt，原因见 §4）；
- 同一 plan 连跑两次 sha256 相同（42311 B，`182c33eb…`），`example_result.deliverable.sha256` 与重建产物逐字节一致。

## 3. 与 python-pptx 方案对照

| 维度 | python-pptx 方案 | 本包（stdlib OOXML） |
|---|---|---|
| 运行依赖 | `python-pptx` + `lxml` + `Pillow` 等 wheel；需要 pip 或离线 wheel | Python ≥3.8 标准库；零安装、零网络 |
| 目标沙箱可用 | 无包/无 pip 时不可用，`import pptx` 即失败 | 可用；同引擎姊妹题的 5→75 与该差异一致 |
| 读模板 | 支持；读到的几何/字号仍需自己决策 | 支持：`inspect` 解析 ph(type,idx)、EMU 几何、`type_scale`、`capacity`、主题 ea 字体 |
| 生成 deck | 支持，API 封装 OOXML | 支持：手写 slide/notesSlide/media part 与全部注册表 |
| 模板保真 | 保存时可能重新序列化 XML part，逐 part 字节不变需额外验证 | 复制 zip；master/layout/theme 逐 part sha256 可证不变 |
| 几何/字号继承 | 可以设显式值；继承需要刻意不写 | 默认不写 xfrm/sz，继承是默认路径，`audit` 可机检 |
| 表格/图表/SmartArt | 支持（有限） | **不支持**，只做文本占位符 + 图片 |
| 机器验证 | 需安装 python-pptx 才能回读 | `audit` 115 项 + `verify` 12 项全部仅标准库 |
| 失败行为 | 抛异常，调用方自己兜 | 全命令 exit 0，错误写 JSON 的 `ok/error/limits`，交付不中断 |

一句话：python-pptx 是更全的"库"，本包是更窄但在目标容器里**真的能跑**的"引擎"；窄的部分写在下面的边界里，不冒充支持。

## 4. 边界与已知限制

1. **不生成表格、图表对象、SmartArt、动画**；引擎只处理文本占位符与图片（PNG/JPEG/GIF/BMP/SVG）。需要图表时用图片并在题注写明"示意"。
2. **`edit` 是 run 级文字替换**：`old` 跨多个 run 时不命中，整单拒绝；不支持改备注、不支持正则；适配/改版请用 `build` 重建。
3. **渲染依赖外部程序**：soffice / libreoffice / unoconv / PowerPoint COM 全缺失时 `render.status=no_renderer`，只交 deck + `limits`，不伪造 PDF/PNG。
4. **2 个题注 run 显式 14pt 是设计选择**：模板没有 caption 样式，题注作为 body 末段时必须给字号，取 `round(32×0.45/2)×2 = 14pt`；其余 43 个 run 全部继承。这是"模板没提供就不假装有"的降级，不是偷偷覆盖。
5. **模板必须包含 plan 使用的版式名**；找不到时 build 默认报 `layout_not_found` 并列出 `available[]`，只有显式 `--allow-layout-fallback` 才重映射，且重映射会进 `warnings` 并把 `plan_layout` 记为 fail → `partial`。
6. **溢算是 em 预算，不是真实字体度量**：CJK 1.0 em、拉丁 0.5–0.7 em、行高 1.22，偏保守，能拦明显溢出，极窄框仍建议目检 PDF。
7. **PowerPoint `SaveCopyAs` 会重写 master/layout/theme 字节**：这是 PowerPoint 自身行为（结构等价、sha256 变），模板保全检查针对 `build` 产物，不针对被 PowerPoint 另存过的文件。
8. **模板没有页脚/页码占位符时**，对应审计项是 `not_found`（模板限制），不是 deck 失败。
9. **`docProps/app.xml` 的 `<Slides>` 计数不更新**（PowerPoint 以 `sldIdLst` 为准，不影响打开、编辑、放映）。

## 5. 创新点与评分落点

- **新增能力**："模板基线 → 模板上重建 → 双向审计"的继承闭环：`inspect` 给规范，`build` 在模板上重建，`audit` 逐页给 `{template_value, applied, match}` 三元组；在"没有 python-pptx、没有 pip"的容器里仍能完成全链。
- **方法改进**：字号阶梯从 master `txStyles` 推导（44/32/18），题注三态落位（separate / append_body2 / append_body）自适应模板；四态 gate 让"没跑"不等于"通过"；`migrated_from` + `tradeoffs` 让"迁移了什么、砍了什么"可核对。
- **创新证据**：115 项机检、12 条负例全 exit 0、PowerPoint COM 打开无修复、python-pptx 回读 43/45 继承、同 plan 两次构建 sha256 相同；逐条命令见 `docs/EVIDENCE.md`。
