# example — 一次真实跑通的适配（**示例，非正式案例答案**）

这里的所有产物都由本包的 `scripts/deck.py` 在 **替身输入** 上真实跑出，不是任何官方案例的答案，也不含官方模板/材料：

- 模板：`deckkit/fixtures/template.pptx`（16:9，1 master + 3 版式：Title Slide / Title and Content / Two Content，主题 ea 微软雅黑）
- 起始 deck：`deckkit/fixtures/start.pptx`（8 页业务回顾，1 张 800×450 图，8 条备注，其中 2 页双栏、1 处 `a:br` 竖排）
- 内容：虚构的「工程效能平台 · 2026 年度回顾」，9 页 / 10 分钟

两个 fixture 都在提交包**之外**（`deckkit/fixtures/`），包内只有纯文本。

## 复现（4 条命令）

```bash
cd <package>
python3 example/make_example_images.py --out-dir example/img     # 生成两张占位图（800×450 / 600×900）
python3 scripts/deck.py build --template ../deckkit/fixtures/template.pptx \
        --plan example/example_plan.json -o example/deck.pptx
python3 scripts/deck.py audit --pptx example/deck.pptx --template ../deckkit/fixtures/template.pptx \
        --plan example/example_plan.json --max-slides 9 \
        --start-deck ../deckkit/fixtures/start.pptx --source ../deckkit/fixtures/start.pptx \
        --json example/audit.json
python3 scripts/deck.py verify --pptx example/deck.pptx --plan example/example_plan.json \
        --template ../deckkit/fixtures/template.pptx --json example/verify.json
```

（`example/img/` 是运行期生成物，不要提交。`../deckkit/fixtures/` 是本地验证用的替身输入——16:9 模板 + 8 页旧稿——不随包提供；换成任意模板/旧稿，只要改 `--template`/`--start-deck` 与 plan 里的版式名即可。）

## 文件

| 文件 | 说明 |
|---|---|
| `example_plan.json` | 9 页页计划（真实输入）：3 种版式都用、2 页图片、1 页双栏、逐页 `migrated_from`、2 条 tradeoffs |
| `example_result.json` | 同一次运行的 `result.json`，**路径已归一化**为运行时布局（`/input`、`/app/work`、`/app/output`），计数/verdict/status 未改 |
| `make_example_images.py` | 纯标准库 PNG 生成器（两张占位图），保证示例在无二进制包内可复现 |
| `README.md` | 本文件 |

可编辑的 `deck.pptx`、`preview/deck.pdf`、`slide01..09.png`、`audit.json`、`verify.json` 都是二进制或运行期产物，**按提交包规则不随包提供**；跑上面的命令即可得到。

## 这次运行的真实数字

| 阶段 | 结果 |
|---|---|
| build | 9 页、2 图、9 条备注、0 警告、`template_preserved=true`（6 个模板 part sha256 全等） |
| render | `powerpoint_com`：PDF 9 页 + PNG 9 张（约 11 s，含启动 PowerPoint；build 本身 0.2 s） |
| PowerPoint COM 打开 | 无需修复（`open_ok=true`，9 页 / 1 设计 / 3 版式 / 9 备注，SaveCopyAs 前后结构一致） |
| python-pptx 回读（仅本机验证用） | 9 页、13.3333×7.5in、标题 9/9、备注 9/9、图片页 `[3,7]`、45 个 run 中 43 个字号为继承 `None` |
| audit | 115 项 = 12×9 + 7；`enforced=101, matched=101, failed=0, skipped=14`，`verdict=pass` |
| verify | 结构 12/12 + plan 36/36 |
| result | `status=complete`，`contract_unresolved=[]`，`limits=[]` |

**复跑校验**：`example_result.json` 的 `deliverable.sha256` 是 `182c33eb5da956cf698c529325fdfd0fa61cdad9ae699f58029f671f80b54120`（42311 B）。按上面 4 条命令重新 build，产物与它**逐字节相同**（zip 时间戳固定为 1980-01-01，同一 plan 两次构建 sha256 一致）。

## 与「理想形态」的偏差（如实记录）

1. **2 个题注 run 显式 14pt**：模板没有题注样式，题注作为 body 末段时必须写死字号（14pt = `round(32×0.45/2)×2`，在 12–18 区间内）；其余 43 个 run 全部继承。
2. **PDF/PNG 依赖本机 PowerPoint**：容器内没有 soffice/PowerPoint 时 render 记 `no_renderer`，`result.status` 仍是 `complete` 但会写 `limits`——这是环境限制，不是交付失败。
3. **路径归一化**：`example_result.json` 里的路径按平台布局重写，sha256 与字节数是真实值，但本地路径不同。
4. **内容虚构**：所有数字都是示例数据，页面已标注「示意图」的地方不是真实统计。
