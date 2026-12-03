"""Unit tests for turning nearest-chunk candidates into search results (no DB, no OpenAI)."""
from services.search_service import Candidate, _merge_text, select_results


def test_merge_text_removes_the_shared_overlap():
    earlier = "the cool thing about elephants is their trunks"
    later = "is their trunks and that is cool"

    assert _merge_text(earlier, later) == "the cool thing about elephants is their trunks and that is cool"


def test_merge_text_without_overlap_joins_both():
    assert _merge_text("first part", "second part") == "first part second part"


def test_merge_text_when_later_is_contained():
    assert _merge_text("a b c d", "c d") == "a b c d"


def test_overlapping_candidates_merge_into_one_result():
    candidates = [
        Candidate(start=0, end=12, text="one two three four", score=0.55),
        Candidate(start=4, end=14, text="three four five", score=0.40),
    ]

    results = select_results(candidates, top_k=5, min_score=0.3)

    assert len(results) == 1
    merged = results[0]
    assert (merged.start, merged.end) == (0, 14)
    assert merged.text == "one two three four five"
    assert merged.score == 0.55


def test_chain_of_overlaps_collapses_to_one():
    # B overlaps A, C overlaps B but not A: everything must end up in one result.
    candidates = [
        Candidate(start=0, end=10, text="a b c", score=0.9),
        Candidate(start=20, end=30, text="g h i", score=0.8),
        Candidate(start=8, end=22, text="c d e f g", score=0.7),
    ]

    results = select_results(candidates, top_k=5, min_score=0.0)

    assert len(results) == 1
    assert (results[0].start, results[0].end) == (0, 30)
    assert results[0].score == 0.9


def test_touching_but_not_overlapping_ranges_stay_separate():
    candidates = [
        Candidate(start=0, end=10, text="a", score=0.9),
        Candidate(start=10, end=20, text="b", score=0.8),
    ]

    assert len(select_results(candidates, top_k=5, min_score=0.0)) == 2


def test_low_scores_are_dropped():
    candidates = [
        Candidate(start=0, end=10, text="relevant", score=0.45),
        Candidate(start=50, end=60, text="unrelated", score=0.12),
    ]

    results = select_results(candidates, top_k=5, min_score=0.3)

    assert [r.text for r in results] == ["relevant"]


def test_nothing_relevant_returns_empty():
    candidates = [Candidate(start=0, end=10, text="x", score=0.1)]

    assert select_results(candidates, top_k=5, min_score=0.3) == []


def test_results_are_sorted_by_score_and_capped_at_top_k():
    candidates = [Candidate(start=i * 100, end=i * 100 + 10, text=str(i), score=s)
                  for i, s in enumerate([0.4, 0.9, 0.6, 0.7])]

    results = select_results(candidates, top_k=2, min_score=0.0)

    assert [r.score for r in results] == [0.9, 0.7]


def test_no_two_results_overlap():
    candidates = [Candidate(start=s, end=s + 15, text=f"t{s}", score=1 - s / 100)
                  for s in range(0, 100, 10)]

    results = select_results(candidates, top_k=10, min_score=0.0)

    for i, a in enumerate(results):
        for b in results[i + 1:]:
            assert a.end <= b.start or b.end <= a.start
