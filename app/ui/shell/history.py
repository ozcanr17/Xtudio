from app.language import tr
from app.ui.steps.step_view import kind


def step_state(steps):
    names = steps.step_names()
    return {step["id"]: (" ".join(part for part in (kind(step)[0], names.object(step)) if part), step) for step in steps.steps}


def listed(items):
    return tr("{} ve {} tane daha", items[0], len(items) - 1) if len(items) > 1 else items[0]


def change_text(older, newer):
    if older == newer:
        return ""
    if isinstance(older, str):
        return tr("yazı değişikliği")
    for present, missing, text in ((newer, older, tr("“{}” ekleme")), (older, newer, tr("“{}” silme"))):
        if names := [value[0] for key, value in present.items() if key not in missing]:
            return text.replace("{}", listed(names))
    changed = [value[0] for key, value in newer.items() if older[key] != value]
    return tr("“{}” düzenleme", listed(changed)) if changed else tr("sıra değişikliği")
