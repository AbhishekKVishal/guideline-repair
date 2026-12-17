"""The fine-tuned code model rung of the RQ1 ladder."""

from __future__ import annotations

import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

DEFAULT_MODEL = "huggingface/CodeBERTa-small-v1"
# Sorting within a pool of this many batches keeps batches random but similar in length.
LENGTH_BUCKET_BATCHES = 50


def format_code_input(record: pd.Series | dict) -> tuple[str, str]:
    """Pair a finding's description with its function, so the same code can differ by rule."""
    return (
        f"{record['rule']} {record['severity']} {record['issue_type']}",
        record["function_source"],
    )


@dataclass
class CodeModelConfig:
    model_name: str = DEFAULT_MODEL
    max_tokens: int = 256
    epochs: int = 2
    batch_size: int = 16
    learning_rate: float = 3e-5
    seed: int = 0
    # Fine-tune only the top encoder layers and the head, which is what makes this CPU-trainable.
    trainable_encoder_layers: int = 2


def length_bucketed_batches(
    lengths: Sequence[int], batch_size: int, generator: random.Random
) -> Iterator[list[int]]:
    """Random batches of similar length, so short functions are not padded to the longest."""
    order = list(range(len(lengths)))
    generator.shuffle(order)
    pool_size = batch_size * LENGTH_BUCKET_BATCHES
    batches: list[list[int]] = []
    for start in range(0, len(order), pool_size):
        pool = sorted(order[start : start + pool_size], key=lambda index: lengths[index])
        batches.extend(
            pool[index : index + batch_size] for index in range(0, len(pool), batch_size)
        )
    generator.shuffle(batches)
    yield from batches


def freeze_lower_layers(model: torch.nn.Module, trainable_layers: int) -> None:
    """Freeze embeddings and all but the last encoder layers; the classifier stays trainable."""
    base = getattr(model, model.base_model_prefix)
    for parameter in base.embeddings.parameters():
        parameter.requires_grad = False
    layers = base.encoder.layer
    for layer in layers[: max(len(layers) - trainable_layers, 0)]:
        for parameter in layer.parameters():
            parameter.requires_grad = False


class FineTunedCodeClassifier:
    """Fine-tune a pretrained code encoder for binary classification on the CPU or GPU."""

    def __init__(self, config: CodeModelConfig | None = None) -> None:
        self.config = config or CodeModelConfig()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(self.config.model_name)
        self.model = None

    def _tokenise(self, records: pd.DataFrame) -> list[list[int]]:
        pairs = [format_code_input(row) for row in records.to_dict("records")]
        return self.tokenizer(
            [item[0] for item in pairs],
            [item[1] for item in pairs],
            truncation="only_second",
            max_length=self.config.max_tokens,
        )["input_ids"]

    def _collate(self, sequences: list[list[int]]) -> dict[str, torch.Tensor]:
        batch = self.tokenizer.pad({"input_ids": sequences}, padding=True, return_tensors="pt")
        return {key: value.to(self.device) for key, value in batch.items()}

    def fit(self, records: pd.DataFrame, labels: Sequence[int]) -> FineTunedCodeClassifier:
        torch.manual_seed(self.config.seed)
        generator = random.Random(self.config.seed)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.config.model_name, num_labels=2
        ).to(self.device)
        freeze_lower_layers(self.model, self.config.trainable_encoder_layers)
        sequences = self._tokenise(records)
        lengths = [len(item) for item in sequences]
        label_tensor = torch.tensor(np.asarray(labels), dtype=torch.long)

        # Balanced loss, the same imbalance treatment as the feature-based rungs.
        counts = torch.bincount(label_tensor, minlength=2).float()
        weights = (counts.sum() / (2 * counts.clamp(min=1))).to(self.device)
        loss_function = torch.nn.CrossEntropyLoss(weight=weights)
        optimiser = torch.optim.AdamW(
            [parameter for parameter in self.model.parameters() if parameter.requires_grad],
            lr=self.config.learning_rate,
        )

        self.model.train()
        for _epoch in range(self.config.epochs):
            for indices in length_bucketed_batches(lengths, self.config.batch_size, generator):
                batch = self._collate([sequences[index] for index in indices])
                optimiser.zero_grad()
                logits = self.model(**batch).logits
                loss = loss_function(logits, label_tensor[indices].to(self.device))
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                optimiser.step()
        return self

    @torch.no_grad()
    def predict_proba(self, records: pd.DataFrame) -> np.ndarray:
        assert self.model is not None, "fit the model first"
        self.model.eval()
        sequences = self._tokenise(records)
        order = sorted(range(len(sequences)), key=lambda index: len(sequences[index]))
        probabilities = np.zeros((len(sequences), 2))
        step = self.config.batch_size * 2
        for start in range(0, len(order), step):
            indices = order[start : start + step]
            logits = self.model(**self._collate([sequences[index] for index in indices])).logits
            probabilities[indices] = torch.softmax(logits, dim=-1).cpu().numpy()
        return probabilities
