"""The points a paper is meant to practise, printed in the free space beside the QR code.

No question moves. When a template leaves no room, nothing is printed and the caller can say so.
"""

from __future__ import annotations

from backend.practice.domain.flow_layout import _QR_MODULES, _content, _qr_origin, _wrap
from backend.practice.domain.layout_params import LayoutParams

_LABEL = "要巩固的知识点："
_MIN_WIDTH = 160.0


def heading_rows(names: tuple[str, ...], params: LayoutParams) -> list[list[object]]:
    """Text, x, y, size for each line. A long list ends with how many points there are."""
    if not names:
        return []
    size = params.font_size
    step = size + 4
    floor = _content(params).top + 4
    first = params.header_y - params.header_font_size - 6
    count = int((first - floor) // step) + 1 if first >= floor else 0
    width = _free_width(params, floor)
    if count < 1 or width < _MIN_WIDTH:
        return []
    for kept in range(len(names), 0, -1):
        text = _LABEL + "、".join(names[:kept]) + ("" if kept == len(names) else f"等 {len(names)} 个")
        lines = _wrap(text, width, width, size)
        if len(lines) <= count:
            return [[line, params.header_x, first - index * step, size] for index, line in enumerate(lines)]
    return []


def _free_width(params: LayoutParams, floor: float) -> float:
    right = params.page_width - params.margin_right
    code = _QR_MODULES * params.qr_module
    quiet = params.qr_quiet_modules * params.qr_module
    x, y = _qr_origin(params, code, quiet)
    if y - quiet < params.header_y and y + code + quiet > floor:
        if x <= params.header_x:
            return 0.0
        right = min(right, x - quiet - 8)
    return right - params.header_x
