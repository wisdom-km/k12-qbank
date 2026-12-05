"""One chat completion for a text slot. The key stays in this file."""

from __future__ import annotations

import httpx


class TextCompleteError(Exception):
    """A mapped completion refusal. The message is the code and nothing else."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def post_completion(
    base_url: str,
    model: str,
    api_key: str,
    timeout: float,
    messages: list[dict[str, str]],
) -> str:
    """Return the assistant text. Do not follow redirects or read the environment proxy."""
    base = base_url.strip().rstrip("/")
    if not base or not model or not api_key:
        raise TextCompleteError("unconfigured")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    limit = 30.0 if timeout <= 0 else min(float(timeout), 60.0)
    try:
        response = httpx.post(
            url,
            json={"model": model, "messages": messages},
            headers={"Authorization": "Bearer " + api_key},
            timeout=limit,
            trust_env=False,
            follow_redirects=False,
        )
    except httpx.TimeoutException:
        raise TextCompleteError("timeout") from None
    except httpx.HTTPError:
        raise TextCompleteError("network") from None
    if response.is_redirect or response.status_code >= 300:
        raise TextCompleteError("network")
    try:
        payload = response.json()
    except Exception:
        raise TextCompleteError("model_output_invalid") from None
    return _content(payload)


def _content(payload: object) -> str:
    if not isinstance(payload, dict):
        raise TextCompleteError("model_output_invalid")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise TextCompleteError("model_output_invalid")
    message = choices[0].get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise TextCompleteError("model_output_invalid")
    return str(message["content"])
