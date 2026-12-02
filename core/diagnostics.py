import json
from dataclasses import dataclass
from pathlib import Path


RULES = "E9,F63,F7,F82,F811,F601,F602"


@dataclass(frozen=True)
class Diagnostic:
    row: int
    column: int
    end_row: int
    end_column: int
    message: str
    code: str
    severity: str


def ruff_arguments(path: str | Path) -> list[str]:
    path = Path(path)
    if path.suffix.lower() not in {".py", ".pyi"}:
        path = path.with_suffix(".py")
    return [
        "-m", "ruff", "check", "--isolated", "--no-cache",
        "--no-respect-gitignore", "--output-format", "json",
        "--select", RULES, "--stdin-filename", str(path), "-",
    ]


def parse_diagnostics(data: bytes) -> list[Diagnostic]:
    diagnostics = []
    for item in json.loads(data):
        start = item["location"]
        end = item.get("end_location") or start
        code = item.get("code") or "invalid-syntax"
        warning = code.startswith(("F60", "F63")) or code == "F811"
        diagnostics.append(Diagnostic(
            start["row"], start["column"], end["row"], end["column"],
            item["message"], code, "warning" if warning else "error",
        ))
    return diagnostics
