"""Run RQ2 on whatever data exists; the synthetic arms need generate_synthetic_javascript.py.

Usage:
    python scripts/run_rq2_synthetic_transfer.py
"""

from __future__ import annotations

import json

import pandas as pd

from guideline_repair.data.javascript_corpus import CORPUS_PATH, build_corpus
from guideline_repair.evaluation.rq2_synthetic_transfer import OUTPUT_DIR, run_rq2


def main() -> None:
    corpus = pd.read_parquet(CORPUS_PATH) if CORPUS_PATH.exists() else build_corpus()
    print(corpus.groupby(["split", "repository"]).size().to_string())
    print(json.dumps(run_rq2(corpus), indent=2))
    print(pd.read_csv(OUTPUT_DIR / "arm_summary.csv").round(3).to_string(index=False))


if __name__ == "__main__":
    main()
