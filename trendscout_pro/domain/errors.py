from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationIssue:
    field: str
    code: str
    message: str


class DomainValidationError(ValueError):
    def __init__(self, issues: tuple[ValidationIssue, ...]):
        self.issues = issues
        super().__init__("; ".join(f"{issue.field}: {issue.message}" for issue in issues))
