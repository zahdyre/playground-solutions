# CHECKLIST — 提交包卫生 + 功能自测

## 包卫生（交付前必查）

- [ ] 全部文件 UTF-8 文本；无二进制（pptx/pdf/png 只出现在运行产物目录，
      不进提交包）；无 .log/.docx/.pdf 混入。
- [ ] ≤50 个文件；单个 ≤500KB；总大小 ≤2MB；无符号链接。
- [ ] `SKILL.md` 在根，YAML frontmatter 有有效 name/description。
- [ ] 根有 `SUBMISSION.md`（好任务/好作品/好效果三段）、`README.md`
      （含评分维度→对应产出对照表）、`GITHUB_URL.txt`（第一行公开链接）。
- [ ] 无账号凭证、API Key、预制的正式案例答案。
- [ ] example 产物标注「示例，非正式案例答案」。

## 功能自测（本地可复跑）

- [ ] `pdf_extract.py`：真实 PDF/文本 → txt/captions.json/figures/meta 齐全。
- [ ] `template_inspect.py`：模板与起始 deck 各出一份报告；起始 deck 图片
      带 true_aspect/distorted 标记。
- [ ] `plan_deck.py`：页数 ≤ max_slides；timing ≤ time_minutes；tradeoffs
      记录被砍内容。
- [ ] `adapt_deck.py`：输出 deck 可被 python-pptx 重新打开；每页版式 ∈ 模板
      版式集合；overflows 逐条含 at_pt；图片放置框纵横比与真实纵横比偏差
      ≤2%；缺模板/python-pptx 时报 ok=false + degrade_to（退出码仍 0）。
- [ ] `audit_deck.py`：all_pages_audited=true；pass 计数 >0；无 fail；gates
      四态齐备。
- [ ] `fit_audit.py`：逐页 {item, template_value, applied, match} 三元组非空；
      summary.fit_match_rate 记录；gates/inputs 四态（enforced /
      skipped_not_provided / not_found / unreadable）。
- [ ] `gain_evidence.py`：registry_evidence 有 baseline/skill/comparison/
      verdict；基线缺失时判 not_verifiable（不编造增益）。
- [ ] `pptx_minimal.py`：--plan 生成的 pptx 可被 python-pptx 重新打开、
      页数/标题/备注齐全（零依赖兜底链路可用）；无参数自检跑通（12 页示例）。
- [ ] `render_preview.py`：有转换器时 deck.pdf 头为 %PDF- 且 PNG 存在；
      无转换器时 render_report 如实告警。
- [ ] `verify.py`：**退出码恒 0**（fail 只进报告）；数字逐字回证
      （numeric_unbacked 为空或已登记）；result.json 契约字段齐全、status
      与自检一致。
- [ ] `compose_result.py`：coverage 六要素 + 结果根镜像；output_contract
      字段全部出现在结果根；contract_unresolved 显式列出；**FORMULA-83
      内嵌全部非空**：template_rule_map / slides（逐页 evidence/notes）/
      machine_checks / consistency_check / fit_audit / numeric_unbacked /
      registry_evidence / gates / verification。
- [ ] 全部脚本退出码 0（含负例：缺文件/缺参数/自检 FAIL 时仍 0）。
- [ ] 重跑整链两次，产物逐字节可比（确定性）。

## 提交前

- [ ] `playground submit --challenge-id ppt-710fbc72 --outputs
      ppt-710fbc72-submission --trace work\trace_710f83.jsonl`
      返回 submitted + attempt_id。
- [ ] GitHub 目录（playground-solutions/ppt-710fbc72/）未登录可打开
      （匿名 200）。
