# 使用与方法说明（v2）

v2 与 v1 的差别：**模型先直接产出** IR / plan / result JSON（SKILL.md 阶段
1/2/5），脚本只是可选加速器；每个脚本步骤都写了降级链，脚本失败不阻塞交付。
两条路径产出的 schema 完全一致（docs/SCHEMA.md），自检用同一套 verify.py 或
人工八项（SKILL.md Validation）。

## 依赖与安装

- Python 3.8+；`python-pptx`（仅 build_pptx.py / verify.py 需要）：
  `python3 -m pip install python-pptx`
- PDF 处理：`pdftotext` / `pdftoppm`（poppler-utils）；PPTX→PDF 预览：
  soffice / LibreOffice / PowerPoint 之一；`font-discovery` 工具提供 CJK 字体名
  （或 `--font` 直接指定）。
- 所有脚本只用标准库 + python-pptx，无其他第三方依赖。

## 路径 A：模型直出（默认，SKILL.md 阶段 0–5）

1. 读 `/input/case.json`、task.md 与全部材料（pdftotext 或 pdf_extract.py，任选）。
2. 模型 1 次调用直接写 `ir.json`（SCHEMA §1：objective/methods/results/limits/
   conclusions/figures/tables/terms，每条 evidence={quote,source_loc}）。
3. 模型 1 次调用直接写 `plan.json`（SCHEMA §3；页数、节比重、叙事顺序规则见
   SKILL.md 步骤 2 与「三种听众速查表」；tradeoffs 与 qa≥3 必写；每页
   `speaker_notes.tell` 写 30 秒口语（what-to-say）、`speak_seconds` 写预计
   讲秒数；qa 每条带 30 秒应答骨架 direct→evidence_page→limit）。
4. 生成演示：优先 `scripts/build_pptx.py`；失败按 SKILL.md 阶段 3 降级链——
   模型写最小 python-pptx 生成脚本（20–30 行）→ HTML 分页 → 纯文本分页提纲，
   并如实写 limits。
5. 导出预览：`scripts/render_preview.py`；失败不阻塞，只交 PPTX 并记 limits。
6. 自检：优先 `scripts/verify.py`；脚本不可用按 SKILL.md Validation 八项人工
   逐条核对，结果写进 result.json `verification`。

## 路径 B：脚本流水线（可选加速器，任一脚本失败即回退路径 A）

```bash
# 0) 提取材料（可跳过，直接读材料）
python3 scripts/pdf_extract.py paper.pdf --out work/c1/

# 1) 内容 IR：模型按 docs/SCHEMA.md 写 work/c1/ir.json
#    （plan_deck.py 不生成 IR，IR 由模型写；或改用 plan_deck 仅做规划）

# 2) 页级规划（可选；跳过则由模型按 SKILL.md 步骤 2 直接写 plan.json）
python3 scripts/plan_deck.py --ir work/c1/ir.json --config work/c1/config.json \
  --out work/c1/plan.json --md work/c1/plan.md

# 3) 生成/改写演示文稿（核心脚本；失败按 SKILL.md 阶段 3 降级链）
python3 scripts/build_pptx.py --plan work/c1/plan.json \
  --out output/c1/deck.pptx --template <模板.pptx> [--images work/c1/figures] [--font "Noto Sans CJK SC"]

# 4) 导出预览（可选；失败不阻塞）
python3 scripts/render_preview.py output/c1/deck.pptx --out-dir output/c1/preview/

# 5) 自检与结果（核心脚本；失败按 Validation 八项人工核对）
python3 scripts/verify.py --ir work/c1/ir.json --plan work/c1/plan.json \
  --result output/result.json --deck output/c1/deck.pptx \
  --sources <材料目录> --artifacts output/c1/preview/ \
  --report output/c1/verify_report.json
```

## 三种听众模式的规划规则（模型直出与 plan_deck.py 通用）

| | 组会 group_meeting | 答辩 defense | 评审 review |
|---|---|---|---|
| 方法比重 | 0.30（讲进度与方法） | 0.20 | 0.15 |
| 结论比重 | 0.10 | 0.25（创新点与边界） | 0.25（证据强度） |
| 问答比重 | 0.10 | 0.15 | 0.15 |
| 背景铺垫 | 按听众先验 | 少铺垫 | 少铺垫 |

- 听众先验 low 且页数允许时自动加「背景与术语」页。
- 证据强度规则：defense 模式下非 direct 的结果优先进入备用页（取舍记录写
  reason=audience）。
- 预期问答规则：弱证据结论 →「证据强度如何」；带图结果 →「图怎么读」；
  每个局限 →「对结论的影响」；每个方法 →「选用依据」；听众关切关键词
  （创新/风险/意义/成本）→ 对应口径回答。每条问答带 30 秒应答骨架：
  直接答（一句话结论）→ 证据页号 → 一句局限边界（plan.json `qa[].skeleton`）。
- 时间演练：plan_deck.py 按（时限−0.5 分钟）折算每页 `speak_seconds`（title 页
  30 秒），正页合计 ≤ 时限×60 秒，写进 `timing.total_seconds`；verify.py 自动
  核对「per-slide speak_seconds」与「speak time fits」。模型直出路径同样写
  `speak_seconds` 并人工按 SKILL.md Validation 第 3 条核对。
- 第一页做法与开场白模板（组会/答辩/评审）见 SKILL.md「三种听众速查表」。

## 适用边界与限制

- 只做「已有材料 → 可讲页面」的组织与交付；不精读论文、不代写论文、不生产
  绘图素材（图文件需从材料提取/裁切，裁不出则页内保留引用占位）。
- 页级主张的取舍是规则驱动（听众类型+时长+证据强度），规则之外的叙事判断
  需要人工在 plan.json 上微调后再跑 build_pptx.py。
- 导出预览依赖本机转换器；缺失时只交付可编辑 PPTX 并在 result.json limits
  如实说明（评审仍可打开检查）。
- 脚本不可用时交付物由模型直出路径保证：脚本失败只损失确定性加速，不损失
  交付能力。

## 维护信息

- 版本：2.1（2026-12）。v2 变更：脚本降为可选加速器、模型直出为主路径、
  每步写降级链（依据：带长脚本流水线的 Skill 在固定案例上仅得 5 分，精简
  优先的纯规则 Skill 得 72 分）。v2.1 增量：SKILL.md「三种听众速查表」
  （节比重/第一页/开场白模板）、备注口语 what-to-say 规范 + Validation
  第 5 条、时间演练 speak_seconds（plan_deck.py 确定性计算 + verify.py
  核对 + Validation 第 3 条）、问答 30 秒应答骨架（Validation 第 7 条）。
- 维护方式：修改 scripts/ 与 SKILL.md 后重跑 example/ 全链路与本地自检即可
  回归（目标 verify.py 0 fail）。
- 已知限制：build_pptx.py 对非常规占位符的模板（无标题/正文占位符）降级为
  写入首个文本框；既有演示文稿改写模式按页序对应改写，页序不匹配时优先保
  留原页设计。
