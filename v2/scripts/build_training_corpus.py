"""Build v2's training corpus: Python guideline data, synthetic Python, synthetic JavaScript.

Python functions come from the Python Software Quality Dataset. Their labels are the
SonarQube issues recorded on them, plus the rule checker's findings for each rule whose
check agrees with those records (``labels`` in the config). The per-rule agreement is
written to v2/reports/labels/checker_agreement.csv.

Synthetic Python comes from v2/scripts/generate_synthetic_python.py and synthetic
JavaScript from v1's scripts/generate_synthetic_javascript.py; both need a Gemini API key.
Without them the corpus is built from the real data alone, and the script says so.

Usage:
    python v2/scripts/build_training_corpus.py
"""

from __future__ import annotations

import pandas as pd

from hybrid_repair.data.training_corpus import (
    AGREEMENT_REPORT,
    build_training_corpus,
    corpus_summary,
)
from hybrid_repair.paths import TRAINING_CORPUS_PATH
from hybrid_repair.settings import load_settings


def main() -> None:
    corpus = build_training_corpus(load_settings())
    print(corpus_summary(corpus).to_string(index=False))

    agreement = pd.read_csv(AGREEMENT_REPORT)
    print("\nRule checker against the issues recorded on the training projects:")
    print(agreement.to_string(index=False, float_format=lambda value: f"{value:.2f}"))
    trusted = agreement.loc[agreement["trusted"], "rule"].tolist()
    print(f"\nTrusted checks ({len(trusted)}): {' '.join(trusted) or 'none'}")

    synthetic = corpus[corpus["origin"] == "synthetic"]
    for language, script in (
        ("python", "v2/scripts/generate_synthetic_python.py"),
        ("javascript", "v1's scripts/generate_synthetic_javascript.py"),
    ):
        if not (synthetic["language"] == language).any():
            print(f"No synthetic {language} yet: run {script} (needs an API key), then rebuild.")
    print(f"\nWrote {len(corpus):,} functions to {TRAINING_CORPUS_PATH}")


if __name__ == "__main__":
    main()
