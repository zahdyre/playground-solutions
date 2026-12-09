# academic-briefing Skill — 提交包说明

本包为题目「按听众与时长组织学术汇报的 Skill」（challenge-20870c35）的提交作品：
一个可被 Agent 调用的学术汇报内容组织 Skill。

## 包结构

- `SKILL.md` — Skill 本体：用途、适用条件、硬性规则、Workflow（阶段 0–5）、
  Validation 七项、Failure modes、预算与输入输出约定。
- `scripts/` — 运行必需脚本（纯标准库 + python-pptx）：
  - `pdf_extract.py`：PDF/文本材料提取（pdftotext/pdftoppm，PyMuPDF 兜底）。
  - `plan_deck.py`：听众/时长驱动的确定性页级规划（一页一主张、证据强度、
    讲解备注、预期问答、取舍记录、时间分配）。
  - `build_pptx.py`：规划 → 可编辑 PPTX；支持模板模式（沿用版式/母版）与
    既有演示文稿原位改写模式；写入备注、CJK 字体（latin+ea）、图绑定。
  - `render_preview.py`：PPTX → PDF/PNG 预览（soffice→libreoffice→PowerPoint
    转换链，缺失时如实记录）。
  - `verify.py`：独立自检（IR 结构、引用逐字溯源、页数/时长/叙事顺序、
    图绑定、问答、取舍、deck 完整性、导出件、result.json 契约与状态诚实）。
- `docs/` — `SCHEMA.md`（IR/配置/规划/结果 schema）、`USAGE.md`（调用流程、
  三种听众模式、边界与维护）、`CHECKLIST.md`（提交前检查单）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：源材料、
  内容 IR、听众配置与示意规划输出；README 给出可复现命令。
- `GITHUB_URL.txt` — 作品公开链接（按题面要求放于提交目录根）。

## 与题面评分维度的对应

- 实际效果：页级主张 + 逐字证据溯源（evidence/source_loc）→ 正确性与可核验；
  六要素（主线/页结构/图引用/讲解逻辑/模板约束/导出渲染）在 result.json
  coverage 中逐项闭环。
- 使用增益：规划、生成、导出、自检全部脚本化 → 返工与人工修改量下降；
  plan.md/change_log/verify_report 提供公平对照与增益证据。
- 创新：材料 → 内容 IR → 听众/时长加权页规划 → 可编辑交付的流水线；取舍
  记录与问答预演是基础 Agent 不稳定的能力。
- 可靠体验：三脚本互为独立（生成/校验分离）、确定性可复跑、Failure modes
  覆盖材料缺图/字体缺失/无转换器/页数超限等。
- 生态：schema/用法/检查单/示例齐全，脚本与模板规则可直接复用。

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）、poppler-utils
（pdftotext/pdftoppm）、LibreOffice（预览导出，可选）。案例容器按题目
resources 提供 scientific-python、office-renderer、pdf-text/render-tool。
