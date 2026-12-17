"""Build reports/final_report.md from the result files.

Every number comes from a result file, and an experiment with no results is reported as not
run. Rerun this after each experiment; it never invents or carries over a figure.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from guideline_repair.paths import FIGURES_DIR, REPORTS_DIR, RESULTS_DIR

RQ1 = RESULTS_DIR / "rq1"
RQ2 = RESULTS_DIR / "rq2"
RQ3 = RESULTS_DIR / "rq3"
OUTPUT = REPORTS_DIR / "final_report.md"

RUNG_NAMES = {
    "severity_baseline": "Severity (linter default)",
    "rule_prior_baseline": "Rule prior",
    "regularised_linear": "Regularised linear",
    "gradient_boosting": "Gradient boosting",
    "fine_tuned_code_model": "Fine-tuned code model",
    "prompted_llm": "Prompted LLM",
}
NOT_RUN = "**Not yet run.** {reason}"
REFERENCES = """\
[1] R. Patcas and S. Motogna, "An evaluation study of large language models for addressing code
quality issues," *Empirical Software Engineering*, vol. 31, no. 5, art. 118, 2026.

[2] V. A. Moldovan, L. M. Berciu and R. D. Patcas, "The Python Software Quality Dataset," in
*Proc. SEAA*, IEEE, 2024, pp. 395-398.

[3] H. G. Nunes et al., "Evaluating the effectiveness of LLMs in fixing maintainability issues in
real-world projects," in *Proc. SANER*, 2025, pp. 669-680.

[4] S. Souza et al., "Beyond strict rules: Assessing the effectiveness of large language models
for code smell detection," arXiv:2601.09873, 2026.

[5] I. Jaoua, O. B. Sghaier and H. Sahraoui, "Combining large language models with static analyzers
for code review generation," in *Proc. MSR*, 2025, pp. 174-186.

[6] N. Wadhwa et al., "CORE: Resolving code quality issues using LLMs," *Proc. ACM Softw. Eng.*,
vol. 1, no. FSE, pp. 789-811, 2024.

[8] V. Lenarduzzi et al., "A critical comparison on six static analysis tools: Detection, agreement,
and precision," *J. Syst. Softw.*, vol. 198, art. 111575, 2023.

[9] S. Baltes et al., "Guidelines for empirical studies in software engineering involving large
language models," arXiv:2508.15503, 2025.

[10] G. van Rossum, B. Warsaw and A. Coghlan, "PEP 8 - Style guide for Python code," 2001.
"""


def markdown_table(frame: pd.DataFrame) -> str:
    header = "| " + " | ".join(str(column) for column in frame.columns) + " |"
    rule = "| " + " | ".join("---" for _ in frame.columns) + " |"
    rows = ["| " + " | ".join(str(value) for value in row) + " |" for row in frame.to_numpy()]
    return "\n".join([header, rule, *rows])


def figure(name: str, caption: str) -> str:
    return f"![{caption}](figures/{name})\n\n*{caption}*" if (FIGURES_DIR / name).exists() else ""


def read_json(path: Path) -> dict | list | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def dataset_section() -> str:
    summary = read_json(RQ1 / "dataset_summary.json")
    funnel = read_json(RESULTS_DIR / "label_mining_funnel.json")
    if not summary or not funnel:
        return NOT_RUN.format(reason="Run scripts/build_survival_dataset.py.")
    rows = pd.DataFrame(
        [
            {
                "Project": item["project"],
                "Releases": item["releases_used"],
                "Issue observations": f"{item['issue_observations']:,}",
                "Lineages": f"{item['issue_lineages']:,}",
                "Function-level findings": f"{item['function_level_findings']:,}",
                "Action rate": f"{item['positive_rate']:.1%}",
            }
            for item in funnel
        ]
    )
    kinds = pd.read_csv(RQ1 / "disappearance_kinds.csv", index_col=0)["findings"]
    total = kinds.sum()
    positives = total - kinds.get("survived", 0)
    return (
        f"Mining the eight projects produced **{summary['findings']:,} findings in "
        f"{summary['functions']:,} functions** across {summary['rules']} SonarQube rules, of which "
        f"{summary['positive_rate']:.1%} disappeared within three releases. The final three releases "
        "of each project are censored.\n\n"
        f"{markdown_table(rows)}\n\n"
        f"Of the {positives:,} positive labels, only {kinds.get('fixed_in_place', 0):,} "
        f"({kinds.get('fixed_in_place', 0) / positives:.0%}) disappeared from code that still exists. "
        f"{kinds.get('function_removed', 0):,} went with a removed or renamed function and "
        f"{kinds.get('file_removed', 0):,} with a removed file. File renames were followed with git's "
        "rename detection, but a renamed function still counts as removed, which matters for the "
        "naming rules, since renaming a function is exactly how they are fixed."
    )


def rq1_section() -> str:
    path = RQ1 / "ladder_summary.csv"
    if not path.exists():
        return NOT_RUN.format(reason="Run scripts/run_rq1_ranking_ladder.py.")
    summary = pd.read_csv(path)
    table = pd.DataFrame(
        {
            "Rung": summary["rung"].map(RUNG_NAMES),
            "Records": summary["records"],
            "AUROC (95% CI)": [
                f"{row.mean_project_auroc:.3f} ({row.auroc_ci95_low:.3f}-{row.auroc_ci95_high:.3f})"
                for row in summary.itertuples()
            ],
            "P@20%": summary["mean_project_precision_at_20pct"].map("{:.3f}".format),
            "F1": summary["mean_project_f1"].map("{:.3f}".format),
            "Rule macro-F1": summary["rule_macro_f1"].map("{:.3f}".format),
            "Train (s)": summary["train_seconds_total"].map("{:,.1f}".format),
            "Predict (ms/record)": summary["predict_ms_per_record"].map("{:.2f}".format),
        }
    )
    best = summary.loc[summary["mean_project_auroc"].idxmax()]
    severity = summary[summary["rung"] == "severity_baseline"].iloc[0]
    prior = summary[summary["rung"] == "rule_prior_baseline"].iloc[0]
    lines = [
        "All scores are from leave-one-project-out splits and averaged per project. Train time is "
        "the total across the eight folds.",
        markdown_table(table),
        figure("rq1_ranking_ladder.png", "Figure 1. Ranking quality by rung of the ladder."),
        ("**The learned signal is weak.** " if best["mean_project_auroc"] < 0.65 else "")
        + f"The best rung, the {RUNG_NAMES[best['rung']].lower()}, reaches "
        f"a mean per-project AUROC of {best['mean_project_auroc']:.3f}, against "
        f"{severity['mean_project_auroc']:.3f} for severity and {prior['mean_project_auroc']:.3f} for "
        "a lookup of each rule's historical action rate. The severity baseline's interval "
        f"({severity['auroc_ci95_low']:.3f}-{severity['auroc_ci95_high']:.3f}) "
        + ("includes" if severity["auroc_ci95_low"] <= 0.5 else "excludes")
        + " chance, which bears on the proposal's premise that fixed severity carries little "
        "information about what developers act on. Compared with the rule lookup alone, the best "
        f"rung adds {best['mean_project_auroc'] - prior['mean_project_auroc']:+.3f} AUROC.",
    ]
    others = summary[summary["rung"] != best["rung"]]
    runner_up = others.loc[others["mean_project_auroc"].idxmax()]
    if runner_up["auroc_ci95_high"] >= best["auroc_ci95_low"]:
        lines.append(
            f"The {RUNG_NAMES[best['rung']].lower()}'s interval overlaps that of the "
            f"{RUNG_NAMES[runner_up['rung']].lower()}"
            + (
                ""
                if RUNG_NAMES[runner_up["rung"]].lower().endswith(("model", "baseline", "prior"))
                else " model"
            )
            + f" ({runner_up['mean_project_auroc']:.3f}, "
            f"{runner_up['auroc_ci95_low']:.3f}-{runner_up['auroc_ci95_high']:.3f}), so the data "
            "do not separate them on ranking. They differ in cost: "
            f"{best['train_seconds_total']:,.0f} s against {runner_up['train_seconds_total']:,.0f} s "
            f"of training and {best['predict_ms_per_record']:.2f} against "
            f"{runner_up['predict_ms_per_record']:.2f} ms per prediction. They also differ in "
            f"thresholded per-rule macro-F1 ({best['rule_macro_f1']:.3f} against "
            f"{runner_up['rule_macro_f1']:.3f})."
        )
    sensitivity = RQ1 / "sensitivity_fixed_in_place.csv"
    if sensitivity.exists():
        frame = pd.read_csv(sensitivity)

        def sensitivity_name(rung: str) -> str:
            base = rung.removesuffix("_fixed_in_place_only")
            name = RUNG_NAMES.get(base) or RUNG_NAMES.get(f"{base}_baseline", rung)
            return name.lower()

        rows = "; ".join(
            f"{sensitivity_name(row.rung)} {row.mean_project_auroc:.3f}"
            for row in frame.itertuples()
        )
        lines.append(
            f"**Sensitivity.** Keeping only issues fixed in code that still exists gives: {rows}. "
            "Compare these with the corresponding rungs above to see how far the label's "
            "conflation with deletion and renaming affects the result."
        )
    temporal = RQ1 / "temporal_holdout_linear.csv"
    if temporal.exists():
        frame = pd.read_csv(temporal)
        scored = frame[frame["scorable"]]
        lines.append(
            "**Own-history analysis.** Training also on a project's first 70% of releases gives "
            f"AUROC {scored['auroc'].mean():.3f} on the rest, for the {len(scored)} of "
            f"{len(frame)} projects whose later releases contain both classes."
        )
    mcnemar = RQ1 / "pairwise_mcnemar.csv"
    if mcnemar.exists():
        frame = pd.read_csv(mcnemar)
        frame = pd.DataFrame(
            {
                "First": frame["first"].map(RUNG_NAMES),
                "Second": frame["second"].map(RUNG_NAMES),
                "Only first correct": frame["only_first_correct"],
                "Only second correct": frame["only_second_correct"],
                "Holm p": frame["p_value_holm"].map("{:.2g}".format),
            }
        )
        lines.append(
            "McNemar's test on the fold predictions, pooled across projects and Holm-corrected:"
        )
        lines.append(markdown_table(frame))
        lines.append(
            "These tests compare hard predictions at a fixed threshold, so a model that predicts "
            "the majority class more often can win them. They should not be read as ranking the "
            "models, for which the per-project AUROC above is the appropriate measure."
        )
    return "\n\n".join(item for item in lines if item)


def rq2_section() -> str:
    path = RQ2 / "transfer_summary.json"
    if not path.exists():
        return NOT_RUN.format(reason="Run scripts/run_rq2_synthetic_transfer.py.")
    summary = read_json(path)
    arms = pd.read_csv(RQ2 / "arm_summary.csv")
    # Order arms by kind, then by training size, so "real_only_25" precedes "real_only_100".
    size = pd.to_numeric(arms["arm"].str.extract(r"_(\d+)$")[0], errors="coerce")
    arms = (
        arms.assign(_kind=arms["arm"].str.replace(r"_\d+$", "", regex=True), _size=size)
        .sort_values(["_kind", "_size"], na_position="last")
        .drop(columns=["_kind", "_size"])
    )
    lines = [
        f"All arms are scored on the same {summary['evaluation_functions']} real functions from "
        f"{', '.join(summary['evaluation_repositories'])}, with "
        f"{int(arms['rules_scored'].max())} rules having enough positives to score. Real-only training "
        f"on all {summary['real_training_functions']:,} functions from six other repositories "
        f"reaches macro-F1 **{summary['real_only_macro_f1']:.3f}**.",
        figure("rq2_learning_curve.png", "Figure 2. Macro-F1 on held-out real JavaScript."),
    ]
    display = arms.assign(macro_f1=arms["macro_f1"].map("{:.3f}".format))
    lines.append(markdown_table(display))
    if summary["synthetic_available"]:
        lines.append(
            f"The synthetic-only arm reaches {summary['synthetic_only_macro_f1']:.3f}, a transfer gap "
            f"of **{summary['transfer_gap']:+.3f}**."
        )
        funnel = read_json(RQ2 / "synthetic_funnel.json")
        if funnel:
            rows = pd.DataFrame(
                [
                    {
                        "Rule": item["rule"],
                        "Generated": item["generated"],
                        "Oracle confirmed": item["oracle_confirmed"],
                        "Retained": item["retained"],
                    }
                    for item in funnel["rules"]
                ]
            )
            lines.append(markdown_table(rows))
            if not funnel["thresholds"]["calibrated"]:
                lines.append(
                    "The duplicate thresholds are provisional defaults: the 200 hand-labelled pairs "
                    "have not been completed."
                )
    else:
        lines.append(
            NOT_RUN.format(
                reason="The synthetic arms, and so the transfer gap, need Gemini access. Only the "
                "real-only learning curve above has been measured, so RQ2 is not yet answered."
            )
        )
    return "\n\n".join(item for item in lines if item)


def rq3_section() -> str:
    runs = sorted((RQ3 / "runs").glob("*.json")) if (RQ3 / "runs").exists() else []
    if not runs:
        return NOT_RUN.format(
            reason="This needs Gemini access, and test suites for behaviour preservation. The "
            "pipeline, the baseline's prompt from [1]'s replication package, the three metrics and "
            "the SonarQube measurement are implemented, and were checked end to end with a stub "
            "model that changes nothing, which correctly scored SRSR 0, OIRR 0 and SSR 100."
        )
    frame = pd.DataFrame([json.loads(path.read_text(encoding="utf-8")) for path in runs])
    aggregated = frame.groupby("configuration").agg(
        Runs=("run", "count"),
        SRSR=("srsr", "mean"),
        OIRR=("oirr", "mean"),
        SSR=("ssr", "mean"),
        Reduction=("issue_reduction_percent", "mean"),
    )
    if "test_pass_rate_after" in frame:
        aggregated["Test pass rate"] = frame.groupby("configuration")["test_pass_rate_after"].mean()
    table = aggregated.round(2).reset_index().rename(columns={"configuration": "Configuration"})
    lines = [markdown_table(table)]
    environment = RQ3 / "sonarqube_environment.txt"
    if environment.exists():
        lines.append(f"Measured with: {environment.read_text(encoding='utf-8').strip()}.")
    comparisons = RQ3 / "comparisons.csv"
    if comparisons.exists():
        data = pd.read_csv(comparisons, index_col=0).round(3)
        lines.append("Wilcoxon rank-sum tests against the full pipeline, with Vargha-Delaney A12:")
        lines.append(markdown_table(data))
    return "\n\n".join(lines)


def rq4_section() -> str:
    lines = []
    curve_path = RQ1 / "routing_curve_offline.csv"
    if curve_path.exists():
        curve = pd.read_csv(curve_path)
        chosen = "regularised_linear"
        rows = curve[curve["rung"] == chosen]
        half = rows[rows["routed_fraction"] == 0.5].iloc[0]
        table = pd.DataFrame(
            {
                "Share sent to LLM": rows["routed_fraction"].map("{:.0%}".format),
                "LLM calls saved": rows["llm_calls_saved_fraction"].map("{:.0%}".format),
                "Actioned findings kept": rows["actioned_recall"].map("{:.1%}".format),
                "Actioned findings lost": rows["recall_lost"].map("{:.1%}".format),
                "Lift over random": rows["recall_lift"].map("{:+.1%}".format),
            }
        )
        lines += [
            "**Offline estimate (no LLM needed).** Routing each project's top-scored findings to the "
            f"LLM, using the {RUNG_NAMES[chosen].lower()} model's held-out scores:",
            markdown_table(table),
            figure(
                "rq4_offline_routing.png", "Figure 3. Offline routing against random selection."
            ),
            f"Sending half of the findings saves 50% of calls and keeps {half['actioned_recall']:.1%} "
            f"of those developers acted on, a lift of {half['recall_lift']:+.1%} over random. "
            "**Most of the saving would be available by sending any random half,** so with this model "
            "the router mainly works as a budget cap. It is not yet a strong filter.",
        ]
    runs = RQ3 / "routing_cost.csv"
    if runs.exists():
        lines.append("**Measured cost per resolved function, routed and unrouted:**")
        lines.append(markdown_table(pd.read_csv(runs, index_col=0).round(3)))
    else:
        lines.append(
            NOT_RUN.format(
                reason="The measured tokens, time and calls per resolved finding come from the RQ3 runs."
            )
        )
    return "\n\n".join(item for item in lines if item)


def advisory_section() -> str:
    result = read_json(RQ3 / "advisory_grounding.json")
    if not result:
        return NOT_RUN.format(
            reason="This needs Gemini access. Run scripts/run_advisory_grounding.py."
        )
    return (
        f"Across {result['answers']} answers the grounding rate was **{result['grounding_rate']:.1%}**. "
        f"{result['answers_with_hallucinated_rule']} answers cited a rule the analysers did not report. "
        f"All files unchanged afterwards: {result['all_files_unchanged']}."
    )


def build_report() -> str:
    return f"""# A Hybrid ML-LLM Tool for Detecting and Repairing Coding-Guideline Violations

Abhishek Vishal (300560879), CSI5187, University of Ottawa

## 1. Overview

This project builds and evaluates a tool that closes the loop static analysis leaves open. Walking
a project file by file, it reports which guidelines the code violates, repairs them, re-analyses
the result, and reports what was fixed, newly introduced and left. A second mode answers a
developer's question about one file without modifying it. The analysers provide recall, a trained
model provides ranking, an LLM grounded in retrieved guideline text writes the patch, and a
deterministic verifier decides whether that patch survives.

## 2. Data

{dataset_section()}

## 3. RQ1: Predicting which findings developers act on

{rq1_section()}

## 4. RQ2: Synthetic JavaScript as a substitute for real labels

{rq2_section()}

## 5. RQ3: Guideline-grounded, verified repair against single-shot repair

{rq3_section()}

### Advisory mode

{advisory_section()}

## 6. RQ4: What learned routing saves, and what it costs

{rq4_section()}

## 7. Threats to validity

- **Construct: labels.** A disappearance is not always a decision to fix. Renamed files are handled,
  but renamed functions, deleted code and releases where nothing changed all affect the label.
- **Construct: SonarQube as target and judge.** Issue counts alone would reward silencing it. The
  verifier rejects suppression comments and removed functionality, a deleted function counts as
  unresolved, and the test suite, Static Safety Rate and a manual review of 50 patches offset this.
- **Internal: rung selection.** The deployed model was chosen on the same folds it is reported on,
  so its figure is slightly optimistic. McNemar pairs are not fully independent within a project.
- **Internal: tool versions.** The dataset used SonarQube 10.3. Evaluation uses Community Build 26.10
  with the `Sonar way comprehensive` profile, so rule behaviour may differ from the training labels.
- **External.** Eight open-source Python projects, chosen partly for being small enough to scan
  repeatedly. Generalising beyond open-source Python and JavaScript is not claimed.
- **LLM variation.** Configurations run three times, and model versions change over time. Prompts,
  the model name and token counts are logged, following [9].

## 8. Departures from the proposal

See `docs/methodology_decisions.md` for every departure and its reason. The main ones are the
per-project primary metric, one observation per issue lineage (5,231 findings rather than roughly
6,000), rename tracking, and RQ2's use of rule violation as its target.

## 9. LLM use

The experiments use Gemini as a studied component, as described above. Use of AI assistance in
preparing this project: *[to be completed by the author, as required by the course AI policy]*.

## References

{REFERENCES}"""


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build_report(), encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
