"""The way from a question to an answer as a graph: find pages, plan, calculate, maybe plan again.

The first plan is the same model call as in the plain pipeline of answer.py.
"""

import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal, TypedDict

from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from app.llm.gateway import Budget, BudgetExceeded, CallRecord, ModelUnavailable, Outcome
from app.llm.prompts import Prompt, load_prompt
from app.normalization.pages import EvidenceUnit
from app.workflow.answer import PLAN_PROMPT, Answer, Model, PlanReply, carry_out
from app.workflow.evidence_text import in_blocks, pages_text, user_message, without_tags

PAGES_PROMPT = "plan_from_pages.v1"
REPLAN_PROMPT = "replan.v1"  # added to the prompt of the first plan
MOST_PLANS = 2
REPLAN_WITHIN_SECONDS = 30


@dataclass(frozen=True)
class Found:
    """The pages to read, best first, and the paid calls that it took to find them."""

    pages: Mapping[str, Iterable[EvidenceUnit]]
    searched: bool = False
    calls: tuple[CallRecord, ...] = ()


@dataclass(frozen=True)
class Tools:
    model: Model
    find: Callable[[], Found]
    budget: Budget
    now: Callable[[], float] = time.monotonic
    most_plans: int = MOST_PLANS  # an experiment measures what the second one is worth


class State(TypedDict, total=False):
    question: str
    started: float
    found: Found
    plans: int
    plan: PlanReply | None
    calls: tuple[CallRecord, ...]
    answer: Answer


def run_graph(question: str, tools: Tools) -> Answer:
    """Raises BudgetExceeded or ModelUnavailable if there is not even a first plan."""
    start: State = {"question": question, "started": tools.now(), "plans": 0}
    # LangGraph would send questions and pages to LangSmith if a variable on this computer said so.
    with tracing_context(enabled=False):
        answer: Answer = GRAPH.invoke(start, context=tools)["answer"]
    return answer


def _find(state: State, runtime: Runtime[Tools]) -> State:
    found = runtime.context.find()
    if found.pages:
        return {"found": found, "calls": found.calls}
    text = "No page fits this question and these filters."
    return {
        "found": found,
        "answer": Answer("abstained", text, None, "evidence_missing", (), found.calls),
    }


def plan_request(question: str, found: Found) -> tuple[Prompt, str]:
    """The prompt and the message for the first plan."""
    if found.searched:
        return load_prompt(PAGES_PROMPT), in_blocks(question, pages_text(found.pages))
    [page] = found.pages.values()
    return load_prompt(PLAN_PROMPT), user_message(question, page)


def _plan(state: State, runtime: Runtime[Tools]) -> State:
    refused = state.get("answer")
    prompt, message = plan_request(state["question"], state["found"])
    if refused:
        again = load_prompt(REPLAN_PROMPT)
        prompt = Prompt(f"{prompt.version}+{again.version}", f"{prompt.text}\n\n{again.text}")
        plan = state["plan"]
        earlier = without_tags(f"{plan.model_dump_json() if plan else ''}\n{refused.text}")
        message += f"\n<refused_plan>\n{earlier}\n</refused_plan>"
    plans = state["plans"] + 1
    try:
        reply = runtime.context.model.ask(prompt, message, PlanReply, runtime.context.budget)
    except BudgetExceeded:
        if refused:  # the first result stands
            return {"plans": plans, "plan": None}
        raise
    calls = (*state["calls"], reply.record)
    if reply.record.outcome is Outcome.ERROR and not refused:
        raise ModelUnavailable(reply.record)
    return {"plans": plans, "plan": reply.value, "calls": calls}


def _calculate(state: State, runtime: Runtime[Tools]) -> State:
    first, plan = state.get("answer"), state["plan"]
    if first and plan is None:  # the second plan gave nothing, so the first result stands
        return {"answer": replace(first, calls=state["calls"])}
    found = state["found"]
    names = [f"p{number}" for number in range(1, len(found.pages) + 1)] if found.searched else [""]
    units = [unit for page in found.pages.values() for unit in page]
    documents = dict(zip(names, found.pages, strict=True))
    return {"answer": carry_out(plan, state["question"], documents, units, state["calls"])}


def _after_finding(state: State) -> Literal["plan", "__end__"]:
    return "plan" if state["found"].pages else "__end__"


def _after_calculating(state: State, runtime: Runtime[Tools]) -> Literal["plan", "__end__"]:
    refused = (
        state["answer"].reason == "calculation_refused"
        and state["plans"] < runtime.context.most_plans
    )
    in_time = runtime.context.now() - state["started"] < REPLAN_WITHIN_SECONDS
    return "plan" if refused and in_time else "__end__"


def _build() -> CompiledStateGraph[State, Tools, State, State]:
    graph = StateGraph(State, context_schema=Tools)
    graph.add_node("find", _find)
    graph.add_node("plan", _plan)
    graph.add_node("calculate", _calculate)
    graph.add_edge(START, "find")
    graph.add_conditional_edges("find", _after_finding)
    graph.add_edge("plan", "calculate")
    graph.add_conditional_edges("calculate", _after_calculating)
    return graph.compile()


GRAPH = _build()
