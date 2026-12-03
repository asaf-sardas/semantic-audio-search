from chunker import chunker


def seg(start, end, text):
    return {"start": start, "end": end, "text": text}


def words(n, end="."):
    return " ".join(["word"] * (n - 1) + [f"word{end}"])


def test_chunk_ends_at_sentence_boundary_once_min_words_reached():
    segments = [
        seg(0, 3, words(8, end=",")),   # 8 words, no boundary
        seg(3, 6, words(8)),            # 16 words total, ends with '.'
        seg(6, 9, words(5)),
    ]

    chunks = chunker(segments, min_words=15, max_words=75, max_time_sec=45, overlap_segments=0)

    assert chunks[0] == {"start": 0, "end": 6, "text": f"{words(8, end=',')} {words(8)}"}
    assert chunks[1]["start"] == 6


def test_no_cut_before_min_words_even_at_a_period():
    segments = [seg(0, 2, words(5)), seg(2, 4, words(5)), seg(4, 6, words(10))]

    chunks = chunker(segments, min_words=15, max_words=75, max_time_sec=45, overlap_segments=0)

    assert len(chunks) == 1
    assert (chunks[0]["start"], chunks[0]["end"]) == (0, 6)


def test_max_words_forces_a_cut_without_punctuation():
    segments = [seg(i, i + 1, words(10, end="")) for i in range(5)]

    chunks = chunker(segments, min_words=15, max_words=20, max_time_sec=999, overlap_segments=0)

    assert [c["end"] for c in chunks] == [2, 4, 5]


def test_max_time_forces_a_cut():
    segments = [seg(0, 30, "short one"), seg(30, 50, "another short one")]

    chunks = chunker(segments, min_words=15, max_words=75, max_time_sec=45, overlap_segments=0)

    assert (chunks[0]["start"], chunks[0]["end"]) == (0, 50)


def test_overlap_repeats_last_segments_in_next_chunk():
    segments = [seg(0, 2, words(8)), seg(2, 4, words(8)), seg(4, 6, words(8)), seg(6, 8, words(8))]

    chunks = chunker(segments, min_words=15, max_words=75, max_time_sec=45, overlap_segments=1)

    # chunk 1 = seg0+seg1; chunk 2 starts again at seg1 (the overlap).
    assert (chunks[0]["start"], chunks[0]["end"]) == (0, 4)
    assert chunks[1]["start"] == 2


def test_empty_segments_are_skipped():
    segments = [seg(0, 1, "   "), seg(1, 2, ""), seg(2, 3, "hello there.")]

    chunks = chunker(segments, min_words=1, max_words=75, max_time_sec=45, overlap_segments=0)

    assert chunks == [{"start": 2, "end": 3, "text": "hello there."}]


def test_last_partial_chunk_is_kept():
    segments = [seg(0, 2, words(16)), seg(2, 3, "a short tail")]

    chunks = chunker(segments, min_words=15, max_words=75, max_time_sec=45, overlap_segments=0)

    assert chunks[-1] == {"start": 2, "end": 3, "text": "a short tail"}


def test_no_segments_gives_no_chunks():
    assert chunker([]) == []
