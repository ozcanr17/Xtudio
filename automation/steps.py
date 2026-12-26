import math

SKIPPED = {"comment"}
WAIT_SECONDS = 5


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


def bounded_wait(steps, index):
    step = steps[index]
    params = step.get("params") or {}
    if step.get("action") != "runtime.wait" or not params.get("until_next"):
        return step
    target = following_target(steps, index)
    return {**step, "params": {**params, "until": target}} if target else step
