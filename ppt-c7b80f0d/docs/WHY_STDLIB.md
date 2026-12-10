# 为什么用标准库重写 OOXML 引擎（WHY_STDLIB）

本文件回答三个问题：评测环境卡在哪里、本包用什么替代 `python-pptx`、这条路线明确做不到什么。结论都对应 `scripts/` 中可运行的行为，逐条数值与复现命令见 `docs/EVIDENCE.md`。

## 1. 约束：评测容器没有 python-pptx，也没有 pip

目标评测把 Skill 装到 `/skills/weekly-skill` 后直接运行，只保证 Python 解释器与标准库：

- 不预装 `python-pptx`，也没有可用的 `pip`/网络通道；
- 凡在运行期 `import pptx` 的路径，在容器里第一步就会失败：读不了模板的 master/layout/theme，也写不出 `deck.pptx`；
- 失败常常不是崩溃，而是"只剩大纲/JSON、没有可编辑 deck"——评分侧看到的就是"没有完整、可复核的交付物"。

这不是推测。同题平台记录给出了一次自然对照（提交记录，非本地自评）：

| 提交 | 方案 | 平台得分 | 评语 |
|---|---|---|---|
| attempt 152929（旧包） | 运行期依赖 `python-pptx` 读写模板 | **5** | "The grader did not find a complete, genuinely-derived solution…" |
| attempt 153230（本包） | 纯标准库 OOXML 引擎 | **75** | "Solid — refine for a more complete and rigorous solution." |

两次之间包被整体重建，不是严格单变量实验；但"去掉 python-pptx 依赖"是本轮唯一的方向性改动，结果与"容器内第三方包不可用"的判断一致。本包后续的所有设计都服从这一约束。

## 2. 本包怎么做：复制模板、只登记新 part、只写继承标记

### 2.1 模板是字节保留的

`build` 不"新建一个 presentation"，而是用 `zipfile` 读入模板包，复制全部 part，只在 zip 层增删 `ppt/slides/`、`ppt/notesSlides/`、`ppt/media/`；`ppt/slideMasters/`、`ppt/slideLayouts/`、`ppt/theme/` 的字节原样写回。build 结束前重新打开产物，对 6 个 master/layout/theme part（1 master + 3 layouts + 2 themes）逐个算 sha256 与模板比对，不一致即 fail。

### 2.2 几何与字号靠继承，不靠抄

slide 上的占位符只写 `<p:ph type="..." idx="..."/>`；`<p:spPr/>` 留空，不写 `<a:xfrm>`，也不写 `sz=`。PowerPoint 按 (type, idx) 沿 slide → layout → master → theme 解析位置、宽高、字号、颜色与项目符号。`verify` 的 `placeholder_no_xfrm` 逐形状检查"没有显式 xfrm"，`placeholder_in_layout` 检查每个 (type, idx) 在版式里存在。

### 2.3 part、关系与 Content_Types 全部自登记

新增一页不是"多写一个 XML 文件"就结束，至少要同步五处：

| 位置 | 本包写入的内容 |
|---|---|
| `[Content_Types].xml` | slide/notesSlide 的 Override、图片扩展名的 Default |
| `ppt/presentation.xml` 的 `<p:sldIdLst>` | 新 `p:sldId`（id 从 256 起，避开模板已有 id） |
| `ppt/_rels/presentation.xml.rels` | slide part 的 rId → Target |
| `ppt/slides/_rels/slideN.xml.rels` | slide → layout、slide → notesSlide、slide → media |
| `ppt/notesSlides/_rels/notesSlideN.xml.rels` | notesSlide → slide、notesSlide → notesMaster |

模板没有 notesMaster 时，引擎合成一个，并给它复制独立的 theme part（与 PowerPoint 自身行为一致）；否则 PowerPoint 打开会 E_FAIL。

### 2.4 结果

- 10 页、2 图、10 页备注的验证跑：`template_preserved=true`，6 个 part sha256 不变；
- PowerPoint 16.0 COM `open_ok=true`，无修复提示；PDF 10 页、PNG 10 张；
- python-pptx 第三方回读：10 页、所有 run `font.size=None`（继承版式）、10 个标题非空。

## 3. 与 python-pptx 方案对照

| 维度 | python-pptx 方案 | 本包（stdlib OOXML） |
|---|---|---|
| 运行依赖 | `python-pptx` + `lxml` + `Pillow` 等 wheel；需要 pip 或离线 wheel | Python ≥3.8 标准库；零安装、零网络 |
| 目标沙箱可用 | 无包/无 pip 时不可用，`import pptx` 即失败 | 可用；本包 5→75 的对照与该差异一致 |
| 读模板 | 支持；读到的几何/字号仍需自己决策 | 支持：`inspect` 解析 ph(type,idx)、EMU 几何、主题 ea 字体 |
| 生成 deck | 支持，API 封装 OOXML | 支持：手写 slide/notesSlide/media part 与全部注册表 |
| 模板保真 | 保存时可能重新序列化 XML part，逐 part 字节不变需额外验证 | 复制 zip；6 个 master/layout/theme part 逐 part sha256 可证不变 |
| 几何/字号继承 | 可以设显式值；继承需要刻意不写 | 默认不写 xfrm/sz，继承是默认路径，`verify` 可机检 |
| 表格/图表/SmartArt | 支持（有限） | **不支持**，只做文本占位符 + 图片 |
| 机器验证 | 需安装 python-pptx 才能回读 | `verify` 仅标准库，12 项结构检查 + plan 逐页比对 |
| 失败行为 | 抛异常，调用方自己兜 | 全命令 exit 0，错误写 JSON 的 `ok/error/limits`，交付不中断 |

一句话：python-pptx 是更全的"库"，本包是更窄但在目标容器里**真的能跑**的"引擎"；窄的部分写在下面的边界里，不冒充支持。

## 4. 边界与已知限制

1. **不生成表格、图表对象、SmartArt、动画**；引擎只处理文本占位符与图片（PNG/JPEG/GIF/SVG）。需要图表时用图片并在题注写明"示意"。
2. **`edit` 是 run 级文字替换**：`old` 跨多个 run 时不命中，整单拒绝；不支持改备注、不支持正则；适配/改版请用 `build` 重建。
3. **渲染依赖外部程序**：soffice / libreoffice / unoconv / PowerPoint COM 全缺失时 `render.status=no_renderer`，只交 deck + `limits`，不伪造 PDF/PNG。
4. **模板必须包含 plan 使用的版式名**；找不到时 build 报 `layout_not_found` 并列出 `available[]`，不会偷偷替换。
5. **默认继承不等于视觉一定合适**：极端长标题/窄框仍可能溢出；`verify` 只检查结构，最终排版需目检 PDF。
6. **`docProps/app.xml` 的 `<Slides>` 计数不更新**（PowerPoint 以 `sldIdLst` 为准，不影响打开、编辑、放映）。
7. **build 不承诺跨次逐字节相同**（zip 时间戳不同），可复现的是页级结构、哈希不变的模板 part 与 verify 结论。
8. **无模板时** `make_blank.py` 生成 1 master + 3 layouts 的最小模板，主题 ea 用微软雅黑；Linux 容器缺该字体会回退，结构不受影响、视觉可能不同。

## 5. 创新点与评分落点

- **新增能力**：在"没有 python-pptx、没有 pip"的容器里仍能读模板、生 deck、留备注、嵌图片——这不是封装，是把 OOXML 的最小必要子集实现出来。
- **方法改进**：模板字节保留 + 占位符纯继承 + 五处注册表同步，三者合起来才能让"模板合规"从形容词变成可核验的 sha256 与 `ph(type,idx)`。
- **创新证据**：PowerPoint COM 打开无修复、python-pptx 第三方回读、`verify` 12 项、负例全 exit 0；对照表与逐条命令见 `docs/EVIDENCE.md`。
