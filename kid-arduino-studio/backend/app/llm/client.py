"""
Unified cloud LLM client wrapping LiteLLM with centralized key resolution,
token tracking, max_token caps, and uniform error handling.
"""

import os
import logging
from typing import Dict, Any, List, Optional, Tuple, Iterator

from app.config import get_api_key_for_model


def _litellm_completion(**kwargs):
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm
    litellm.drop_params = True
    return litellm.completion(**kwargs)


logger = logging.getLogger("kid-arduino-studio.llm")


def estimate_tokens(text: str) -> int:
    """Fallback token estimation when provider doesn't report usage."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def call_llm(
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 2500,
    response_format: Optional[Dict[str, str]] = None,
    api_key: Optional[str] = None,
    timeout: float = 60.0,
) -> Tuple[str, int, int, int]:
    """
    Synchronous cloud LLM call.
    Returns: (content, prompt_tokens, completion_tokens, total_tokens)
    """
    if not model or model.startswith("ollama/") or model.startswith("ollama_chat/") or model == "local":
        raise RuntimeError("Aktif bir bulut yapay zeka modeli seçili değil. Lütfen Sistem Yönetimi ekranından bir model seçin.")

    resolved_key = api_key or get_api_key_for_model(model)
    if not resolved_key:
        raise RuntimeError(
            f"Seçilen model ('{model}') için API anahtarı bulunamadı. Lütfen Sistem Yönetimi ekranından ilgili sağlayıcının API anahtarını girin."
        )

    call_kwargs: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "api_key": resolved_key,
        "timeout": timeout,
    }
    if response_format:
        call_kwargs["response_format"] = response_format

    resp = _litellm_completion(**call_kwargs)
    content = resp.choices[0].message.content or ""

    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    if hasattr(resp, "usage") and resp.usage:
        prompt_tokens = getattr(resp.usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(resp.usage, "completion_tokens", 0) or 0
        total_tokens = getattr(resp.usage, "total_tokens", 0) or (prompt_tokens + completion_tokens)
    else:
        prompt_tokens = estimate_tokens(str(messages))
        completion_tokens = estimate_tokens(content)
        total_tokens = prompt_tokens + completion_tokens

    return content, prompt_tokens, completion_tokens, total_tokens


def stream_llm(
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 2500,
    api_key: Optional[str] = None,
    timeout: float = 120.0,
) -> Iterator[str]:
    """
    Streaming cloud LLM call yielding string deltas.
    """
    if not model or model.startswith("ollama/") or model.startswith("ollama_chat/") or model == "local":
        raise RuntimeError("Aktif bir bulut yapay zeka modeli seçili değil. Lütfen Sistem Yönetimi ekranından bir model seçin.")

    resolved_key = api_key or get_api_key_for_model(model)
    if not resolved_key:
        raise RuntimeError(
            f"Seçilen model ('{model}') için API anahtarı bulunamadı. Lütfen Sistem Yönetimi ekranından ilgili sağlayıcının API anahtarını girin."
        )

    stream_resp = _litellm_completion(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=resolved_key,
        stream=True,
        timeout=timeout,
    )
    for chunk_obj in stream_resp:
        if chunk_obj.choices and chunk_obj.choices[0].delta:
            delta = chunk_obj.choices[0].delta.content or ""
            if delta:
                yield delta
