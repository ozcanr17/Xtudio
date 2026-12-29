from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.language import tr

READ = Path(__file__).with_name("shapes.js").read_text(encoding="utf-8").strip()
SIDE, MOST, SAME, SHIFTS = 24, 4, .9, (-1, 0, 1)


def grid(mark):
    import numpy as np
    return np.array([int(level) for level in mark], np.float32).reshape(SIDE, SIDE) / 9


@lru_cache(4096)
def closeness(one, two):
    import numpy as np
    if one == two:
        return 1.0
    first, second, best = grid(one), np.pad(grid(two), 1), 0.0
    for down in SHIFTS:
        for across in SHIFTS:
            moved = second[1 + down:1 + down + SIDE, 1 + across:1 + across + SIDE]
            best = max(best, float(np.minimum(first, moved).sum() / max(1e-6, np.maximum(first, moved).sum())))
    return best


def same_shape(one, two):
    return any(closeness(first, second) >= SAME for first in one.get("marks") or () for second in two.get("marks") or ())


def with_shapes(locator, items, controls):
    found = locator.evaluate_all(READ, [controls, SIDE, MOST])
    for item in items:
        item["marks"] = found.get(str(item["index"])) or []
    if len(items) > 2:
        shared = {mark for mark, total in Counter(mark for item in items for mark in set(item["marks"])).items() if total == len(items)}
        for item in items:
            item["marks"] = [mark for mark in item["marks"] if mark not in shared] or item["marks"]
    return items


def unread(items):
    lacking = sum(not item["marks"] for item in items)
    return tr("{} öğenin şekli okunamadı.", lacking) if lacking else ""
