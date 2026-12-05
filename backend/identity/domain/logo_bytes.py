"""Logo bytes. SVG is refused so a stored file cannot run as markup."""

from __future__ import annotations

MAX_LOGO_BYTES = 512 * 1024
_ALLOWED = frozenset({"image/png", "image/jpeg", "image/webp"})


def sniff_logo(data: bytes, declared: str) -> str | None:
    """Return the mime to store, or None when the body is not a real allowed image."""
    if not isinstance(data, (bytes, bytearray)):
        return None
    blob = bytes(data)
    if not blob or len(blob) > MAX_LOGO_BYTES:
        return None
    kind = _kind(blob)
    header = declared.split(";", 1)[0].strip().lower()
    if kind is None or header not in _ALLOWED or header != kind:
        return None
    return kind


def _kind(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None
