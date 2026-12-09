#!/usr/bin/env python3
"""Generate demo inputs for the example chain (runtime, NOT part of the
submission package outputs).

Usage:
  python3 make_example_inputs.py [--out-dir <dir>]

Creates in <out-dir> (default ./example_gen):
  template_demo.pptx   16:9 template from python-pptx's default master/layouts
                       (slide size set to 13.33x7.5in) - demonstrates template
                       mode without shipping any binary in the package.
  start_deck_demo.pptx an 8-slide skeleton deck (title + problem + method +
                       3 results + conclusion + qa) with one decorative
                       rectangle on slide 2 - demonstrates in-place edit mode:
                       every slide is rewritten by the plan, the decoration
                       must survive, and each slide gets a before/after diff.
  figures/fig1.png     synthetic box plot (schematic demo data, NOT real)
  figures/fig2.png     synthetic line chart (schematic demo data, NOT real)

matplotlib is optional: when missing, images are skipped and the pipeline
falls back to the honest "point to the source" placeholders.
"""
import os
import sys

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
except ImportError:
    sys.stderr.write("python-pptx not installed; run: python3 -m pip install python-pptx\n")
    sys.exit(2)

SKELETON = [
    ("（待改写）钙钛矿太阳能电池汇报", ""),
    ("（待改写）研究问题", "占位内容：将被 plan 改写"),
    ("（待改写）方法", "占位内容：将被 plan 改写"),
    ("（待改写）结果一", "占位内容：将被 plan 改写"),
    ("（待改写）结果二", "占位内容：将被 plan 改写"),
    ("（待改写）结果三", "占位内容：将被 plan 改写"),
    ("（待改写）结论", "占位内容：将被 plan 改写"),
    ("（待改写）问答", "占位内容：将被 plan 改写"),
]


def make_template(path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.save(path)
    print("template:", path, "layouts=%d" % len(prs.slide_layouts))


def make_start_deck(path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = SKELETON[0][0]
    for title, body in SKELETON[1:]:
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text_frame.text = body
    # a non-text decorative shape on slide 2 that in-place edit must preserve
    s2 = list(prs.slides)[1]
    s2.shapes.add_shape(1, Inches(11.5), Inches(0.4), Inches(1.2), Inches(0.6))  # rectangle
    prs.save(path)
    print("start deck:", path, "slides=%d" % len(prs.slides._sldIdLst))


def make_figures(out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("WARN: matplotlib missing; figure images skipped (placeholders will be used)")
        return
    os.makedirs(out_dir, exist_ok=True)
    fig, ax = plt.subplots(figsize=(4, 2.4), dpi=150)
    ax.boxplot([[0.21, 0.24, 0.22, 0.25], [0.30, 0.33, 0.31, 0.34]],
               labels=["298 K", "240 K"])
    ax.set_ylabel("V_oc loss (V)")
    ax.set_title("synthetic demo (not real data)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig1.png"))
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(4, 2.4), dpi=150)
    ax.plot([298, 280, 260, 240], [1.0, 0.9, 0.7, 0.5], "o-", label="R_rec (demo)")
    ax.plot([298, 280, 260, 240], [1.0, 1.0, 0.99, 0.98], "s--", label="R_series (demo)")
    ax.set_xlabel("T (K)")
    ax.legend(fontsize=7)
    ax.set_title("synthetic demo (not real data)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig2.png"))
    plt.close(fig)
    print("figures:", os.path.join(out_dir, "fig1.png"), os.path.join(out_dir, "fig2.png"))


def main():
    out_dir = "example_gen"
    if len(sys.argv) > 2 and sys.argv[1] == "--out-dir":
        out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    make_template(os.path.join(out_dir, "template_demo.pptx"))
    make_start_deck(os.path.join(out_dir, "start_deck_demo.pptx"))
    make_figures(os.path.join(out_dir, "figures"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
