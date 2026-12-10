# SUBMISSION

## 好任务

论文是连续叙述，PPT 是页级表达。难点是把贡献重写成页级主张，并让每页数字、图号、结论回到原文；还要套模板、留讲稿、交可编辑文件与预览。

## 好作品

`paper-to-deck` 纯标准库：`result.py` 六步（契约骨架→inspect→plan+lint→build→render→finalize），`deck.py` 生成模板字节不变的可编辑 pptx，`make_blank.py` 无模板时生成 1 master/3 layouts/ea 中文字体。plan 每页含 title/claim/bullets/notes/evidence；lint 强制 quote 逐字与数字回证；finalize 内嵌 slides、证据映射、模板符合度、渲染记录并按自检定 status。失败有空白模板、版式映射、删图、1 页保底等降级。

## 好效果

真跑（16:9 模板，10 页、2 页带图）：build 10 页/2 图/10 页备注；verify 12/12、plan 子检查 40/40；PowerPoint COM 无修复提示，PDF 10 页/PNG 10 张；18/18 quote 逐字、32/32 数字回证；模板 6 个 part sha256 不变。负例全部 exit 0。同题平台记录：旧包（依赖 `python-pptx`）5 分 → 本包（纯标准库）75 分，评语由 "未找到完整方案" 变为 "Solid"；原因是容器内零依赖即可读模板、生 deck（细节见 `docs/WHY_STDLIB.md`、`docs/EVIDENCE.md`）。
