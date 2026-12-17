"""Generate, oracle-check and deduplicate the synthetic JavaScript for RQ2.

Needs a Gemini API key (guideline-repair set-api-key). Finished model calls are cached, so a run
stopped by a quota limit can simply be started again.

Usage:
    python scripts/generate_synthetic_javascript.py
    python scripts/generate_synthetic_javascript.py --export-labelling-sheet
"""

from __future__ import annotations

import argparse
import json

import pandas as pd

from guideline_repair.data.javascript_corpus import CORPUS_PATH, load_rule_config
from guideline_repair.evaluation.rq1_ranking_ladder import load_settings
from guideline_repair.evaluation.rq2_synthetic_transfer import OUTPUT_DIR, SYNTHETIC_PAIRS_PATH
from guideline_repair.knowledge.rule_retriever import default_retriever
from guideline_repair.llm.gemini_model import build_gemini_model, complete_prompt
from guideline_repair.llm.usage_tracking import ModelCallTracker, RequestPacer
from guideline_repair.paths import INTERIM_DATA_DIR
from guideline_repair.synthetic.duplicate_cascade import DuplicateIndex, filter_duplicates
from guideline_repair.synthetic.pair_generation import (
    CodePair,
    generate_pairs_for_rule,
    validate_with_oracle,
    write_pairs,
)
from guideline_repair.synthetic.threshold_calibration import calibrate, export_labelling_sheet

LABELLING_SHEET = INTERIM_DATA_DIR / "duplicate_threshold_labelling_sheet.csv"
EMBEDDING_MODEL = "flax-sentence-embeddings/st-codesearch-distilroberta-base"


def build_embedder():
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBEDDING_MODEL)
    return lambda sources: model.encode(list(sources), show_progress_bar=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-labelling-sheet", action="store_true")
    arguments = parser.parse_args()

    settings = load_settings()
    rules = load_rule_config()["rules"]
    model = build_gemini_model()
    tracker = ModelCallTracker(namespace="rq2", pacer=RequestPacer(10))

    def complete(prompt: str, system: str) -> str:
        return complete_prompt(model, prompt, tracker, system, temperature=0.7)

    embedder = build_embedder()
    thresholds = calibrate(LABELLING_SHEET)
    corpus = pd.read_parquet(CORPUS_PATH)
    held_out = corpus.loc[corpus["split"] == "evaluation", "source"]

    # Only the evaluation set can suffer leakage; compare against it once, without embeddings
    # per candidate on the real corpus being recomputed for every rule.
    real_index = DuplicateIndex(thresholds, embedder)
    real_index.add_many(held_out)

    retriever = default_retriever()
    retained: list[CodePair] = []
    funnel = []
    for rule in rules:
        raw = generate_pairs_for_rule(
            rule["id"], rule["focus"], retriever, complete, settings["rq2"]["pairs_per_rule"]
        )
        confirmed, verdicts = validate_with_oracle(raw)
        kept, report = filter_duplicates(
            [pair.violating for pair in confirmed], real_index, thresholds, embedder
        )
        retained.extend(confirmed[index] for index in kept)
        funnel.append(
            {
                "rule": rule["id"],
                "generated": len(raw),
                "oracle_verdicts": verdicts,
                "oracle_confirmed": len(confirmed),
                **report.to_dict(),
            }
        )
        print(json.dumps(funnel[-1]), flush=True)

    write_pairs(SYNTHETIC_PAIRS_PATH, retained)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "synthetic_funnel.json").write_text(
        json.dumps(
            {
                "thresholds": thresholds.to_dict(),
                "model_calls": tracker.usage.calls,
                "tokens": tracker.usage.total_tokens,
                "rules": funnel,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    if arguments.export_labelling_sheet:
        sources = [pair.violating for pair in retained]
        export_labelling_sheet(sources, embedder, LABELLING_SHEET, settings["random_seed"])
        print(f"Label the '{LABELLING_SHEET.name}' sheet by hand, then run this script again.")


if __name__ == "__main__":
    main()
