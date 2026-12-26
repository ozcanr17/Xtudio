import ast
import io
import json
import tokenize

from app.projects.project import write_text

CODE_FOLDERS = ("test_cases", "libraries")


def assigned_names(source):
    tree = ast.parse(source)
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
    names |= {node.arg for node in ast.walk(tree) if isinstance(node, ast.arg)}
    names |= {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
              for alias in node.names}
    return names | {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}


def code_references(source, name):
    parts = name.split(".")
    try:
        shadowed = parts[0] in assigned_names(source)
        tokens = [token for token in tokenize.generate_tokens(io.StringIO(source).readline)
                  if token.type not in {tokenize.NL, tokenize.COMMENT}]
    except (SyntaxError, ValueError, tokenize.TokenError):
        return []
    wanted = [piece for part in parts for piece in (part, ".")][:-1]
    found = []
    for index, token in enumerate(tokens):
        if token.type == tokenize.STRING:
            try:
                value = ast.literal_eval(token.string)
            except (SyntaxError, ValueError):
                continue
            if value in (f"web.{name}", name if len(parts) > 1 else None):
                offset = token.string.rindex(name)
                found.append((token.start[0], token.start[1] + offset, token.start[1] + offset + len(name)))
        elif not shadowed and [item.string for item in tokens[index:index + len(wanted)]] == wanted:
            before = tokens[index - 1].string if index else ""
            after = tokens[index + len(wanted)].string if index + len(wanted) < len(tokens) else ""
            last = tokens[index + len(wanted) - 1]
            if before != "." and not (after == "=" and before in {"(", ","}) and token.start[0] == last.end[0]:
                found.append((token.start[0], token.start[1], last.end[1]))
    return found


def replace_in_code(source, changes):
    edits = {}
    for old, new in sorted(changes, key=lambda change: -len(change[0])):
        for line, start, end in code_references(source, old):
            if not any(row == line and start < stop and begin < end for row, begin, stop in edits):
                edits[line, start, end] = new
    lines = source.splitlines(keepends=True)
    for (line, start, end), new in sorted(edits.items(), reverse=True):
        lines[line - 1] = lines[line - 1][:start] + new + lines[line - 1][end:]
    return "".join(lines)


def code_files(project):
    for folder in CODE_FOLDERS:
        yield from sorted(project.path(folder).rglob("*.py"))


def rename_in_code(project, changes):
    changed = []
    for path in code_files(project):
        source = path.read_text(encoding="utf-8-sig")
        updated = replace_in_code(source, changes)
        if updated != source:
            write_text(path, updated)
            changed.append(project.relative(path))
    return changed


def affected_tests(project, records):
    identifiers = {record[field] for record in records for field in ("id", "project_id") if record.get(field)}
    names = {record["variable"] for record in records if record.get("variable")}
    result = []
    for relative, case in (*project.catalog("test_cases"), *project.catalog("shared_steps")):
        content = json.dumps(case.get("steps", []), ensure_ascii=False)
        used = any(identifier in content for identifier in identifiers)
        script = project.path(case["script"]) if case.get("mode") == "python" and case.get("script") else None
        if not used and script and script.is_file():
            source = script.read_text(encoding="utf-8-sig")
            used = any(code_references(source, name) for name in names)
        if used:
            result.append((relative, case.get("name") or relative))
    return result
