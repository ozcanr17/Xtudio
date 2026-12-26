from app.projects.project import _has_reference, read_json
from automation.steps import without

HOLDERS = ("test_cases", "shared_steps")


def used_steps(project, relative):
    needles, found = project.keys_for(relative), {}
    for folder in HOLDERS:
        for path, data in project.catalog(folder):
            if rows := [row for row, step in enumerate(data.get("steps") or ()) if _has_reference(step, needles)]:
                found[path] = rows
    return found


def without_steps(project, used):
    documents = {path: read_json(project.path(path)) for path in used}
    return {path: {**data, "steps": without(data["steps"], used[path])} for path, data in documents.items()}
