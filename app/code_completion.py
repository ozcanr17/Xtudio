import re

from automation.inspection import ascii_key
from automation.operations import free_operations, object_operations, registry, type_label
from automation.steps import FIRST, LOOPS, OTHERWISE
from automation.script import HEADER_NAMES, NOTE, PAGE_OPEN, field_literal, literal
from app.language import tr

STAGES = (tr("Nesne"), tr("İşlem"), tr("Parametre"))
DONE = (tr("Henüz yok"), tr("Nesne"), tr("Nesne, işlem"), tr("Nesne, işlem, parametre"))
LIMIT = 200
TIMEOUT = tr("Adım bu süre içinde tamamlanmazsa test kalır.")


class Suggestion:
    __slots__ = ("text", "kind", "title", "detail", "example", "insert", "back")

    def __init__(self, text, kind, title, detail, example, insert, back=0):
        self.text, self.kind, self.title, self.detail = text, kind, title, detail
        self.example, self.insert, self.back = example, insert, back


class Completion:
    __slots__ = ("stage", "items", "start", "closed")

    def __init__(self, stage, items=(), start=0, closed=False):
        self.stage, self.items, self.start, self.closed = stage, list(items)[:LIMIT], start, closed

    @property
    def done(self):
        return DONE[3 if self.closed else self.stage]


def fold(text):
    return ascii_key(text, "") if text.strip("_ ") else text


def open_call(line):
    stack, quote, skip = [], "", False
    for index, char in enumerate(line):
        if skip:
            skip = False
        elif quote:
            if char == "\\":
                skip = True
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "#":
            return None, "#", []
        elif char in "([{":
            stack.append((index, []))
        elif char in ")]}" and stack:
            stack.pop()
        elif char == "," and stack:
            stack[-1][1].append(index)
    call = stack[-1] if stack and line[stack[-1][0]] == "(" else None
    return call, quote, stack


def headed(operation, text):
    action = next(iter(operation.actions.values()))
    return text if operation.name not in HEADER_NAMES else f"for {LOOPS[action]} in {text}:" if action in LOOPS else f"with {text}:" if action == FIRST else f"if {text}:"


def ranked(items, wanted):
    scored = []
    for item, texts in items:
        folded = [fold(text) for text in texts]
        if not wanted or any(text.startswith(wanted) for text in folded):
            scored.append((0, item))
        elif any(wanted in text for text in folded):
            scored.append((1, item))
    return [item for _, item in sorted(scored, key=lambda pair: pair[0])]


class Completer:
    def __init__(self, names, words=()):
        self.names, self.words = names, sorted(set(words))

    def complete(self, line):
        call, quote, _ = open_call(line)
        if quote == "#":
            return Completion(0)
        if call:
            return self.parameters(line, call, quote)
        if quote:
            return Completion(0)
        if line.rstrip().endswith(")"):
            return Completion(2, closed=True)
        fragment = re.search(r"[\w.]*$", line).group()
        owner, _, last = fragment.rpartition(".")
        start = len(line) - len(last)
        found = self.names.objects.get(owner)
        items = self.children(owner, last)
        if found:
            return Completion(1, self.operations(found, last) + items, start)
        if not owner:
            items += self.free(last, not line[:start].strip())
        elif owner in self.names.pages or items:
            items += ranked([(self.page_open(owner), ("ac", PAGE_OPEN.label))], fold(last))
        return Completion(0, items, start)

    def children(self, owner, last):
        items, wanted = [], fold(last)
        for part, name in self.names.children(owner).items():
            found = self.names.objects.get(name)
            if found:
                place = tr(", {} içinde.", self.place(name)) if "." in name else "."
                items.append((Suggestion(part, self.kind(found), part, f"{found.label}. {self.kind(found)}{place}", name, part + "."), (part, found.label)))
            else:
                inside = next(iter(self.names.children(name)), "ac(…)")
                kind = tr("Sayfa") if name in self.names.pages else tr("Grup")
                items.append((Suggestion(part, kind, part, tr("Seçince içindeki nesneler listelenir."), f"{name}.{inside}", part + "."), (part,)))
        result = ranked(items, wanted)
        if not owner and len(wanted) > 1:
            known = {item.insert for item in result}
            deep = [(Suggestion(name, self.kind(found), name, f"{found.label}. {self.kind(found)}.", name, name + "."),
                     (name.rpartition(".")[2], found.label)) for name, found in self.names.objects.items() if "." in name and name + "." not in known]
            result += ranked(deep, wanted)
        return result

    def place(self, name):
        return name.rpartition(".")[0]

    def kind(self, found):
        return tr("Görsel deseni") if found.engine == "vision" else type_label(found.entry)

    def page_open(self, owner):
        url = literal(self.names.pages.get(owner) or "https://")
        return Suggestion("ac", tr("Sayfa"), PAGE_OPEN.label, PAGE_OPEN.description, f"{owner}.ac({url})", "ac(")

    def operations(self, found, last):
        uses, checks, others = object_operations(found.engine, found.entry)
        items = [(self.operation(item, f"{found.name.rpartition('.')[2]}.{item.name}", found), (item.name, item.label))
                 for item in (*uses, *checks, *others)]
        return ranked(items, fold(last))

    def operation(self, item, path, found=None):
        first = next((self.example(item, field, found)[0] for field in item.fields if field.required or field.name == "beklenen"), "")
        return Suggestion(item.name, item.topic, item.label, item.description, headed(item, f"{path}({first})"), item.name + "(")

    def free(self, last, opening=False):
        wanted = fold(last)
        items = ranked([(self.operation(item, item.name), (item.name, item.label)) for item in (*free_operations(), NOTE) if OTHERWISE not in item.actions.values()], wanted)
        for item in items if opening else ():
            if item.text in HEADER_NAMES:
                item.insert = headed(registry()[item.text], item.insert).removesuffix(":")
        words = [(Suggestion(word, "Python", word, tr("Python testlerinde kullanılabilir."), word, word), (word,)) for word in self.words]
        return items + (ranked(words, wanted) if wanted else [])

    def example(self, operation, field, found):
        entry = found.entry if found else {}
        if field.choices:
            value = field.default if field.default is not None else field.choices[0][0]
            return field_literal(operation, field, value), 0
        value = field.default
        if value is None and field.name == "beklenen":
            value = field.hint or str(entry.get("value" if operation.name.startswith("degeri") else "text") or "")[:80]
        if value is None and field.name == "url" and found is None:
            value = ""
        if value is None and field.name == "secenek":
            option = next(iter(entry.get("options") or ()), "")
            value = option.get("label") or option.get("text") or option.get("value") or "" if isinstance(option, dict) else option
        if value is None:
            value = 0 if field.kind == "number" else ""
        return literal(value), int(value == "")

    def parameters(self, line, call, quote):
        start, commas = call
        path = re.search(r"[\w.]*$", line[:start]).group()
        operation, found = self.lookup(path, line[start + 1:])
        cut = commas[-1] + 1 if commas else start + 1
        text = line[cut:]
        cut += len(text) - len(text.lstrip())
        text = text.lstrip()
        if operation is None or quote and "=" not in text:
            return Completion(2)
        used = {name for name in re.findall(r"(\w+)\s*=(?!=)", line[start:cut])}
        pieces = [line[left + 1:right] for left, right in zip([start, *commas], commas)]
        used |= {field.name for field, piece in zip(operation.fields, pieces) if "=" not in piece.split('"')[0]}
        items, name = [], re.match(r"(\w+)\s*=", text)
        for field in operation.fields:
            if field.name in used or name and field.name != name[1]:
                continue
            if name and field.choices:
                for key, label, _ in field.choices:
                    value = f"{field.name}={field_literal(operation, field, key)}"
                    items.append((Suggestion(value, label, field.label, operation.description, f"{operation.name}({value})", value + ", "), (value,)))
                continue
            sample, back = self.example(operation, field, found)
            if found is None and operation is PAGE_OPEN:
                sample, back = literal(self.names.pages.get(path.rpartition(".")[0]) or ""), 0
            value = f"{field.name}={sample}"
            items.append((Suggestion(value, tr("saniye") if "sure" in field.name or "saniye" in field.name else tr("değer"), field.name,
                                     f"{field.label}. {operation.description}", f"{operation.name}({value})",
                                     value + ("" if back else ", "), back), (field.name, field.label)))
        if not name and "zaman_asimi" not in used and not operation.name.startswith(("bekle", "not_ekle")):
            items.append((Suggestion("zaman_asimi=10", tr("saniye"), "zaman_asimi", TIMEOUT, f"{operation.name}(…, zaman_asimi=10)",
                                     "zaman_asimi=10, "), ("zaman_asimi", tr("Zaman aşımı"))))
        result = self.matching(items, text, bool(name))
        missing = any(field.required and field.default is None and field.name not in used for field in operation.fields)
        if not text:
            ending = re.sub(r"[,\s]+$", "", line[start + 1:])
            finish = Suggestion(")", tr("satırı bitir"), tr("Satırı bitir"), tr("Yazılmayan parametreler varsayılan değeriyle çalışır."),
                                f"{operation.name}({ending})", ")")
            result = result + [finish] if missing else result[:0] + ([finish] + result if used or not operation.fields else result + [finish])
        return Completion(2, result, cut)

    def matching(self, items, text, exact):
        if not exact:
            return ranked(items, fold(text))
        plain = text.replace(" ", "").casefold()
        return [item for item, _ in items if item.text.replace(" ", "").casefold().startswith(plain) and item.text != text.rstrip()]

    def lookup(self, path, inside):
        if path == "action":
            return None, None
        owner, _, name = path.rpartition(".")
        if not owner:
            operation = NOTE if name == NOTE.name else registry().get(name)
            return (operation if operation and operation.target_kind != "object" else None), None
        if name == PAGE_OPEN.name and self.names.is_group(owner):
            return PAGE_OPEN, None
        found, operation = self.names.find(owner), registry().get(name)
        return (operation if found and operation and operation.target_kind == "object" else None), found
