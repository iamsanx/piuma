"""Application identity shared by startup, Qt metadata and network requests."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ApplicationVersion:
    major: int
    minor: int
    patch: int
    stage: str | None = None

    @property
    def number(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def display(self) -> str:
        return f"{self.number} {self.stage}" if self.stage else self.number

    @property
    def user_agent(self) -> str:
        suffix = f"-{self.stage.lower()}" if self.stage else ""
        return f"Piuma/{self.number}{suffix}"


APP_VERSION = ApplicationVersion(1, 0, 0, "Beta")
