class CrewError(Exception):
    """An actionable failure that must not be reported as successful work."""


class HerdrContextError(CrewError):
    pass


class TransportError(CrewError):
    def __init__(self, message, *, code="transport_error", ambiguous=False):
        super().__init__(message)
        self.code = code
        self.ambiguous = ambiguous
