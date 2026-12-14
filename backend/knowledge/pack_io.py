"""Knowledge pack zip. Standard library only. No database."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
import zlib
from dataclasses import dataclass

from backend.knowledge.models import CARD_TYPES, GRADE_BANDS, NODE_TYPES, ORIGINS, SCOPES

_LIMIT = 10 * 1024 * 1024
_UNPACK = 20 * 1024 * 1024
_MAX_MEMBERS = 2000
_CHUNK = 64 * 1024
_FILES = ("manifest.json", "points.csv", "methods.csv", "textbook_lessons.csv", "question_tags.csv")
_POINT_COLUMNS = (
    "point_id",
    "subject_id",
    "grade_band",
    "name",
    "parent_id",
    "prerequisite_ids",
    "chapter_name",
    "status",
)
_METHOD_COLUMNS = ("method_id", "subject_id", "display_name", "status")
_NODE_COLUMNS = (
    "node_id",
    "subject_id",
    "edition",
    "volume",
    "parent_id",
    "node_type",
    "title",
    "sort_order",
    "point_ids",
)
_TAG_COLUMNS = ("question_version_id", "primary_point_id", "support_point_ids", "method_ids")


@dataclass(frozen=True)
class Snap:
    points: tuple[tuple[str, ...], ...]
    methods: tuple[tuple[str, ...], ...]
    nodes: tuple[tuple[str, ...], ...]
    lessons: tuple[tuple[str, ...], ...]
    cards: tuple[tuple[str, ...], ...]
    tags: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class PackReport:
    valid: bool
    errors: tuple[str, ...]
    diff: dict[str, dict[str, object]]
    pack_sha256: str
    knowledge_revision: str
    plan_digest: str
    preview_token: str
    writes: dict[str, tuple[dict[str, object], ...]]

    def public(self) -> dict[str, object]:
        return {
            "valid": self.valid,
            "errors": list(self.errors),
            "diff": self.diff,
            "pack_sha256": self.pack_sha256,
            "knowledge_revision": self.knowledge_revision,
            "plan_digest": self.plan_digest,
            "preview_token": self.preview_token,
        }


def revision_of(snap: Snap) -> str:
    return _sha(json.dumps(_snap_body(snap), ensure_ascii=True, separators=(",", ":")).encode("utf-8"))


def inspect_pack(snap: Snap, raw: bytes) -> PackReport:
    digest = _sha(raw)
    revision = revision_of(snap)
    parsed, errors = _parse(raw)
    writes: dict[str, tuple[dict[str, object], ...]] = {
        "points": (),
        "methods": (),
        "nodes": (),
        "cards": (),
        "tags": (),
    }
    diff = _empty_diff()
    if parsed is not None:
        more, diff, writes = _diff(snap, parsed)
        errors.extend(more)
    plan = _sha(json.dumps(writes, ensure_ascii=True, sort_keys=True, default=str).encode("utf-8"))
    token = _sha((digest + "\n" + revision + "\n" + plan).encode("utf-8"))
    return PackReport(not errors, tuple(errors), diff, digest, revision, plan, token, writes)


def build_zip(snap: Snap, subject_id: str, include_retired: bool) -> bytes:
    points = [row for row in snap.points if row[1] == subject_id and _keep(row[7], include_retired)]
    methods = [row for row in snap.methods if row[1] == subject_id and _keep(row[3], include_retired)]
    nodes = [row for row in snap.nodes if row[1] == subject_id and _keep(row[8], include_retired)]
    node_ids = {row[0] for row in nodes}
    point_ids = {row[0] for row in points}
    lessons = [row for row in snap.lessons if row[0] in node_ids]
    cards = [row for row in snap.cards if row[2] == subject_id and _keep(row[8], include_retired)]
    tags = [row for row in snap.tags if row[1] in point_ids]
    editions = sorted({row[2] for row in nodes if row[2]})
    volumes = sorted({row[3] for row in nodes if row[3]})
    manifest = {
        "format": "k12-knowledge-pack",
        "schema_version": 1,
        "subject_id": subject_id,
        "edition": editions[0] if len(editions) == 1 else "",
        "volume": volumes[0] if len(volumes) == 1 else "",
        "source": "export",
    }
    lesson_map: dict[str, list[str]] = {}
    for node_id, point_id, _sort in lessons:
        lesson_map.setdefault(node_id, []).append(point_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr("points.csv", _csv(list(_POINT_COLUMNS), [_point_row(row) for row in points]))
        archive.writestr("methods.csv", _csv(list(_METHOD_COLUMNS), [_method_row(row) for row in methods]))
        archive.writestr(
            "textbook_lessons.csv",
            _csv(list(_NODE_COLUMNS), [_node_row(row, lesson_map.get(row[0], [])) for row in nodes]),
        )
        if tags:
            archive.writestr("question_tags.csv", _csv(list(_TAG_COLUMNS), [_tag_row(row) for row in tags]))
        for card in cards:
            archive.writestr("cards/" + _safe(card[0]) + ".md", _markdown(card))
    return buf.getvalue()


def safe_filename(subject_id: str) -> str:
    cleaned = "".join(ch for ch in subject_id if ch.isalnum() or ch in "._-")
    return "knowledge-" + (cleaned or "pack") + ".zip"


def _parse(raw: bytes) -> tuple[dict[str, object] | None, list[str]]:
    errors: list[str] = []
    if len(raw) > _LIMIT:
        return None, ["zip: larger than 10 MiB"]
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        return None, ["zip: not a zip"]
    names: dict[str, bytes] = {}
    total = 0
    members = 0
    with archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            members += 1
            if members > _MAX_MEMBERS:
                return None, ["zip: too many entries"]
            try:
                payload = _member(archive, info, _UNPACK - total)
            except (RuntimeError, zipfile.BadZipFile, ValueError, OSError, EOFError, zlib.error):
                return None, ["zip: unreadable"]
            if payload is None:
                return None, ["zip: unpacked payload is too large"]
            total += len(payload)
            if not _safe_name(name):
                errors.append("zip: blocked path " + name)
                continue
            names[name] = payload
    if errors:
        return None, errors
    if "manifest.json" not in names:
        return None, ["manifest.json: missing"]
    try:
        manifest = json.loads(names["manifest.json"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, ["manifest.json: invalid"]
    if not isinstance(manifest, dict):
        return None, ["manifest.json: invalid"]
    if manifest.get("format") != "k12-knowledge-pack" or manifest.get("schema_version") != 1:
        errors.append("manifest.json: unsupported pack")
    subject = str(manifest.get("subject_id") or "")
    if not subject:
        errors.append("manifest.json: subject_id is required")
    edition = str(manifest.get("edition") or "")
    volume = str(manifest.get("volume") or "")
    points = _table(names, "points.csv", _POINT_COLUMNS, errors)
    methods = _table(names, "methods.csv", _METHOD_COLUMNS, errors)
    nodes = _table(names, "textbook_lessons.csv", _NODE_COLUMNS, errors)
    tags = _table(names, "question_tags.csv", _TAG_COLUMNS, errors) if "question_tags.csv" in names else []
    cards = []
    for name, payload in sorted(names.items()):
        if not name.startswith("cards/"):
            continue
        try:
            cards.append(_card(name, payload.decode("utf-8"), subject))
        except ValueError as exc:
            errors.append(name + ": " + str(exc))
    if errors:
        return None, errors
    return {
        "subject_id": subject,
        "edition": edition,
        "volume": volume,
        "points": points,
        "methods": methods,
        "nodes": nodes,
        "tags": tags,
        "cards": cards,
    }, []


def _diff(snap: Snap, parsed: dict[str, object]) -> tuple[list[str], dict[str, dict[str, object]], dict[str, tuple[dict[str, object], ...]]]:
    errors: list[str] = []
    subject = str(parsed["subject_id"])
    known_points = {row[0]: row for row in snap.points}
    known_methods = {row[0]: row for row in snap.methods}
    point_rows = []
    for index, row in enumerate(parsed["points"], start=2):  # type: ignore[arg-type]
        item, problem = _point(row, subject)
        if problem:
            errors.append("points.csv:" + str(index) + ": " + problem)
            continue
        point_rows.append(item)
    method_rows = []
    for index, row in enumerate(parsed["methods"], start=2):  # type: ignore[arg-type]
        item, problem = _method(row, subject)
        if problem:
            errors.append("methods.csv:" + str(index) + ": " + problem)
            continue
        method_rows.append(item)
    node_rows = []
    for index, row in enumerate(parsed["nodes"], start=2):  # type: ignore[arg-type]
        item, problem = _node(row, subject, str(parsed["edition"]), str(parsed["volume"]))
        if problem:
            errors.append("textbook_lessons.csv:" + str(index) + ": " + problem)
            continue
        node_rows.append(item)
    card_rows = list(parsed["cards"])  # type: ignore[arg-type]
    tag_rows = []
    for index, row in enumerate(parsed["tags"], start=2):  # type: ignore[arg-type]
        item, problem = _tag(row)
        if problem:
            errors.append("question_tags.csv:" + str(index) + ": " + problem)
            continue
        tag_rows.append(item)
    merged_points = set(known_points) | {row["point_id"] for row in point_rows}
    merged_methods = set(known_methods) | {row["method_id"] for row in method_rows}
    merged_nodes = {row[0] for row in snap.nodes} | {row["node_id"] for row in node_rows}
    _unknown_refs(errors, point_rows, node_rows, card_rows, tag_rows, merged_points, merged_methods, merged_nodes)
    if not errors:
        _cycles(errors, point_rows, known_points, node_rows, snap.nodes)
    point_diff, point_writes = _classify(point_rows, "point_id", {key: _point_tuple(row) for key, row in known_points.items() if row[1] == subject or key in {item["point_id"] for item in point_rows}}, _point_tuple_from_write)
    method_diff, method_writes = _classify(method_rows, "method_id", {key: _method_tuple(row) for key, row in known_methods.items()}, _method_tuple_from_write)
    node_known = {row[0]: _node_tuple(row, snap.lessons) for row in snap.nodes}
    node_diff, node_writes = _classify(node_rows, "node_id", node_known, _node_tuple_from_write)
    card_known = {row[0]: _card_tuple(row) for row in snap.cards}
    card_diff, card_writes = _classify(card_rows, "card_id", card_known, _card_tuple_from_write)
    tag_known = {row[0]: row for row in snap.tags}
    tag_diff, tag_writes = _classify(tag_rows, "question_version_id", {key: _tag_tuple(row) for key, row in tag_known.items()}, _tag_tuple_from_write)
    diff = {
        "points": point_diff,
        "methods": method_diff,
        "textbook_nodes": node_diff,
        "cards": card_diff,
        "question_tags": tag_diff,
    }
    writes = {
        "points": tuple(point_writes),
        "methods": tuple(method_writes),
        "nodes": tuple(node_writes),
        "cards": tuple(card_writes),
        "tags": tuple(tag_writes),
    }
    return errors, diff, writes


def _unknown_refs(errors, points, nodes, cards, tags, point_ids, method_ids, node_ids) -> None:
    for row in points:
        parent = str(row["parent_id"])
        if parent and parent not in point_ids:
            errors.append("points.csv: unknown parent " + parent)
        for item in row["prerequisite_ids"]:
            if item not in point_ids:
                errors.append("points.csv: unknown prerequisite " + item)
    for row in nodes:
        parent = str(row["parent_id"])
        if parent and parent not in node_ids:
            errors.append("textbook_lessons.csv: unknown parent " + parent)
        for item in row["point_ids"]:
            if item not in point_ids:
                errors.append("textbook_lessons.csv: unknown point " + item)
    for row in cards:
        for item in row["point_ids"]:
            if item not in point_ids:
                errors.append("cards: unknown point " + item)
        if row["method_id"] and row["method_id"] not in method_ids:
            errors.append("cards: unknown method " + row["method_id"])
    for row in tags:
        if row["primary_point_id"] not in point_ids:
            errors.append("question_tags.csv: unknown point " + row["primary_point_id"])
        for item in row["support_point_ids"]:
            if item not in point_ids:
                errors.append("question_tags.csv: unknown point " + item)
        for item in row["method_ids"]:
            if item not in method_ids:
                errors.append("question_tags.csv: unknown method " + item)


def _cycles(errors, points, known, nodes, known_nodes) -> None:
    graph: dict[str, tuple[str, ...]] = {}
    for row in known.values():
        graph[row[0]] = tuple(item for item in (row[4],) + tuple(part for part in row[5].split(";") if part) if item)
    for row in points:
        graph[str(row["point_id"])] = tuple(
            item for item in (str(row["parent_id"]),) + tuple(row["prerequisite_ids"]) if item
        )
    for row in points:
        if _loop(graph, str(row["point_id"])):
            errors.append("points.csv: cycle at " + str(row["point_id"]))
            break
    node_graph: dict[str, tuple[str, ...]] = {}
    for row in known_nodes:
        node_graph[row[0]] = (row[4],) if row[4] else ()
    for row in nodes:
        node_graph[str(row["node_id"])] = (str(row["parent_id"]),) if row["parent_id"] else ()
    for row in nodes:
        if _loop(node_graph, str(row["node_id"])):
            errors.append("textbook_lessons.csv: cycle at " + str(row["node_id"]))
            break


def _loop(edges: dict[str, tuple[str, ...]], start: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        for nxt in edges.get(node, ()):
            if nxt == start:
                return True
            if nxt in seen or nxt not in edges:
                continue
            seen.add(nxt)
            stack.append(nxt)
    return False


def _classify(rows, key, known, shape):
    create: list[str] = []
    update: list[str] = []
    same: list[str] = []
    writes = []
    seen: set[str] = set()
    for row in rows:
        ident = str(row[key])
        if ident in seen:
            continue
        seen.add(ident)
        current = shape(row)
        if ident not in known:
            create.append(ident)
            writes.append(row)
        elif known[ident] == current:
            same.append(ident)
        else:
            update.append(ident)
            writes.append(row)
    return _bucket(create, update, same), writes


def _bucket(create: list[str], update: list[str], same: list[str]) -> dict[str, object]:
    return {
        "create": len(create),
        "update": len(update),
        "unchanged": len(same),
        "create_ids": create,
        "update_ids": update,
        "unchanged_ids": same,
    }


def _empty_diff() -> dict[str, dict[str, object]]:
    empty = _bucket([], [], [])
    return {name: dict(empty) for name in ("points", "methods", "textbook_nodes", "cards", "question_tags")}


def _point(row: dict[str, str], subject: str) -> tuple[dict[str, object] | None, str]:
    if row.get("subject_id") != subject:
        return None, "subject mismatch"
    if row.get("grade_band") not in GRADE_BANDS:
        return None, "grade_band"
    if row.get("status") not in {"draft", "approved", "retired"}:
        return None, "status"
    if not row.get("point_id") or not row.get("name"):
        return None, "required field"
    priors = tuple(part for part in (row.get("prerequisite_ids") or "").split(";") if part)
    return {
        "point_id": row["point_id"],
        "subject_id": subject,
        "grade_band": row["grade_band"],
        "name": row["name"],
        "parent_id": row.get("parent_id") or "",
        "prerequisite_ids": priors,
        "chapter_name": row.get("chapter_name") or "",
        "status": row["status"],
    }, ""


def _method(row: dict[str, str], subject: str) -> tuple[dict[str, object] | None, str]:
    if row.get("subject_id") != subject:
        return None, "subject mismatch"
    if row.get("status") not in {"draft", "approved", "retired"} or not row.get("method_id") or not row.get("display_name"):
        return None, "required field"
    return {
        "method_id": row["method_id"],
        "subject_id": subject,
        "display_name": row["display_name"],
        "status": row["status"],
    }, ""


def _node(row: dict[str, str], subject: str, edition: str, volume: str) -> tuple[dict[str, object] | None, str]:
    if row.get("subject_id") != subject:
        return None, "subject mismatch"
    if edition and (row.get("edition") or "") != edition:
        return None, "edition mismatch"
    if volume and (row.get("volume") or "") != volume:
        return None, "volume mismatch"
    if row.get("node_type") not in NODE_TYPES or not row.get("node_id") or not row.get("title"):
        return None, "required field"
    try:
        sort_order = int(row.get("sort_order") or "0")
    except ValueError:
        return None, "sort_order"
    return {
        "node_id": row["node_id"],
        "subject_id": subject,
        "edition": row.get("edition") or "",
        "volume": row.get("volume") or "",
        "parent_id": row.get("parent_id") or "",
        "node_type": row["node_type"],
        "title": row["title"],
        "sort_order": sort_order,
        "status": "approved",
        "point_ids": tuple(part for part in (row.get("point_ids") or "").split(";") if part),
    }, ""


def _tag(row: dict[str, str]) -> tuple[dict[str, object] | None, str]:
    if not row.get("question_version_id") or not row.get("primary_point_id"):
        return None, "required field"
    return {
        "question_version_id": row["question_version_id"],
        "primary_point_id": row["primary_point_id"],
        "support_point_ids": tuple(part for part in (row.get("support_point_ids") or "").split(";") if part),
        "method_ids": tuple(part for part in (row.get("method_ids") or "").split(";") if part),
    }, ""


def _card(name: str, text: str, subject: str) -> dict[str, object]:
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        raise ValueError("missing frontmatter")
    marker = "\n---"
    end = text.find(marker, 3)
    if end < 0:
        raise ValueError("missing frontmatter")
    header = text[4:end]
    body = text[end + 4 :]
    if body.startswith("\r\n"):
        body = body[2:]
    elif body.startswith("\n"):
        body = body[1:]
    fields: dict[str, object] = {}
    for line in header.splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError("frontmatter")
        key, value = line.split(":", 1)
        fields[key.strip()] = _yaml(value.strip())
    for key in ("card_id", "card_type", "title"):
        if not fields.get(key):
            raise ValueError("missing " + key)
    if fields["card_type"] not in CARD_TYPES:
        raise ValueError("card_type")
    scope = str(fields.get("scope") or "org_standard")
    origin = str(fields.get("origin") or "import")
    status = str(fields.get("status") or "draft")
    if scope not in SCOPES or origin not in ORIGINS or status not in {"draft", "pending_review", "approved", "retired"}:
        raise ValueError("enum")
    if scope != "org_standard":
        raise ValueError("scope must be org_standard")
    card_subject = str(fields.get("subject_id") or subject)
    if card_subject != subject:
        raise ValueError("subject mismatch")
    if not _paired(body):
        raise ValueError("unpaired formula")
    return {
        "card_id": str(fields["card_id"]),
        "card_type": str(fields["card_type"]),
        "subject_id": subject,
        "title": str(fields["title"]),
        "scope": scope,
        "origin": origin,
        "status": status,
        "point_ids": tuple(str(item) for item in fields.get("point_ids") or ()),
        "method_id": str(fields.get("method_id") or ""),
        "source_book": str(fields.get("source_book") or ""),
        "source_page": str(fields.get("source_page") or ""),
        "sections": tuple(_sections(body)),
    }


def _yaml(value: str) -> object:
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return ()
        return tuple(part.strip() for part in inner.split(",") if part.strip())
    return value


def _sections(body: str) -> tuple[tuple[str, str], ...]:
    heading = ""
    found = False
    lines: list[str] = []
    chunks: list[tuple[str, str]] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if found or lines:
                chunks.append((heading, "\n".join(lines).strip()))
            heading = line[3:].strip()
            lines = []
            found = True
            continue
        lines.append(line)
    if found or any(line.strip() for line in lines):
        chunks.append((heading, "\n".join(lines).strip()))
    return tuple(chunks)


def _paired(text: str) -> bool:
    return text.replace("\\$", "").count("$") % 2 == 0


def _table(names: dict[str, bytes], filename: str, columns: tuple[str, ...], errors: list[str]) -> list[dict[str, str]]:
    if filename not in names:
        if filename in {"points.csv", "methods.csv", "textbook_lessons.csv"}:
            errors.append(filename + ": missing")
        return []
    try:
        text = names[filename].decode("utf-8-sig")
    except UnicodeDecodeError:
        errors.append(filename + ": encoding")
        return []
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or any(column not in reader.fieldnames for column in columns):
        errors.append(filename + ": missing column")
        return []
    return [{column: (row.get(column) or "").strip() for column in columns} for row in reader]


def _member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, room: int) -> bytes | None:
    taken = 0
    chunks: list[bytes] = []
    with archive.open(info) as handle:
        while True:
            block = handle.read(_CHUNK)
            if not block:
                return b"".join(chunks)
            taken += len(block)
            if taken > _UNPACK or taken > room:
                return None
            chunks.append(block)


def _safe_name(name: str) -> bool:
    if not name or name.startswith("/") or ".." in name.split("/"):
        return False
    if name in _FILES:
        return True
    if name.startswith("cards/") and name.count("/") == 1 and name.endswith(".md"):
        leaf = name.split("/", 1)[1]
        return bool(leaf) and leaf not in {".", ".."}
    return False


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _keep(status: str, include_retired: bool) -> bool:
    return include_retired or status != "retired"


def _csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def _point_row(row: tuple[str, ...]) -> list[str]:
    return [row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7]]


def _method_row(row: tuple[str, ...]) -> list[str]:
    return [row[0], row[1], row[2], row[3]]


def _node_row(row: tuple[str, ...], point_ids: list[str]) -> list[str]:
    return [row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], ";".join(point_ids)]


def _tag_row(row: tuple[str, ...]) -> list[str]:
    return [row[0], row[1], row[2], row[3]]


def _markdown(card: tuple[str, ...]) -> str:
    points = card[6]
    lines = [
        "---",
        "card_id: " + card[0],
        "card_type: " + card[1],
        "subject_id: " + card[2],
        "title: " + card[3],
        "scope: " + card[4],
        "origin: " + card[5],
        "status: " + card[8],
        "point_ids: [" + ", ".join(part for part in points.split(";") if part) + "]",
        "method_id: " + card[7],
        "source_book: " + card[10],
        "source_page: " + card[11],
        "---",
        card[9],
    ]
    return "\n".join(lines) + "\n"


def _safe(card_id: str) -> str:
    cleaned = "".join(ch for ch in card_id if ch.isalnum() or ch in "._-")
    return cleaned or "card"


def _snap_body(snap: Snap) -> dict[str, object]:
    return {
        "points": snap.points,
        "methods": snap.methods,
        "nodes": snap.nodes,
        "lessons": snap.lessons,
        "cards": snap.cards,
        "tags": snap.tags,
    }


def _point_tuple(row: tuple[str, ...]) -> tuple[str, ...]:
    return row[:8]


def _point_tuple_from_write(row: dict[str, object]) -> tuple[str, ...]:
    return (
        str(row["point_id"]),
        str(row["subject_id"]),
        str(row["grade_band"]),
        str(row["name"]),
        str(row["parent_id"]),
        ";".join(row["prerequisite_ids"]),  # type: ignore[arg-type]
        str(row["chapter_name"]),
        str(row["status"]),
    )


def _method_tuple(row: tuple[str, ...]) -> tuple[str, ...]:
    return row[:4]


def _method_tuple_from_write(row: dict[str, object]) -> tuple[str, ...]:
    return (str(row["method_id"]), str(row["subject_id"]), str(row["display_name"]), str(row["status"]))


def _node_tuple(row: tuple[str, ...], lessons: tuple[tuple[str, ...], ...]) -> tuple[str, ...]:
    points = ";".join(item[1] for item in lessons if item[0] == row[0])
    return row[:8] + (points,)


def _node_tuple_from_write(row: dict[str, object]) -> tuple[str, ...]:
    return (
        str(row["node_id"]),
        str(row["subject_id"]),
        str(row["edition"]),
        str(row["volume"]),
        str(row["parent_id"]),
        str(row["node_type"]),
        str(row["title"]),
        str(row["sort_order"]),
        ";".join(row["point_ids"]),  # type: ignore[arg-type]
    )


def _card_tuple(row: tuple[str, ...]) -> tuple[str, ...]:
    return row[:12]


def section_body(sections: tuple[tuple[str, str], ...] | list[tuple[str, str]]) -> str:
    parts: list[str] = []
    for heading, text in sections:
        parts.append("## " + heading)
        if text:
            parts.append(text)
    if not parts:
        return ""
    return "\n".join(parts) + "\n"


def _card_tuple_from_write(row: dict[str, object]) -> tuple[str, ...]:
    body = section_body(tuple(row["sections"]))  # type: ignore[arg-type]
    return (
        str(row["card_id"]),
        str(row["card_type"]),
        str(row["subject_id"]),
        str(row["title"]),
        str(row["scope"]),
        str(row["origin"]),
        ";".join(row["point_ids"]),  # type: ignore[arg-type]
        str(row["method_id"]),
        str(row["status"]),
        body,
        str(row["source_book"]),
        str(row["source_page"]),
    )


def _tag_tuple(row: tuple[str, ...]) -> tuple[str, ...]:
    return row


def _tag_tuple_from_write(row: dict[str, object]) -> tuple[str, ...]:
    return (
        str(row["question_version_id"]),
        str(row["primary_point_id"]),
        ";".join(row["support_point_ids"]),  # type: ignore[arg-type]
        ";".join(row["method_ids"]),  # type: ignore[arg-type]
    )
