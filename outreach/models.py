from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Contact:
    name: str
    role: str
    email: str
    source: str  # where the contact detail was found; required, so every address is traceable


@dataclass(frozen=True)
class Company:
    id: str
    name: str
    domain: str
    industry: str
    employees: int
    city: str
    contact: Contact


@dataclass(frozen=True)
class Fact:
    """One researched claim, with the exact sentence it came from."""
    signal: str
    text: str     # the source sentence, verbatim
    source: str   # file or URL it came from


@dataclass
class Research:
    company: Company
    facts: list[Fact] = field(default_factory=list)


@dataclass
class Score:
    total: int
    breakdown: dict[str, int]

    def explain(self) -> str:
        return ", ".join(f"{k} +{v}" for k, v in self.breakdown.items() if v) or "no matching criteria"
