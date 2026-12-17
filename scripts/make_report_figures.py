"""Draw the report's figures from the result files. A missing result skips its figure."""

from __future__ import annotations

import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

from guideline_repair.paths import FIGURES_DIR, RESULTS_DIR

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
SECONDARY_INK = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
# Categorical slots in their validated order; a colour follows its series in every figure.
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"

RUNG_LABELS = {
    "severity_baseline": "Severity (linter default)",
    "rule_prior_baseline": "Rule prior",
    "regularised_linear": "Regularised linear",
    "gradient_boosting": "Gradient boosting",
    "fine_tuned_code_model": "Fine-tuned code model",
    "prompted_llm": "Prompted LLM",
}


def style_axes(axes: plt.Axes) -> None:
    axes.set_facecolor(SURFACE)
    axes.grid(axis="both", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(BASELINE)
    axes.tick_params(colors=MUTED, length=0, labelsize=9)


def save(figure: plt.Figure, name: str) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    figure.savefig(FIGURES_DIR / name, dpi=200, bbox_inches="tight", facecolor=SURFACE)
    plt.close(figure)
    print(f"Wrote {FIGURES_DIR / name}")


def ladder_figure() -> None:
    path = RESULTS_DIR / "rq1" / "ladder_summary.csv"
    if not path.exists():
        return
    table = pd.read_csv(path)
    table = table[table["rung"].isin(RUNG_LABELS)].iloc[::-1].reset_index(drop=True)
    figure, axes = plt.subplots(figsize=(7, 0.55 * len(table) + 1.3), facecolor=SURFACE)
    style_axes(axes)
    axes.axvline(0.5, color=SECONDARY_INK, linewidth=1, linestyle=(0, (4, 3)))
    for index, row in table.iterrows():
        axes.plot(
            [row["auroc_ci95_low"], row["auroc_ci95_high"]],
            [index, index],
            color=BLUE,
            linewidth=2,
            solid_capstyle="round",
        )
        axes.plot(
            row["mean_project_auroc"],
            index,
            "o",
            color=BLUE,
            markersize=8,
            markeredgecolor=SURFACE,
            markeredgewidth=2,
        )
        axes.annotate(
            f"{row['mean_project_auroc']:.3f}",
            (row["auroc_ci95_high"], index),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=9,
        )
    axes.set_yticks(range(len(table)), [RUNG_LABELS[item] for item in table["rung"]], color=INK)
    axes.set_xlim(0.45, 0.68)
    axes.set_xlabel(
        "Mean per-project AUROC, with 95% bootstrap interval", color=SECONDARY_INK, fontsize=9
    )
    axes.annotate(
        "chance",
        (0.5, len(table) - 0.45),
        color=SECONDARY_INK,
        fontsize=8,
        ha="center",
        annotation_clip=False,
    )
    axes.grid(axis="y", visible=False)
    save(figure, "rq1_ranking_ladder.png")


def routing_figure() -> None:
    path = RESULTS_DIR / "rq1" / "routing_curve_offline.csv"
    if not path.exists():
        return
    table = pd.read_csv(path)
    series = [
        ("severity_baseline", ORANGE),
        ("regularised_linear", BLUE),
        ("fine_tuned_code_model", AQUA),
    ]
    figure, axes = plt.subplots(figsize=(6.2, 4.4), facecolor=SURFACE)
    style_axes(axes)
    axes.plot([0, 1], [0, 1], color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
    handles = [
        Line2D([0], [0], color=MUTED, linewidth=1, linestyle=(0, (4, 3)), label="Random routing")
    ]
    for rung, color in series:
        group = table[table["rung"] == rung]
        if group.empty:
            continue
        axes.plot(
            group["routed_fraction"],
            group["actioned_recall"],
            color=color,
            linewidth=2,
            marker="o",
            markersize=5,
            markeredgecolor=SURFACE,
        )
        handles.append(
            Line2D([0], [0], color=color, linewidth=2, marker="o", label=RUNG_LABELS[rung])
        )
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    axes.set_xlabel(
        "Share of each project's findings sent to the LLM", color=SECONDARY_INK, fontsize=9
    )
    axes.set_ylabel(
        "Share of findings developers acted on that are kept", color=SECONDARY_INK, fontsize=9
    )
    axes.legend(handles=handles, frameon=False, fontsize=9, labelcolor=INK, loc="lower right")
    save(figure, "rq4_offline_routing.png")


def transfer_figure() -> None:
    path = RESULTS_DIR / "rq2" / "arm_summary.csv"
    if not path.exists():
        return
    table = pd.read_csv(path)

    def curve(prefix: str) -> pd.DataFrame:
        group = table[table["arm"].str.fullmatch(rf"{prefix}_\d+")].copy()
        group["size"] = group["arm"].str.extract(r"(\d+)$").astype(int)
        return group.sort_values("size")

    figure, axes = plt.subplots(figsize=(6.2, 4), facecolor=SURFACE)
    style_axes(axes)
    handles = []
    real = curve("real_only")
    axes.plot(
        real["size"],
        real["macro_f1"],
        color=BLUE,
        linewidth=2,
        marker="o",
        markersize=5,
        markeredgecolor=SURFACE,
    )
    handles.append(
        Line2D([0], [0], color=BLUE, linewidth=2, marker="o", label="Real functions only")
    )
    combined = curve("synthetic_plus")
    if len(combined):
        axes.plot(
            combined["size"],
            combined["macro_f1"],
            color=ORANGE,
            linewidth=2,
            marker="o",
            markersize=5,
            markeredgecolor=SURFACE,
        )
        handles.append(
            Line2D([0], [0], color=ORANGE, linewidth=2, marker="o", label="Synthetic plus real")
        )
    full = table.loc[table["arm"] == "real_only_full", "macro_f1"]
    if len(full):
        axes.axhline(float(full.iloc[0]), color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        handles.append(
            Line2D(
                [0],
                [0],
                color=MUTED,
                linewidth=1,
                linestyle=(0, (4, 3)),
                label="All real training functions",
            )
        )
    axes.set_ylim(bottom=0)
    axes.set_xlabel("Real labelled functions used for training", color=SECONDARY_INK, fontsize=9)
    axes.set_ylabel("Macro-F1 on held-out real JavaScript", color=SECONDARY_INK, fontsize=9)
    axes.legend(handles=handles, frameon=False, fontsize=9, labelcolor=INK, loc="lower right")
    save(figure, "rq2_learning_curve.png")


def main() -> None:
    ladder_figure()
    routing_figure()
    transfer_figure()


if __name__ == "__main__":
    main()
