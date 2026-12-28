import copy

from app.language import tr
from app.projects.project import holds, new_id, read_json, write_json
from automation.steps import inserted, level_after, moved, replaced, settled, shifted, tidied, without

LIMIT = 100


def copies(steps):
    result = copy.deepcopy(steps)
    for step in result:
        step["id"] = new_id()
    return result

OPENING = {"web.open", "web.navigate", "web.recorded_page"}


def on_page(step):
    target = step.get("target")
    return step["action"] in OPENING or isinstance(target, dict) and target.get("engine") == "web"


class StepList:
    __slots__ = ("steps", "past", "future", "editing")

    def __init__(self, steps=()):
        self.steps = list(steps)
        self.past, self.future = [], []
        self.editing = None

    def remember(self, editing=None):
        if editing is None or editing != self.editing:
            self.past.append(copy.deepcopy(self.steps))
            del self.past[:-LIMIT]
            self.future.clear()
        self.editing = editing

    def restore(self, source, target):
        if not source:
            return False
        target.append(copy.deepcopy(self.steps))
        self.steps = source.pop()
        self.editing = None
        return True

    def undo(self):
        return self.restore(self.past, self.future)

    def redo(self):
        return self.restore(self.future, self.past)

    def insert(self, index, step):
        self.remember()
        self.steps = settled([*self.steps[:index], step, *self.steps[index:]])

    def insert_all(self, index, steps, level=None):
        self.remember()
        self.steps = inserted(self.steps, index, steps, level)

    def remove(self, *rows):
        self.remember()
        self.steps = without(self.steps, rows)

    def move(self, source, target):
        if source == target or not (0 <= source < len(self.steps) and 0 <= target < len(self.steps)):
            return False
        steps = moved(self.steps, source, target)
        if steps is None or steps == self.steps:
            return False
        self.remember()
        self.steps = steps
        return True

    def update(self, index, step):
        self.remember(step["id"])
        self.steps = replaced(self.steps, index, step)


class Draft(StepList):
    __slots__ = ("transferred", "base", "end", "tabs", "tab", "level")

    def __init__(self, steps=()):
        super().__init__(steps)
        self.transferred = False
        self.base = self.end = None
        self.tabs, self.tab, self.level = None, 0, 0

    def remember(self, editing=None):
        super().remember(editing)
        self.transferred = False

    def restore(self, source, target):
        restored = super().restore(source, target)
        self.transferred = self.transferred and not restored
        return restored

    def append(self, step):
        self.remember()
        self.steps.append(step)

    def clear(self):
        self.remember()
        self.steps = []
        self.tabs, self.tab = None, 0

    def last_url(self, end=None):
        return next((step["params"].get("url", "") for step in reversed(self.steps[:end])
                     if step["action"] in {"web.navigate", "web.recorded_page"}), "")

    def continuation(self, at=None):
        before = self.steps[:at]
        if not any(map(on_page, before)) or before[-1]["action"] == "web.close":
            return {}
        return {"continued": True, "tabs": self.tabs, "tab": self.tab, "last_url": self.last_url(at)}

    def begin(self, at=None, afresh=False):
        self.remember()
        if afresh:
            self.steps, self.tabs, self.tab = [], None, 0
        self.base = self.end = len(self.steps) if at is None else at
        self.level = 0 if at is None else level_after(self.steps, at)

    def record(self, steps):
        previous = self.steps[self.base:self.end]
        for old, step in zip(previous, steps):
            if old["action"] == step["action"]:
                step["id"] = old["id"]
        self.steps[self.base:self.end] = shifted(steps, self.level)
        self.end = self.base + len(steps)

    def finish(self, tabs, tab):
        changed = self.end > self.base
        if not changed and self.past:
            self.past.pop()
        self.base = self.end = None
        if changed:
            self.tabs, self.tab = tabs, tab
        return changed

    def copies(self):
        return copies(self.steps)

    def save(self, path):
        if self.steps:
            document = {"version": 1, "transferred": self.transferred, "steps": self.steps}
            if not holds(path, document):
                write_json(path, document)
        elif path.is_file():
            path.unlink()

    @classmethod
    def load(cls, path):
        data = read_json(path)
        steps = data.get("steps") if isinstance(data, dict) and data.get("version") == 1 else None
        if not isinstance(steps, list) or not all(isinstance(step, dict) and step.get("id") and isinstance(step.get("action"), str)
                                                  and isinstance(step.get("params", {}), dict) for step in steps):
            raise ValueError(tr("Kayıtlı taslak okunamadı."))
        draft = cls([tidied({"params": {}, "target": "", **step}) for step in steps])
        draft.transferred = bool(data.get("transferred"))
        return draft
