import ast
import copy
import difflib
import io
import json
import tokenize

from .actions import ACTIONS
from .inspection import ascii_key
from app.language import tr
from .operations import IMAGE_NAMES, STATE, USE, Field, Operation, describe_step, registry

HIDDEN = "\0gizli"
HIDDEN_NAME = "gizli_deger"
WRITES = {"object.write", "object.append"}
PAGE_OPEN = Operation("ac", tr("Sayfayı aç"), USE, "web.navigate", (Field("url", tr("Sayfa adresi"), "url", required=True),),
                      topic=tr("Sayfa"), description=tr("Sayfayı bu adreste açar."))
NOTE = Operation("not_ekle", tr("Not ekle"), USE, "comment", (Field("metin", tr("Not"), "description", required=True, blank=True),),
                 topic=tr("Not"), description=tr("Teste bir not ekler. Not çalıştırılmaz."))
EMPTY = "bos_adim"
COMMON = ("zaman_asimi", "etkin", "kaydet", "devam_et")
STATES = {key.upper(): key for key, _, _ in registry()[STATE].fields[0].choices}
UNSUPPORTED = (
    ((ast.For, ast.While, ast.AsyncFor), tr("Döngü adım listesinde gösterilemez.")),
    ((ast.If, ast.Match), tr("Koşul adım listesinde gösterilemez.")),
    ((ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef), tr("Ek fonksiyon veya sınıf adım listesinde gösterilemez.")),
    ((ast.Assign, ast.AnnAssign, ast.AugAssign), tr("Atama adım listesinde gösterilemez. Sonucu saklamak için işleme kaydet=\"ad\" yaz.")),
    ((ast.Import, ast.ImportFrom), tr("Bu içe aktarma adım listesinde gösterilemez.")),
    ((ast.With, ast.Try), tr("Bu blok adım listesinde gösterilemez.")),
)
OTHER = tr("Bu satır adım listesinde gösterilemez.")
STEP_FIELDS = ("action", "target", "params", "timeout", "enabled", "store")


class ScriptError(ValueError):
    def __init__(self, message, convertible=False):
        super().__init__(message)
        self.convertible = convertible


class Issue:
    __slots__ = ("line", "message", "convertible")

    def __init__(self, line, message, convertible=False):
        self.line, self.message, self.convertible = line, message, convertible


class Statement:
    __slots__ = ("line", "spec", "target")

    def __init__(self, line, spec, target=None):
        self.line, self.spec, self.target = line, spec, target


def literal(value):
    if isinstance(value, str):
        return HIDDEN_NAME if value == HIDDEN else json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(map(literal, value)) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{literal(key)}: {literal(item)}" for key, item in value.items()) + "}"
    return repr(value)


def field_literal(operation, field, value):
    if operation.name == STATE and value in STATES.values():
        return "Durum." + value.upper()
    return literal(value)


def bind(operation, args, kwargs):
    kwargs = dict(kwargs)
    common = {name: kwargs.pop(name) for name in COMMON if name in kwargs}
    fields = operation.fields
    if len(args) > len(fields):
        raise ScriptError(tr("{} en çok {} değer alır.", operation.name, len(fields)))
    values = {field.name: value for field, value in zip(fields, args)}
    for name, value in kwargs.items():
        if operation.field(name) is None:
            known = ", ".join([field.name for field in fields] + ["zaman_asimi"])
            raise ScriptError(tr("{} işleminde “{}” parametresi yok. Kullanılabilenler: {}.", operation.name, name, known))
        if name in values:
            raise ScriptError(tr("“{}” iki kez verilmiş.", name))
        values[name] = value
    for name, value in values.items():
        field = operation.field(name)
        keys = [choice[0] for choice in field.choices]
        if field.kind == "choice" and value not in keys and not (isinstance(value, str) and "${" in value):
            raise ScriptError(tr("“{}” için şunlardan birini kullan: ", name) + ", ".join(field_literal(operation, field, key) for key in keys) + ".")
    try:
        action, params = operation.build({**operation.defaults(), **values})
    except ValueError as exc:
        raise ScriptError(str(exc)) from exc
    return action, params, common


def finish(action, params, common):
    spec = {"action": action, "params": params}
    timeout = common.get("zaman_asimi")
    if timeout is not None:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ScriptError(tr("zaman_asimi sıfırdan büyük bir sayı olmalı."))
        spec["timeout"] = timeout
    if not isinstance(common.get("etkin", True), bool):
        raise ScriptError(tr("etkin için True veya False kullan."))
    spec["enabled"] = common.get("etkin", True)
    if common.get("kaydet") is not None:
        if not isinstance(common["kaydet"], str) or not common["kaydet"]:
            raise ScriptError(tr("kaydet için bir değişken adı yaz."))
        spec["store"] = common["kaydet"]
    if common.get("devam_et"):
        if not action.startswith("assert."):
            raise ScriptError(tr("devam_et yalnızca kontrol işlemlerinde kullanılır."))
        params["soft"] = True
    return spec


def common_arguments(step):
    result = []
    if step.get("timeout") is not None:
        result.append(f"zaman_asimi={literal(step['timeout'])}")
    if not step.get("enabled", True):
        result.append("etkin=False")
    if step.get("store"):
        result.append(f"kaydet={literal(step['store'])}")
    if (step.get("params") or {}).get("soft"):
        result.append("devam_et=True")
    return result


def arguments(operation, values):
    result, skipped = [], False
    for index, field in enumerate(operation.fields):
        if field.name not in values:
            skipped = True
            continue
        text = field_literal(operation, field, values[field.name])
        if index == 0 and (field.required or operation.name == STATE) and not skipped:
            result.append(text)
        elif values[field.name] != field.default or type(values[field.name]) is not type(field.default):
            result.append(f"{field.name}={text}")
    return result


def render(step, names):
    action, params, target = step["action"], dict(step.get("params") or {}), step.get("target") or ""
    if action == "comment":
        text = step.get("description") or ""
        if text and text == text.strip() and len(text.splitlines()) == 1 and step.get("enabled", True):
            return "# " + text
        return f"not_ekle({', '.join([literal(text), *common_arguments({'enabled': step.get('enabled', True)})])})"
    if not action:
        return f"{EMPTY}({', '.join(common_arguments({'enabled': step.get('enabled', True)}))})"
    name = names.name_of(step) if target else None
    if name and names.objects[name].private and action in WRITES and not str(params.get("value", "")).startswith("${"):
        params["value"] = HIDDEN
    if action == "web.navigate" and set(params) == {"url"} and not target and params["url"] in names.page_by_url:
        page = names.page_by_url[params["url"]]
        return f"{page}.ac({', '.join([literal(params['url']), *common_arguments(step)])})"
    operation, values = describe_step({**step, "params": params})
    kind = operation.target_kind if operation else ""
    if operation and (kind == "object") == bool(name) and (kind or not target):
        try:
            built = bind(operation, [], values)[1]
        except ScriptError:
            built = None
        if built is not None and all(built.get(key) == value for key, value in params.items() if key != "soft"):
            parts = arguments(operation, values)
            if kind and kind != "object" and target:
                parts.append(f"hedef={literal(target)}")
            return f"{name + '.' if name else ''}{operation.name}({', '.join(parts + common_arguments({**step, 'params': params}))})"
    parts = [literal(action)]
    if target:
        parts.append(name or literal(target))
    params.pop("soft", None) if params.get("soft") else None
    parts += common_arguments(step)
    plain = all(key.isidentifier() and key not in COMMON for key in params)
    parts += [f"{key}={literal(value)}" for key, value in params.items()] if plain else [f"**{literal(params)}"]
    return f"action({', '.join(parts)})"


def function_name(name):
    return "test_" + ascii_key(name, "adsiz").removeprefix("test_")


def generate(name, steps, names):
    body = [render(step, names) for step in steps]
    if not any(not line.startswith("#") for line in body):
        body.append("pass")
    return "\n".join([f"def {function_name(name)}():", *("    " + line for line in body)]) + "\n"


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else None


def constant(node):
    if isinstance(node, ast.Name) and node.id == HIDDEN_NAME:
        return HIDDEN
    path = dotted(node)
    if path and path.startswith("Durum."):
        if path[6:] not in STATES:
            raise ScriptError(tr("Durum için şunlardan birini kullan: ") + ", ".join("Durum." + key for key in STATES) + ".")
        return STATES[path[6:]]
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError):
        raise ScriptError(tr("Adımda yalnızca sabit değer kullanılabilir. Değişken için \"${ad}\" yaz."), True) from None


def find_object(path, names):
    found = names.objects.get(path)
    if found is None:
        raise ScriptError(tr("“{}” nesne kataloğunda yok. Ctrl+Boşluk ile önerilere bak.", path))
    return found


def raw_action(node, args, kwargs, names):
    if not args or not isinstance(args[0], str) or args[0] not in ACTIONS and args[0] != "comment":
        raise ScriptError(tr("action için geçerli bir işlem adı yaz."))
    target = args[1] if len(args) > 1 else kwargs.pop("target", "")
    if "timeout" in kwargs:
        kwargs["zaman_asimi"] = kwargs.pop("timeout")
    common = {name: kwargs.pop(name) for name in COMMON if name in kwargs}
    found = target if not isinstance(target, (str, dict)) else None
    if found is None and target:
        name = names.name_of({"target": target})
        found = names.objects[name] if name else None
    return finish(args[0], kwargs, common), found or target


def interpret(node, names):
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        message = next((text for types, text in UNSUPPORTED if isinstance(node, types)), OTHER)
        raise ScriptError(message + tr(" Test Python testine dönüştürülürse bu satır çalışır."), True)
    call, path = node.value, dotted(node.value.func)
    if path is None or any(isinstance(item, ast.Starred) for item in call.args):
        raise ScriptError(OTHER, True)
    kwargs, args = {}, []
    for index, item in enumerate(call.args):
        name = dotted(item)
        if path == "action" and index == 1 and name and name in names.objects:
            args.append(names.objects[name])
        else:
            args.append(constant(item))
    for item in call.keywords:
        value = constant(item.value)
        if item.arg:
            kwargs[item.arg] = value
        elif isinstance(value, dict):
            kwargs.update(value)
    if path == "action":
        spec, target = raw_action(node, args, kwargs, names)
        return spec, target
    owner, _, name = path.rpartition(".")
    if not owner:
        if name == NOTE.name:
            _, params, common = bind(NOTE, args, kwargs)
            return {"action": "comment", "params": {}, "description": str(params["description"]), "enabled": common.get("etkin", True)}, ""
        if name == EMPTY:
            return {"action": "", "params": {}, "enabled": kwargs.get("etkin", True)}, ""
        operation = registry().get(name)
        if operation is None or operation.target_kind == "object":
            raise ScriptError(tr("“{}” bir test işlemi değil. Python testine dönüştürürsen kendi fonksiyonlarını kullanabilirsin.", name)
                              if operation is None else tr("{} bir nesne üzerinde kullanılır. Örnek: sayfa.nesne.{}(…)", name, name), operation is None)
        target = kwargs.pop("hedef", "")
        if operation.target_kind and not target:
            raise ScriptError(tr("{} için hedef=\"…\" yaz.", name))
        return finish(*bind(operation, args, kwargs)), target
    if name == PAGE_OPEN.name and names.is_group(owner):
        return finish(*bind(PAGE_OPEN, args, kwargs)), ""
    operation = registry().get(name)
    target = find_object(owner, names)
    if operation is None or operation.target_kind != "object":
        raise ScriptError(tr("“{}” işlemi bu nesnede yok. Ctrl+Boşluk ile önerilere bak.", name))
    if operation.name in IMAGE_NAMES and target.engine != "vision":
        raise ScriptError(tr("“{}” yalnızca görsellerde kullanılır.", name))
    spec = finish(*bind(operation, args, kwargs))
    value = spec["params"].get("value")
    if target.private and spec["action"] in WRITES and value != HIDDEN and not str(value).startswith("${"):
        raise ScriptError(tr("Parolayı teste yazma. Bunun yerine \"${env:RPA_TEST_PASSWORD}\" gibi bir ortam değişkeni kullan."))
    return spec, target


def comments(source):
    lines, own, inline = source.splitlines(), [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            before = lines[token.start[0] - 1][:token.start[1]]
            (inline if before.strip() else own).append((token.start[0], token.string[1:].strip()))
    return own, inline


def syntax_message(error):
    if isinstance(error, IndentationError):
        return tr("Girinti hatalı. Adımlar fonksiyonun içinde dört boşlukla başlar.")
    return tr("Satır tamamlanmadı veya hatalı yazıldı. Parantez, tırnak ve virgülleri kontrol et.")


def parse(source, names):
    try:
        tree = ast.parse(source)
        own, inline = comments(source)
    except (SyntaxError, ValueError, RecursionError, tokenize.TokenError) as exc:
        return [], [Issue(getattr(exc, "lineno", None) or 1, syntax_message(exc))]
    issues = [Issue(line, tr("Satır sonundaki not adımda saklanamaz. Notu kendi satırına taşı.")) for line, _ in inline]
    result = [Statement(line, {"action": "comment", "params": {}, "description": text, "enabled": True}) for line, text in own]
    body, opened = [], False
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not opened:
            opened = True
            if node.args.args or node.args.kwonlyargs or node.args.vararg or node.args.kwarg or node.decorator_list:
                issues.append(Issue(node.lineno, tr("Test fonksiyonu parametre veya süsleyici almaz."), True))
            body += node.body
        elif not (isinstance(node, ast.ImportFrom) and node.module == "automation"):
            body.append(node)
    for node in body:
        if isinstance(node, ast.Pass):
            continue
        try:
            spec, target = interpret(node, names)
            result.append(Statement(node.lineno, spec, target))
        except ScriptError as exc:
            issues.append(Issue(node.lineno, str(exc), exc.convertible))
    return sorted(result, key=lambda item: item.line), sorted(issues, key=lambda item: item.line)


def target_name(statement):
    return getattr(statement.target, "name", statement.target) or ""


def signature(statement):
    return json.dumps([target_name(statement), statement.spec], sort_keys=True, ensure_ascii=False, default=str)


def step_statement(step, names):
    statements, issues = parse(render(step, names) + "\n", names)
    return statements[0] if len(statements) == 1 and not issues else Statement(0, {"action": step["action"], "opaque": step["id"]})


def updated(old, statement, new_id):
    spec, target = copy.deepcopy(statement.spec), statement.target
    step = {**(copy.deepcopy(old) if old else {"id": new_id()})}
    if spec["params"].get("value") == HIDDEN:
        before = (old or {}).get("params", {}).get("value")
        if before is None or old.get("action") not in WRITES:
            raise ScriptError(tr("Gizli değer yalnızca kendi adımında kalabilir. Yeni satırda \"${env:RPA_TEST_PASSWORD}\" gibi bir ortam değişkeni kullan."))
        spec["params"]["value"] = before
    for key in ("timeout", "store"):
        step.pop(key, None)
    step.update(spec)
    return step, target


def attach(step, old, target, names, save):
    if not hasattr(target, "name"):
        step["target"] = target or ""
        return step
    if old and names.name_of(old) == target.name:
        step["target"] = copy.deepcopy(old["target"])
        return step
    step.pop("catalog_id", None)
    step.pop("object_name", None)
    if target.target is None:
        target.target = save(target.source)["id"]
        names.by_target[target.target] = target.name
    step["target"] = copy.deepcopy(target.target)
    if isinstance(target.target, dict):
        step.update(target.details)
    return step


def reconcile(steps, statements, names, new_id, save, removed=None):
    removed = {} if removed is None else removed
    before = [step_statement(step, names) for step in steps]
    old_keys, new_keys = [signature(item) for item in before], [signature(item) for item in statements]
    pairs, left, right = {}, [], []
    for tag, start, stop, begin, end in difflib.SequenceMatcher(None, old_keys, new_keys, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs.update(zip(range(begin, end), range(start, stop)))
        else:
            left.append(list(range(start, stop)))
            right.append(list(range(begin, end)))
    free = [index for block in left for index in block]
    for index in (index for block in right for index in block):
        same = next((old for old in free if old_keys[old] == new_keys[index]), None)
        if same is not None:
            pairs[index] = same
            free.remove(same)
    result, exact = [None] * len(statements), set(pairs)

    def score(old, new):
        name = target_name(before[old])
        return (before[old].spec["action"] == statements[new].spec["action"]) + (bool(name) and name == target_name(statements[new]))

    for block, wanted in zip(left, right):
        block, wanted = [item for item in block if item in free], [item for item in wanted if item not in pairs]
        aligned = len(block) == len(wanted)
        for position, index in enumerate(wanted):
            choice = block[position] if aligned else max((item for item in block if item in free), key=lambda old: score(old, index), default=None)
            if choice is not None and choice in free and (aligned or score(choice, index)):
                pairs[index] = choice
                free.remove(choice)
    for index, statement in enumerate(statements):
        if index in exact:
            result[index] = steps[pairs[index]]
        elif index not in pairs and removed.get(new_keys[index]):
            result[index] = removed[new_keys[index]].pop()
        else:
            old = steps[pairs[index]] if index in pairs else None
            try:
                step, target = updated(old, statement, new_id)
            except ScriptError as exc:
                raise IssueError(Issue(statement.line, str(exc))) from exc
            result[index] = (step, old, target)
    for old in free:
        removed.setdefault(old_keys[old], []).append(steps[old])
    return [attach(*item, names, save) if isinstance(item, tuple) else item for item in result]


class IssueError(ValueError):
    def __init__(self, issue):
        super().__init__(issue.message)
        self.issue = issue
