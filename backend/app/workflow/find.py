"""Finds the pages to read for a question that names no document."""

from sqlalchemy import Engine

from app.documents.store import get_document
from app.llm.gateway import Budget
from app.retrieval.keyword import Scope
from app.retrieval.search import DEFAULT_METHOD, Method, Searcher
from app.workflow.graph import Found

PAGES = 3
DEPTH = 100  # units, so that three different pages are among them


def find_pages(
    engine: Engine,
    searcher: Searcher,
    question: str,
    scope: Scope,
    budget: Budget,
    method: Method = DEFAULT_METHOD,
) -> Found:
    """The pages of the best evidence. Whole pages are read, because they are short."""
    result = searcher.search(question, method, scope, DEPTH, budget)
    best = list(dict.fromkeys(hit.document_id for hit in result.hits))[:PAGES]
    with engine.connect() as connection:
        stored = {name: get_document(connection, name) for name in best}
    pages = {name: page.evidence for name, page in stored.items() if page is not None}
    return Found(pages, searched=True, calls=(result.call,) if result.call else ())
