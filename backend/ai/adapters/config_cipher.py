"""AES-256-GCM for institution AI keys. The plaintext never leaves this file in a log."""

from __future__ import annotations

import base64
import os
import secrets
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.ai.domain.slots import ConfigFault

_EPHEMERAL: bytes | None = None
_MISSING = "生产环境未配置 K12_CONFIG_KEY，不能写入新的 API Key。"
_DEV = "开发环境使用进程内临时密钥。重启后已保存的密钥无法解开。"


@dataclass(frozen=True)
class KeyState:
    ready: bool
    mode: str
    message: str
    key: bytes | None


class AesSlotCipher:
    """Reads K12_CONFIG_KEY on each call so a test can change the environment."""

    def status(self) -> KeyState:
        return key_state()

    def encrypt(self, plaintext: str) -> tuple[bytes, bytes]:
        state = key_state()
        if not state.ready or state.key is None:
            raise ConfigFault("config_key_missing")
        nonce = secrets.token_bytes(12)
        token = AESGCM(state.key).encrypt(nonce, plaintext.encode("utf-8"), None)
        return token, nonce

    def decrypt(self, ciphertext: bytes, nonce: bytes) -> str:
        state = key_state()
        if not state.ready or state.key is None:
            raise ConfigFault("config_key_missing")
        try:
            raw = AESGCM(state.key).decrypt(nonce, ciphertext, None)
        except Exception:
            raise ConfigFault("decrypt_failed") from None
        return raw.decode("utf-8")


def key_state() -> KeyState:
    """production without a key stays up and refuses to store a new key."""
    raw = os.environ.get("K12_CONFIG_KEY", "").strip()
    env = os.environ.get("K12_ENV", "").strip() or "development"
    if raw:
        return KeyState(True, "configured", "", parse_key(raw))
    if env == "production":
        return KeyState(False, "missing", _MISSING, None)
    return KeyState(True, "dev_ephemeral", _DEV, _ephemeral())


def parse_key(raw: str) -> bytes:
    """32-byte base64, 64 hex characters, or an HKDF-SHA256 passphrase."""
    text = raw.strip()
    if len(text) == 64 and all(char in "0123456789abcdefABCDEF" for char in text):
        return bytes.fromhex(text)
    decoded = _b64(text)
    if len(decoded) == 32:
        return decoded
    return HKDF(algorithm=SHA256(), length=32, salt=b"k12-config-key", info=b"k12-ai-slot-v1").derive(
        text.encode("utf-8")
    )


def _ephemeral() -> bytes:
    global _EPHEMERAL
    if _EPHEMERAL is None:
        _EPHEMERAL = secrets.token_bytes(32)
    return _EPHEMERAL


def _b64(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except Exception:
        padded = text + ("=" * (-len(text) % 4))
        try:
            return base64.urlsafe_b64decode(padded)
        except Exception:
            return b""
