from app.language import tr


def said(value):
    return tr("Nesne bulunamadı") if value is None else tr("Evet") if value is True else tr("Hayır") if value is False else value


def difference(expected, actual):
    return tr("Beklenen: {}. Bulunan: {}", said(expected), said(actual))


STATES = {
    "exists": tr("Nesne sayfada bulunamadı"), "visible": tr("Nesne sayfada görünmüyor"),
    "not_exists": tr("Nesne hâlâ sayfada duruyor"), "hidden": tr("Nesne hâlâ sayfada görünüyor"),
    "enabled": tr("Nesne kullanılamıyor, kullanılabilir olması bekleniyordu"), "disabled": tr("Nesne kullanılabiliyor, kullanılamaz olması bekleniyordu"),
    "checked": tr("Kutu işaretli değil, işaretli olması bekleniyordu"), "selected": tr("Seçenek seçili değil, seçili olması bekleniyordu"),
    "window_exists": tr("Pencere açık değil"),
}


def unmet(action, expected, actual, target=""):
    if not isinstance(expected, bool) or actual is not None and not isinstance(actual, bool):
        return ""
    name = str(action).removeprefix("assert.")
    if name == "image" or str(target).startswith("images."):
        return f"Image did not reach the requested state: {target}" if expected and name not in {"not_exists", "hidden"} else f"Image is still on the screen: {target}"
    return STATES.get(name, "") if actual is not None and (expected or name in {"not_exists", "hidden", "disabled"}) else ""


def named(error):
    return f"{type(error).__name__}: {error}"


class AutomationError(RuntimeError):
    pass


class StepError(AutomationError):
    pass


class ComputerError(AutomationError):
    pass


class TargetError(AutomationError):
    pass


class Mismatch(AutomationError):
    pass


class MissingTarget(AutomationError):
    pass


class NoPage(AutomationError):
    pass


class StillThere(AutomationError):
    pass


class Frozen(AutomationError):
    def __init__(self):
        super().__init__(tr("Sayfa yanıt vermeyi bıraktı, tarayıcı kapatıldı. Sayfa donmuş olabilir."))


SHIFTING = ("Execution context was destroyed", "Cannot find context with specified id", "Frame was detached", "Element is not attached", "because of a navigation")


def shifting(error):
    return any(sign in str(error) for sign in SHIFTING)


class BrowserGone(AutomationError):
    def __init__(self):
        super().__init__("The browser has been closed during the run.")


class AmbiguousTarget(AutomationError):
    pass


class Cancelled(AutomationError):
    pass


class AssertionFailure(AssertionError):
    def __init__(self, expected, actual, note=""):
        self.expected = expected
        self.actual = actual
        self.note = note
        super().__init__(note or difference(expected, actual) + ".")


class Finished(Cancelled):
    pass
