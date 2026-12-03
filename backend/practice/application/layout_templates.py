"""Named template use cases. Issued papers are not read or rewritten here."""

from __future__ import annotations

import uuid

from backend.kernel.result import Err, Ok
from backend.practice.domain.layout_params import LayoutError, LayoutParams, layout_mapping, load_layout
from backend.practice.domain.layout_template import (
    BUILTIN_ID,
    BUILTIN_NAME,
    PaperLayoutTemplate,
    validate_template,
)


def list_templates(templates: object) -> Ok[tuple[dict[str, object], ...]] | Err:
    """Built-in fallback plus saved rows. The fallback is default only when none is saved as default."""
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return Err("layout_invalid", loaded.message)
    saved = tuple(templates.list_all())  # type: ignore[attr-defined]
    has_default = any(row.is_default for row in saved)
    rows = [_public(PaperLayoutTemplate(BUILTIN_ID, BUILTIN_NAME, loaded, not has_default))]
    rows.extend(_public(row) for row in saved)
    return Ok(tuple(rows))


def create_template(
    name: str,
    raw_params: object,
    is_default: bool,
    updated_by: str,
    templates: object,
) -> Ok[PaperLayoutTemplate] | Err:
    checked = validate_template(name, raw_params)
    if isinstance(checked, Err):
        return checked
    row = PaperLayoutTemplate("tpl-" + uuid.uuid4().hex[:12], name.strip(), checked.value, is_default)
    templates.save(row, updated_by)  # type: ignore[attr-defined]
    return Ok(row)


def update_template(
    template_id: str,
    name: str,
    raw_params: object,
    is_default: bool,
    updated_by: str,
    templates: object,
) -> Ok[PaperLayoutTemplate] | Err:
    if template_id == BUILTIN_ID:
        return Err("validation_failed", "builtin-default 不能修改")
    if templates.get(template_id) is None:  # type: ignore[attr-defined]
        return Err("not_found", "the layout template does not exist")
    checked = validate_template(name, raw_params)
    if isinstance(checked, Err):
        return checked
    row = PaperLayoutTemplate(template_id, name.strip(), checked.value, is_default)
    templates.save(row, updated_by)  # type: ignore[attr-defined]
    return Ok(row)


def make_default(template_id: str, updated_by: str, templates: object) -> Ok[str] | Err:
    if template_id != BUILTIN_ID and templates.get(template_id) is None:  # type: ignore[attr-defined]
        return Err("not_found", "the layout template does not exist")
    if not templates.set_default(template_id, updated_by):  # type: ignore[attr-defined]
        return Err("not_found", "the layout template does not exist")
    return Ok(template_id)


def remove_template(template_id: str, templates: object) -> Ok[str] | Err:
    if template_id == BUILTIN_ID:
        return Err("default_template_protected", "系统默认模板不能删除")
    found = templates.get(template_id)  # type: ignore[attr-defined]
    if found is None:
        return Err("not_found", "the layout template does not exist")
    if found.is_default:
        return Err("default_template_protected", "当前默认模板不能删除")
    if not templates.delete(template_id):  # type: ignore[attr-defined]
        return Err("not_found", "the layout template does not exist")
    return Ok(template_id)


def effective_layout(template_id: str | None, templates: object | None) -> Ok[LayoutParams] | Err:
    """Resolve the parameters for one new paper. An issued paper is not consulted."""
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return Err("layout_invalid", loaded.message)
    chosen = (template_id or "").strip()
    if chosen and chosen != BUILTIN_ID:
        if templates is None:
            return Err("not_found", "the layout template does not exist")
        found = templates.get(chosen)  # type: ignore[attr-defined]
        if found is None:
            return Err("not_found", "the layout template does not exist")
        return Ok(found.params)
    if not chosen and templates is not None:
        default = templates.get_default()  # type: ignore[attr-defined]
        if default is not None:
            return Ok(default.params)
    return Ok(loaded)


def _public(row: PaperLayoutTemplate) -> dict[str, object]:
    return {
        "template_id": row.template_id,
        "name": row.name,
        "is_default": row.is_default,
        "params": layout_mapping(row.params),
    }
