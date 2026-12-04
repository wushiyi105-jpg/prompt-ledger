class DomainError(ValueError):
    pass


class Conflict(DomainError):
    pass


class ModelError(DomainError):
    pass
