from __future__ import annotations

import json
from typing import Any, TypeVar

from pydantic import BaseModel

from hunt.config import get_settings

T = TypeVar("T", bound=BaseModel)


def llm_available() -> bool:
    return bool(get_settings().openai_api_key)


def _chat():
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model="gpt-4o-mini",
        api_key=get_settings().openai_api_key,
        temperature=0,
        timeout=20,
        max_retries=1,
    )


def extract_model(system: str, user: str, model: type[T]) -> T | None:
    if not llm_available():
        return None
    try:
        structured = _chat().with_structured_output(model)
        result = structured.invoke(
            [
                ("system", system),
                ("user", user[:14000]),
            ]
        )
        if isinstance(result, model):
            return result
        if isinstance(result, dict):
            return model.model_validate(result)
    except Exception:
        return None
    return None


def structured_extract(system: str, user: str, schema_hint: str) -> dict[str, Any] | None:
    if not llm_available():
        return None
    try:
        msg = _chat().invoke(
            [
                ("system", system + " Reply with JSON only. Schema: " + schema_hint),
                ("user", user[:12000]),
            ]
        )
        text = msg.content if isinstance(msg.content, str) else str(msg.content)
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
    except Exception:
        return None
    return None


def embed_texts(texts: list[str]) -> list[list[float]] | None:
    if not llm_available() or not texts:
        return None
    try:
        from langchain_openai import OpenAIEmbeddings

        emb = OpenAIEmbeddings(model="text-embedding-3-small", api_key=get_settings().openai_api_key)
        return emb.embed_documents(texts)
    except Exception:
        return None
