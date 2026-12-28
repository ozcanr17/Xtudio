import ast

from app.projects.project import new_id, read_json, write_text
from app.projects.references import replace_in_code
from automation.names import CodeNames
from automation.script import HIDDEN_NAME, dotted, generate, parse
from automation.steps import FIRST, lowered, reach_of
from app.language import tr

HEADER = "from automation import *\n\n\n"


def used_names(tree, names):
    paths = {dotted(node) for node in ast.walk(tree) if isinstance(node, (ast.Attribute, ast.Name))}
    return [name for name in (*names.objects, *names.former) if name in paths]


def python_source(source, project, names, save):
    if HIDDEN_NAME in source:
        raise ValueError(tr("Bu testte düz yazılmış bir parola var. Önce adımını aç, “Yeni parola” ile kaydet."))
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(tr("{}. satır hatalı yazılmış. Önce onu düzelt.", exc.lineno)) from exc
    identifiers = {}
    for name in used_names(tree, names):
        found = names.find(name)
        if isinstance(found.target, dict):
            relative = project.capture_object(found.engine, name, found.target["locator"], {"name": found.label, **reach_of(found.target)},
                                              found.target.get("alternatives", ()))
            identifiers[name] = read_json(project.path(relative))["id"]
        elif found.target is None:
            identifiers[name] = save(found.source)["id"]
    known = CodeNames(project)
    changes = [(name, known.by_target[key]) for name, key in identifiers.items() if known.by_target[key] != name]
    changes += [(name, names.former[name].name) for name in used_names(tree, names) if name in names.former]
    source = replace_in_code(source, changes) if changes else source
    roots = set(known.children())
    calls = {path.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Attribute) and (path := dotted(node))}
    missing = sorted(root for root in calls if root in names.children() and root not in roots)
    functions = [node.name for node in tree.body if isinstance(node, ast.FunctionDef)]
    start = next((name for name in functions if name.startswith("test_")), None)
    prefix = "".join(f'{root} = nesne("{root}")\n' for root in missing)
    return (HEADER[:-1] + prefix + "\n\n" if prefix else HEADER) + source.strip() + (f"\n\n\n{start}()\n" if start else "\n")


def unrolled(source, names, title):
    statements, issues = parse(source, names)
    if issues or not any(item.spec["action"] == FIRST for item in statements):
        return source
    steps = [{**item.spec, "target": getattr(item.target, "target", item.target) or "", **({"level": item.level} if item.level else {})} for item in statements]
    return generate(title, lowered(steps), names)


def convert(project, data, source, names, save):
    source = unrolled(source, names, data["name"])
    content = python_source(source, project, names, save)
    relative = project.create_case(f"{data['name']} (Python)", "python")
    created = read_json(project.path(relative))
    write_text(project.path(created["script"]), content)
    extra = {key: value for key, value in data.items() if key not in {"id", "case_id", "name", "mode", "steps", "script", "code_draft"}}
    project.save(relative, {**extra, **created, "id": created.get("id") or new_id()})
    return relative
