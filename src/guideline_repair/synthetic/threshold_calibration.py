"""Calibrate the cascade's thresholds on human-labelled pairs.

The proposal calibrates on 200 hand-labelled pairs. That judgement is deliberately not
automated: ``export_labelling_sheet`` writes the pairs with an empty ``human_is_duplicate``
column, and until a person fills it in the thresholds stay at their defaults and are
reported as provisional.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from guideline_repair.synthetic.duplicate_cascade import (
    CascadeThresholds,
    Embedder,
    build_minhash,
    cosine_matrix,
)

SHEET_SIZE = 200
LABEL_COLUMN = "human_is_duplicate"


def export_labelling_sheet(
    sources: Sequence[str], embedder: Embedder, path: Path, seed: int = 0, size: int = SHEET_SIZE
) -> pd.DataFrame:
    """Pick pairs spread across the similarity range, so both classes are well represented.

    Uniform random pairs would almost all be obvious non-duplicates, which cannot locate a
    threshold; half the sheet is therefore taken from the most similar pairs.
    """
    generator = np.random.default_rng(seed)
    embeddings = embedder(sources)
    similarity = cosine_matrix(embeddings, embeddings)
    rows, columns = np.triu_indices(len(sources), k=1)
    scores = similarity[rows, columns]
    order = np.argsort(scores)[::-1]
    closest = order[: size // 2]
    others = generator.choice(order[size // 2 :], size - len(closest), replace=False)
    table = []
    for index in np.concatenate([closest, others]):
        first, second = int(rows[index]), int(columns[index])
        table.append(
            {
                "first_source": sources[first],
                "second_source": sources[second],
                "minhash_jaccard": build_minhash(sources[first]).jaccard(
                    build_minhash(sources[second])
                ),
                "embedding_cosine": float(scores[index]),
                LABEL_COLUMN: "",
            }
        )
    sheet = pd.DataFrame(table).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.to_csv(path, index=False)
    return sheet


def best_threshold(scores: np.ndarray, labels: np.ndarray) -> float:
    """The cut that maximises F1; ties go to the higher, more conservative threshold."""
    best_f1, best = -1.0, 1.0
    for candidate in sorted(set(np.round(scores, 4)), reverse=True):
        predicted = scores >= candidate
        true_positive = np.sum(predicted & labels)
        if true_positive == 0:
            continue
        precision = true_positive / predicted.sum()
        recall = true_positive / labels.sum()
        f1 = 2 * precision * recall / (precision + recall)
        if f1 > best_f1:
            best_f1, best = float(f1), float(candidate)
    return best


def calibrate(sheet_path: Path) -> CascadeThresholds:
    """Read a labelling sheet; returns provisional defaults if it is not fully labelled."""
    if not sheet_path.exists():
        return CascadeThresholds()
    sheet = pd.read_csv(sheet_path)
    labels = sheet[LABEL_COLUMN]
    if labels.isna().any() or len(sheet) < SHEET_SIZE:
        return CascadeThresholds()
    truth = labels.astype(str).str.strip().str.lower().isin({"1", "true", "yes", "y"}).to_numpy()
    if truth.sum() == 0 or truth.all():
        return CascadeThresholds()
    return CascadeThresholds(
        minhash_jaccard=best_threshold(sheet["minhash_jaccard"].to_numpy(), truth),
        embedding_cosine=best_threshold(sheet["embedding_cosine"].to_numpy(), truth),
        calibrated=True,
    )
