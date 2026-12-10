---
name: bio-pathway
description: "Create, revise and verify editable biological mechanism, pathway and source-data figures from an actual figure workorder, original panels and data. Deliver the layered SVG, matched PNG/PDF previews, and an element-level provenance and edit record."
---

# 生物机制图与通路图

先读 /input/case.json、task.md、artifacts/figure-workorder.json（如有）与这些文件指向的原材料。按工单中的面板、文件名、尺寸、目标受众、语言和修改范围作图。将科研判断留给当前 Agent；工具负责落图、导出和核对。目录中的 example 是接口演示。

## 1. 开工并保存结果骨架

在 /app/work/<case_id>/ 建立工作副本。在 /app/output/result.json 写入原 case_id、实际 output_contract 的每个键与当前状态 partial。公开接口使用 editable_source、export_artifact、content_map、compliance_checks、exceptions；正式工单可能附加或改变字段和类型，逐键遵从。用相对 /app/output 的真实文件位置填产物字段，逐步更新。

列清需要查看的页、图、表、原始数据文件及工单要求。对 PDF 先用 pdftotext -layout，再用 pdftoppm -f N -l N -r 200 -png 对目标页渲染，查看原面板及图注。扫描件靠读图/OCR复核。若作者图、文字和数据矛盾，按工单的指定权威来源处理，记录冲突与处理理由。文件名相似时核对图号、子图、图注和数据行。未取得原图或数据时，报告具体缺口。

## 2. 选择出图方式

**原图修订或来源保留式重绘（含 figure03）。** 先打开原始图版，并将 redraw_inventory 写盘。逐面板登记细胞/区室轮廓、实体、连线两端与端点形状、层级、标注、图例、颜色、图号和比例尺（如有）。每项记原始 ID 或页/框位置、可见标签/形态、目标 SVG 对象、kept/changed/uncertain。先厘清工单的改动范围，再动图。

- 源 SVG 用副本局部改，可保留原 ID、viewBox、坐标、transform、连接器、字体和顺序。仅改命中的对象和因此失真的对应图例。记录 source_sha256、改前/改后具体值、科学依据以及核验结果。脚本可应用有旧值前提的文本/属性编辑；见下文和 example/example_redraw_ir.json。
- PDF 优先提取指定页面或子图的矢量层。若原图只有位图，保留原画布比例，记录关键对象的归一化坐标，沿原图轮廓重建可编辑路径、连接器和文字。可用单独参考图层描摹，交付前移出可见图层。逐项比对原稿和成稿；看不清的标记及与原稿有差异的部分写入 exceptions。
- 如工单要求编辑指定的图稿，须在原图上实际完成；若要求演示额外的编辑和重导出，在单独的版本副本演示一处标签编辑，记录两个版本、目标和预览。外观、结构保留和未改区域需打开图检查。

**从正文新建机制图。** 按读者阅读顺序组织区室和通路。实体表记录 ID、主名/别名、类别、定位、可引用证据及页/段/图位置。遵从材料及物种的命名规则，区分基因、转录本、蛋白、复合物和家族。同名跨区室实体用不同 ID。实体定位和跨膜通道以材料为准。

每条边先写关系表，列出 source、kind、target、direction、evidence、source_loc 及 IR id。区分调控主体与靶标，尤其是被动句、负调控和多蛋白复合物。结合用无向几何，观察到的相关性用单独图例及无向连线。激活用箭头、抑制在被抑制端用 T 形端点、修饰写明材料支持的修饰、转运跨对应区室；反馈保留指回靶点的方向和符号。候选和已确证边用线型与文字说明。其他支持的关系见 docs/SCHEMA.md。保留有据的环和并行分支；自动布局报告的异常回源判断。

**按源数据绘图。** 读取实际表格的 sheet、列、行、单位、分组及缺失值。每组 data_map 连接到文件和原始单元格或行号。图种、刻度、单位、组序、负值和误差定义取自工单或数据；轴刻度与数据值分开验证。工单要求的误差棒、散点、特殊轴或多面板用原生 SVG 或环境已有绘图库完成，保留文本/路径可编辑。内置渲染器只用于简单数值型线图/分组柱图。所有编码（色彩、大小、宽度、显著性等）记录依据并与实际图例一致。

## 3. 生成、局部编辑与同源导出

默认图稿按元素和面板分组，为可改对象设稳定 ID。生物箭头的端点、线型、区室外形和图例需要同时能看懂。为图例和图注预留空间，使用目标版面可辨的字号；核查字体回退、重叠、裁边。自由图形直接写分层 SVG。也可按 docs/SCHEMA.md 写 IR 并运行：

~~~bash
S=/skills/weekly-skill/scripts
python3 "$S/render.py" --ir /app/work/CASE/ir.json --out-dir /app/output/CASE --dpi 300 --result-update /app/output/result.json
~~~

使用已有 SVG 的 redraw IR 指定 meta.original_figure.svg（相对 IR 路径）和 svg_edits。每项指定 id、field、before、after、source_loc、reason。工具检查唯一 ID、旧值及改动范围，写 edit_record.json。更复杂的路径修改可直接在原始 DOM 副本上进行并记录同样的信息。对任意已审定的最终 SVG 可直接导出：

~~~bash
python3 "$S/render.py" --svg /app/work/CASE/final.svg --out-dir /app/output/CASE --dpi 300 --result-update /app/output/result.json
~~~

将 CASE 换成真实 case_id。检查 render_report.json 的 files、warnings、error 及文件头。脚本自身用 Python 标准库，转换时寻找 CairoSVG、浏览器、Inkscape、rsvg-convert、LibreOffice 等本机工具。也可直接用 Inkscape 导出同一 SVG。若缺转换工具，保存可编辑稿及实际取得的预览，记录缺口。有外链图像或字体时打包或内联所需素材，同时复核拷贝后路径能解析。

## 4. 核验与交付

- 将 PNG 以全图和局部放大两种尺度打开。对 PDF 用 pdfinfo 确认页数和页面尺寸，渲染后打开对照 PNG。检视目标端点是否真是 T 端、修饰标签是否紧邻正确对象、转运是否穿越正确边界、并列子图/图例是否被遮挡。记录实际像素、物理尺寸、目标与有效分辨率、转换器、字体检查证据，以及检查过的面板。已打开检查和仅验证文件头分别记录。
- 对语义分组与内置 IR 规范匹配的图，可用下列检查。只将原始源文本、表或 PDF 作为 --sources；将由 PDF 提取的文本注明页/段。单文件也可直接传入。对于原有 ID 和自由图稿，沿源图 ID 对照 redraw_inventory 逐项人工核对。未按该脚本约定组织的 SVG 无需重排原图来满足检查。
- 逐一比较 content_map 和图面：实体/边/区室双向覆盖，方向表全覆盖，端点符号、图例键与图面数据编码一致；数字对应相应原始行、单位和条件。机器核对元数据后仍要检查实际图元。留存版本、输入与工作副本、修改对象与前后值、异常及待人工确认项。未取得人类确认就如实登记。
- 交付 result.json 中实际契约字段，给出关键证据定位和真实检查结果。只有实际完成所需图稿、导出和审阅后才能按契约标为完成；有缺口写明 partial、exceptions 和受影响的产物。导出或核验脚本的 JSON 报告比默认退出码更具体。不得用衍生统计量估算无 Skill 的基线；平台统一测量对照。

~~~bash
python3 "$S/verify.py" --ir /app/work/CASE/ir.json --sources /app/work/CASE/source-only --artifacts /app/output/CASE --result-update /app/output/result.json
~~~

预算为每案例 64 次模型请求、900 秒、单次输出 16384 tokens。尽早保存可打开的第一版，优先把时间用在实际图稿与逐项纠错。到时交付已取得的结果并标出缺口。
