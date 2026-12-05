"""Roster spreadsheet download and one-transaction import."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.guard import signed_in
from backend.identity.application.roster_import import import_roster
from backend.identity.application.roster_sheet import SheetFault, file_from_multipart, template_bytes
from backend.kernel.result import Err, Ok

_OVERHEAD = 2_200_000


def register_import(app: FastAPI) -> None:
    @app.get("/api/students/import/template")
    def template(request: Request, format: str = "xlsx") -> Response:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        try:
            payload, name, media = template_bytes(format)
        except SheetFault as exc:
            return error_response(request.state.request_id, Err("validation_failed", exc.message))
        return Response(
            content=payload,
            media_type=media,
            headers={"Content-Disposition": 'attachment; filename="' + name + '"'},
        )

    @app.post("/api/students/import")
    async def students_import(request: Request, dry_run: int = 1) -> JSONResponse:
        payload, filename, failed = await _payload(request)
        if failed is not None:
            return error_response(request.state.request_id, failed)

        def work(db: object) -> Ok[object] | Err:
            return import_roster(
                db,
                request.state.actor,
                payload,
                filename,
                dry_run != 0,
                request.app.state.deps,
                request.state.request_id,
            )

        result = run_use(request, work)
        if isinstance(result, Err) and result.message in {"文件超过 2 MB", "解压后的表格过大"}:
            return error_response(request.state.request_id, result, status=413)
        if isinstance(result, Ok) and dry_run == 0 and result.value.get("errors"):  # type: ignore[union-attr]
            return JSONResponse(status_code=422, content=result.value)  # type: ignore[arg-type]
        return _json(request, result)


async def _payload(request: Request) -> tuple[bytes, str, Err | None]:
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            if int(raw_length) > _OVERHEAD:
                return b"", "", Err("payload_too_large", "文件超过 2 MB")
        except ValueError:
            return b"", "", Err("validation_failed", "validation_failed")
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        try:
            payload, filename = file_from_multipart(content_type, await request.body())
        except SheetFault as exc:
            return b"", "", Err("validation_failed", exc.message)
        return payload, filename, None
    payload = await request.body()
    hinted = request.headers.get("x-filename", "")
    if hinted:
        filename = hinted
    elif payload[:2] == b"PK":
        filename = "roster.xlsx"
    else:
        filename = "roster.csv"
    return payload, filename, None


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]
