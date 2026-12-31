"""The sample has dev's mix of questions and never changes by accident (AC-6)."""

import pytest
from app.evaluation.labels import Label
from app.evaluation.tuning_sample import pick_sample, stratum


def label(number: int, program: str = "add(1, 2)", *gold: str) -> Label:
    return Label(
        key=f"dev:page-{number}",
        program=program,
        exe_ans=3.0,
        gold_inds=dict.fromkeys(gold or ("table_1",), ""),
        answer="3",
    )


@pytest.mark.parametrize(
    ("program", "gold", "expected"),
    [
        ("add(1, 2)", ("table_1", "table_2"), (1, "table")),
        ("add(1, 2), divide(#0, 2)", ("text_4",), (2, "text")),
        ("add(1, 2), add(#0, 1), add(#1, 1)", ("text_4", "table_1"), (3, "both")),
        ("add(1, 2), add(#0, 1), add(#1, 1), add(#2, 1)", ("table_1",), (3, "table")),
    ],
)
def test_questions_are_grouped_by_steps_and_source(
    program: str, gold: tuple[str, ...], expected: tuple[int, str]
) -> None:
    assert stratum(label(0, program, *gold)) == expected


def test_groups_keep_their_share() -> None:
    labels = [label(i) for i in range(60)]
    labels += [label(i, "add(1, 2), add(#0, 1)", "text_1") for i in range(60, 90)]
    labels += [label(i, "add(1, 2), add(#0, 1), add(#1, 1)") for i in range(90, 100)]

    numbers = [int(key.removeprefix("dev:page-")) for key in pick_sample(labels, 10)]

    assert sum(number < 60 for number in numbers) == 6
    assert sum(60 <= number < 90 for number in numbers) == 3
    assert sum(number >= 90 for number in numbers) == 1


def test_size_is_exact_when_the_shares_are_not_whole() -> None:
    labels = [label(i) for i in range(5)]
    labels += [label(i, "add(1, 2)", "text_1") for i in range(5, 10)]
    labels += [label(i, "add(1, 2)", "text_1", "table_1") for i in range(10, 15)]

    sample = pick_sample(labels, 4)

    assert len(sample) == len(set(sample)) == 4


def test_order_of_the_labels_does_not_matter() -> None:
    labels = [label(i) for i in range(50)]

    assert pick_sample(labels, 10) == pick_sample(labels[::-1], 10)
