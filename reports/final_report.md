# A Hybrid ML-LLM Tool for Detecting and Repairing Coding-Guideline Violations

Abhishek Vishal (300560879), CSI5187, University of Ottawa

## 1. Overview

This project builds and evaluates a tool that closes the loop static analysis leaves open. Walking
a project file by file, it reports which guidelines the code violates, repairs them, re-analyses
the result, and reports what was fixed, newly introduced and left. A second mode answers a
developer's question about one file without modifying it. The analysers provide recall, a trained
model provides ranking, an LLM grounded in retrieved guideline text writes the patch, and a
deterministic verifier decides whether that patch survives.

## 2. Data

Mining the eight projects produced **5,231 findings in 4,730 functions** across 93 SonarQube rules, of which 30.4% disappeared within three releases. The final three releases of each project are censored.

| Project | Releases | Issue observations | Lineages | Function-level findings | Action rate |
| --- | --- | --- | --- | --- | --- |
| click | 16 | 2,246 | 251 | 245 | 28.6% |
| jinja | 15 | 3,175 | 374 | 357 | 17.1% |
| requests | 8 | 555 | 122 | 119 | 10.1% |
| cookiecutter | 28 | 1,297 | 199 | 194 | 45.9% |
| seaborn | 24 | 7,421 | 1,201 | 1,035 | 26.5% |
| django-rest-framework | 17 | 6,534 | 638 | 565 | 7.6% |
| scrapy | 35 | 24,598 | 2,126 | 1,908 | 46.8% |
| poetry | 93 | 20,781 | 857 | 808 | 18.2% |

Of the 1,589 positive labels, only 463 (29%) disappeared from code that still exists. 603 went with a removed or renamed function and 523 with a removed file. File renames were followed with git's rename detection, but a renamed function still counts as removed, which matters for the naming rules, since renaming a function is exactly how they are fixed.

## 3. RQ1: Predicting which findings developers act on

All scores are from leave-one-project-out splits and averaged per project. Train time is the total across the eight folds.

| Rung | Records | AUROC (95% CI) | P@20% | F1 | Rule macro-F1 | Train (s) | Predict (ms/record) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Severity (linter default) | 5231 | 0.511 (0.485-0.538) | 0.244 | 0.177 | 0.167 | 0.0 | 0.00 |
| Rule prior | 5231 | 0.550 (0.525-0.576) | 0.288 | 0.204 | 0.204 | 0.0 | 0.00 |
| Regularised linear | 5231 | 0.561 (0.530-0.589) | 0.289 | 0.218 | 0.191 | 7.0 | 0.11 |
| Gradient boosting | 5231 | 0.518 (0.491-0.546) | 0.247 | 0.148 | 0.186 | 26.5 | 0.11 |
| Fine-tuned code model | 5231 | 0.564 (0.533-0.594) | 0.285 | 0.286 | 0.269 | 4,615.2 | 22.68 |

![Figure 1. Ranking quality by rung of the ladder.](figures/rq1_ranking_ladder.png)

*Figure 1. Ranking quality by rung of the ladder.*

**The learned signal is weak.** The best rung, the fine-tuned code model, reaches a mean per-project AUROC of 0.564, against 0.511 for severity and 0.550 for a lookup of each rule's historical action rate. The severity baseline's interval (0.485-0.538) includes chance, which bears on the proposal's premise that fixed severity carries little information about what developers act on. Compared with the rule lookup alone, the best rung adds +0.014 AUROC.

The fine-tuned code model's interval overlaps that of the regularised linear model (0.561, 0.530-0.589), so the data do not separate them on ranking. They differ in cost: 4,615 s against 7 s of training and 22.68 against 0.11 ms per prediction. They also differ in thresholded per-rule macro-F1 (0.269 against 0.191).

**Sensitivity.** Keeping only issues fixed in code that still exists gives: gradient boosting 0.546; rule prior 0.597. Compare these with the corresponding rungs above to see how far the label's conflation with deletion and renaming affects the result.

**Own-history analysis.** Training also on a project's first 70% of releases gives AUROC 0.583 on the rest, for the 3 of 8 projects whose later releases contain both classes.

McNemar's test on the fold predictions, pooled across projects and Holm-corrected:

| First | Second | Only first correct | Only second correct | Holm p |
| --- | --- | --- | --- | --- |
| Severity (linter default) | Rule prior | 723 | 640 | 0.079 |
| Severity (linter default) | Regularised linear | 650 | 778 | 0.0039 |
| Severity (linter default) | Gradient boosting | 583 | 887 | 2.5e-14 |
| Severity (linter default) | Fine-tuned code model | 1027 | 1023 | 0.95 |
| Rule prior | Regularised linear | 394 | 605 | 2.1e-10 |
| Rule prior | Gradient boosting | 548 | 935 | 1.2e-22 |
| Rule prior | Fine-tuned code model | 944 | 1023 | 0.16 |
| Regularised linear | Gradient boosting | 454 | 630 | 6.4e-07 |
| Regularised linear | Fine-tuned code model | 924 | 792 | 0.0063 |
| Gradient boosting | Fine-tuned code model | 1016 | 708 | 1.1e-12 |

These tests compare hard predictions at a fixed threshold, so a model that predicts the majority class more often can win them. They should not be read as ranking the models, for which the per-project AUROC above is the appropriate measure.

## 4. RQ2: Synthetic JavaScript as a substitute for real labels

All arms are scored on the same 400 real functions from async, axios, express, moment, underscore, with 15 rules having enough positives to score. Real-only training on all 2,536 functions from six other repositories reaches macro-F1 **0.412**.

![Figure 2. Macro-F1 on held-out real JavaScript.](figures/rq2_learning_curve.png)

*Figure 2. Macro-F1 on held-out real JavaScript.*

| arm | macro_f1 | rules_scored |
| --- | --- | --- |
| real_only_25 | 0.068 | 15 |
| real_only_50 | 0.140 | 15 |
| real_only_100 | 0.227 | 15 |
| real_only_200 | 0.295 | 15 |
| real_only_400 | 0.271 | 15 |
| real_only_full | 0.412 | 15 |

**Not yet run.** The synthetic arms, and so the transfer gap, need Gemini access. Only the real-only learning curve above has been measured, so RQ2 is not yet answered.

## 5. RQ3: Guideline-grounded, verified repair against single-shot repair

**Not yet run.** This needs Gemini access, and test suites for behaviour preservation. The pipeline, the baseline's prompt from [1]'s replication package, the three metrics and the SonarQube measurement are implemented, and were checked end to end with a stub model that changes nothing, which correctly scored SRSR 0, OIRR 0 and SSR 100.

### Advisory mode

**Not yet run.** This needs Gemini access. Run scripts/run_advisory_grounding.py.

## 6. RQ4: What learned routing saves, and what it costs

**Offline estimate (no LLM needed).** Routing each project's top-scored findings to the LLM, using the regularised linear model's held-out scores:

| Share sent to LLM | LLM calls saved | Actioned findings kept | Actioned findings lost | Lift over random |
| --- | --- | --- | --- | --- |
| 10% | 90% | 14.4% | 85.6% | +4.4% |
| 20% | 80% | 27.0% | 73.0% | +7.0% |
| 30% | 70% | 36.1% | 63.9% | +6.1% |
| 40% | 60% | 46.9% | 53.1% | +6.9% |
| 50% | 50% | 58.3% | 41.7% | +8.3% |
| 60% | 40% | 68.0% | 32.0% | +8.0% |
| 70% | 30% | 75.6% | 24.4% | +5.6% |
| 80% | 20% | 84.7% | 15.3% | +4.7% |
| 90% | 10% | 90.5% | 9.5% | +0.5% |

![Figure 3. Offline routing against random selection.](figures/rq4_offline_routing.png)

*Figure 3. Offline routing against random selection.*

Sending half of the findings saves 50% of calls and keeps 58.3% of those developers acted on, a lift of +8.3% over random. **Most of the saving would be available by sending any random half,** so with this model the router mainly works as a budget cap. It is not yet a strong filter.

**Not yet run.** The measured tokens, time and calls per resolved finding come from the RQ3 runs.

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
