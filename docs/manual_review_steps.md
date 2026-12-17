# Manual review steps

The proposal specifies two human judgements. They are not automated, because automating them
would remove the independent check they exist to provide.

## 1. Calibrating duplicate thresholds (200 pairs)

Needed for RQ2. Until it is done, the cascade uses default thresholds and the report marks them
as provisional.

1. Run `python scripts/generate_synthetic_javascript.py --export-labelling-sheet`.
2. Open `data/interim/duplicate_threshold_labelling_sheet.csv`.
3. For each row, read both functions and fill `human_is_duplicate` with `yes` or `no`. A pair is
   a duplicate if keeping both would add no real variety to a training set.
4. Run `generate_synthetic_javascript.py` again. Generation replays from the cache at no cost,
   and the cascade now uses the calibrated thresholds.

## 2. Reviewing sampled patches (50 patches)

Needed for the RQ3 threat analysis: SonarQube is both target and judge, so the proposal offsets
that with the tests, Static Safety Rate, and this review.

After RQ3 has run, review 50 accepted patches sampled at random from the full pipeline's runs.
Record for each: does the change preserve behaviour, does it really address the finding rather
than silence it, and would you accept it in code review. Save the results as
`reports/results/rq3/manual_patch_review.csv` with the columns `project`, `path`,
`behaviour_preserved`, `addresses_finding`, `would_accept` and `notes`.
