"""Roster spreadsheet. The standard library only. No openpyxl and no pandas."""

from __future__ import annotations

import csv
import io
import zipfile
from xml.etree import ElementTree

HEADERS = ("学号", "姓名", "当前年级", "班级", "入学日期", "报读学科", "任课老师账号")
EXAMPLES = (
    ("", "示例甲", "六年级", "1班", "2024-09-01", "数学,英语", ""),
    ("202406001", "示例乙", "7", "2班", "2023-09-01", "math,english", "teacher-demo"),
)
_MAX_BYTES = 2 * 1024 * 1024
_MAX_XML = 8 * 1024 * 1024
_MAX_ROWS = 2000
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


class SheetFault(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def file_from_multipart(content_type: str, body: bytes) -> tuple[bytes, str]:
    """Read the file part with the standard library. No python-multipart."""
    payload, filename, _fields = multipart_parts(content_type, body)
    return payload, filename


def multipart_parts(content_type: str, body: bytes) -> tuple[bytes, str, dict[str, str]]:
    """Read the file part and the text fields. No python-multipart."""
    boundary = _boundary(content_type)
    if boundary == "":
        raise SheetFault("缺少文件")
    token = b"--" + boundary.encode("latin-1", "replace")
    payload = b""
    filename = ""
    found = False
    fields: dict[str, str] = {}
    for part in body.split(token):
        chunk = part[2:] if part.startswith(b"\r\n") else part
        if chunk.startswith(b"--") or chunk == b"":
            continue
        header, sep, data = chunk.partition(b"\r\n\r\n")
        if sep == b"":
            header, sep, data = chunk.partition(b"\n\n")
        if sep == b"":
            continue
        if data.endswith(b"\r\n"):
            data = data[:-2]
        elif data.endswith(b"\n"):
            data = data[:-1]
        text = header.decode("latin-1", "replace")
        name = _part_name(text)
        if name == "file":
            payload = data
            filename = _filename(text)
            found = True
        elif name:
            fields[name] = data.decode("utf-8", "replace")
    if not found:
        raise SheetFault("缺少文件")
    return payload, filename, fields


def _boundary(content_type: str) -> str:
    marker = "boundary="
    index = content_type.lower().find(marker)
    if index < 0:
        return ""
    raw = content_type[index + len(marker):].strip()
    if raw.startswith('"'):
        end = raw.find('"', 1)
        return raw[1:end] if end > 1 else ""
    return raw.split(";", 1)[0].strip()


def _part_name(header: str) -> str:
    for piece in header.split(";"):
        item = piece.strip()
        if item.lower().startswith("name="):
            return item.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _filename(header: str) -> str:
    for piece in header.split(";"):
        item = piece.strip()
        if item.lower().startswith("filename="):
            value = item.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                return value
    return "roster.csv"


def template_bytes(kind: str) -> tuple[bytes, str, str]:
    if kind == "csv":
        return _csv(EXAMPLES), "roster-template.csv", "text/csv; charset=utf-8"
    if kind == "xlsx":
        return _xlsx(EXAMPLES), "roster-template.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    raise SheetFault("format 只能是 xlsx 或 csv")


def read_table(payload: bytes, filename: str) -> list[dict[str, str]]:
    if len(payload) > _MAX_BYTES:
        raise SheetFault("文件超过 2 MB")
    name = filename.lower()
    if name.endswith(".xlsx") or payload[:2] == b"PK":
        rows = _read_xlsx(payload)
    else:
        rows = _read_csv(payload)
    if len(rows) > _MAX_ROWS:
        raise SheetFault("行数超过 2000")
    return rows


def _csv(rows: tuple[tuple[str, ...], ...]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def _read_csv(payload: bytes) -> list[dict[str, str]]:
    text = _decode(payload)
    reader = csv.reader(io.StringIO(text))
    table = list(reader)
    return _as_dicts(table)


def _decode(payload: bytes) -> str:
    if payload.startswith(b"\xff\xfe") or payload.startswith(b"\xfe\xff"):
        return payload.decode("utf-16")
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise SheetFault("无法识别文件编码，请使用 UTF-8 或 GBK")


def _read_xlsx(payload: bytes) -> list[dict[str, str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise SheetFault("不是有效的 xlsx 文件") from exc
    total = sum(info.file_size for info in archive.infolist())
    if total > _MAX_XML:
        raise SheetFault("解压后的表格过大")
    shared = _shared_strings(archive)
    sheet = _first_sheet(archive)
    root = _xml(archive, sheet)
    table: list[list[str]] = []
    for row in root.findall(".//m:sheetData/m:row", _NS):
        cells: dict[int, str] = {}
        for cell in row.findall("m:c", _NS):
            ref = str(cell.get("r") or "A1")
            column = _column_index(ref)
            cells[column] = _cell_text(cell, shared)
        if not cells:
            table.append([])
            continue
        width = max(cells) + 1
        table.append([cells.get(index, "") for index in range(width)])
    return _as_dicts(table)


def _as_dicts(table: list[list[str]]) -> list[dict[str, str]]:
    if not table:
        raise SheetFault("表格是空的")
    header = [cell.strip() for cell in table[0]]
    missing = [name for name in HEADERS if name not in header]
    if missing:
        raise SheetFault("缺少表头：" + "、".join(missing))
    indexes = {name: header.index(name) for name in HEADERS}
    rows: list[dict[str, str]] = []
    for offset, raw in enumerate(table[1:], start=2):
        item = {name: (raw[indexes[name]].strip() if indexes[name] < len(raw) else "") for name in HEADERS}
        item["__row"] = str(offset)
        if any(item[name] for name in HEADERS):
            rows.append(item)
    return rows


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _xml(archive, "xl/sharedStrings.xml")
    values = []
    for node in root.findall("m:si", _NS):
        values.append("".join(text.text or "" for text in node.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
    return values


def _first_sheet(archive: zipfile.ZipFile) -> str:
    names = archive.namelist()
    for name in names:
        if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
            return name
    raise SheetFault("xlsx 里没有工作表")


def _xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    info = archive.getinfo(name)
    if info.file_size > _MAX_XML:
        raise SheetFault("解压后的表格过大")
    with archive.open(name) as handle:
        payload = handle.read(_MAX_XML + 1)
    if len(payload) > _MAX_XML:
        raise SheetFault("解压后的表格过大")
    return ElementTree.fromstring(payload)


def _cell_text(cell: ElementTree.Element, shared: list[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(text.text or "" for text in cell.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
    value = cell.find("m:v", _NS)
    if value is None or value.text is None:
        return ""
    if kind == "s":
        index = int(value.text)
        return shared[index] if 0 <= index < len(shared) else ""
    return value.text


def _column_index(ref: str) -> int:
    letters = "".join(char for char in ref if char.isalpha()).upper()
    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - 64)
    return max(index - 1, 0)


def _xlsx(rows: tuple[tuple[str, ...], ...]) -> bytes:
    strings = list(HEADERS) + [cell for row in rows for cell in row]
    unique: list[str] = []
    for value in strings:
        if value not in unique:
            unique.append(value)
    index = {value: pos for pos, value in enumerate(unique)}
    sheet_rows = [_xml_row(1, [index[value] for value in HEADERS])]
    for row_no, row in enumerate(rows, start=2):
        sheet_rows.append(_xml_row(row_no, [index[value] for value in row]))
    shared = "".join(f"<si><t>{_escape(value)}</t></si>" for value in unique)
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="名册" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
            "</Relationships>"
        ),
        "xl/sharedStrings.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(strings)}" uniqueCount="{len(unique)}">{shared}</sst>'
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            + "".join(sheet_rows)
            + "</sheetData></worksheet>"
        ),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def _xml_row(row_no: int, indexes: list[int]) -> str:
    cells = []
    for column, value in enumerate(indexes):
        ref = chr(ord("A") + column) + str(row_no)
        cells.append(f'<c r="{ref}" t="s"><v>{value}</v></c>')
    return f'<row r="{row_no}">{"".join(cells)}</row>'


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
