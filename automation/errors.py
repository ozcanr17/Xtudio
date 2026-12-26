from app.language import tr


def said(value):
    return tr("Nesne bulunamadı") if value is None else tr("Evet") if value is True else tr("Hayır") if value is False else value


def difference(expected, actual):
    return tr("Beklenen: {}. Bulunan: {}", said(expected), said(actual))


class AutomationError(RuntimeError):
    """An operation could not be performed safely."""


class MissingTarget(AutomationError):
    """The requested object was not found."""


class NoPage(AutomationError):
    pass


class AmbiguousTarget(AutomationError):
    """More than one candidate matched a single-target operation."""


class Cancelled(AutomationError):
    """The operator requested cancellation."""


class AssertionFailure(AssertionError):
    def __init__(self, expected, actual):
        self.expected = expected
        self.actual = actual
        super().__init__(difference(expected, actual) + ".")


class Finished(Cancelled):
    pass
