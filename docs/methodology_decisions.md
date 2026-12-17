# Methodology decisions and departures from the proposal

Each entry states what changed from the proposal, and why. All are repeated in the final report.

## Label mining

- **`CLOSED` rows are excluded.** In this dataset an analysis lists issues already fixed by then
  as `CLOSED`, with no line number. A release's issue set is its `OPEN` rows only.
- **Files are tracked across renames.** The proposal lists the conflation of fixes and deleted
  files as a threat. Moves turned out to be the larger part of it: when a project moved to a
  `src/` layout, every issue in the moved files looked fixed. Jinja's false `file_removed`
  positives fell from 108 to 27 once git's rename detection was applied.
- **One observation per issue lineage.** A long-lived issue otherwise appears once per release
  with identical code, inflating the sample without adding independent evidence. The cost is a
  smaller dataset (see below), and a function rarely has several labels at the same release.
- **Dataset size.** The sample is 5,231 findings in 4,730 functions, below the proposal's roughly
  6,000 records. The eight projects do not have more independent lineages at function level.

## RQ1

- **Per-project metrics are primary.** Leave-one-project-out makes scores anti-correlated with a
  project's base rate, because holding out a project with a high action rate lowers the rate its
  records are scored against. This pushed pooled AUROC to 0.32 for a severity lookup. The pooled
  figure is reported only to document the effect.
- **Added baselines.** A rule-prior model was added beside the severity baseline, since a learned
  model has to beat what the rule identifier alone can predict.
- **Code model.** CodeBERTa-small-v1, the top two encoder layers fine-tuned, truncated at 128
  tokens. This is a CPU constraint: the full configuration was projected at over four hours.

## Routing

- **Ranks instead of an absolute threshold.** Scores are not comparable across projects, so a
  global threshold would route almost everything from one project and nothing from another.
  The router takes each project's top-scored share.

## RQ2

- **The task is rule violation, not survival.** Synthetic pairs have no development history to
  mine, so the shared label is "does this function violate rule R", with the analyser as oracle.
  This answers the proposal's substitution question, but for a different target than RQ1.
- **Rules without enough positives are not scored.** Of 20 rules, 15 have at least five positives
  in the held-out set. `no-eval`, `no-throw-literal`, `no-empty`, `no-unneeded-ternary` and
  `sonarjs/no-collapsible-if` do not.

## RQ3

- **Evaluation SonarQube profile.** The current server's default profile, `Sonar way core`, covers
  only 4.6% of the dataset's findings. Scans use `Sonar way comprehensive`, which covers all of
  them. The server is SonarQube Community Build 26.10, whereas the dataset used 10.3.
- **SonarQube findings are targets as well.** Baseline issues are passed to every configuration,
  so all of them attempt the same work. The loop's verifier cannot re-check these without a scan
  per iteration, so they are judged by the amortised project scans.
- **Deleted functions do not count as resolved.** This is stricter than [1].
- **Files per project.** Twelve files per project, sampled once and shared by all configurations,
  to fit Gemini quotas. Issue reduction therefore covers those files and is not a whole-project
  figure like [1]'s 36.02%.

## Architecture

- **ADK orchestration is deterministic.** The proposal has the LLM orchestrate deterministic
  tools. Repair uses a custom ADK agent in which the model only drafts text, and the loop and the
  verifier are ordinary code. This gives a stronger guarantee that the model cannot override a
  verdict, and spends no model calls on orchestration. Advisory mode does use an LLM calling
  read-only tools.
- **Gemini is called with an API key.** The key is read from `GEMINI_API_KEY`, or else from
  `.credentials/gemini_api_key.txt`, which git ignores. It is sent in the `x-goog-api-key`
  header, never in a URL, so it stays out of logs. An earlier Google OAuth sign-in was removed
  in favour of the key.
