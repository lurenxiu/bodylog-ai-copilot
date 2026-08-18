"""Small, auditable retrieval baseline for lifestyle knowledge cards."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    title: str
    context_tags: list[str]
    content: str = Field(min_length=1)
    source_name: str
    source_url: str
    reviewed_at: str


def default_knowledge_directory() -> Path:
    return Path(__file__).resolve().parents[4] / "knowledge_base" / "lifestyle"


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        raise ValueError("Knowledge document must start with frontmatter")
    _, raw_metadata, content = text.split("---", 2)
    metadata: dict[str, str] = {}
    for line in raw_metadata.strip().splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            raise ValueError(f"Invalid metadata line: {line}")
        metadata[key.strip()] = value.strip()
    return metadata, content.strip()


def load_knowledge_chunks(
    directory: Path | None = None,
) -> list[KnowledgeChunk]:
    knowledge_directory = directory or default_knowledge_directory()
    chunks: list[KnowledgeChunk] = []
    for path in sorted(knowledge_directory.glob("*.md")):
        metadata, content = _parse_frontmatter(path.read_text(encoding="utf-8"))
        chunks.append(
            KnowledgeChunk(
                chunk_id=metadata["id"],
                title=metadata["title"],
                context_tags=[
                    tag.strip()
                    for tag in metadata["context_tags"].split(",")
                    if tag.strip()
                ],
                content=content,
                source_name=metadata["source_name"],
                source_url=metadata["source_url"],
                reviewed_at=metadata["reviewed_at"],
            )
        )
    return chunks


def retrieve_lifestyle_knowledge(
    context_tags: list[str],
    *,
    top_k: int = 2,
    directory: Path | None = None,
) -> list[KnowledgeChunk]:
    """Rank reviewed chunks by exact canonical context-tag overlap."""
    requested = set(context_tags)
    scored: list[tuple[int, str, KnowledgeChunk]] = []
    for chunk in load_knowledge_chunks(directory):
        if "__rules__" in chunk.context_tags:
            continue
        score = len(requested.intersection(chunk.context_tags))
        if score:
            scored.append((score, chunk.chunk_id, chunk))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:top_k]]
