"""Fine-tuned code encoder (CodeBERTa) as a multi-label rule detector.

One sigmoid output per rule, trained with binary cross-entropy. A rule's loss is masked out
on functions of the other language, and positives are up-weighted per rule because most
functions break most rules rarely. Only the top encoder layers are trained, which keeps it
trainable on a CPU.
"""

from __future__ import annotations

import json
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from guideline_repair.ranking.code_model import freeze_lower_layers, length_bucketed_batches
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from hybrid_repair.detection.rule_detector import (
    METADATA_FILE,
    RuleDetectorBase,
    language_mask,
)

MAX_POSITIVE_WEIGHT = 30.0


@dataclass
class TransformerSettings:
    base_model: str = "huggingface/CodeBERTa-small-v1"
    max_tokens: int = 256
    epochs: int = 3
    batch_size: int = 16
    learning_rate: float = 5e-5
    trainable_encoder_layers: int = 3
    seed: int = 0


class TransformerRuleDetector(RuleDetectorBase):
    kind = "transformer"

    def __init__(
        self,
        rules: Sequence[str],
        settings: TransformerSettings | None = None,
        default_threshold: float = 0.5,
    ) -> None:
        super().__init__(rules, default_threshold)
        self.settings = settings or TransformerSettings()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(self.settings.base_model)
        self.model = None

    def _encode(self, sources: Sequence[str], languages: Sequence[str]) -> list[list[int]]:
        texts = [
            f"{language}\n{source}" for source, language in zip(sources, languages, strict=True)
        ]
        return self.tokenizer(texts, truncation=True, max_length=self.settings.max_tokens)[
            "input_ids"
        ]

    def _collate(self, sequences: list[list[int]]) -> dict[str, torch.Tensor]:
        batch = self.tokenizer.pad({"input_ids": sequences}, padding=True, return_tensors="pt")
        return {key: value.to(self.device) for key, value in batch.items()}

    def fit(
        self,
        sources: Sequence[str],
        languages: Sequence[str],
        labels: np.ndarray,
        progress: bool = True,
    ) -> TransformerRuleDetector:
        torch.manual_seed(self.settings.seed)
        generator = random.Random(self.settings.seed)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.settings.base_model,
            num_labels=len(self.rules),
            problem_type="multi_label_classification",
        ).to(self.device)
        freeze_lower_layers(self.model, self.settings.trainable_encoder_layers)

        sequences = self._encode(sources, languages)
        lengths = [len(item) for item in sequences]
        targets = torch.tensor(labels, dtype=torch.float32)
        mask = torch.tensor(language_mask(languages, self.rules), dtype=torch.float32)
        positives = (targets * mask).sum(0)
        negatives = ((1 - targets) * mask).sum(0)
        positive_weight = (negatives / positives.clamp(min=1)).clamp(1.0, MAX_POSITIVE_WEIGHT)
        loss_function = torch.nn.BCEWithLogitsLoss(
            pos_weight=positive_weight.to(self.device), reduction="none"
        )
        optimiser = torch.optim.AdamW(
            [parameter for parameter in self.model.parameters() if parameter.requires_grad],
            lr=self.settings.learning_rate,
        )

        self.model.train()
        for epoch in range(self.settings.epochs):
            total = 0.0
            batches = 0
            for indices in length_bucketed_batches(lengths, self.settings.batch_size, generator):
                batch = self._collate([sequences[index] for index in indices])
                batch_mask = mask[indices].to(self.device)
                optimiser.zero_grad()
                logits = self.model(**batch).logits
                losses = loss_function(logits, targets[indices].to(self.device)) * batch_mask
                loss = losses.sum() / batch_mask.sum().clamp(min=1)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                optimiser.step()
                total += loss.item()
                batches += 1
            if progress:
                print(
                    f"transformer epoch {epoch + 1}: mean loss {total / max(batches, 1):.4f}",
                    flush=True,
                )
        return self

    @torch.no_grad()
    def predict_proba(self, sources: Sequence[str], languages: Sequence[str]) -> np.ndarray:
        assert self.model is not None, "fit or load the model first"
        self.model.eval()
        sequences = self._encode(sources, languages)
        order = sorted(range(len(sequences)), key=lambda index: len(sequences[index]))
        probabilities = np.zeros((len(sequences), len(self.rules)), dtype=np.float32)
        step = self.settings.batch_size * 2
        for start in range(0, len(order), step):
            indices = order[start : start + step]
            logits = self.model(**self._collate([sequences[index] for index in indices])).logits
            probabilities[indices] = torch.sigmoid(logits).cpu().numpy()
        return probabilities * language_mask(languages, self.rules)

    def save(self, directory: Path) -> None:
        assert self.model is not None
        directory.mkdir(parents=True, exist_ok=True)
        self.model.save_pretrained(directory / "encoder")
        self.tokenizer.save_pretrained(directory / "encoder")
        metadata = {**self._metadata(), "settings": asdict(self.settings)}
        (directory / METADATA_FILE).write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> TransformerRuleDetector:
        metadata = json.loads((directory / METADATA_FILE).read_text(encoding="utf-8"))
        settings = TransformerSettings(**metadata["settings"])
        settings.base_model = str(directory / "encoder")
        detector = cls(metadata["rules"], settings)
        detector.model = AutoModelForSequenceClassification.from_pretrained(settings.base_model).to(
            detector.device
        )
        return detector
