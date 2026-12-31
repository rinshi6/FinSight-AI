"""The reranker refuses a missing or damaged model, and the real one ranks sensibly (AC-3)."""

import re
from pathlib import Path

import pytest
from app.retrieval.rerank import FILES, FOLDER, REVISION, Reranker, RerankerNotReady

HAS_MODEL = all((FOLDER / file.name).exists() for file in FILES)
needs_model = pytest.mark.skipif(not HAS_MODEL, reason="run scripts/download_reranker.py")


def test_the_model_is_pinned() -> None:
    assert re.fullmatch(r"[0-9a-f]{40}", REVISION)
    assert all(re.fullmatch(r"[0-9a-f]{64}", file.sha256) for file in FILES)


def test_a_missing_model_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(RerankerNotReady, match=r"model\.onnx is missing"):
        Reranker(tmp_path).scores("question", ["text"])


def test_a_damaged_model_is_never_loaded(tmp_path: Path) -> None:
    for file in FILES:
        (tmp_path / file.name).write_bytes(b"damaged")
    with pytest.raises(RerankerNotReady, match="damaged"):
        Reranker(tmp_path).scores("question", ["text"])


@needs_model
def test_the_real_model_prefers_the_answer() -> None:
    texts = [
        "in millions | interest expense | 2009: $ 3.8",  # not in order of length
        "the weather was fine .",
        "word " * 2000,  # longer than the model can read, so it is cut
    ]
    scores = Reranker(FOLDER).scores("what was the interest expense in 2009?", texts)

    assert len(scores) == 3
    assert max(scores) == scores[0]


@needs_model
def test_a_score_does_not_depend_on_the_other_texts() -> None:
    reranker = Reranker(FOLDER)
    alone = reranker.scores("revenue in 2020", ["revenue grew ."])[0]
    together = reranker.scores("revenue in 2020", ["a " * 300, "revenue grew .", "x"])[1]

    assert alone == pytest.approx(together, abs=1e-4)
    assert reranker.scores("revenue", []) == []
