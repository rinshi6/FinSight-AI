"""A small local model that reads the question and one text together. It costs no paid call."""

import hashlib
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime
from tokenizers import CompiledTokenizer, Padding, Tokenizer, Truncation

from app.core.settings import ENV_FILE
from app.ingestion.download import SourceFile

NAME = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
BASE_URL = f"https://huggingface.co/{NAME}/resolve/{REVISION}"
FOLDER = ENV_FILE.parent / "data" / "models"
MODEL = SourceFile(
    "onnx/model.onnx", "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a"
)
TOKENIZER = SourceFile(
    "tokenizer.json", "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"
)
FILES = (MODEL, TOKENIZER)
LONGEST = 512  # word pieces that the model can read
BATCH = 16
THREADS = 4


class RerankerNotReady(Exception):
    """The model files are missing or damaged."""


class Reranker:
    """Loads the model at the first use, so everything else starts without it."""

    def __init__(self, folder: Path = FOLDER) -> None:
        self._folder = folder
        self._loading = threading.Lock()
        self._loaded: tuple[CompiledTokenizer, Any] | None = None

    def scores(self, question: str, texts: Sequence[str]) -> list[float]:
        """How well each text fits the question. Only comparable within one question."""
        tokenizer, model = self._load()
        scores = np.zeros(len(texts))
        # Similar lengths together, because a batch is as slow as its longest text.
        order = sorted(range(len(texts)), key=lambda place: len(texts[place]))
        for start in range(0, len(order), BATCH):
            places = order[start : start + BATCH]
            encoded = tokenizer.encode_batch(
                [(question, texts[place]) for place in places],
                truncation=Truncation(LONGEST),
                padding=Padding(pad_id=0, pad_token="[PAD]"),  # noqa: S106 - not a password
            )
            inputs = {
                "input_ids": np.array([each.ids for each in encoded], dtype=np.int64),
                "attention_mask": np.array(
                    [each.attention_mask for each in encoded], dtype=np.int64
                ),
                "token_type_ids": np.array([each.type_ids for each in encoded], dtype=np.int64),
            }
            scores[places] = model.run(None, inputs)[0][:, 0]
        return [float(score) for score in scores]

    def _load(self) -> tuple[CompiledTokenizer, Any]:
        with self._loading:
            if self._loaded is None:
                for file in FILES:
                    _check(self._folder / file.name, file.sha256)
                options = onnxruntime.SessionOptions()
                options.intra_op_num_threads = THREADS
                tokenizer = Tokenizer.from_file(self._folder / TOKENIZER.name)
                self._loaded = (
                    tokenizer.compile(),
                    onnxruntime.InferenceSession(
                        self._folder / MODEL.name, options, providers=["CPUExecutionProvider"]
                    ),
                )
            return self._loaded


def _check(path: Path, sha256: str) -> None:
    try:
        with path.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
    except FileNotFoundError as error:
        raise RerankerNotReady(f"{path.name} is missing") from error
    if actual != sha256:
        raise RerankerNotReady(f"{path.name} is damaged")
