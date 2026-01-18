from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

from openai import OpenAI


class OpenAIJSONError(RuntimeError):
    pass


def _require_api_key() -> None:
    # OpenAI SDK will also look for OPENAI_API_KEY, but we raise a clearer error early.
    if not os.getenv("OPENAI_API_KEY"):
        raise OpenAIJSONError(
            "Missing OPENAI_API_KEY env var. Set it before running the LLM-as-judge steps."
        )


def call_json_schema(
    *,
    system_prompt: str,
    user_prompt: str,
    json_schema: Dict[str, Any],
    model: str = "gpt-4.1-mini",
    temperature: float = 0.0,
    max_output_tokens: int = 16000,
    client: Optional[OpenAI] = None,
) -> Dict[str, Any]:
    """
    Call OpenAI Responses API forcing JSON Schema output.

    Returns a parsed JSON object (dict).
    """
    _require_api_key()
    client = client or OpenAI()

    # Payload shape differs between SDK versions:
    # - Some expect `text={"format": {"type":"json_schema","name":...,"schema":...,"strict":...}}`
    # - Others accept `response_format={"type":"json_schema","json_schema":{"name":...,"schema":...,"strict":...}}`
    text_format_payload: Dict[str, Any] = {
        "type": "json_schema",
        "name": "structured_output",
        "schema": json_schema,
        "strict": True,
    }
    response_format_payload: Dict[str, Any] = {
        "type": "json_schema",
        "json_schema": {
            "name": "structured_output",
            "schema": json_schema,
            "strict": True,
        },
    }

    # OpenAI Python SDK has had multiple call signatures across versions.
    # Prefer Responses API with `text={"format": ...}`; fall back to `response_format=...`.
    def _create_with_text_format() -> Any:
        return client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_output_tokens=max_output_tokens,
            text={"format": text_format_payload},
        )

    def _create_with_response_format() -> Any:
        return client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_output_tokens=max_output_tokens,
            response_format=response_format_payload,
        )

    # Try preferred format first.
    try:
        resp = _create_with_text_format()
    except TypeError:
        resp = _create_with_response_format()

    # Some models reject sampling params like `temperature` entirely. Retry without them if needed.
    # We only add temperature when it's non-default AND the model supports it.
    if temperature not in (0.0, 0, None):
        try:
            resp = client.responses.create(
                model=model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                text={"format": text_format_payload},
            )
        except Exception:
            # Keep the response from the no-temperature request.
            pass

    def _extract_response_text(r: Any) -> str:
        # 1) Convenience field (not always present / populated)
        t = (getattr(r, "output_text", None) or "").strip()
        if t:
            return t

        # 2) Walk the structured response
        try:
            for item in getattr(r, "output", []) or []:
                for c in getattr(item, "content", []) or []:
                    ct = (getattr(c, "text", None) or "").strip()
                    if ct:
                        return ct
        except Exception:
            pass

        # 3) Debug dump
        try:
            dumped = r.model_dump()  # pydantic v2
        except Exception:
            try:
                dumped = r.dict()  # older
            except Exception:
                dumped = None

        raise OpenAIJSONError(
            "OpenAI returned empty output_text and no content.text found. "
            f"Raw response dump (truncated): {str(dumped)[:2000]}"
        )

    text = _extract_response_text(resp)

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise OpenAIJSONError(f"Failed to parse JSON from OpenAI output: {e}\nRaw: {text}") from e


