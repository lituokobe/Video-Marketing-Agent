from dataclasses import dataclass


@dataclass(slots=True)
class BaseLobsterAgent:
    name: str
    role: str

    def identity(self) -> str:
        return f"{self.role}:{self.name}"
