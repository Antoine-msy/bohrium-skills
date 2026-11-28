#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generate_sample_paper.py — deterministic single-column sample paper (example only).

Produces examples/sample_paper.pdf (3 pages, A4) with title/authors/abstract/
keywords, a plotted figure, a text table, body sections, conclusion and
references. Used only for the Skill's self-test and minimal example; it is NOT
a formal competition case.

Note: matplotlib only emits an extractable text layer when text is drawn with
normalized figure coordinates and family= (not fontname=/bold), hence put().
"""
import os
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(HERE, "..", "examples", "sample_paper.pdf")
OUT_GT = os.path.join(HERE, "..", "examples", "sample_paper_gt.json")

PAGE_W, PAGE_H = 8.27, 11.69
MARGIN = 0.9
TEXT_W = PAGE_W - 2 * MARGIN
BODY_FS = 10.5


def adv(n, fs=BODY_FS):
    return fs * 1.35 / 72 * n + 0.12


def wrap_par(text, chars=88, fs=BODY_FS):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def put(fig, x_in, y_top_in, text, fs=BODY_FS, family="sans-serif", align="left",
        color="0.1"):
    fig.text(x_in / PAGE_W, 1 - y_top_in / PAGE_H, text,
             fontsize=fs, family=family, ha=align, va="top", color=color)


def para(fig, text, y, fs=BODY_FS, chars=88, color="0.1"):
    for ln in wrap_par(text, chars, fs):
        if y > PAGE_H - 0.7:
            break
        put(fig, MARGIN, y, ln, fs=fs, color=color)
        y += adv(1, fs)
    return y


def heading(fig, text, y, fs=13):
    put(fig, MARGIN, y, text, fs=fs)
    return y + adv(1, fs) + 0.08


def main():
    os.makedirs(os.path.dirname(OUT_PDF), exist_ok=True)
    gt = []
    with PdfPages(OUT_PDF) as pdf:
        # ---------------- page 1 ----------------
        fig = plt.figure(figsize=(PAGE_W, PAGE_H), dpi=72)
        fig.subplots_adjust(0, 0, 1, 1)
        y = 0.9
        put(fig, PAGE_W / 2, y, "A Deterministic Model of Two-Phase Flow", fs=16, align="center")
        gt.append({"page": 1, "kind": "title", "text": "A Deterministic Model of Two-Phase Flow"})
        y += 0.55
        put(fig, PAGE_W / 2, y, "A. Author, B. Coauthor", fs=11, align="center", color="0.3")
        y += 0.45
        for ln in wrap_par("Abstract. We study a reduced two-phase flow model. The key result is "
                           "that the interface speed scales with the viscosity ratio. The model "
                           "reproduces the measured front position within five percent. Limitations "
                           "include the neglect of surface tension.", 100, 9):
            put(fig, MARGIN, y, ln, fs=9)
            y += adv(1, 9)
        gt.append({"page": 1, "kind": "abstract",
                   "text": "Abstract. We study a reduced two-phase flow model."})
        y += 0.25
        put(fig, MARGIN, y, "Keywords: two-phase flow; reduced model; interface speed", fs=9)
        gt.append({"page": 1, "kind": "keywords",
                   "text": "Keywords: two-phase flow; reduced model; interface speed"})
        y += 0.55
        y = heading(fig, "1. Introduction", y)
        gt.append({"page": 1, "kind": "heading", "text": "1. Introduction"})
        y = para(fig, "Two-phase displacement is central to porous-media recovery. Existing "
                 "models either resolve the full interface at high cost, or lose the front "
                 "position entirely. We derive a reduced model that keeps the front as an "
                 "explicit variable. The problem setting is a Hele-Shaw cell with a fixed "
                 "injection rate. Our main question is whether the interface speed can be "
                 "written as a closed function of the viscosity ratio.", y)
        gt.append({"page": 1, "kind": "body",
                   "text": "Two-phase displacement is central to porous-media recovery."})
        y -= 0.1
        # figure (plotted image) + caption below it
        ax = fig.add_axes([0.30, 1 - (y + 2.1) / PAGE_H, 0.40, 1.55 / PAGE_H])
        ax.plot([0, 1, 2, 3], [0, 1.5, 1.2, 2.4], "o-", color="#2563EB")
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title("Interface speed vs time", fontsize=8)
        y += 2.35
        put(fig, MARGIN, y, "Figure 1. Interface speed rises monotonically with time.", fs=9, color="0.15")
        gt.append({"page": 1, "kind": "caption",
                   "text": "Figure 1. Interface speed rises monotonically with time."})
        y += 0.35
        y = heading(fig, "2. Methods", y)
        gt.append({"page": 1, "kind": "heading", "text": "2. Methods"})
        y = para(fig, "We nondimensionalize the momentum balance and retain a single "
                 "viscosity ratio parameter. The governing equation is integrated over the "
                 "cell width, which closes the front-speed law without a free parameter. The "
                 "discretization uses a first-order upwind scheme on 200 cells.", y)
        gt.append({"page": 1, "kind": "body",
                   "text": "We nondimensionalize the momentum balance and retain a single"})
        pdf.savefig(fig)
        plt.close(fig)

        # ---------------- page 2 ----------------
        fig = plt.figure(figsize=(PAGE_W, PAGE_H), dpi=72)
        fig.subplots_adjust(0, 0, 1, 1)
        y = 0.9
        put(fig, MARGIN, y, "Table 1. Parameter values used in all runs.", fs=9.5)
        gt.append({"page": 2, "kind": "caption", "text": "Table 1. Parameter values used in all runs."})
        y += 0.35
        rows = [("Parameter", "Value", "Unit"),
                ("viscosity ratio", "0.42", "-"),
                ("injection rate", "1.35", "mL/min"),
                ("cell width", "2.50", "mm")]
        for i, r in enumerate(rows):
            put(fig, MARGIN, y + i * 0.30, "   ".join(c.ljust(18) for c in r), fs=9, family="monospace")
        y += 1.35
        gt.append({"page": 2, "kind": "table", "text": "Parameter | Value | Unit"})
        y = para(fig, "The reduced model is integrated for twenty time units. We record the "
                 "front position at ten equally spaced probes. Each configuration is repeated "
                 "three times and the mean is reported.", y)
        gt.append({"page": 2, "kind": "body",
                   "text": "The reduced model is integrated for twenty time units."})
        y -= 0.15
        y = heading(fig, "3. Results", y)
        gt.append({"page": 2, "kind": "heading", "text": "3. Results"})
        y = para(fig, "The front speed is linear in the viscosity ratio over the tested range, "
                 "with a slope of 0.81. The predicted front position matches the reference "
                 "within five percent at all probes. The largest deviation occurs near the "
                 "inlet, where the upwind scheme is first-order accurate.", y)
        gt.append({"page": 2, "kind": "body",
                   "text": "The front speed is linear in the viscosity ratio over the tested range"})
        pdf.savefig(fig)
        plt.close(fig)

        # ---------------- page 3 ----------------
        fig = plt.figure(figsize=(PAGE_W, PAGE_H), dpi=72)
        fig.subplots_adjust(0, 0, 1, 1)
        y = 0.9
        y = heading(fig, "4. Conclusion", y)
        gt.append({"page": 3, "kind": "heading", "text": "4. Conclusion"})
        y = para(fig, "We showed that a one-parameter reduced model captures the measured front "
                 "position. The model is deterministic and cheap to evaluate. The main limitation "
                 "is the neglect of surface tension, which matters for narrow cells. Future work "
                 "will add a curvature term.", y)
        gt.append({"page": 3, "kind": "body",
                   "text": "We showed that a one-parameter reduced model captures the measured front"})
        y -= 0.3
        y = heading(fig, "References", y)
        gt.append({"page": 3, "kind": "heading", "text": "References"})
        refs = ["[1] Smith, J. Two-phase flow in Hele-Shaw cells. J. Fluid Mech. 2020.",
                "[2] Lee, K. Reduced models of interface dynamics. Phys. Rev. Fluids 2021.",
                "[3] Chen, M. Upwind schemes for porous-media transport. J. Comput. Phys. 2019."]
        for r in refs:
            put(fig, MARGIN, y, r, fs=9)
            gt.append({"page": 3, "kind": "reference", "text": r})
            y += 0.32
        pdf.savefig(fig)
        plt.close(fig)

    with open(OUT_GT, "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=1)
    print("[sample] wrote %s and %s (%d gt blocks)" % (OUT_PDF, OUT_GT, len(gt)))


if __name__ == "__main__":
    main()
