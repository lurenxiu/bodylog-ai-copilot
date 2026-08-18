"""Model adapter for the Qwen Anthropic-compatible API."""

from __future__ import annotations

import os

from langchain_anthropic import ChatAnthropic


def create_chat_model() -> ChatAnthropic:
    """Create the chat model from local environment variables."""
    api_key = os.getenv("DASHSCOPE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "DASHSCOPE_API_KEY or ANTHROPIC_API_KEY is required in .env"
        )

    return ChatAnthropic(
        api_key=api_key,
        base_url=os.getenv(
            "ANTHROPIC_BASE_URL",
            "https://dashscope.aliyuncs.com/apps/anthropic",
        ),
        model=os.getenv("MODEL_NAME", "qwen3.7-plus"),
        temperature=0,
        top_p=1.0,
        top_k=0,
        max_tokens=1024,
        # Qwen 3.7 Plus enables thinking by default. The current chat UI expects
        # a plain text final message, and simple BodyLog routing does not need
        # extended reasoning.
        thinking={"type": "disabled"},
    )
