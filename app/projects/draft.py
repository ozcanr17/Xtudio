import copy

from app.language import tr
from app.projects.project import new_id, new_step, read_json, write_json
from automation.steps import tidied

LIMIT = 100


def copies(steps):
    result = copy.deepcopy(steps)
    for step in result:
        step["id"] = new_id()
    return result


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
        self.steps.insert(index, step)

    def insert_all(self, index, steps):
        self.remember()
        self.steps[index:index] = steps

    def remove(self, *rows):
        self.remember()
        for row in sorted(rows, reverse=True):
            self.steps.pop(row)

    def move(self, source, target):
        if source == target or not (0 <= source < len(self.steps) and 0 <= target < len(self.steps)):
            return False
        self.remember()
        self.steps.insert(target, self.steps.pop(source))
        return True

    def update(self, index, step):
        self.remember(step["id"])
        self.steps[index] = step


class Draft(StepList):
    __slots__ = ("transferred", "base", "end", "tabs", "tab")

    def __init__(self, steps=()):
        super().__init__(steps)
        self.transferred = False
        self.base = self.end = None
        self.tabs, self.tab = None, 0

    def remember(self, editing=None):
        super().remember(editing)
        self.transferred = False

    def restore(self, source, target):
        restored = super().restore(source, target)
        self.transferred = self.transferred and not restored
        return restored

    def append(self, step, browser, url):
        self.remember()
        if not self.steps:
            self.steps.extend([new_step("web.open", params={"browser": browser}), new_step("web.navigate", params={"url": url})])
        self.steps.append(step)

    def clear(self):
        self.remember()
        self.steps = []
        self.tabs, self.tab = None, 0

    def last_url(self, end=None):
        return next((step["params"].get("url", "") for step in reversed(self.steps[:end])
                     if step["action"] in {"web.navigate", "web.recorded_page"}), "")

    def continuation(self, at=None):
        if not self.steps[:at]:
            return {}
        return {"continued": True, "tabs": self.tabs, "tab": self.tab, "last_url": self.last_url(at)}

    def begin(self, at=None):
        self.remember()
        self.base = self.end = len(self.steps) if at is None else at

    def record(self, steps):
        previous = self.steps[self.base:self.end]
        for old, step in zip(previous, steps):
            if old["action"] == step["action"]:
                step["id"] = old["id"]
        self.steps[self.base:self.end] = steps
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
            path.parent.mkdir(parents=True, exist_ok=True)
            write_json(path, {"version": 1, "transferred": self.transferred, "steps": self.steps})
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
