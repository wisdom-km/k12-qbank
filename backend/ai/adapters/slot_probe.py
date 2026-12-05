"""One short chat-completions ping for a saved slot. The key stays in this file."""

from __future__ import annotations

import httpx

from backend.ai.domain.probe import ProbeFault


def probe_slot(base_url: str, model: str, api_key: str, timeout: float) -> None:
    """Raise ProbeFault. Do not follow redirects or attach the body or the key."""
    base = base_url.strip().rstrip("/")
    if not base or not model or not api_key:
        raise ProbeFault("unconfigured")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
    }
    limit = 5.0 if timeout <= 0 else min(float(timeout), 8.0)
    try:
        response = httpx.post(
            url,
            json=body,
            headers={"Authorization": "Bearer " + api_key},
            timeout=limit,
            trust_env=False,
            follow_redirects=False,
        )
    except httpx.TimeoutException:
        raise ProbeFault("timeout") from None
    except httpx.HTTPError:
        raise ProbeFault("network_error") from None
    if response.status_code in {401, 403}:
        raise ProbeFault("auth_failed")
    if response.is_redirect or response.status_code >= 300:
        raise ProbeFault("network_error")
