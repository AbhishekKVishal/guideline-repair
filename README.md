# guideline-repair

A hybrid ML-LLM tool that detects, ranks and repairs coding-guideline violations in Python
and JavaScript, and the empirical study that evaluates it (CSI5187, University of Ottawa).

**Author:** Abhishek Vishal (300560879)

Four components each do one job:

| Component | Job | Implementation |
|---|---|---|
| Analysers | Recall: find violations | ruff, bandit, radon; ESLint and SonarJS |
| Trained model | Precision: rank what developers act on | scikit-learn on mined survival labels |
| LLM | Write the patch, grounded in guideline text | Gemini through Google's Agent Development Kit |
| Verifier | Decide whether a patch survives | parsing, guards, re-analysis, the project's tests |

A patch is written only after it passes the verifier, atomically, on a dedicated git branch.
Failed patches go back to the model with the error, up to three attempts. The model has no
tools in repair mode, so it cannot write a file or override a verdict.

## Setup

For every command in order, from install to final report, see [Run.md](Run.md).

Requires Python 3.11 to 3.13, Node.js 20+ and Git. Commands are for Windows PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,transformers]"
.\.venv\Scripts\python.exe scripts\install_portable_tools.py eslint
```

The study also needs the dataset dump and SonarQube, which are installed under the project
and change nothing system-wide:

```powershell
.\.venv\Scripts\python.exe scripts\install_portable_tools.py dataset pg-restore sonar
```

### Gemini API key

Gemini is called with an API key from [AI Studio](https://aistudio.google.com/apikey). Give
it to the tool in either of two ways:

- **Saved:** run `guideline-repair set-api-key`. It asks for the key without echoing it and
  saves it to `.credentials/gemini_api_key.txt`, which git ignores.
- **For one terminal only:** run `$env:GEMINI_API_KEY = "<your key>"`. When this variable is
  set, it takes priority over the saved file.

`guideline-repair forget-api-key` deletes the saved key. `guideline-repair models` lists what
the key can call, and also confirms the key works. Set `GUIDELINE_REPAIR_MODEL` to choose a
model.

## Using the tool

```powershell
guideline-repair scan path\to\file.py                 # findings, highest priority first; no LLM
guideline-repair repair path\to\project --python path\to\project\venv\python.exe
guideline-repair ask path\to\file.py "Where did I go wrong?"    # never changes the file
```

`repair` writes `findings_report.md` (before) and `repair_report.md` (fixed, newly introduced,
left), and leaves your current branch untouched. Without `--python` the tests are not run, and
the tool says so.

## Reproducing the study

Results land in `reports/results/`, and `scripts/generate_final_report.py` builds the report
from them, so no number in it is typed by hand. Every long step resumes where it stopped.

| Step | Command | Needs |
|---|---|---|
| Extract the dataset | `python -m guideline_repair.data.dump_extraction` | dump, pg_restore |
| Mine labels | `python scripts/build_survival_dataset.py` | network (bare clones) |
| RQ1 | `python scripts/run_rq1_ranking_ladder.py --with-code-model --with-llm` | API key for `--with-llm` |
| Prepare subjects | `python scripts/prepare_subject_projects.py` | **runs third-party code** |
| RQ2 | `python scripts/generate_synthetic_javascript.py`, then `run_rq2_synthetic_transfer.py` | API key |
| RQ3, RQ4 | `python scripts/run_rq3_repair_evaluation.py` | API key, SonarQube, subjects |
| Advisory | `python scripts/run_advisory_grounding.py` | API key, checked-out subjects |
| Report | `python scripts/make_report_figures.py`, then `generate_final_report.py` | results |

`prepare_subject_projects.py` installs each subject project and runs its test suite, which
executes that project's code on your machine. Consider running it in a disposable VM or
container. Label mining and SonarQube scans only read the code and execute none of it.

Two steps need a person and are deliberately not automated: labelling 200 pairs to calibrate
the duplicate thresholds, and reviewing 50 sampled patches. See `docs/manual_review_steps.md`.

## Project layout

```text
configs/                    experiment settings, subject projects, JavaScript rules, rule mapping
data/{raw,interim,processed}/   dataset dump and derived tables (not in git)
docs/                       architecture, methodology, manual steps
models/                     trained priority model (not in git)
reports/                    final report, figures, and result tables
scripts/                    entry points for setup, experiments and the report
src/guideline_repair/
    agents/                 ADK repair loop and read-only advisory agent
    analysis/               analyser wrappers and symbol location
    data/                   dump extraction, label mining, subject checkout, JavaScript corpus
    evaluation/             SonarQube service, metrics, statistics, RQ1-RQ3 experiments
    features/               AST metrics and identifier tokens
    knowledge/              guideline catalogue and retrieval
    llm/                    Gemini API key, ADK model, caching and token accounting
    ranking/                baselines, feature models, code model, LLM ranker, router
    repair/                 prompts, guards, verifier, git workspace, project walk, reports
    synthetic/              pair generation, duplicate cascade, threshold calibration
    cli.py                  the guideline-repair command
tests/                      unit and integration tests
```

Run the tests with `pytest`. Gemini is replaced by a scripted model, so they need no API key.
