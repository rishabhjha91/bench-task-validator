from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class Finding:
    rule: str
    severity: Severity
    message: str
    path: str = ""

    def as_dict(self) -> dict:
        return {"rule": self.rule, "severity": self.severity.value,
                "message": self.message, "path": self.path}


@dataclass
class TaskReport:
    task: str
    findings: list[Finding] = field(default_factory=list)
    runs: dict[str, dict] = field(default_factory=dict)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.ERROR]

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {"task": self.task, "ok": self.ok,
                "findings": [f.as_dict() for f in self.findings], "runs": self.runs}
