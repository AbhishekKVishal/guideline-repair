# Running and testing the project

Commands are for Windows PowerShell, run from the project root. Steps 1, 3 and 4 only need to
run once; skip any whose output already exists. Every long step resumes where it stopped if it
is interrupted.

## 0. Activate the environment

Do this in every new terminal.

```powershell
cd "C:\Projects\Course projecs\Applications of NLP\Project"
.\.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run the script, allow it once with
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 1. Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,transformers]"
python scripts\install_portable_tools.py eslint dataset pg-restore sonar
```

This installs the package with its development and model extras, then ESLint, the dataset
dump, pg_restore and SonarQube under the project folder. Nothing is installed system-wide.

## 2. Test the code

```powershell
pytest                           # unit tests
pytest --cov=guideline_repair    # unit tests with coverage
ruff check .                     # lint
```

## 3. Build the dataset

```powershell
python -m guideline_repair.data.dump_extraction    # dump -> data\interim\dump_tables\*.parquet
python scripts\build_survival_dataset.py           # labels -> data\processed\finding_records.parquet
python scripts\checkout_subject_sources.py         # last release of each of the 8 subject projects
```

## 4. Train the ranker (RQ1)

```powershell
python scripts\run_rq1_ranking_ladder.py --with-code-model
```

With the fine-tuned code model this takes about 80 minutes on a CPU. Without the flag it takes
about a minute. Results go to `reports\results\rq1\`, and the deployed model is saved to
`models\priority_ranker.joblib`.

## 5. Try the tool

`scan` does not use the LLM, so it works without an API key.

```powershell
guideline-repair --help
guideline-repair scan src\guideline_repair\cli.py
```

## 6. Set the Gemini API key

Create a key at [AI Studio](https://aistudio.google.com/apikey), then save it once. For more
on the key, see the [README](README.md#gemini-api-key).

```powershell
guideline-repair set-api-key              # asks for the key (not echoed), saves it to .credentials\
guideline-repair models                   # lists the models the key can call; proves it works
$env:GUIDELINE_REPAIR_MODEL = "<model name from the list>"    # optional
guideline-repair ask src\guideline_repair\cli.py "Where did I go wrong?"
```

`ask` is the read-only advisory mode and never changes the file.

## 7. Prepare the subject projects

```powershell
python scripts\prepare_subject_projects.py
```

This installs each subject project and runs its test suite, which executes that project's code
on your machine. Consider using a disposable VM. RQ3 needs it to measure whether repairs
preserve behaviour.

## 8. Run the remaining experiments

These need the Gemini API key from step 6.

```powershell
python scripts\run_rq1_ranking_ladder.py --with-llm                        # RQ1 prompted-LLM rung
python scripts\generate_synthetic_javascript.py                            # RQ2 synthetic pairs
python scripts\generate_synthetic_javascript.py --export-labelling-sheet   # sheet for the 200 hand labels
python scripts\run_rq2_synthetic_transfer.py                               # RQ2 (real-only arm needs no key)
python scripts\run_rq3_repair_evaluation.py                                # RQ3 and RQ4; starts SonarQube itself
python scripts\run_advisory_grounding.py                                   # advisory-mode grounding
```

- **Without step 7:** run RQ3 with `--no-tests`. Behaviour preservation is then unmeasured, and
  the results must say so.
- **One project first:** add `--projects click` to try RQ3 on a single project.

The two manual steps, labelling 200 pairs and reviewing 50 patches, are described in
[docs/manual_review_steps.md](docs/manual_review_steps.md).

## 9. Repair a real project

```powershell
guideline-repair repair workspace\subjects\click\source --python <path to that project's python.exe> --max-files 2
```

- **Without `--python`:** the tests are skipped, and the tool says so.
- **Your current branch is not touched:** repairs are committed on a separate git branch.
- **Reports:** `findings_report.md` (before) and `repair_report.md` (after).

## 10. Rebuild the report

```powershell
python scripts\make_report_figures.py
python scripts\generate_final_report.py    # -> reports\final_report.md
```

All numbers in the report are read from `reports\results\`. Experiments that have not run are
shown as "Not yet run".

---

# Version 2: hybrid repair of a project

Version 2 (in `v2/`) fixes a project directory file by file. A detector trained on Python
guideline data and synthetic JavaScript finds issues, Gemini reviews each file for more,
and Gemini then rewrites the file to fix all of them. SonarQube only measures the project
before and after. See [v2/README.md](v2/README.md) for the design.

Version 2 needs version 1's install, dataset and portable tools (steps 1 and 3 above).

## V1. Install

```powershell
python -m pip install -e v2
python scripts\install_portable_tools.py eslint-repair   # ESLint for v2's static checker
```

## V2. Test

```powershell
pytest v2\tests                  # unit tests; no API key or network needed
cd dummy_project
python -m pytest -q              # the dummy project's own Python tests
node --test tests/web.test.js    # and its JavaScript tests
cd ..
```

## V3. Build the corpus and train the detector

```powershell
python v2\scripts\build_training_corpus.py
python v2\scripts\train_rule_detector.py                       # TF-IDF, about 2 minutes
python v2\scripts\train_rule_detector.py --model transformer   # CodeBERTa, 1-2 hours on CPU
```

- **Building the corpus:** this also runs the rule checker on every file and cleans the
  labels. Each check's agreement with the dataset is written to
  `v2\reports\labels\checker_agreement.csv`.
- **Label source:** `labels.python_labels` in `v2/configs/hybrid_repair.yaml` sets where the
  labels come from: `dataset`, `auto` or `checker`.
- **Choosing the detector:** `detector.deployed` in the same file chooses which trained
  detector `fix` uses.

## V4. See what the model finds, and the SonarQube "before" report

Neither command uses the LLM.

```powershell
hybrid-repair detect dummy_project
hybrid-repair sonar-report dummy_project --label before --key dummy_project
```

The report is written to `v2\reports\sonarqube\dummy_project\before.md`.

## V5. Add synthetic Python and JavaScript

These use the API key from step 6. `hybrid-repair set-api-key` saves the same key.

```powershell
python v2\scripts\generate_synthetic_python.py     # Gemini writes pairs; the checker confirms them
python scripts\generate_synthetic_javascript.py    # version 1's generator
python v2\scripts\build_training_corpus.py         # rebuild with the synthetic examples
python v2\scripts\train_rule_detector.py           # retrain
```

`generate_synthetic_python.py` covers the rules whose check is trusted, 40 confirmed pairs
each by default; `--rules` and `--pairs-per-rule` change that. Rerunning it continues where
it stopped.

## V6. Fix and compare

```powershell
python v2\scripts\run_hybrid_evaluation.py
```

This copies `dummy_project` and scans the copy with SonarQube. It then fixes the copy file by
file, checking with the project's tests, scans it again, and writes `comparison.md` under
`v2\reports\evaluations\`. The static checker (ESLint and ruff) joins the detector and the
review, and re-checks each rewrite for up to 3 rounds. Add `--no-checker` to run without it,
as in the first evaluation.

`dummy_project_2` is a second test project, a clinic booking service with security problems as
well as code-quality ones. It was written after the pipeline was tuned on `dummy_project`, so it
shows how the pipeline does on code it has not seen. Run it with its test command:

```powershell
python v2\scripts\run_hybrid_evaluation.py --project dummy_project_2 --test-command "python -m pytest -q -p no:cacheprovider && node --test tests/web.test.js"
```

`dummy_project_3` is the held-out project. Check that the pipeline still matches its freeze
manifest before and after running it:

```powershell
python v2\scripts\freeze_pipeline.py verify v2\reports\freeze\pipeline-20261128-010625.json
python v2\scripts\run_hybrid_evaluation.py --project dummy_project_3 --test-command "python -m pytest -q -p no:cacheprovider && node --test tests/web.test.js"
```

To fix a project of your own in place:

```powershell
hybrid-repair fix path\to\project --test-command "python -m pytest -q"
```

Add `--advisory` to report issues without changing any file.
