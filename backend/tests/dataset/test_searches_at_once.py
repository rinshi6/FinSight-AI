"""Many searches across all pages at the same moment, on the real index (AC-1). Only reads."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from app.core.database import create_db_engine
from app.core.settings import load_settings
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.semantic import nearest
from sqlalchemy.exc import ProgrammingError

pytestmark = pytest.mark.timing  # runs alone, because it loads the whole computer
AT_ONCE = 8


def test_eight_searches_at_once_all_succeed() -> None:
    settings = load_settings()
    engine = create_db_engine(settings)
    vectors = np.random.default_rng(0).normal(size=(AT_ONCE, 1536))

    def search(vector: list[float]) -> int:
        with engine.connect() as connection:
            return len(nearest(connection, vector, settings.embedding_model, Scope(), 50))

    try:
        ready = search(vectors[0].tolist()) == 50
    except (IndexNotReady, ProgrammingError):  # no complete index, or no tables, as in CI
        ready = False
    if not ready:
        pytest.skip("needs the index: uv run python scripts/embed.py")
    with ThreadPoolExecutor(AT_ONCE) as pool:
        assert list(pool.map(search, vectors.tolist())) == [50] * AT_ONCE
    engine.dispose()
