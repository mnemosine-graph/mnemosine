from __future__ import annotations

from mnemosine.ingestion.chunker import Chunk, chunk_text


def test_short_text_is_single_chunk() -> None:
    chunks: list[Chunk] = chunk_text("Hello world", chunk_size=600, overlap=60)
    assert len(chunks) == 1
    assert chunks[0].text == "Hello world"
    assert chunks[0].offset == 0


def test_long_text_produces_multiple_chunks() -> None:
    text = "word " * 300
    chunks = chunk_text(text, chunk_size=100, overlap=10)
    assert len(chunks) >= 2


def test_chunks_have_correct_offsets() -> None:
    text = "a " * 200
    chunks = chunk_text(text, chunk_size=100, overlap=10)
    assert chunks[0].offset == 0
    assert chunks[1].offset > 0


def test_overlap_produces_earlier_start() -> None:
    text = "token " * 200
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    assert len(chunks) >= 2
    # each chunk after the first starts before the end of the previous
    for i in range(1, len(chunks)):
        assert chunks[i].offset < chunks[i - 1].offset + len(chunks[i - 1].text)
