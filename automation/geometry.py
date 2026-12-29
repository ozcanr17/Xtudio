from dataclasses import dataclass

from app.language import tr
from .errors import StepError

SCALES = (1.0, .9, 1.1, .8, 1.25, 1.5)
REACH, REACH_LIMITS = (75, 150), (25, 400)


def reach_of(record):
    try:
        low, high = (int(value) for value in record.get("size_range") or REACH)
    except (TypeError, ValueError):
        return REACH
    return min(100, max(REACH_LIMITS[0], low)), max(100, min(REACH_LIMITS[1], high))


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self):
        if self.width <= 0 or self.height <= 0:
            raise ValueError("A region needs positive width and height.")

    @property
    def center(self):
        return self.x + self.width // 2, self.y + self.height // 2

    def offset(self, dx, dy):
        return Region(self.x + dx, self.y + dy, self.width, self.height)

    def expand(self, pixels):
        return Region(self.x - pixels, self.y - pixels,
                      self.width + 2 * pixels, self.height + 2 * pixels)

    def intersect(self, other):
        x, y = max(self.x, other.x), max(self.y, other.y)
        right, bottom = min(self.x + self.width, other.x + other.width), min(
            self.y + self.height, other.y + other.height)
        return Region(x, y, right - x, bottom - y) if right > x and bottom > y else None

    def as_dict(self):
        return {"left": self.x, "top": self.y, "width": self.width, "height": self.height}

    def _vision(self):
        from .runtime import current
        return current().vision

    def click(self, pattern, **params):
        return self._vision().perform("click", pattern, region=self, **params)

    def wait(self, pattern, timeout=10):
        return self._vision().perform("wait_visible", pattern, region=self, timeout=timeout)

    def exists(self, pattern):
        return self._vision().perform("exists", pattern, region=self)

    def screenshot(self, path=None):
        return self._vision().screenshot(path, self)

    def ocr(self, **params):
        return self._vision().ocr(self, **params)


def to_physical(rect, *, origin=(0, 0), factor=1.0):
    if factor <= 0:
        raise ValueError("Coordinate scale must be positive.")
    x, y, width, height = rect
    left, top = round(x * factor), round(y * factor)
    right, bottom = round((x + width) * factor), round((y + height) * factor)
    return Region(origin[0] + left, origin[1] + top, right - left, bottom - top)


def offset(at):
    try:
        across, down = (float(part) for part in (at.split(",") if isinstance(at, str) else at))
    except (TypeError, ValueError) as exc:
        raise StepError(tr("Tıklanacak noktayı iki sayıyla yaz. Örnek: 40, -25")) from exc
    return across, down
