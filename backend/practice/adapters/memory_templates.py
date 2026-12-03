"""In-memory named paper templates. The built-in fallback is not stored."""

from __future__ import annotations

from dataclasses import replace

from backend.practice.domain.layout_template import BUILTIN_ID, PaperLayoutTemplate


class MemoryLayoutTemplates:
    def __init__(self) -> None:
        self._rows: dict[str, PaperLayoutTemplate] = {}

    def list_all(self) -> tuple[PaperLayoutTemplate, ...]:
        return tuple(self._rows[key] for key in sorted(self._rows))

    def get(self, template_id: str) -> PaperLayoutTemplate | None:
        return self._rows.get(template_id)

    def get_default(self) -> PaperLayoutTemplate | None:
        for row in self._rows.values():
            if row.is_default:
                return row
        return None

    def save(self, template: PaperLayoutTemplate, updated_by: str) -> None:
        del updated_by
        rows = dict(self._rows)
        if template.is_default:
            for key, row in list(rows.items()):
                if row.is_default and key != template.template_id:
                    rows[key] = replace(row, is_default=False)
        rows[template.template_id] = template
        self._rows = rows

    def set_default(self, template_id: str, updated_by: str) -> bool:
        del updated_by
        if template_id == BUILTIN_ID:
            self._rows = {key: replace(row, is_default=False) for key, row in self._rows.items()}
            return True
        if template_id not in self._rows:
            return False
        self._rows = {
            key: replace(row, is_default=key == template_id) for key, row in self._rows.items()
        }
        return True

    def delete(self, template_id: str) -> bool:
        return self._rows.pop(template_id, None) is not None
