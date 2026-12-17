"""Generate checker-confirmed synthetic Python examples of each guideline rule with Gemini.

Needs a Gemini API key (hybrid-repair set-api-key). By default it covers the rules whose check is
trusted on the real data (from the last corpus build's agreement report), or every checked
rule if the corpus has not been built yet. Finished model calls are cached and the pairs file
is rewritten after every rule, so a run stopped by a quota limit can simply be started again.
Rebuild the corpus and retrain afterwards to use the new examples.

Usage:
    python v2/scripts/generate_synthetic_python.py
    python v2/scripts/generate_synthetic_python.py --rules python:S1481 --pairs-per-rule 20
"""

from __future__ import annotations

import argparse
import json
from collections import Counter

import pandas as pd

from hybrid_repair.analysis.python_rule_checks import CHECKED_RULES
from hybrid_repair.data.synthetic_python import (
    generate_rule_pairs,
    read_pairs,
    structure_key,
    write_pairs,
)
from hybrid_repair.data.training_corpus import AGREEMENT_REPORT
from hybrid_repair.llm.gemini_file_client import GeminiFileClient
from hybrid_repair.paths import SYNTHETIC_PYTHON_PATH, SYNTHETIC_REPORTS_DIR
from hybrid_repair.settings import load_settings


def default_rules() -> list[str]:
    if AGREEMENT_REPORT.exists():
        report = pd.read_csv(AGREEMENT_REPORT)
        trusted = sorted(report.loc[report["trusted"], "rule"])
        if trusted:
            return trusted
    return sorted(CHECKED_RULES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules", nargs="+", help="rule ids, e.g. python:S1481")
    parser.add_argument("--pairs-per-rule", type=int)
    arguments = parser.parse_args()

    settings = load_settings()
    synthetic = settings["synthetic_python"]
    corpus = settings["python_corpus"]
    rules = arguments.rules or default_rules()
    unknown = sorted(set(rules) - CHECKED_RULES)
    if unknown:
        parser.error(f"no check exists for {', '.join(unknown)}, so pairs cannot be confirmed")
    target = arguments.pairs_per_rule or synthetic["pairs_per_rule"]

    llm = GeminiFileClient(
        settings["repair"]["model"],
        temperature=synthetic["temperature"],
        requests_per_minute=synthetic["requests_per_minute"],
    )
    # Pairs from earlier runs are kept; rules that already have enough are skipped.
    existing = read_pairs(SYNTHETIC_PYTHON_PATH)
    kept = list(existing)
    seen = {structure_key(pair.violating) for pair in existing}
    have = {rule: sum(pair.rule_id == rule for pair in existing) for rule in rules}

    funnel = []
    for rule in rules:
        missing = target - have[rule]
        if missing <= 0:
            print(f"{rule}: already has {have[rule]} pairs", flush=True)
            continue
        pairs, report = generate_rule_pairs(
            llm,
            rule,
            missing,
            synthetic["batch_size"],
            synthetic["max_batches_per_rule"],
            corpus["min_function_lines"],
            synthetic["max_lines"],
            seen,
        )
        kept.extend(pairs)
        write_pairs(SYNTHETIC_PYTHON_PATH, kept)
        funnel.append(report)
        print(json.dumps(report), flush=True)

    SYNTHETIC_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "model": llm.model_name,
        "pairs_total": len(kept),
        "pairs_per_rule": dict(sorted(Counter(pair.rule_id for pair in kept).items())),
        "this_run": funnel,
    }
    (SYNTHETIC_REPORTS_DIR / "python_funnel.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(f"\n{len(kept)} pairs in {SYNTHETIC_PYTHON_PATH}")
    print(
        "Now rebuild the corpus and retrain: v2/scripts/build_training_corpus.py, then "
        "v2/scripts/train_rule_detector.py"
    )


if __name__ == "__main__":
    main()
