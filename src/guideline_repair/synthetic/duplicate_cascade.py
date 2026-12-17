"""Four-stage duplicate detection, cheapest first.

1. Normalised hash: identical once whitespace and comments are ignored.
2. AST skeleton: identical structure after alpha-renaming identifiers and literals.
3. MinHash: near-identical token shingles.
4. Embedding similarity: semantically close within the same rule.

The cascade runs twice: against the accepted pool, which removes redundancy, and against
the real corpus, which stops an example leaking from the evaluation set into training.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass

import numpy as np
from datasketch import MinHash, MinHashLSH

from guideline_repair.analysis.javascript_syntax import parse_javascript, walk

_LINE_COMMENT = re.compile(r"//[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_WHITESPACE = re.compile(r"\s+")
_TOKEN = re.compile(r"[A-Za-z_$][\w$]*|\d+|\S")

IDENTIFIER_NODES = {"identifier", "property_identifier", "shorthand_property_identifier"}
LITERAL_NODES = {"string", "number", "template_string", "regex"}
NUM_PERMUTATIONS = 128
SHINGLE_SIZE = 4

Embedder = Callable[[Sequence[str]], np.ndarray]


@dataclass(frozen=True)
class CascadeThresholds:
    """Similarity above which a pair counts as a duplicate."""

    minhash_jaccard: float = 0.8
    embedding_cosine: float = 0.97
    # False until scripts/calibrate_duplicate_thresholds.py has used 200 human-labelled pairs.
    calibrated: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def strip_comments(source: str) -> str:
    return _BLOCK_COMMENT.sub(" ", _LINE_COMMENT.sub(" ", source))


def normalised_hash(source: str) -> str:
    normalised = _WHITESPACE.sub("", strip_comments(source))
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def ast_skeleton(source: str) -> str:
    """Canonical structure: identifiers numbered by first use, literals reduced to their type."""
    names: dict[str, str] = {}
    parts: list[str] = []
    for node in walk(parse_javascript(source)):
        if node.type in IDENTIFIER_NODES:
            text = node.text.decode("utf-8", errors="replace")
            names.setdefault(text, f"v{len(names)}")
            parts.append(names[text])
        elif node.type in LITERAL_NODES:
            parts.append(node.type)
        elif node.child_count == 0:
            parts.append(node.type)
        else:
            parts.append(f"({node.type}")
    return " ".join(parts)


def skeleton_hash(source: str) -> str:
    return hashlib.sha256(ast_skeleton(source).encode("utf-8")).hexdigest()


def token_shingles(source: str, size: int = SHINGLE_SIZE) -> set[str]:
    tokens = _TOKEN.findall(strip_comments(source))
    if len(tokens) < size:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[index : index + size]) for index in range(len(tokens) - size + 1)}


def build_minhash(source: str) -> MinHash:
    signature = MinHash(num_perm=NUM_PERMUTATIONS)
    for shingle in token_shingles(source):
        signature.update(shingle.encode("utf-8"))
    return signature


def cosine_matrix(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    left = first / np.clip(np.linalg.norm(first, axis=1, keepdims=True), 1e-12, None)
    right = second / np.clip(np.linalg.norm(second, axis=1, keepdims=True), 1e-12, None)
    return left @ right.T


class DuplicateIndex:
    """Reference pool that a candidate is compared against, stage by stage."""

    def __init__(self, thresholds: CascadeThresholds, embedder: Embedder | None = None) -> None:
        self.thresholds = thresholds
        self.embedder = embedder
        self._hashes: set[str] = set()
        self._skeletons: set[str] = set()
        self._lsh = MinHashLSH(threshold=thresholds.minhash_jaccard, num_perm=NUM_PERMUTATIONS)
        self._embeddings: list[np.ndarray] = []
        self._size = 0

    def add(self, source: str) -> None:
        self._hashes.add(normalised_hash(source))
        self._skeletons.add(skeleton_hash(source))
        self._lsh.insert(str(self._size), build_minhash(source))
        if self.embedder is not None:
            self._embeddings.append(self.embedder([source])[0])
        self._size += 1

    def add_many(self, sources: Iterable[str]) -> None:
        for source in sources:
            self.add(source)

    def first_matching_stage(self, source: str) -> str | None:
        """Return the stage that flags this candidate as a duplicate, or None if it is new."""
        if normalised_hash(source) in self._hashes:
            return "normalised_hash"
        if skeleton_hash(source) in self._skeletons:
            return "ast_skeleton"
        if self._lsh.query(build_minhash(source)):
            return "minhash"
        if self.embedder is not None and self._embeddings:
            candidate = self.embedder([source])
            similarities = cosine_matrix(candidate, np.vstack(self._embeddings))
            if float(similarities.max()) >= self.thresholds.embedding_cosine:
                return "embedding"
        return None


@dataclass
class CascadeReport:
    """Per-rule funnel from candidate to retained, with the reason for each rejection."""

    candidates: int = 0
    redundant_by_stage: dict | None = None
    leaked_by_stage: dict | None = None
    retained: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def filter_duplicates(
    candidates: Sequence[str],
    real_corpus_index: DuplicateIndex | None,
    thresholds: CascadeThresholds,
    embedder: Embedder | None = None,
) -> tuple[list[int], CascadeReport]:
    """Run both passes for one rule; returns retained candidate indices and the funnel."""
    accepted_pool = DuplicateIndex(thresholds, embedder)
    report = CascadeReport(len(candidates), {}, {}, 0)
    retained: list[int] = []
    for index, source in enumerate(candidates):
        leak = real_corpus_index.first_matching_stage(source) if real_corpus_index else None
        if leak:
            report.leaked_by_stage[leak] = report.leaked_by_stage.get(leak, 0) + 1
            continue
        redundant = accepted_pool.first_matching_stage(source)
        if redundant:
            report.redundant_by_stage[redundant] = report.redundant_by_stage.get(redundant, 0) + 1
            continue
        accepted_pool.add(source)
        retained.append(index)
    report.retained = len(retained)
    return retained, report
