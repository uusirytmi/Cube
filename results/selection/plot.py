"""Draw phase-costs.png from evaluation/summary.json (requires Matplotlib)."""

import json
from pathlib import Path

from matplotlib import font_manager, rcParams
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


HERE = Path(__file__).resolve().parent
METHODS = {
    "baseline": ("基準手順（v0.3）", "Baseline (v0.3)"),
    "edge_only": ("エッジ手数を最小化", "Shortest edge moves"),
    "equal_cost": ("同じエッジ手数で先読み", "Equal-cost lookahead"),
    "lookahead": ("各操作＋2手まで先読み", "Lookahead (up to +2)"),
    "with_pure": ("先読み＋純エッジ3循環", "Lookahead + pure edge cycle"),
}


def main():
    summary = json.loads((HERE / "evaluation" / "summary.json").read_text(encoding="utf-8"))
    families = font_manager.get_font_names()
    japanese_font = next((f for f in ("Noto Sans CJK JP", "Yu Gothic", "Hiragino Sans")
                          if f in families), None)
    rcParams["font.family"] = japanese_font or "DejaVu Sans"
    title = "エッジ手順の選び方と平均手数" if japanese_font else "Average moves by edge-selection method"
    cases = f"{summary['count']:,}"
    subtitle = (f"5方式を同じ評価用 {cases} 局で比較" if japanese_font
                else f"Five methods on the same {cases} evaluation cases")
    labels = [pair[0 if japanese_font else 1] for pair in METHODS.values()]

    edge_color, corner_color, target_color = "#205D78", "#E8B86B", "#762D4F"
    ink = "#202D34"
    figure = Figure(figsize=(10.3, 4.8), dpi=160, facecolor="white")
    figure.text(.04, .91, title, fontsize=21, weight="bold", color=ink)
    figure.text(.04, .845, subtitle, fontsize=11, color="#46565E")
    legend = [
        Patch(color=edge_color, label="Phase E  エッジ" if japanese_font else "Phase E  Edges"),
        Patch(color=corner_color, label="Phase C  コーナー" if japanese_font else "Phase C  Corners"),
        Line2D([0], [0], color=target_color, linestyle="--", linewidth=1.5,
               label="目標 60 HTM" if japanese_font else "Target 60 HTM"),
    ]
    figure.legend(handles=legend, loc="upper left", bbox_to_anchor=(.036, .815), ncol=3,
                  frameon=False, borderaxespad=0, handlelength=1.8, fontsize=10)

    ax = figure.add_axes((.27, .15, .61, .54))
    ax.set_xlim(0, 70)
    ax.set_ylim(len(METHODS) - .52, -.52)
    ax.set_xticks(range(0, 71, 10))
    ax.set_yticks(range(len(METHODS)), labels, fontsize=11)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#E2E7E9", linewidth=.7)
    ax.spines[["left", "right", "top"]].set_visible(False)
    ax.spines["bottom"].set_color("#BDC8CD")
    ax.tick_params(axis="both", length=0, pad=8, labelcolor=ink)
    ax.set_xlabel("平均手数（HTM）" if japanese_font else "Average face turns (HTM)",
                  color=ink, fontsize=10)

    total_x = 73
    ax.text(total_x, -.58, "合計 HTM" if japanese_font else "Total HTM",
            color=ink, weight="bold", va="bottom")
    for i, method in enumerate(METHODS):
        means = summary["methods"][method]["mean"]
        edge, corner = means["e_htm"], means["c_htm"]
        ax.barh(i, edge, height=.56, color=edge_color)
        ax.barh(i, corner, left=edge, height=.56, color=corner_color)
        ax.text(edge / 2, i, f"{edge:.3f}", va="center", ha="center", color="white")
        ax.text(edge + corner / 2, i, f"{corner:.3f}", va="center", ha="center", color=ink)
        ax.text(total_x, i, f"{means['htm']:.3f}", va="center", color=ink, weight="bold")
    ax.axvline(60, linestyle="--", linewidth=1.4, color=target_color)
    figure.savefig(HERE / "phase-costs.png")


if __name__ == "__main__":
    main()
