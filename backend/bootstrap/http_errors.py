"""HTTP error bodies. Login failures stay generic."""

from __future__ import annotations

from fastapi.responses import JSONResponse

from backend.identity.application.run import execute
from backend.kernel.result import Err, Ok

_STATUS = {
    "invalid_credentials": 401,
    "unauthenticated": 401,
    "permission_denied": 403,
    "unauthorized": 403,
    "csrf": 403,
    "password_change_required": 403,
    "account_locked": 429,
    "ip_throttled": 429,
    "validation_failed": 400,
    "base_url_rejected": 400,
    "config_key_missing": 409,
    "weak_password": 400,
    "current_password_wrong": 400,
    "not_found": 404,
    "snapshot_not_found": 404,
    "paper_not_found": 404,
    "file_missing": 404,
    "username_taken": 409,
    "external_id_taken": 409,
    "slot_conflict": 409,
    "already_granted": 409,
    "not_granted": 409,
    "payload_too_large": 413,
    "too_large": 413,
    "no_active_publication": 409,
    "default_template_protected": 409,
    "not_image": 400,
    "page_out_of_range": 400,
    "qr_mismatch": 409,
    "page_already_received": 409,
    "intake_ownership_conflict": 409,
    "intake_photo_required": 409,
    "file_purpose_conflict": 409,
    "ai_run_in_progress": 409,
    "ai_daily_limit": 429,
    "formula_unsupported": 409,
    "formula_unstructured": 409,
    "formula_too_wide": 409,
    "cannot_adopt_unsure": 409,
    "suggestion_stale": 409,
    "suggestion_required": 409,
    "decision_conflict": 409,
    "evidence_changed": 409,
    "batch_preview_required": 409,
    "batch_preview_changed": 409,
    "batch_intent_conflict": 409,
    "student_create_conflict": 409,
    "conflict": 409,
    "import_preview_required": 409,
    "import_preview_changed": 409,
    "decision_needs_recheck": 409,
    "report_has_pending_recheck": 409,
    "same_question_not_verification": 409,
    "independent_verification_required": 409,
    "invalid_action": 409,
    "mistake_changed": 409,
    "invalid_verdict": 409,
    "note_too_long": 409,
    "paper_in_use": 409,
    "confirmations_retired": 410,
    "intake_archived": 410,
    "text_slot_unconfigured": 409,
    "model_output_invalid": 409,
    "share_locked": 429,
    "share_unavailable": 410,
    "passcode_rejected": 400,
    "knowledge_cycle_detected": 409,
    "pack_preview_required": 409,
    "pack_preview_changed": 409,
    "referenced": 409,
    "invalid_role": 409,
    "classroom_evidence_required": 409,
}
_GENERIC = {"invalid_credentials", "unauthenticated"}


def error_response(request_id: str, err: Err, status: int | None = None) -> JSONResponse:
    status = _STATUS.get(err.code, 409) if status is None else status
    if err.code in _GENERIC:
        code, message = "unauthenticated", "sign in"
    else:
        code, message = err.code, err.message
    content: dict[str, object] = {"code": code, "message": message, "request_id": request_id}
    for key, value in (err.extra or {}).items():
        if key not in content:
            content[key] = value
    return JSONResponse(status_code=status, content=content)


def run_use(request: object, work: object) -> Ok[object] | Err:
    deps = request.app.state.deps  # type: ignore[attr-defined]
    opener = request.app.state.opener  # type: ignore[attr-defined]
    request_id = request.state.request_id  # type: ignore[attr-defined]
    return execute(opener, work, deps.logger, request_id)  # type: ignore[arg-type]
