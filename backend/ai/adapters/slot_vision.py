"""Pick the vision model per call. A saved slot wins over the process fallback."""

from __future__ import annotations

from backend.ai.adapters.volcengine_model import VolcengineModel
from backend.ai.application.slots import resolve
from backend.ai.domain.records import JudgeAsk, JudgeResult, TranscribeAsk, TranscribeResult


class SlotVision:
    def __init__(self, slots: object, cipher: object, fallback: object, factory: object | None = None) -> None:
        self._slots = slots
        self._cipher = cipher
        self._fallback = fallback
        self._factory = factory or _volcengine

    def transcribe(
        self,
        image: bytes,
        items: tuple[TranscribeAsk, ...],
        item_crops: dict[int, bytes] | None = None,
    ) -> TranscribeResult:
        model = self._pick()
        if item_crops:
            return model.transcribe(image, items, item_crops)  # type: ignore[no-any-return]
        return model.transcribe(image, items)  # type: ignore[no-any-return]

    def judge(self, items: tuple[JudgeAsk, ...]) -> JudgeResult:
        return self._pick().judge(items)  # type: ignore[no-any-return]

    def channel_kind(self) -> str:
        """web_slot, env, or unconfigured. The key stays inside the adapter."""
        resolved = resolve(self._slots, self._cipher, "vision_grading")
        if resolved is None:
            return "unconfigured"
        if resolved.source == "db":
            return "web_slot"
        return "env"

    def describe(self) -> tuple[str, str] | None:
        """Provider and model of the saved slot. None when the environment decides."""
        resolved = resolve(self._slots, self._cipher, "vision_grading")
        if resolved is None or resolved.source != "db":
            return None
        return str(resolved.provider), str(resolved.model_name)

    def _pick(self) -> object:
        resolved = resolve(self._slots, self._cipher, "vision_grading")
        if resolved is None or resolved.source != "db":
            return self._fallback
        return self._factory(  # type: ignore[operator]
            resolved.base_url,
            resolved.model_name,
            resolved.api_key,
            float(resolved.timeout_sec),
            resolved.provider == "volcengine",
        )


def _volcengine(base_url: str, model: str, api_key: str, timeout: float, include_thinking: bool) -> VolcengineModel:
    return VolcengineModel(base_url, model, api_key, timeout, include_thinking=include_thinking)
