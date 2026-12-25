SKIPPED = {"comment"}
WAIT_SECONDS = 5


def wait_params(seconds=WAIT_SECONDS):
    return {"seconds": seconds, "until_next": True}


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
