import math
from keyword import iskeyword

from app.language import tr

SKIPPED = {"comment"}
NOT_NOW = tr("Şu an yapılamadı, sıradaki alternatife geçildi.")
WAIT_SECONDS = 5
CONDITIONS = {"flow.if_visible", "flow.if_text", "flow.if_value", "flow.if_variable"}
LOOPS = {"flow.each_row": "satir", "flow.each_value": "deger", "flow.repeat": "sira"}
OTHERWISE = "flow.else"
SHARED = "flow.shared"
FIRST = "flow.first"
HEADERS = {*CONDITIONS, *LOOPS, OTHERWISE, FIRST}
VERDICT = {"expected", "actual", "passed"}
PROOFS, PAUSES = {"python", "library.call"}, {"runtime.wait", "web.wait_load"}
PLAIN = {*LOOPS, OTHERWISE, FIRST, "comment"}
CONDITION_SECONDS, OPTION_SECONDS = 5, 2
ABSENT = {"assert.not_exists", "assert.hidden", "object.wait_hidden", "object.wait_detached"}
BRIEF = ("object.", "assert.", "vision.")


def reach_of(source):
    metadata = source.get("metadata") or {}
    return {key: found for key in ("reach", "look") if (found := source.get(key) or metadata.get(key))}


def loop_name(action, params):
    name = str((params or {}).get("name") or "")
    return name if name.isidentifier() and not iskeyword(name) else LOOPS[action]


def is_condition(step):
    action = step.get("action")
    return action in CONDITIONS or bool(step.get("condition")) and action not in PLAIN


def is_header(step):
    return step.get("action") in HEADERS and not step.get("missed") or is_condition(step)


def patience(step, default):
    return min(default, CONDITION_SECONDS) if is_condition(step) and str(step.get("action")).startswith(BRIEF) else default


def level_of(step):
    return step.get("level") or 0


def leveled(step, level):
    if level_of(step) == level:
        return step
    result = {key: value for key, value in step.items() if key != "level"}
    return {**result, "level": level} if level else result


def level_after(steps, index):
    return level_of(steps[index - 1]) + is_header(steps[index - 1]) if index > 0 else 0


def block_end(steps, index):
    level = level_of(steps[index])
    return next((row for row in range(index + 1, len(steps)) if level_of(steps[row]) <= level), len(steps)) if is_header(steps[index]) else index + 1


def ensured(steps, index):
    for row in owners(steps, index):
        closing = steps[row].get("action") == OTHERWISE
        step = steps[owner_of(steps, row)] if closing and owner_of(steps, row) is not None else steps[row]
        params = step.get("params") or {}
        if step.get("action") == "flow.if_variable" and params.get("present", True) != closing:
            yield str(params.get("variable", "")).partition(".")[0]


def chain_end(steps, index):
    end = block_end(steps, index)
    if is_condition(steps[index]) and end < len(steps) and steps[end].get("action") == OTHERWISE and level_of(steps[end]) == level_of(steps[index]):
        return block_end(steps, end)
    return end


def rails(steps, hidden=()):
    result = [""] * len(steps)
    for index, step in enumerate(steps):
        if not is_header(step):
            continue
        end, closing = block_end(steps, index), step.get("action") == OTHERWISE
        goes_on, last = chain_end(steps, index) != end, max(row for row in range(index, end) if row not in hidden or row == index)
        for row in range(index, end):
            above, below = row > index or closing, goes_on or row < last
            result[row] += ("+" if row == index else "|") if above and below else "'" if above and row == index else "L" if above else "," if below else " "
    return result


def settled(steps):
    result, opened = [], []
    for step in steps:
        wanted, level = max(0, level_of(step)), min(max(0, level_of(step)), level_after(result, len(result)))
        if step.get("action") == OTHERWISE:
            if (owner := next((entry for entry in reversed(opened) if entry[1] and entry[0] <= wanted), None)) is not None:
                level, owner[1] = owner[0], False
                opened = [entry for entry in opened if entry[0] < level]
        opened = [entry for entry in opened if entry[0] < level]
        result.append(leveled(step, level))
        if is_header(step):
            opened.append([level, is_condition(step)])
    return result


def owner_of(steps, index):
    level = level_of(steps[index])
    row = next((row for row in range(index - 1, -1, -1) if level_of(steps[row]) <= level), None)
    return row if row is not None and level_of(steps[row]) == level and is_condition(steps[row]) else None


def unfolded(project, steps, seen=()):
    for step in steps or ():
        if not step.get("enabled", True):
            continue
        yield step
        key = (step.get("params") or {}).get("shared")
        if step.get("action") == SHARED and key not in seen:
            try:
                inner = project.lookup("shared_steps", str(key))[1].get("steps")
            except (OSError, ValueError):
                continue
            yield from unfolded(project, inner, (*seen, key))


def finding(output):
    return output["actual"] if isinstance(output, dict) and VERDICT <= output.keys() else output


def proves(step):
    action = str(step.get("action"))
    return not is_condition(step) and (action.startswith("assert.") or action in PROOFS or "wait" in action and action not in PAUSES)


def unchecked(project, case):
    hooks = [case.get(name) or [] for name in ("setup", "teardown")]
    if case.get("mode", "steps") != "steps" or any(isinstance(hook, str) for hook in hooks):
        return False
    steps = list(unfolded(project, [*hooks[0], *(case.get("steps") or ()), *hooks[1]]))
    return bool(steps) and not any(map(proves, steps))


def orphans(steps):
    result, former = set(), {}
    for index, step in enumerate(steps):
        level = level_of(step)
        if step.get("action") == OTHERWISE and not former.get(level):
            result.add(index)
        former = {key: value for key, value in former.items() if key < level}
        former[level] = is_condition(step)
    return result


def owners(steps, index):
    result, level = [], level_of(steps[index])
    for row in range(index - 1, -1, -1):
        if level_of(steps[row]) < level:
            level = level_of(steps[row])
            result.append(row)
    return result


def running(steps, selection=(), from_step=None):
    loops = lambda index: [row for row in owners(steps, index) if steps[row].get("action") in LOOPS]
    if from_step is not None:
        return set(range(min([from_step, *loops(from_step)]), len(steps)))
    return {row for index in selection for row in (index, *loops(index))} if selection else set(range(len(steps)))


class Walk:
    __slots__ = ("steps", "active", "rounds", "bound", "phase")

    def __init__(self, steps, active):
        self.steps, self.active, self.rounds, self.bound, self.phase = steps, active, [], {}, ""

    def step(self, index):
        step = bounded_wait(self.steps, index)
        if self.phase == "option":
            return as_option(step)
        return {**step, "params": {**(step.get("params") or {}), "missed": True}} if self.phase == "missed" else step

    def ask(self, index, phase):
        self.phase = phase
        reply = yield index, True
        self.phase = ""
        return reply

    @property
    def repeated(self):
        return any(number > 1 for number in self.rounds)

    def skip(self, first, last):
        for index in range(first, last):
            if index in self.active:
                yield index, False

    def visits(self, index=0, last=None):
        former, last = None, len(self.steps) if last is None else last
        while index < last:
            step, end = self.steps[index], block_end(self.steps, index)
            action, decided, former = step.get("action"), former, None
            if index not in self.active:
                if is_header(step) and (yield from self.visits(index + 1, end)):
                    return True
            elif action == OTHERWISE and decided is not False or is_header(step) and not step.get("enabled", True):
                former = True if action != OTHERWISE else None
                yield from self.skip(index, end)
            else:
                output, failure = yield index, True
                if failure == "stop":
                    return True
                if action in LOOPS and not failure:
                    if (yield from self.repeat(step, index, end, output)):
                        return True
                elif action == FIRST:
                    if not failure and (yield from self.choose(index, end)):
                        return True
                elif is_header(step):
                    former = bool(failure or output)
                    if output and not failure:
                        if (yield from self.visits(index + 1, end)):
                            return True
                    else:
                        yield from self.skip(index + 1, end)
            index = end
        return False

    def choose(self, index, end):
        row, done, asked = index + 1, False, False
        while row < end:
            step, stop, inner = self.steps[row], chain_end(self.steps, row), block_end(self.steps, row)
            action = step.get("action")
            if done or row not in self.active or not step.get("enabled", True) or action in SKIPPED:
                yield from self.skip(row, stop)
            elif not action or action in PLAIN:
                done = True
                if (yield from self.visits(row, stop)):
                    return True
            else:
                asked = True
                output, failure = yield from self.ask(row, "" if is_condition(step) else "option")
                if failure == "stop":
                    return True
                done = bool(output) and not failure
                if done and (yield from self.visits(row + 1, inner)):
                    return True
                yield from self.skip(inner if done else row + 1, stop if done else inner)
                if not done and inner < stop:
                    done = True
                    if self.steps[inner].get("enabled", True):
                        _, failure = yield inner, True
                        if failure == "stop" or (yield from self.visits(inner + 1, stop)):
                            return True
                    else:
                        yield from self.skip(inner, stop)
            row = stop
        if asked and not done and (self.steps[index].get("params") or {}).get("on_none") != "next":
            _, failure = yield from self.ask(index, "missed")
            return failure == "stop"
        return False

    def repeat(self, step, index, end, items):
        params = step.get("params") or {}
        name = loop_name(step["action"], params)
        before = self.bound.get(name)
        if not items:
            yield from self.skip(index + 1, end)
        for number, item in enumerate(items or (), 1):
            self.bound[name] = item
            self.rounds.append(number)
            broken = yield from self.visits(index + 1, end)
            self.rounds.pop()
            if broken and params.get("on_error") != "next":
                return True
        self.bound.pop(name, None)
        if before is not None:
            self.bound[name] = before
        return False


def merged_status(former, status, repeated):
    order = ("SKIP", "UNMET", "PASS", "MET", "RUNNING", "CANCELLED", "FAIL", "ERROR")
    return former if repeated and former in order and former != "RUNNING" and order.index(former) > order.index(status) else status


def without(steps, rows):
    result, gone = list(steps), set(rows)
    for row in sorted(rows, reverse=True):
        if row in gone and is_condition(steps[row]):
            end = block_end(steps, row)
            if chain_end(steps, row) != end:
                gone.add(end)
    for row in gone:
        for child in range(row + 1, block_end(steps, row)):
            result[child] = leveled(result[child], max(0, level_of(result[child]) - 1))
    return settled([step for index, step in enumerate(result) if index not in gone])


def shifted(steps, base):
    lowest = min(map(level_of, steps), default=0)
    return [leveled(step, level_of(step) - lowest + base) for step in steps]


def moved(steps, source, target):
    size = chain_end(steps, source) - source
    line = target + (target > source)
    if source < line <= source + size:
        line = source + size + 1
    if line > len(steps):
        return None
    block, rest = steps[source:source + size], [*steps[:source], *steps[source + size:]]
    place = line if line <= source else line - size
    lowest = level_of(rest[place]) + (rest[place].get("action") == OTHERWISE) if place < len(rest) else 0
    inside, own = level_after(rest, place), level_of(block[0])
    base = inside if place and is_header(rest[place - 1]) else max(lowest, min(own, inside))
    return settled([*rest[:place], *shifted(block, base), *rest[place:]])


def expanded(steps, rows):
    return sorted({child for row in rows for child in range(row, chain_end(steps, row))})


def nested(steps, rows, change):
    taken = expanded(steps, rows)
    if not taken or taken != list(range(taken[0], taken[-1] + 1)) or steps[taken[0]].get("action") == OTHERWISE:
        return None
    first, last = taken[0], taken[-1] + 1
    block, level = steps[first:last], level_of(steps[first])
    if change > 0:
        result = settled([*steps[:first], *shifted(block, level + 1), *steps[last:]])
        return result if level_of(result[first]) > level else None
    parent = next(iter(owners(steps, first)), None)
    if parent is None:
        return None
    end = chain_end(steps, parent)
    return settled([*steps[:first], *steps[last:end], *shifted(block, level_of(steps[parent])), *steps[end:]])


def inserted(steps, index, new, level=None):
    if level is None:
        level = level_after(steps, index) if index < len(steps) or index and is_header(steps[index - 1]) else 0
    return settled([*steps[:index], *shifted(new, level), *steps[index:]])


def replaced(steps, row, step):
    end, result = block_end(steps, row), [*steps[:row], step, *steps[row + 1:]]
    if is_condition(steps[row]) and not is_condition(step) and chain_end(steps, row) != end:
        result = without(result, [end])
    return settled(result)


def enclosed(steps, rows, head):
    taken = expanded(steps, rows)
    if not taken or taken != list(range(taken[0], taken[-1] + 1)) or steps[taken[0]].get("action") == OTHERWISE:
        return None
    first, last = taken[0], taken[-1] + 1
    level = level_of(steps[first])
    return settled([*steps[:first], leveled(head, level), *shifted(steps[first:last], level + 1), *steps[last:]])


def condition_of(steps, index):
    if not 0 <= index < len(steps):
        return None
    chain = [row for row in (index, *owners(steps, index)) if is_condition(steps[row])]
    return next((row for row in chain if chain_end(steps, row) == block_end(steps, row)), None)


def idle(steps):
    return {child for row, step in enumerate(steps) if is_header(step) and not step.get("enabled", True)
            for child in range(row + 1, block_end(steps, row))}


def wait_params(seconds=WAIT_SECONDS):
    return {"seconds": seconds, "until_next": True}


def tidy_seconds(seconds):
    step = .25 if seconds <= 1 else .5
    return math.ceil(round(seconds / step, 3)) * step


def tidied(step):
    seconds = (step.get("params") or {}).get("seconds")
    if step.get("action") != "runtime.wait" or step.get("measured") is None or seconds != step["measured"]:
        return step
    return {**step, "params": {**step["params"], "seconds": tidy_seconds(seconds)}}


def following_target(steps, index):
    for step in steps[index + 1:]:
        if step.get("enabled", True) and step.get("action") not in SKIPPED:
            action = step.get("action", "")
            return step.get("target") or None if action.startswith(("object.", "assert.", "audio.")) else None
    return None


def spare_waits(steps):
    return [row for row, step in enumerate(steps) if step.get("action") == "runtime.wait" and step.get("measured") is not None
            and (step.get("params") or {}).get("until_next") and following_target(steps, row)]


def as_option(step):
    timed = str(step.get("action")).startswith(BRIEF) and step.get("timeout") is None
    return {**step, "condition": True, "option": True, **({"timeout": OPTION_SECONDS} if timed else {})}


def probe_of(step):
    action, params = str(step.get("action") or ""), step.get("params") or {}
    if action in {"flow.if_text", "web.wait_text", "assert.page_text"}:
        return {"text": params.get("expected", "")} if params.get("present", True) else None
    if action in ABSENT or params.get("visible") is False or not step.get("target"):
        return None
    return {"target": step["target"]} if action.startswith((*BRIEF, "flow.if_visible")) else None


def options_of(steps, index):
    row, end = index + 1, block_end(steps, index)
    while row < end:
        if steps[row].get("enabled", True) and steps[row].get("action") not in SKIPPED:
            yield row
        row = chain_end(steps, row)


def lowered(steps):
    index = next((row for row, step in enumerate(steps) if step.get("action") == FIRST), None)
    if index is None:
        return list(steps)
    end, level, result = block_end(steps, index), level_of(steps[index]), []
    rest, head = steps[end:], steps[index]
    if not head.get("enabled", True):
        return [*steps[:index], *lowered(rest)]
    closed = False
    for row in options_of(steps, index):
        step, stop = steps[row], chain_end(steps, row)
        block = steps[row:stop]
        if step.get("action") and step["action"] not in PLAIN and not is_condition(step):
            block = [{**step, "condition": True}, *block[1:]]
        result += shifted(block, level)
        if not is_condition(block[0]) or stop != block_end(steps, row):
            closed = True
            break
        level += 1
        result.append(leveled({"action": OTHERWISE, "params": {}, "enabled": True}, level - 1))
    if not closed and result:
        lost = leveled({"action": FIRST, "params": {"missed": True}, "enabled": True, "missed": True}, level)
        return [*steps[:index], *lowered(result), lost, *lowered(rest)] if (head.get("params") or {}).get("on_none") != "next" else [*steps[:index], *lowered(result[:-1]), *lowered(rest)]
    return [*steps[:index], *lowered(result), *lowered(rest)]


def bounded_wait(steps, index):
    step = steps[index]
    params = step.get("params") or {}
    if step.get("action") == FIRST:
        return {**step, "params": {**params, "options": [probe_of(steps[row]) for row in options_of(steps, index)]}}
    if step.get("action") != "runtime.wait" or not params.get("until_next"):
        return step
    target = following_target(steps, index)
    return {**step, "params": {**params, "until": target}} if target else step
