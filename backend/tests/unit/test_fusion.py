"""Reciprocal Rank Fusion, against scores worked out by hand (AC-2)."""

from app.retrieval.fusion import fuse


def test_worked_example() -> None:
    fused = fuse([["a", "b", "c"], ["c", "a", "d"]])

    assert [unit for unit, _ in fused] == ["a", "c", "b", "d"]
    assert dict(fused) == {
        "a": 1 / 61 + 1 / 62,
        "c": 1 / 63 + 1 / 61,
        "b": 1 / 62,
        "d": 1 / 63,
    }


def test_two_good_places_beat_one_best_place() -> None:
    fused = fuse([["single", "both"], ["other", "both"]])
    assert fused[0][0] == "both"


def test_equal_scores_have_a_fixed_order() -> None:
    one = fuse([["y", "x"], ["x", "y"]])
    assert [unit for unit, _ in one] == ["x", "y"]
    assert one == fuse([["x", "y"], ["y", "x"]])
    votes = [["p", "q", "r"], ["q", "r", "p"], ["r", "p", "q"]]  # three sums in another order
    assert [unit for unit, _ in fuse(votes)] == ["p", "q", "r"]


def test_empty_rankings() -> None:
    assert fuse([[], []]) == []
    assert fuse([[], ["a"]]) == [("a", 1 / 61)]
