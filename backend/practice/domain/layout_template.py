"""Named paper templates. Saving checks floors, margins, and collisions. No I/O."""

from __future__ import annotations

from dataclasses import dataclass

from backend.kernel.result import Err, Ok
from backend.practice.domain.flow_layout import chrome_of, content_size
from backend.practice.domain.layout_params import LayoutError, LayoutParams, load_layout, parse_layout

BUILTIN_ID = "builtin-default"
BUILTIN_NAME = "系统默认 A4"
_QR_MODULES = 29
_SAFE = 16.0
_TEMPLATE_MIN = {
    "blank_width": 36.0,
    "blank_height": 20.0,
    "mark_inset": 16.0,
    "margin_left": 24.0,
    "margin_right": 24.0,
    "margin_top": 24.0,
    "margin_bottom": 24.0,
}


@dataclass(frozen=True)
class _Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def top(self) -> float:
        return self.y + self.h


@dataclass(frozen=True)
class PaperLayoutTemplate:
    template_id: str
    name: str
    params: LayoutParams
    is_default: bool = False


def builtin_template() -> PaperLayoutTemplate | LayoutError:
    """Read-only fallback. Its parameters are the bundled layout file."""
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return loaded
    return PaperLayoutTemplate(BUILTIN_ID, BUILTIN_NAME, loaded, False)


def validate_template(name: str, raw_params: object) -> Ok[LayoutParams] | Err:
    """Accept a template name and a parameter object, or say which rule failed."""
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 64:
        return Err("validation_failed", "name 长度必须在 1 到 64")
    if not isinstance(raw_params, dict):
        return Err("validation_failed", "params 必须是对象")
    parsed = parse_layout(raw_params)
    if isinstance(parsed, LayoutError):
        return Err("validation_failed", parsed.message)
    blocked = _guards(parsed)
    if blocked is not None:
        return blocked
    return Ok(parsed)


def _guards(params: LayoutParams) -> Err | None:
    for field, floor in _TEMPLATE_MIN.items():
        if float(getattr(params, field)) < floor:
            return Err("validation_failed", field + " 小于下限 " + _text(floor))
    width, height = content_size(params)
    if width < 200:
        return Err("validation_failed", "content_width 小于下限 200")
    needed = params.large_height + params.line_height + params.box_top_gap + params.item_gap
    if height <= needed:
        return Err("validation_failed", "content_height 放不下一道大解答题")
    return _collisions(params)


def _collisions(params: LayoutParams) -> Err | None:
    chrome = chrome_of(params)
    qr = chrome["qr"]
    quiet = params.qr_quiet_modules * params.qr_module
    side = (_QR_MODULES + 2 * params.qr_quiet_modules) * params.qr_module
    code = _Rect(float(qr["x"]) - quiet, float(qr["y"]) - quiet, side, side)  # type: ignore[index]
    header = _Rect(
        params.header_x,
        params.header_y - params.header_font_size,
        16 * params.header_font_size,
        2 * params.header_font_size,
    )
    marks = tuple(_Rect(float(item[0]), float(item[1]), float(item[2]), float(item[3])) for item in chrome["marks"])  # type: ignore[union-attr]
    if not _inside(code, params):
        return Err("validation_failed", "二维码超出页面安全区")
    if not _inside(header, params):
        return Err("validation_failed", "页眉超出页面安全区")
    if any(_hits(code, mark) for mark in marks):
        return Err("validation_failed", "二维码与定位块重叠")
    if any(_hits(header, mark) for mark in marks):
        return Err("validation_failed", "页眉与定位块重叠")
    if _hits(header, code):
        return Err("validation_failed", "页眉与二维码重叠")
    content_w, content_h = content_size(params)
    content = _Rect(params.margin_left, params.margin_bottom, content_w, content_h)
    if _hits(code, content):
        return Err("validation_failed", "二维码与正文区重叠")
    if _hits(header, content):
        return Err("validation_failed", "页眉与正文区重叠")
    return None


def _inside(rect: _Rect, params: LayoutParams) -> bool:
    return (
        rect.x >= _SAFE
        and rect.y >= _SAFE
        and rect.right <= params.page_width - _SAFE
        and rect.top <= params.page_height - _SAFE
    )


def _hits(left: _Rect, right: _Rect) -> bool:
    return left.x < right.right and right.x < left.right and left.y < right.top and right.y < left.top


def _text(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return str(value)
