# 使用与方法说明

## 依赖与安装

- Python 3.8+；`python-pptx`（仅 build_pptx.py / verify.py 需要）：
  `python3 -m pip install python-pptx`
- PDF 处理：`pdftotext` / `pdftoppm`（poppler-utils）；PPTX→PDF 预览：
  LibreOffice（`soffice`）或 Windows PowerPoint；`font-discovery` 工具提供
  CJK 字体名（或 `--font` 直接指定）。
- 所有脚本只用标准库 + python-pptx，无其他第三方依赖。

## 完整调用流程（以单个案例为例）

```bash
# 0) 提取材料
python3 scripts/pdf_extract.py paper.pdf --out work/c1/

# 1) 构建内容 IR（模型辅助，1-2 次调用，按 docs/SCHEMA.md）
#    写入 work/c1/ir.json；听众/时长约束写入 work/c1/config.json

# 2) 页级规划（确定性）
python3 scripts/plan_deck.py --ir work/c1/ir.json --config work/c1/config.json \
  --out work/c1/plan.json --md work/c1/plan.md

# 3) 生成/改写演示文稿
python3 scripts/build_pptx.py --plan work/c1/plan.json \
  --out output/c1/deck.pptx --template <模板.pptx> [--images work/c1/figures] [--font "Noto Sans CJK SC"]

# 4) 导出预览
python3 scripts/render_preview.py output/c1/deck.pptx --out-dir output/c1/preview/

# 5) 自检与结果
python3 scripts/verify.py --ir work/c1/ir.json --plan work/c1/plan.json \
  --result output/result.json --deck output/c1/deck.pptx \
  --sources <材料目录> --artifacts output/c1/preview/ \
  --report output/c1/verify_report.json
```

## 三种听众模式的行为差异（plan_deck.py 内置）

| | 组会 group_meeting | 答辩 defense | 评审 review |
|---|---|---|---|
| 方法比重 | 0.30（讲进度与方法） | 0.20 | 0.15 |
| 结论比重 | 0.10 | 0.25（创新点与边界） | 0.25（证据强度） |
| 问答比重 | 0.10 | 0.15 | 0.15 |
| 背景铺垫 | 按听众先验 | 少铺垫 | 少铺垫 |

- 听众先验 low 且页数允许时自动加「背景与术语」页。
- 证据强度规则：defense 模式下非 direct 的结果优先进入备用页（取舍记录写
  reason=audience）。
- 预期问答由规则生成：弱证据结论 →「证据强度如何」；带图结果 →「图怎么读」；
  每个局限 →「对结论的影响」；每个方法 →「选用依据」；听众关切关键词
  （创新/风险/意义/成本）→ 对应口径回答。

## 适用边界与限制

- 只做「已有材料 → 可讲页面」的组织与交付；不精读论文、不代写论文、不生产
  绘图素材（图文件需从材料提取/裁切，裁不出则页内保留引用占位）。
- 页级主张的取舍是规则驱动（听众类型+时长+证据强度），规则之外的叙事判断
  需要人工在 plan.json 上微调后再跑 build_pptx.py。
- 导出预览依赖本机转换器；缺失时只交付可编辑 PPTX 并在 result.json limits
  如实说明（评审仍可打开检查）。

## 维护信息

- 版本：1.0（2026-12）；维护方式：修改 scripts/ 与 SKILL.md 后重跑
  example/ 与本地自测即可回归。
- 已知限制：build_pptx.py 对非常规占位符的模板（无标题/正文占位符）降级为
  写入首个文本框；既有演示文稿改写模式按页序对应改写，页序不匹配时优先保
  留原页设计。
