from app.language import tr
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
        super().__init__(tr("Beklenen: {}. Bulunan: {}.", expected, actual))


class Finished(Cancelled):
    pass
