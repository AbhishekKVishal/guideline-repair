# Version 2: hybrid guideline repair, file by file

Give it a project directory. It reads every Python and JavaScript file in turn and fixes the
coding-guideline violations in it. Three sources find the violations: a model trained on
guideline data, an LLM review, and a static checker (ESLint with SonarJS, unicorn and
typescript-eslint rules for JavaScript; ruff for Python). The checker also re-checks every
rewrite, and what it still finds goes back to the LLM for another round. SonarQube plays no
part in the repair; it only measures the project before and after.

```
                     training (once)
  Python Software Quality Dataset ──┐
  (functions + recorded SonarQube    │
   issues + rule-checker findings)   ├──► rule detector (multi-label NLP model)
  synthetic Python, checker-        ─┤          │
  confirmed (needs Gemini API key)   │          │
  synthetic JavaScript, ESLint-     ─┘          │
  checked (needs Gemini API key)                │
                                                ▼
                     repair (per file)   ┌─────────────┐
  file ──► split into functions ───────► │  detector   │──► model issues ──┐
    │                                    └─────────────┘                   │
    ├──────────────► Gemini review (file attached) ──► LLM issues ─────────┤
    ├──────────────► static checker (ESLint / ruff) ──► linter issues ─────┤
    │                                                                      ▼
    └──────────────► Gemini fix (file attached + all issues + guidelines) ──► corrected file
                                         │
                       parses? keeps definitions? no suppressions? ── no ──► retry with reason
                                         │ yes
                       static checker on the rewrite: issues left? ── yes ──► Gemini again
                                         │ none, or no longer improving    (up to 3 rounds)
                       parameters changed? ── yes ──► Gemini updates the callers in other
                                         │            files, tests included (calls only)
                       tests still pass? ── yes ──► replace the file (and callers)
                                         └─ no ───► restore the originals

                     evaluation
  SonarQube scan (before) ──► fix the project ──► SonarQube scan (after) ──► comparison
```

## Layout

```
v2/
├── configs/hybrid_repair.yaml           all settings
├── scripts/
│   ├── build_training_corpus.py         Python dataset + synthetic data → corpus
│   ├── generate_synthetic_python.py     Gemini-written pairs, confirmed by the rule checker
│   ├── train_rule_detector.py           train, tune thresholds, score on held-out data
│   └── run_hybrid_evaluation.py         SonarQube before → fix → SonarQube after → compare
├── src/hybrid_repair/
│   ├── analysis/code_units.py           split files into functions; syntax checks
│   ├── analysis/python_rule_checks.py   static checks for 28 of the detector's Python rules
│   ├── data/                            training corpus, label cleaning, synthetic Python
│   ├── detection/                       code tokens, TF-IDF and CodeBERTa detectors, scoring
│   ├── llm/gemini_file_client.py        Gemini with the file attached, API key, cache
│   ├── repair/                          prompts, issue collection, validation, per-file and
│   │                                    per-project fixing
│   ├── evaluation/sonar_comparison.py   SonarQube scan, before/after comparison, reports
│   └── cli.py                           hybrid-repair command
└── tests/                               unit tests (no network, no API key needed)
```

It reuses version 1 (the package at the repository root): the dataset extraction, ESLint
labelling, rule catalogue, Gemini client and API key, and the project-local SonarQube.

## Setup

From the repository root, with version 1 already installed (see [Run.md](../Run.md)):

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -e v2
python scripts\install_portable_tools.py eslint-repair   # the static checker's ESLint
```

The checker's ESLint lives in `.tools/eslint-repair/`, apart from version 1's ESLint, whose
rule set is the oracle for synthetic data and stays unchanged. ruff comes with version 1.

## Commands

```powershell
python v2\scripts\build_training_corpus.py            # build the training corpus
python v2\scripts\train_rule_detector.py              # TF-IDF detector, ~2 min
python v2\scripts\train_rule_detector.py --model transformer   # fine-tuned CodeBERTa, 1-2 h on CPU

hybrid-repair detect dummy_project                    # trained model only; no LLM, no changes
hybrid-repair sonar-report dummy_project --label before --key dummy_project
hybrid-repair set-api-key                             # save the Gemini API key (or set GEMINI_API_KEY)
python v2\scripts\generate_synthetic_python.py        # checker-confirmed synthetic Python
hybrid-repair fix path\to\project --test-command "python -m pytest -q"
hybrid-repair fix path\to\project --advisory          # report issues, change nothing
python v2\scripts\run_hybrid_evaluation.py            # full before/fix/after on dummy_project
```

`fix` changes files in place. Each original is saved under
`v2/reports/fix_runs/<project>-<time>/originals/` first, and the run's report is written
next to it. `run_hybrid_evaluation.py` works on a copy, so `dummy_project/` stays as the
"before" state.

## Design decisions

- **Labels come from analysers, never from the LLM.**
  - **Python dataset functions:** labelled with the SonarQube issues the dataset recorded
    inside each function.
  - **Synthetic JavaScript:** kept only if ESLint confirms that the violating version breaks
    the rule and the compliant version does not.
  - **Synthetic Python:** kept only if the rule checker confirms the same. Gemini supplies
    variety; the checker decides the label.
- **Cleaner Python labels.** The dataset's recorded issues are trustworthy, but its
  "no issue" labels are not. A rule that was switched off for a project or release leaves
  every violation of it unrecorded: S1226 has 18 recorded issues in the six training
  projects and 184 in the two test projects. The rule checker
  (`analysis/python_rule_checks.py`) applies 28 of the rules to every file in the same way.
  - **Trust:** for each check, agreement is the share of the dataset's recorded issues on the
    training projects that the check also finds. Checks with high agreement are trusted.
  - **Labels:** a trusted rule's label becomes "recorded or found by the check". Every other
    rule keeps the recorded label.
  - **Never dropped:** a recorded issue stays in the labels in every case.
  - **Not SonarQube:** SonarQube itself is never used to label, because it is the evaluator.
  - **Check of the checker:** on `dummy_project` it found all 21 of SonarQube's issues for
    the checked rules. Its only extras were 2 one-line commented-out-code comments, which
    SonarQube did not flag.
  - **Two scores:** results are reported against the cleaned labels, and separately against
    the recorded issues alone.
- **One rule set per language.** A Python rule is trained on and reported for Python only,
  and likewise for JavaScript.
- **Held-out scoring.** Python scores come from two projects never trained on (jinja and
  requests), with thresholds chosen on a third (click). JavaScript scores come from real
  functions in repositories never trained on.
- **Safe replacement.** A rewritten file must parse, keep every module-level function,
  class and method name, add no suppression comments, and not shrink below half its size.
  With `--test-command`, a file whose fix breaks the tests is restored at once.
- **Static checker in the loop, SonarQube out of it.** The checker's rules
  (`configs/eslint_repair.config.mjs`, and the ruff selection in
  `src/hybrid_repair/analysis/static_checker.py`) follow the guideline families of SonarQube's
  "Sonar way comprehensive" profile. Many SonarJS rules are these same ESLint rules under a
  Sonar id (S6660 is `no-lonely-if`, S6582 is `prefer-optional-chain`). So the checker and the
  evaluation overlap, and results should say so. SonarQube itself is never called during a
  repair. `--no-checker` turns the checker off, to measure what it adds.
- **Tests are not repaired.** `tests/` directories are skipped, so they can judge the fixes.
  The one exception is a function whose parameters a fix changed: the calls to it in other
  files, tests included, are updated to match. The update must change only lines that call
  the function and keep every assertion, and the tests must still pass. Otherwise the fix
  and the caller updates are all undone.
- **SonarQube profiles are pinned.** The server's default JavaScript profile ("Sonar way
  core") flagged none of `dummy_project`'s JavaScript violations, so both languages are
  scanned with "Sonar way comprehensive".
- **Public names are kept, parameters may change.** Renaming a public function breaks its
  callers in other files, so a naming issue on a public function's own name is left alone.
  Its parameters may be renamed (positional calls keep working, and Python calls that pass
  the old name as a keyword are updated). A parameter list may also be restructured when a
  rule requires it, such as too many parameters, with its callers updated as above.

## Current results

TF-IDF detector, 34 Python rules, trained on 24,687 functions from six projects, scored on
the 22 rules with positives in the two held-out projects.

| Training labels | Scored against | Macro-F1 | Precision | Recall |
|---|---|---|---|---|
| Recorded issues only | recorded issues | 0.217 | 0.214 | 0.318 |
| Cleaned (recorded + trusted checks) | recorded issues | 0.229 | 0.228 | 0.312 |
| Cleaned (recorded + trusted checks) | cleaned labels | 0.238 | 0.249 | 0.311 |

**What the checks are trusted with.** 24 of the 28 checks pass both tests: agreement of at
least 0.5 and precision of at least 0.6 where the rule was switched on.
- **Left out:** S125 (precision 0.16), S116 (0.43), S1066 (0.58) and S4144. These keep their
  recorded labels.
- **Effect on the training data:** cleaning raises the number of training functions with an
  issue from 3,890 to 4,465.
- **Where the agreement report is:** `v2/reports/labels/checker_agreement.csv`.

**What the cleaner labels did.**
- **Overall:** cleaning helped a little: +0.012 macro-F1 against SonarQube's own recorded
  issues.
- **Gains:** S5754 (0.40 → 0.67), S117 (0.09 → 0.14) and S1186.
- **Small losses:** S5806 and S1192.
- **Still near zero:** the rules that need data flow, S1481 unused variable (0.04) and S1172
  unused parameter (0.04), even though their labels are now consistent.

So for those rules, the labels are no longer the main limit. A model that sees a whole
function as a bag of tokens cannot tell whether a variable is ever read. These are the
gaps the LLM review is there to cover.

The scores before cleaning are kept in `v2/reports/detector/tfidf_recorded_labels_baseline/`,
and the current ones are in `v2/reports/detector/tfidf/`.

Fine-tuned CodeBERTa (top 3 layers, 2 epochs, 95 minutes on a CPU), trained on the recorded
labels and scored on the same held-out projects: macro-F1 0.16 (precision 0.18, recall
0.20). It is worse than TF-IDF on every
summary measure, so TF-IDF is the deployed detector (`detector.deployed: tfidf`). Scores
are in `v2/reports/detector/transformer/`.

SonarQube before the fix, `dummy_project`: 38 issues (22 Python, 16 JavaScript). See
`v2/reports/sonarqube/dummy_project/before.md`.

### Repair of `dummy_project` (gemini-3.8-flash)

| Run | Pipeline | Python | JavaScript | Fixed | New issues | Tests |
|---|---|---|---|---|---|---|
| 2026-11-09 | detector + review | 22 → 1 | 16 → 8 | 29 of 38 (76%) | 0 | pass |
| 2026-11-27 02:30 | + static checker, rounds, caller updates | 22 → 1 | 16 → 0 | 38 of 38 | 1 | pass |
| 2026-11-27 02:40 | + rest-parameter guard, all of ruff's SIM rules | 22 → 0 | 16 → 0 | 38 of 38 | 0 | pass |

Each run has its reports in `v2/reports/evaluations/dummy_project-<time>/`.

- **First run, why 9 were left:** 7 were never flagged by anyone. All 7 were JavaScript,
  where the detector has no rules and the review missed modern-syntax rules (for-of,
  optional chaining, lonely `if`, repeated `push`). The other 2 were flagged, but the prompt
  then forbade changing public signatures: `shippingOption` has 8 parameters, and
  `Catalog.search` has the parameter `maxPrice`.
- **Second run:** the static checker found all 16 JavaScript issues up front. One new issue
  appeared: nested `with` statements (S9154), which the ruff selection did not check. And
  `shippingOption` only looked fixed. It became `(order, address, options = {}, ...rest)`
  and still accepted the old 8 arguments through `...rest`, which SonarQube counts as one
  parameter. The rewrite validation now rejects a new rest parameter, `*args` or `**kwargs`
  on a public function.
- **Third run:** `shippingOption(options)` takes one options object. The 7 calls in
  `tests/web.test.js` were updated to it, with their 33 assertions and expected values
  unchanged. `Catalog.search`'s `maxPrice` became `max_price`; every caller passes it by
  position. The unused `notes` parameter of `OrderProcessor.place_order` was removed; no
  caller passed it. Every file was clean after its first rewrite, so the re-check rounds
  were not needed. 19 LLM calls; the 9 review calls came from the cache of earlier runs,
  because the review prompt and the files are unchanged.
- **Caveats:** one project, one run per setting. The static checker shares many rules with
  SonarQube (see the design decisions), so this measures how well the LLM fixes what an
  analyser points out. It does not show the trained detector finding these issues on its
  own. Run with `--no-checker` to measure the detector and the review without the checker.

### Repair of `dummy_project_2`, a held-out project (gemini-3.8-flash)

`dummy_project_2` is a clinic booking service written after the pipeline above was tuned on
`dummy_project`, and run with that pipeline unchanged. Unlike `dummy_project` it has security
problems; this SonarQube server reports them as vulnerabilities, so they count among the
issues.

| Run | Code smells | Vulnerabilities | Fixed | New issues | Tests |
|---|---|---|---|---|---|
| 2026-11-27 06:05 | 55 → 14 | 15 → 4 | 54 of 70 (74.3% fewer) | 2 | pass |

Reports: `v2/reports/evaluations/dummy_project_2-20261127-060547/`. 27 LLM calls, none cached.

- **Where the 16 left came from:**
  - **Python security (4):** the hard-coded password, the constant salt, MD5 and `random` in
    `clinic/accounts.py`. Nothing flagged them: the review missed them, and the ruff
    selection has no security rules. The same problems in JavaScript were fixed, because
    the checker's SonarJS rules include security.
  - **Rules the checker does not cover (7):** Python S3358 (nested conditional), S5806
    (shadowed `sum`), S9409 (consecutive `append`); JavaScript S7773 (`Number.parseInt`,
    `Number.isNaN`), S7765 (`.includes()`), S7719 (needless `.getTime()`). The JavaScript
    ones are eslint-plugin-unicorn rules that the checker's configuration leaves off.
  - **Renames the pipeline will not make (5):** the method `fullName` (S100) and four
    camelCase attributes (S116). The rename of `fullName` was rejected three times, because
    renaming public definitions is not allowed; no source flagged the attributes.
- **New issues (2):** S7771 twice: the new AES-GCM code wrote `buf.length - 16` where
  SonarQube prefers a negative index. The checker leaves this unicorn rule off as well.
- **Problems SonarQube does not see:**
  - `encryptNote` moved from AES-CBC to AES-GCM but kept the fixed all-zero IV. Reusing a
    GCM nonce is worse than a fixed CBC IV (it allows forged tags), and SonarQube is
    silent about both the old fixed IV and the new one.
  - The API secret became `process.env.API_SECRET || '<the old literal>'`.
  - The rest-parameter guard rejected the right fix for `arguments`
    (`summarise(...items)`). The fix that passed was `summarise(items = [])`, which
    changed the function's interface; the test calls were updated to pass an array. The
    guard needs to allow a rest parameter that replaces no named parameters.
- **What went well:** `eval` became `ast.literal_eval` and `JSON.parse`; `mktemp` became
  `NamedTemporaryFile`; 0o777 became 0o600; the shell string became an argument list;
  TLS 1.0 and the unverified context became `ssl.create_default_context()`; MD5 became
  SHA-256 and `Math.random` became `crypto.randomInt` in JavaScript. `bookingRequest`'s 9
  parameters became one options object, with the test calls updated and their assertions
  unchanged.

### Tuning on both projects, then a frozen run on `dummy_project_3`

After the run above, the gaps it showed were fixed in general ways, using only
`dummy_project` and `dummy_project_2`:
- The ESLint checker gained 119 rules: every rule in SonarQube's JavaScript profile that
  SonarJS takes from core ESLint, typescript-eslint or unicorn, with SonarJS's options,
  generated from the analyser bundled with the local server.
- The Python checker gained flake8-bandit's security rules, version 2's own SonarQube rule
  checks, and checks for nested conditionals, constant salts and repeated `append`.
- The rest-parameter guard now allows a rest parameter that replaces no named parameters.
- The review now looks for security problems. The fix prompt requires complete security
  fixes (no fixed IVs, no old secret as a fallback) and allows hashes and ciphertexts to
  change.
- Renames: a public function, method or attribute may be renamed to follow the naming
  convention, with its uses in other files, tests included, updated; otherwise the fix is
  undone.

The pipeline was then frozen with `python v2/scripts/freeze_pipeline.py freeze`: 265 files
(the source of versions 1 and 2, the configs, the evaluation script, the detector, the
checker's packages), plus the ruff version and the LLM model name, in
`v2/reports/freeze/pipeline-20261128-010625.json`. Only then was `dummy_project_3` (event
ticketing) written. It ran once, and `freeze_pipeline.py verify` confirmed the pipeline
was unchanged after the run.

| Run | Project | Before | After | New issues | Tests |
|---|---|---|---|---|---|
| 2026-11-28 00:34 (tuning) | `dummy_project_2` | 70 | 0 | 0 | pass |
| 2026-11-28 00:54 (tuning) | `dummy_project` | 38 | 0 | 0 | pass |
| 2026-11-28 01:10 (**held out**, frozen) | `dummy_project_3` | 51 (43 smells, 8 vulnerabilities) | 0 | 0 | pass |

- **What the held-out run did:**
  - SQL built from strings became parameterised queries. Names with quotes now work, and
    an injection string matches nothing; this was checked after the run, not by the tests.
  - `pickle` became JSON, with permissions 0o600.
  - Unsalted SHA-1 passwords became salted PBKDF2, compared in constant time.
  - Reset codes now come from `secrets`, and the JWT signature is compared in constant time.
  - `Event.isWeekend` became `is_weekend`, and the attribute `basePrice` became
    `base_price`; the test calls were updated to match.
  - 22 LLM calls.
- **Weaknesses SonarQube does not report:** secrets read from the environment fall back to
  an empty string when unset: `JWT_SECRET` (so tokens could be forged), the notes key in
  `dummy_project_2`, and SMTP and database passwords. The PIN hash is salted SHA-256, not a
  slow key-derivation function.
- **Limits of the claim:** one held-out project and one run. The same person who wrote the
  pipeline wrote the project, so it is unseen by the pipeline but not written blind. The
  checker shares SonarQube's rules, so a clean scan shows the LLM fixes what an analyser
  points out. Gemini is recorded by name only; the provider may change the model behind
  it.

Not yet run: **synthetic JavaScript**. Until it exists, the detector covers Python rules
only.
