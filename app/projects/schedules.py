import datetime as dt

from app.language import tr
from app.projects.project import new_id, read_json, set_aside, write_json

PLANS, OUTCOMES = ".studio/schedules.json", ".studio/schedule_results.json"
DAYS = (tr("Pazartesi"), tr("Salı"), tr("Çarşamba"), tr("Perşembe"), tr("Cuma"), tr("Cumartesi"), tr("Pazar"))
EVERY, WEEKDAYS = list(range(7)), list(range(5))
LATE, MISSED = dt.timedelta(hours=1), "missed_schedules.log"


def read(project, relative, empty):
    path = project.path(relative)
    try:
        found = read_json(path) if path.is_file() else empty
        if not isinstance(found, type(empty)):
            raise ValueError(tr("Dosyanın içeriği beklenen biçimde değil."))
    except (OSError, ValueError) as exc:
        project.broken[relative] = f"{path.name}: {exc}"
        return empty
    project.broken.pop(relative, None)
    return found


def usable(plan):
    return isinstance(plan, dict) and bool(plan.get("id") and plan.get("target") and moment_of(plan))


def load(project):
    return list(filter(usable, read(project, PLANS, [])))


def save(project, plans):
    strange = [plan for plan in read(project, PLANS, []) if not usable(plan)]
    if PLANS in project.broken:
        set_aside(project.path(PLANS))
        del project.broken[PLANS]
    write_json(project.path(PLANS), [*plans, *strange])


def outcomes(project):
    from automation.browser_host import alive

    found = read(project, OUTCOMES, {})
    return {key: {**outcome, "status": "ERROR", "cut": True, "message": tr("Koşu yarıda kesildi.")} if outcome.get("status") == "RUNNING" and not alive(outcome.get("process") or 0) else outcome
            for key, outcome in found.items() if isinstance(outcome, dict)}


def note(project, identifier, outcome):
    write_json(project.path(OUTCOMES), {**outcomes(project), identifier: outcome})


def fresh(target="", name=""):
    return {"id": new_id(), "target": target, "name": name, "days": EVERY, "date": "", "time": "02:00", "enabled": True, "hidden": True,
            "windows": False, "wake": False}


def moment_of(plan):
    try:
        return dt.time.fromisoformat(plan["time"])
    except (KeyError, TypeError, ValueError):
        return None


def moments(plan, start, days=8):
    clock = moment_of(plan)
    if plan.get("date"):
        try:
            return [dt.datetime.combine(dt.date.fromisoformat(plan["date"]), clock)]
        except ValueError:
            return []
    first = start.date()
    return [dt.datetime.combine(first + dt.timedelta(offset), clock) for offset in range(-1, days)
            if (first + dt.timedelta(offset)).weekday() in plan.get("days", EVERY)]


def upcoming(plan, now):
    return next((moment for moment in moments(plan, now) if moment > now), None) if plan.get("enabled") else None


def due(plans, since, now):
    since = max(since, now - LATE)
    return [plan for plan in plans if plan.get("enabled") and not plan.get("windows") and any(since < moment <= now for moment in moments(plan, now))]


def spoken(plan):
    return f"{days_of(plan)} {plan['time']}"


def days_of(plan):
    days = sorted(plan.get("days", EVERY))
    if plan.get("date"):
        when = dt.date.fromisoformat(plan["date"]).strftime("%d.%m.%Y")
    elif days == EVERY:
        when = tr("Her gün")
    elif days == WEEKDAYS:
        when = tr("Hafta içi her gün")
    else:
        when = ", ".join(DAYS[day] for day in days)
    return when
