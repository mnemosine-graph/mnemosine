from __future__ import annotations

from dataclasses import dataclass

import tiktoken


@dataclass
class Chunk:
    """A text chunk with its position in the original document."""

    text: str
    offset: int
    index: int


def chunk_text(
    text: str,
    chunk_size: int = 600,
    overlap: int = 60,
    encoding_name: str = "cl100k_base",
) -> list[Chunk]:
    """Split text into overlapping token-based chunks.

    Args:
        text: The input text to chunk.
        chunk_size: Maximum number of tokens per chunk.
        overlap: Number of tokens to repeat from the previous chunk.
        encoding_name: tiktoken encoding name.

    Returns:
        List of Chunk objects with text, offset, and index.
    """
    enc = tiktoken.get_encoding(encoding_name)
    tokens = enc.encode(text)

    if len(tokens) <= chunk_size:
        return [Chunk(text=text, offset=0, index=0)]

    step = chunk_size - overlap
    chunks: list[Chunk] = []
    idx = 0
    i = 0

    while i < len(tokens):
        chunk_tokens = tokens[i : i + chunk_size]
        chunk_str = enc.decode(chunk_tokens)
        prefix = enc.decode(tokens[:i])
        offset = len(prefix)
        chunks.append(Chunk(text=chunk_str, offset=offset, index=idx))
        i += step
        idx += 1

    return chunks
