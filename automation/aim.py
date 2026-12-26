import json
import re
import struct
import zlib
from pathlib import Path

KEY = b"Xtudio"
SIGNATURE = b"\x89PNG\r\n\x1a\n"
HEADER_END = 33
CONTAINER = re.compile(r'^(.*\[(?:id|data-testid)="(?:[^"\\]|\\.)*"\])\s*>')
SLACK = 12
SMALLEST = .004
VIEW = "() => ({width: innerWidth, height: innerHeight, left: scrollX, top: scrollY})"


def container_of(spec):
    found = CONTAINER.match(spec.get("value") or "") if isinstance(spec, dict) and spec.get("kind") == "css" else None
    return found[1] if found else ""


def fraction(box, width, height):
    left, top = max(0, box[0] / width), max(0, box[1] / height)
    right, bottom = min(1, (box[0] + box[2]) / width), min(1, (box[1] + box[3]) / height)
    return [round(value, 5) for value in (left, top, right - left, bottom - top)] if right - left > SMALLEST and bottom - top > SMALLEST else None


def recorded_box(place, view):
    x, y, width, height = place["box"]
    ratio = view["width"] / place["view"][0]
    if not place.get("fixed"):
        x, y = x - view["left"], y - view["top"]
    return [x * ratio - SLACK, y - SLACK, width * ratio + 2 * SLACK, height + 2 * SLACK]


def web_mark(web):
    view = web.active().evaluate(VIEW)
    touched, url = web.touched or (None, "")
    if touched is not None and url == web.active().url and touched.count() == 1:
        box = touched.bounding_box(timeout=300)
        area = fraction([box[key] for key in ("x", "y", "width", "height")], view["width"], view["height"]) if box else None
        if area:
            return {"kind": "found", "box": area}
    if web.touched or not web.sought:
        return None
    specs, place = web.sought
    if place and (area := fraction(recorded_box(place, view), view["width"], view["height"])):
        return {"kind": "expected", "box": area}
    for spec in specs:
        if scope := container_of(spec):
            holder = web.locator({"kind": "css", "value": scope, "frames": spec.get("frames", [])})
            box = holder.bounding_box(timeout=300) if holder.count() == 1 else None
            area = fraction([box[key] for key in ("x", "y", "width", "height")], view["width"], view["height"]) if box else None
            if area:
                return {"kind": "expected", "box": area}
    return None


def screen_mark(vision):
    kind, region = vision.aimed or ("", None)
    whole = vision.monitors()[0]
    if not region or region == whole:
        return None
    area = fraction([region.x - whole.x, region.y - whole.y, region.width, region.height], whole.width, whole.height)
    return {"kind": kind, "box": area} if area else None


def stamp(path, mark):
    path = Path(path)
    data = path.read_bytes()
    if not mark or not data.startswith(SIGNATURE):
        return
    body = b"tEXt" + KEY + b"\0" + json.dumps(mark, separators=(",", ":")).encode("ascii")
    chunk = struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body))
    path.write_bytes(data[:HEADER_END] + chunk + data[HEADER_END:])


def read_mark(path):
    try:
        with open(path, "rb") as source:
            head = source.read(2048)
        if not head.startswith(SIGNATURE) or head[HEADER_END + 4:HEADER_END + 8] != b"tEXt":
            return None
        size = struct.unpack(">I", head[HEADER_END:HEADER_END + 4])[0]
        name, _, text = head[HEADER_END + 8:HEADER_END + 8 + size].partition(b"\0")
        mark = json.loads(text) if name == KEY else None
        return mark if mark and mark["kind"] in {"found", "expected"} and len(mark["box"]) == 4 else None
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return None
