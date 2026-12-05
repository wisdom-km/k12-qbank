"""One short chat-completions ping. The key and the response body stay here."""

from __future__ import annotations

import os

import httpx

from backend.ai.domain.probe import ProbeFault


def live_probe() -> None:
    """Raise ProbeFault. Do not attach the response body or the key to it."""
    base = os.environ.get("K12_AI_BASE_URL", "").strip().rstrip("/")
    model = os.environ.get("K12_AI_MODEL", "").strip()
    key = os.environ.get("K12_AI_API_KEY", "").strip()
    if not base or not model or not key:
        raise ProbeFault("unconfigured")
    if base.endswith("/chat/completions"):
        url = base
    else:
        url = base + "/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
    }
    try:
        response = httpx.post(
            url,
            json=body,
            headers={"Authorization": "Bearer " + key},
            timeout=5.0,
            trust_env=False,
        )
    except httpx.TimeoutException:
        raise ProbeFault("timeout") from None
    except httpx.HTTPError:
        raise ProbeFault("network_error") from None
    if response.status_code in {401, 403}:
        raise ProbeFault("auth_failed")
    if response.status_code >= 400:
        raise ProbeFault("network_error")
