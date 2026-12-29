import math
import os
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from app.projects.project import ProjectError
from .errors import AmbiguousTarget, AutomationError, ComputerError, MissingTarget, StepError
from .geometry import REACH, SCALES, Region, reach_of, to_physical
from .step_aside import StepAside
from .screen_text import ScreenText, contains, matches, plain, region_of

MARGIN = 24
NEAREST, CLICKS = .5, ("click", "double_click", "right_click")
COARSE_SIDE, COARSE_SCENE, COARSE_CONTRAST = 9, 300_000, 4
COARSE_PEAKS, COARSE_FACTOR, COARSE_SLACK = 80, 2, .12
SIZE_SIDE, SIZE_SPAN, SIZE_FACTOR, SIZE_FLOOR, SIZE_SLACK, SIZE_PEAKS, SIZE_LIMIT, SIZE_STARTS = 10, 18, 6, .4, .4, 8, 20, 3
SAME_SIZE, REDRAWN, REDRAWN_LEAST, CLOSE_SIZE = .03, .04, .9, .08
WORKERS, STRIPE = min(8, os.cpu_count() or 1), 240
STRAY, TILE, TILE_FLOOR = 40, 64, .08
ABSENT = {"exists", "visible", "wait_hidden", "wait_detached"}
PALE, SHIFTED, READ_NEAR, READ_LIMIT, READ_MARGIN = .5, 70, .55, 5, 8
LOOKALIKES, GLYPHS, GLYPH_LEAST = str.maketrans("1|l0", "iiio"), {"", "o", "c", "d", "i", "j", "u", "ci", "di", "i3", "io"}, .7


@dataclass(frozen=True)
class Pattern:
    file: str
    similarity: float = 0.9
    scales: tuple[float, ...] = (1.0,)
    offset: tuple[int, int] = (0, 0)
    alternatives: tuple[str, ...] = ()
    mask: str | None = None
    grayscale: bool = False
    ambiguity: str = "unique"
    region: str | None = None
    strategy: str = "color"
    offsets: tuple = ()
    reach: tuple[int, int] = REACH

    def __post_init__(self):
        if not 0 < self.similarity <= 1:
            raise ValueError("Similarity must be greater than zero and at most 1.")
        if not self.scales or len(self.scales) > 30 or any(
                not math.isfinite(scale) or not 0.05 <= scale <= 10 for scale in self.scales):
            raise ValueError("Provide up to 30 scales between 0.05 and 10.")
        if self.ambiguity not in {"unique", "best"}:
            raise ValueError("Match policy must be unique or best.")
        if self.strategy not in {"color", "gray", "edge"}:
            raise ValueError("Match strategy must be color, gray or edge.")

    def similar(self, value):
        return replace(self, similarity=value)

    def scale(self, value):
        return replace(self, scales=(value,))

    def target_offset(self, dx, dy):
        return replace(self, offset=(dx, dy), offsets=())

    def looks(self):
        own = dict(self.offsets)
        return [replace(self, file=file, alternatives=(), offsets=(), offset=own.get(file, self.offset), mask=self.mask if file == self.file else None) for file in (self.file, *self.alternatives)]

    @classmethod
    def from_record(cls, record):
        return cls(record["file"], record.get("similarity", 0.9),
                   tuple(record.get("scales") or (1.0,)),
                   tuple(record.get("offset") or (0, 0)), tuple(record.get("alternatives") or ()),
                   record.get("mask"), record.get("grayscale", False),
                   record.get("ambiguity", "unique"), record.get("region"),
                   record.get("strategy", "color"), tuple((file, tuple(point)) for file, point in (record.get("offsets") or {}).items()), reach_of(record))


@dataclass(frozen=True)
class Match:
    region: Region
    confidence: float
    scale: float
    file: str
    offset: tuple[int, int] = (0, 0)

    @property
    def point(self):
        x, y = self.region.center
        dx, dy = self.offset
        return x + round(dx * self.scale), y + round(dy * self.scale)

    @property
    def x(self):
        return self.point[0]

    @property
    def y(self):
        return self.point[1]


def _strays(first, second):
    import cv2
    import numpy as np
    around = np.ones((3, 3), np.uint8)
    beyond = cv2.max(cv2.subtract(first, cv2.dilate(second, around)), cv2.subtract(cv2.erode(second, around), first))
    return beyond.max(axis=2) > STRAY


def _content(image):
    import cv2
    import numpy as np
    around = np.ones((3, 3), np.uint8)
    return cv2.subtract(cv2.dilate(image, around), cv2.erode(image, around)).max(axis=2) > STRAY


def image_agreement(first, second):
    import cv2
    import numpy as np
    soft = [cv2.blur(image, (3, 3)) for image in (first, second)]
    strays = _strays(first, second) | _strays(second, first) | _strays(*soft) | _strays(*reversed(soft))
    if not strays.any():
        return 100.0
    matter = strays | _content(first) | _content(second)
    side = min(TILE, *first.shape[:2])
    window = lambda mask: cv2.boxFilter(mask.astype(np.float32), -1, (side, side), normalize=False, borderType=cv2.BORDER_CONSTANT)
    return 100 * (1 - min(1.0, float((window(strays) / np.maximum(window(matter), side * side * TILE_FLOOR)).max())))


def closest_agreement(first, second, slack=2):
    height, width = min(first.shape[0], second.shape[0]), min(first.shape[1], second.shape[1])
    apart = [abs(first.shape[side] - second.shape[side]) for side in (0, 1)]
    if max(apart) > slack:
        return None
    places = [(down, across) for down in range(apart[0] + 1) for across in range(apart[1] + 1)]
    cut = lambda image, down, across: image[down if image.shape[0] > height else 0:][:height, across if image.shape[1] > width else 0:][:, :width]
    return max(image_agreement(cut(first, *place), cut(second, *place)) for place in places)


def read_image(path):
    import cv2
    import numpy as np
    try:
        image = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error) as exc:
        raise StepError(f"Could not read image: {path}") from exc
    if image is None:
        raise StepError(f"Invalid image: {path}")
    return image


def write_image(path, image):
    import cv2
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    success, encoded = cv2.imencode(path.suffix or ".png", image)
    if not success:
        raise ComputerError(f"Could not encode image: {path}")
    path.write_bytes(encoded.tobytes())


def _bgr(image):
    import cv2
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image[:, :, :3]


def _intersection_ratio(first, second):
    common = first.intersect(second)
    return (common.width * common.height / min(first.width * first.height, second.width * second.height)
            if common else 0)


@lru_cache(maxsize=1)
def _workers():
    return ThreadPoolExecutor(WORKERS, "vision")


def _compared(scene, tpl, method, weights, spread):
    import cv2
    import numpy as np
    height = tpl.shape[0]
    rows = scene.shape[0] - height + 1
    parts = min(WORKERS, rows // max(STRIPE // 2, height))
    if not spread or scene.shape[0] * scene.shape[1] < COARSE_SCENE or parts < 2:
        return cv2.matchTemplate(scene, tpl, method, mask=weights)
    edges = [rows * part // parts for part in range(parts + 1)]
    return np.concatenate([*_workers().map(lambda first, last: cv2.matchTemplate(scene[first:last + height - 1], tpl, method, mask=weights),
                                           edges[:-1], edges[1:])])


def _agreement(scene, tpl, weights, spread=True):
    import cv2
    import numpy as np
    deviation = cv2.meanStdDev(tpl, mask=weights)[1].max()
    if deviation < 1:
        heat = _compared(scene, tpl, cv2.TM_SQDIFF, weights, spread)
        pixels = int(np.count_nonzero(weights)) if weights is not None else tpl.shape[0] * tpl.shape[1]
        channels = tpl.shape[2] if tpl.ndim == 3 else 1
        heat = 1 - np.sqrt(np.maximum(heat, 0) / (pixels * channels)) / 255
    else:
        heat = _compared(scene, tpl, cv2.TM_CCOEFF_NORMED, weights, spread)
    np.nan_to_num(heat, copy=False, nan=-1, posinf=-1, neginf=-1)
    return heat


def _peaks(heat, floor, limit, width, height, spread=2):
    import cv2
    for _ in range(limit):
        _, score, _, (x, y) = cv2.minMaxLoc(heat)
        if score + 1e-7 < floor:
            return
        yield score, x, y
        dx, dy = max(1, width // spread), max(1, height // spread)
        heat[max(0, y - dy):y + dy + 1, max(0, x - dx):x + dx + 1] = -1


def _small(image, factor):
    import cv2
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    gray = cv2.GaussianBlur(gray, (0, 0), factor / 2)
    return cv2.resize(gray, (int(gray.shape[1] / factor), int(gray.shape[0] / factor)), interpolation=cv2.INTER_AREA)


def _coarse_hits(scene, tpl, similarity, reduced):
    import cv2
    height, width = tpl.shape[:2]
    factor = min(COARSE_FACTOR, min(width, height) // COARSE_SIDE)
    if factor < 2 or scene.shape[0] * scene.shape[1] < COARSE_SCENE:
        return []
    sample = _small(tpl, factor)
    if cv2.meanStdDev(sample)[1].max() < COARSE_CONTRAST:
        return []
    if factor not in reduced:
        reduced[factor] = _small(scene, factor)
    heat, margin, hits = _agreement(reduced[factor], sample, None), factor + 2, []
    peaks = list(_peaks(heat, max(.3, similarity - COARSE_SLACK), COARSE_PEAKS, sample.shape[1], sample.shape[0], 4))
    if len(peaks) == COARSE_PEAKS:
        return []
    for _, x, y in peaks:
        left, top = max(0, x * factor - margin), max(0, y * factor - margin)
        window = scene[top:y * factor + height + margin, left:x * factor + width + margin]
        if window.shape[0] < height or window.shape[1] < width:
            continue
        for score, dx, dy in _peaks(_agreement(window, tpl, None), similarity, 1, width, height):
            hits.append((score, left + dx, top + dy))
    return hits


def _resized(image, width, height):
    import cv2
    if image.shape[:2] == (height, width):
        return image
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA if width < image.shape[1] else cv2.INTER_CUBIC)


def _alike(first, second):
    import cv2
    return float(cv2.matchTemplate(first, second, cv2.TM_CCOEFF_NORMED)[0, 0])


def _loosely_alike(first, second):
    import cv2
    if cv2.meanStdDev(first)[1].max() < COARSE_CONTRAST and cv2.meanStdDev(second)[1].max() < COARSE_CONTRAST:
        return 1.0
    soft = [cv2.GaussianBlur(image, (3, 3), 0) for image in (first, second)]
    slack = min(2, (min(second.shape[:2]) - 4) // 2)
    return float(cv2.matchTemplate(soft[0], soft[1][slack:second.shape[0] - slack, slack:second.shape[1] - slack], cv2.TM_CCOEFF_NORMED).max())


def _own_size(scene, tpl, score, x, y, width, height):
    own_height, own_width = tpl.shape[:2]
    if width < own_width:
        return min(1.0, score / max(.5, _alike(_resized(_resized(tpl, width, height), own_width, own_height), tpl)))
    for top in range(max(0, y - 1), y + 2):
        for left in range(max(0, x - 1), x + 2):
            patch = scene[top:top + height, left:left + width]
            if patch.shape[:2] == (height, width):
                score = max(score, _alike(_resized(patch, own_width, own_height), tpl))
    return score


def _refined(scene, tpl, place):
    import cv2
    center_x, center_y, starts, factor = place
    start = max(starts)
    own_height, own_width = tpl.shape[:2]
    margin, best, seen = math.ceil(factor) + 3 + int(max(own_width, own_height) * start * .05), None, set()
    for step in (.03, .015, .0075):
        for scale in [start * (1 + turn * step) for start in starts for turn in (0, -2, -1, 1, 2)] if best is None else [best[5] * (1 - step), best[5] * (1 + step)]:
            width, height = round(own_width * scale), round(own_height * scale)
            if (width, height) in seen:
                continue
            seen.add((width, height))
            left, top = max(0, int(center_x - width / 2 - margin)), max(0, int(center_y - height / 2 - margin))
            window = scene[top:int(center_y + height / 2 + margin) + 1, left:int(center_x + width / 2 + margin) + 1]
            if window.shape[0] < height or window.shape[1] < width:
                continue
            _, score, _, (x, y) = cv2.minMaxLoc(_agreement(window, _resized(tpl, width, height), None, False))
            if best is None or score > best[0]:
                best = score, left + x, top + y, width, height, scale
    return best


def _sizes(reach):
    first, last = (round(12 * math.log2(value / 100)) for value in reach)
    return [2 ** (step / 12) for step in range(first, last + 1)]


def _sized_hits(scene, tpl, similarity, reach=REACH):
    import cv2
    own_height, own_width = tpl.shape[:2]
    jobs = []
    for scale in _sizes(reach):
        width, height = round(own_width * scale), round(own_height * scale)
        if min(width, height) >= COARSE_SIDE and width <= scene.shape[1] and height <= scene.shape[0]:
            jobs.append((scale, width, height, max(1.0, int(2 * min(SIZE_FACTOR, min(width, height) / SIZE_SIDE, max(width, height) / SIZE_SPAN)) / 2)))
    reduced = {factor: _small(scene, factor) if factor > 1 else scene for factor in sorted({job[3] for job in jobs})}

    def search(job):
        scale, width, height, factor = job
        sample = _resized(tpl, width, height)
        sample = _small(sample, factor) if factor > 1 else sample
        if cv2.meanStdDev(sample)[1].max() < COARSE_CONTRAST:
            return []
        heat = cv2.matchTemplate(reduced[factor], sample, cv2.TM_CCOEFF_NORMED)
        return [(score, x * factor + width / 2, y * factor + height / 2, scale, factor)
                for score, x, y in _peaks(heat, max(SIZE_FLOOR, similarity - SIZE_SLACK), SIZE_PEAKS, sample.shape[1], sample.shape[0])]

    places = []
    for _, x, y, scale, factor in sorted((hit for hits in _workers().map(search, jobs) for hit in hits), reverse=True):
        near = next((place for place in places if abs(x - place[0]) <= own_width * scale / 2 and abs(y - place[1]) <= own_height * scale / 2), None)
        if near is None and len(places) < SIZE_LIMIT:
            places.append((x, y, [scale], factor))
        elif near and len(near[2]) < SIZE_STARTS:
            near[2].append(scale)
    hits = []
    for found in filter(None, _workers().map(lambda place: _refined(scene, tpl, place), places)):
        score, x, y, width, height, scale = found
        same = abs(scale - 1) < SAME_SIZE
        score = score if same else _own_size(scene, tpl, score, x, y, width, height)
        if score + 1e-7 >= (similarity if same else max(similarity - REDRAWN, min(similarity, REDRAWN_LEAST))):
            hits.append((score, x, y, width, height, scale))
    return hits


def _shades(image, weights=None):
    import cv2
    import numpy as np
    average, spread = cv2.meanStdDev(image, mask=weights)
    return np.asarray(average).ravel(), float(np.asarray(spread).max())


def _true_shade(scene, template, mask, match, origin):
    region = match.region
    x, y = region.x - origin[0], region.y - origin[1]
    patch = _resized(scene[y:y + region.height, x:x + region.width], template.shape[1], template.shape[0])
    (wanted, strong), (seen, shown) = _shades(template, mask), _shades(patch, mask)
    contrast = shown / strong if strong >= COARSE_CONTRAST else 1.0
    drift = float(abs(wanted - seen).max())
    keep = min(1.0, (contrast + 1 - PALE)) if contrast < PALE else 1.0
    keep *= SHIFTED / drift if drift > SHIFTED else 1.0
    return match if keep >= 1 else replace(match, confidence=match.confidence * keep)


def locate_all(scene, template, *, pattern, origin=(0, 0), mask=None, limit=30, every=True):
    import cv2
    import numpy as np

    if limit < 1:
        return []
    if template.ndim == 3 and template.shape[2] == 4:
        alpha = template[:, :, 3]
        if np.any(alpha < 255):
            mask = alpha if mask is None else cv2.bitwise_and(mask, alpha)
    scene, template = _bgr(scene), _bgr(template)
    if pattern.grayscale or pattern.strategy != "color":
        scene = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY)
        template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    if pattern.strategy == "edge":
        scene = _edges(scene)
    if mask is not None and (mask.shape != template.shape[:2] or not np.any(mask)):
        raise StepError("The image mask must match the template and have visible pixels.")
    candidates, reduced = [], {}
    loose = pattern.scales == SCALES and mask is None and pattern.strategy != "edge" and cv2.meanStdDev(template)[1].max() >= COARSE_CONTRAST
    for scale in (1.0,) if loose else pattern.scales:
        width, height = round(template.shape[1] * scale), round(template.shape[0] * scale)
        if min(width, height) < 2 or width > scene.shape[1] or height > scene.shape[0]:
            continue
        tpl = template if scale == 1 else cv2.resize(template, (width, height),
                    interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
        weights = mask
        if pattern.strategy == "edge":
            tpl = _edges(tpl)
            if cv2.meanStdDev(tpl)[1].max() < 1:
                continue
        if mask is not None and scale != 1:
            weights = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
            if not np.any(weights):
                continue
        hits = _coarse_hits(scene, tpl, pattern.similarity, reduced) if weights is None and pattern.strategy != "edge" else []
        for score, x, y in hits or _peaks(_agreement(scene, tpl, weights), pattern.similarity, limit, width, height):
            candidates.append(Match(Region(origin[0] + x, origin[1] + y, width, height), min(score, 1.0), scale, pattern.file, pattern.offset))
        if candidates and not every and scale == 1:
            break
    if loose and (every or not candidates):
        sized = _sized_hits(scene, template, pattern.similarity, pattern.reach)
        best = max(sized, default=None)
        candidates += [Match(Region(origin[0] + x, origin[1] + y, width, height), min(score, 1.0), scale, pattern.file, pattern.offset)
                       for score, x, y, width, height, scale in sized
                       if every or score >= best[0] - REDRAWN and abs(scale / best[5] - 1) < CLOSE_SIZE]
    if pattern.strategy != "edge":
        shaded = [(candidate, _true_shade(scene, template, mask, candidate, origin)) for candidate in candidates]
        candidates = [seen for found, seen in shaded if seen is found or seen.confidence >= pattern.similarity]
    result = []
    for candidate in sorted(candidates, key=lambda match: (-match.confidence, abs(match.scale - 1))):
        if all(_intersection_ratio(candidate.region, match.region) < 0.55 for match in result):
            result.append(candidate)
            if len(result) == limit:
                break
    return result


def _edges(image):
    import cv2
    import numpy as np
    blurred = cv2.GaussianBlur(image, (3, 3), 0)
    dx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0, ksize=3)
    dy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)
    return np.clip(cv2.magnitude(dx, dy) / 4, 0, 255).astype(np.uint8)


def monitor_number(value):
    head, _, number = str(value).partition(":")
    return int(number) if head == "monitor" and number.isdigit() else 0


def screens():
    from mss import mss
    with mss() as capture:
        return [Region(item["left"], item["top"], item["width"], item["height"]) for item in capture.monitors[1:]]



class Vision:
    def __init__(self, project, windows=None, checkpoint=lambda: None, web=None, acquire_desktop=lambda: None):
        self.project = project
        self.windows = windows
        self.web = web
        self.checkpoint = checkpoint
        self.acquire_desktop = acquire_desktop
        self._templates = {}
        self._capture, self.aside = None, StepAside()
        self.reader = ScreenText()
        self._words, self._seen = {}, None
        self.forget_aim()

    def forget_aim(self):
        self.aimed = None

    def capture(self):
        self.acquire_desktop()
        if self._capture is None:
            from mss import mss
            self._capture = mss()
        return self._capture

    def close(self):
        self.reader.close()
        if self._capture:
            self._capture.close()
            self._capture = None

    def monitors(self):
        return [Region(m["left"], m["top"], m["width"], m["height"]) for m in self.capture().monitors]

    def fitted(self, area, former=None):
        whole, *areas = self.monitors()
        if (seen := area.intersect(whole)) == area:
            return area
        home = next((item for item in areas if (item.x, item.y) == (0, 0)), areas[0] if areas else whole)
        if seen is None:
            old = Region(*map(int, former)) if former else Region(area.x // home.width * home.width, area.y // home.height * home.height, home.width, home.height)
            width, height = min(area.width, home.width), min(area.height, home.height)
            x, y = (min(max(0, round((place - start) * now / size)), now - length) for place, start, size, now, length in (
                (area.x, old.x, old.width, home.width, width), (area.y, old.y, old.height, home.height, height)))
            return Region(home.x + x, home.y + y, width, height)
        return seen

    def region(self, value, visited=()):
        if isinstance(value, Region):
            return value
        if value is None or value == "":
            return self.monitors()[0]
        if isinstance(value, (list, tuple)):
            return Region(*map(int, value))
        if isinstance(value, str):
            number = monitor_number(value)
            value = {"type": "monitor", "monitor": number} if number else self.project.lookup("regions", value)[1]
        kind = value.get("type", "screen")
        identity = value.get("id")
        if identity and identity in visited:
            raise StepError("Circular region reference.")
        if kind == "monitor":
            index = int(value.get("monitor", 1))
            areas = self.monitors()
            return areas[index if 0 <= index < len(areas) else 0]
        if kind in {"window", "client"}:
            window = self.windows().window(value["window"], exact=value.get("exact", True))
            area = window.bounds(client=True) if kind == "client" else window.frame()
            if not value.get("rect"):
                return area
            x, y, width, height = value["rect"]
            return Region(area.x + x, area.y + y, width, height)
        if kind == "element":
            _, target = self.project.lookup("objects", value["target"])
            if target["engine"] == "windows":
                return Region(*self.windows().perform("bounds", [target["locator"]]))
            if target["engine"] == "web":
                origin = tuple(value["viewport_origin"])
                bounds = self.web().perform("bounds", [target["locator"]])
                if not bounds:
                    raise MissingTarget("The web element has no layout bounds.")
                factor = value.get("factor") or self.web().active().evaluate("devicePixelRatio")
                return to_physical([bounds[key] for key in ("x", "y", "width", "height")],
                                   origin=origin, factor=factor)
        if kind == "viewport":
            return to_physical(value["rect"], origin=tuple(value["viewport_origin"]), factor=value.get("factor", 1))
        if kind == "relative":
            parent = self.region(value["parent"], (*visited, identity))
            x, y, w, h = value["rect"]
            return Region(parent.x + x, parent.y + y, w, h)
        if kind != "screen":
            raise StepError(f"Unknown region type: {kind}")
        return self.fitted(Region(*map(int, value["rect"])), value.get("monitor_area"))

    def screenshot(self, path=None, region=None):
        import numpy as np
        bounds = self.region(region)
        if bounds.intersect(self.monitors()[0]) != bounds:
            raise StepError(f"Region is outside the virtual desktop: {bounds}")
        shot = self.aside.grab(lambda: np.array(self.capture().grab(bounds.as_dict()))[:, :, :3].copy(), bounds)
        if path is not None:
            path = Path(path)
            if not path.is_absolute():
                path = self.project.path(path)
            write_image(path, shot)
        return shot

    def color(self, region=None):
        import numpy as np
        sample = self.screenshot(region=region)
        bgr = np.median(sample.reshape(-1, 3), axis=0)
        return "#" + "".join(f"{round(channel):02x}" for channel in reversed(bgr))

    def pattern(self, value):
        if isinstance(value, Pattern):
            return value
        if isinstance(value, dict):
            return Pattern.from_record(value)
        if not isinstance(value, str):
            raise StepError("Expected an image pattern or repository key.")
        key = value.removeprefix("images.")
        try:
            _, data = self.project.lookup("images", key)
            return Pattern.from_record(data)
        except ProjectError:
            if Path(value).suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
                raise
            return Pattern(value)

    def _load(self, relative):
        path = self.project.path(relative)
        try:
            info = path.stat()
        except OSError as exc:
            raise StepError(f"Image file is unavailable: {relative}") from exc
        fingerprint = (info.st_mtime_ns, info.st_size)
        cached = self._templates.get(path)
        if cached is None or cached[0] != fingerprint:
            if len(self._templates) >= 32:
                self._templates.clear()
            cached = (fingerprint, read_image(path))
            self._templates[path] = cached
        return cached[1]

    def find_all(self, value, region=None, scene=None, limit=30, every=False):
        import cv2
        pattern = self.pattern(value)
        bounds = (self.region(region or pattern.region) if scene is None
                  else Region(*(region or [0, 0, scene.shape[1], scene.shape[0]]))
                  if not isinstance(region, Region) else region)
        scene = self.screenshot(region=bounds) if scene is None else scene
        hits = []
        for look in pattern.looks():
            self.checkpoint()
            mask = cv2.cvtColor(_bgr(self._load(look.mask)), cv2.COLOR_BGR2GRAY) if look.mask else None
            hits.extend(locate_all(scene, self._load(look.file), pattern=look, origin=(bounds.x, bounds.y), mask=mask, limit=limit, every=every))
        result = []
        for hit in sorted(hits, key=lambda match: -match.confidence):
            if all(_intersection_ratio(hit.region, existing.region) < 0.55 for existing in result):
                result.append(hit)
        return result[:limit]

    def first_look(self, pattern, hits, region=None, scene=None):
        if len(hits) < 2 or pattern.ambiguity != "unique" or not pattern.alternatives:
            return hits
        return next(filter(None, (self.find_all(look, region, scene=scene, limit=2) for look in pattern.looks())), hits)

    def _said(self, image):
        import cv2
        around = cv2.copyMakeBorder(_bgr(image), READ_MARGIN, READ_MARGIN, READ_MARGIN, READ_MARGIN, cv2.BORDER_REPLICATE)
        try:
            read = [("".join(letter for letter in plain(word).translate(LOOKALIKES) if letter.isalnum()), box) for words in self.reader.lines(around) for word, box in words]
        except (AutomationError, OSError):
            read = []
        whole, core = "".join(word for word, _ in read), list(read)
        while core and core[0][0] in GLYPHS:
            core.pop(0)
        while core and core[-1][0] in GLYPHS:
            core.pop()
        edges = [(core[0][1][0] - READ_MARGIN) / image.shape[1], (core[-1][1][0] + core[-1][1][2] - READ_MARGIN) / image.shape[1]] if core else [0, 1]
        return whole, "".join(word for word, _ in core), edges

    def _same_wording(self, image, template, wording):
        whole, core, edges = wording
        seen, seen_core, _ = self._said(image)
        if seen == whole:
            return True
        if len(core) < 3 or seen_core != core:
            return False
        height, width = template.shape[:2]
        fitted, start, end = _resized(_bgr(image), width, height), round(edges[0] * width) - 1, round(edges[1] * width) + 1
        parts = [(0, start)] * (start >= COARSE_SIDE) + [(end, width)] * (width - end >= COARSE_SIDE)
        return all(_loosely_alike(fitted[:, left:right], _bgr(template)[:, left:right]) >= GLYPH_LEAST for left, right in parts)

    def _wording(self, file):
        image = self._load(file)
        key = zlib.crc32(image.tobytes())
        if key not in self._words:
            self._words[key] = self._said(image)
        return self._words[key]

    def find_by_wording(self, value, region=None):
        pattern = self.pattern(value)
        if pattern.scales != SCALES or pattern.mask or pattern.strategy == "edge":
            return []
        bounds = self.region(region or pattern.region)
        scene = self.screenshot(region=bounds)
        mark = (pattern.file, pattern.alternatives, bounds, zlib.crc32(scene.tobytes()))
        if self._seen and self._seen[0] == mark:
            return self._seen[1]
        hits = []
        for look in pattern.looks():
            file, wording = look.file, self._wording(look.file)
            if len(wording[0]) < 2:
                continue
            loose = replace(look, similarity=READ_NEAR)
            for near in locate_all(scene, self._load(file), pattern=loose, origin=(bounds.x, bounds.y), limit=READ_LIMIT):
                self.checkpoint()
                x, y, area = near.region.x - bounds.x, near.region.y - bounds.y, near.region
                if _true_shade(_bgr(scene), _bgr(self._load(file)), None, near, (bounds.x, bounds.y)) is not near:
                    continue
                if self._same_wording(scene[y:y + area.height, x:x + area.width], self._load(file), wording):
                    hits.append(replace(near, confidence=max(near.confidence, min(pattern.similarity, REDRAWN_LEAST))))
        self._seen = mark, hits
        return hits

    def _confirmed(self, captures, pattern, *, frames, movement, deadline):
        if not 1 <= int(frames) <= 60 or movement < 0:
            raise ValueError("Frames must be 1–60 and movement must be nonnegative.")
        last, count = None, 0
        for pixels, region in captures:
            self.checkpoint()
            hits = self.first_look(pattern, self.find_all(pattern, region, scene=pixels, limit=2), region, pixels)
            if len(hits) > 1 and pattern.ambiguity == "unique":
                hits = []
            if not hits:
                last, count = None, 0
            else:
                candidate = hits[0]
                count = count + 1 if last and math.dist(last.point, candidate.point) <= movement else 1
                last = candidate
                if count >= int(frames):
                    return candidate
            if time.monotonic() >= deadline:
                break
        raise MissingTarget(f"Image was not confirmed in {frames} consecutive frames: {pattern.file}")

    def video_find(self, target, *, source, similarity=None, region=None, frames=3, movement=24, stride=1, timeout=10):
        import cv2
        pattern, best = self.pattern(target), 0
        if similarity is not None:
            pattern = pattern.similar(min(1, float(similarity) / 100))
        index_or_path = source if type(source) is int else str(self.project.path(source))
        stream = cv2.VideoCapture(*((source, cv2.CAP_MSMF) if type(source) is int and sys.platform == "win32" else (index_or_path,)))
        try:
            if not stream.isOpened():
                raise ComputerError(f"Could not open {'camera' if type(source) is int else 'video source'}: {source}")
            stride = int(stride)
            if not 1 <= stride <= 120:
                raise ValueError("Frame stride must be 1–120.")

            def captures():
                nonlocal best
                index = 0
                while True:
                    self.checkpoint()
                    ok, pixels = stream.read()
                    if not ok:
                        return
                    index += 1
                    if (index - 1) % stride:
                        continue
                    height, width = pixels.shape[:2]
                    frame = Region(0, 0, width, height)
                    bounds = Region(*region) if isinstance(region, (tuple, list)) else (
                        self.region(region) if region else frame)
                    if frame.intersect(bounds) != bounds:
                        raise ValueError("Video region falls outside the frame.")
                    scene = pixels[bounds.y:bounds.y + bounds.height, bounds.x:bounds.x + bounds.width]
                    if index <= stride * 40:
                        near = self.find_all(replace(pattern, similarity=NEAREST), bounds, scene=scene, limit=1, every=True)
                        best = max(best, near[0].confidence if near else 0)
                    yield scene, bounds

            try:
                return self._confirmed(captures(), pattern, frames=frames, movement=movement, deadline=time.monotonic() + timeout)
            except MissingTarget as exc:
                raise MissingTarget(f"{exc}. Closest match: {math.floor(best * 100)}%" if best else str(exc)) from exc
        finally:
            stream.release()

    def perform(self, operation, target, *, region=None, timeout=0, value=None, **options):
        if operation in {"find_text", "wait_text", "click_text"}:
            action = options.pop("how", "click") if operation == "click_text" else operation.removesuffix("_text")
            if action not in {"find", "wait", *CLICKS}:
                raise StepError(f"Unsupported image operation: {action}")
            return self.text_on_screen(action, value, region=region, timeout=timeout, **options)
        pattern, similarity = self.pattern(target), options.pop("similarity", None)
        if similarity is not None:
            pattern = pattern.similar(min(1, float(similarity) / 100))
        any_size = options.pop("any_size", None)
        if any_size is not None:
            pattern = replace(pattern, scales=SCALES if any_size else (1.0,))
        if operation == "find_all":
            return self.find_all(pattern, region, every=True)
        deadline = time.monotonic() + timeout
        self.aside.forget()
        if operation == "find" and int(options.get("frames", 1)) > 1:
            bounds = self.region(region or pattern.region)
            def captures():
                while True:
                    yield self.screenshot(region=bounds), bounds
                    time.sleep(0.08)
            return self._confirmed(captures(), pattern, frames=options["frames"],
                                   movement=options.get("movement", 24), deadline=deadline)
        while True:
            self.checkpoint()
            with self.aside.turn(operation not in ABSENT):
                hits = self.find_all(pattern, region, limit=2) or self.find_by_wording(pattern, region)
            self.aimed = ("found", hits[0].region) if hits else ("expected", self.region(region or pattern.region))
            if operation in {"exists", "visible"}:
                return bool(hits)
            if operation in {"wait_hidden", "wait_detached"} and not hits:
                return True
            if hits and operation not in {"wait_hidden", "wait_detached"}:
                break
            if time.monotonic() >= deadline:
                if operation in {"wait_hidden", "wait_detached"}:
                    raise MissingTarget(f"Image is still on the screen: {pattern.file}")
                raise MissingTarget(f"Image did not reach the requested state: {pattern.file}.{self.nearest(pattern, region)}")
            time.sleep(0.12)
        hits = hits if operation == "similarity" else self.first_look(pattern, hits, region)
        if len(hits) > 1 and pattern.ambiguity == "unique" and operation != "similarity":
            raise AmbiguousTarget(f"Image matched {len(hits)} places: {pattern.file}.")
        hit = hits[0]
        if operation in {"find", "wait_visible", "wait_exists"}:
            return hit
        if operation == "bounds":
            return hit.region
        if operation == "similarity":
            return hit.confidence
        if operation == "read_text":
            return self.written(hit.region)
        if operation == "screenshot":
            self.screenshot(value, hit.region)
            return str(value)
        if operation == "highlight":
            return self.windows().highlight(hit.region, fill=True)
        if operation == "drag":
            destination = self.perform("find", options["destination"], region=region, timeout=timeout)
            return self.windows().drag(hit.point, destination.point)
        if operation == "write":
            self.windows().mouse("click", *hit.point)
            return self.windows().type_text(str(value))
        if operation in {"click", "right_click", "double_click", "middle_click", "hover"}:
            with self.windows().holding(options.get("held")):
                return self.windows().mouse(operation, *hit.point)
        raise StepError(f"Unsupported image operation: {operation}")

    def text_lines(self, region=None, lang=None, second=False):
        bounds = self.region(region)
        return self.reader.lines(self.screenshot(region=bounds), lang, second), bounds

    def ocr(self, region=None, lang=None, second=False):
        return "\n".join(" ".join(word for word, _ in words) for words in self.text_lines(region, lang, second)[0])

    def written(self, region):
        import cv2
        image = self.screenshot(region=region)
        framed = cv2.copyMakeBorder(image, MARGIN, MARGIN, MARGIN, MARGIN, cv2.BORDER_REPLICATE)
        for picture, second in ((framed, False), (framed, True), (image, True)):
            if second and self.reader.readers < 2:
                continue
            if text := "\n".join(" ".join(word for word, _ in words) for words in self.reader.lines(picture, None, second)).strip():
                return text
        raise MissingTarget("No readable text in the image.")

    def says(self, wanted, region=None, lang=None):
        read = self.ocr(region, lang)
        if contains(read, wanted) or self.reader.readers < 2:
            return read
        again = self.ocr(region, lang, True)
        return again if contains(again, wanted) else read

    def text_on_screen(self, operation, wanted, *, region=None, lang=None, timeout=0):
        deadline = time.monotonic() + timeout
        self.aside.forget()
        while True:
            self.checkpoint()
            with self.aside.turn(True):
                for second in range(self.reader.readers):
                    lines, bounds = self.text_lines(region, lang, bool(second))
                    if places := [region_of(box, bounds) for box in matches(lines, wanted)]:
                        break
            self.aimed = ("found", places[0]) if places else ("expected", bounds)
            if places:
                break
            if time.monotonic() >= deadline:
                raise MissingTarget(f"OCR text was not found: {wanted}")
            time.sleep(.15)
        if operation == "find" or operation == "wait":
            return places[0]
        if len(places) > 1:
            raise AmbiguousTarget(f"Screen text matched {len(places)} places: {wanted}")
        return self.windows().mouse(operation, *places[0].center)

    def nearest(self, pattern, region):
        hits = self.find_all(replace(pattern, similarity=NEAREST), region, limit=1, every=True)
        return f" Closest match: {math.floor(hits[0].confidence * 100)}%" if hits else ""
