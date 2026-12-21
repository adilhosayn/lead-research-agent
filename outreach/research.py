"""Research step: read a company's page snapshot and record facts with their source.

Demo mode reads local snapshots in data/pages/. A live version would fetch the
company's public pages (respecting robots.txt) into the same format. Nothing is
inferred or invented: a fact is a sentence that literally matched an ICP signal.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Company, Contact, Fact, Research

DATA = Path(__file__).resolve().parent.parent / "data"


def load_companies(path: Path = DATA / "companies.json") -> list[Company]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [Company(**{**r, "contact": Contact(**r["contact"])}) for r in rows]


def load_icp(path: Path = DATA / "icp.json") -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def research(company: Company, icp: dict, pages_dir: Path = DATA / "pages") -> Research:
    page = pages_dir / f"{company.id}.txt"
    result = Research(company)
    if not page.exists():
        return result
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", page.read_text(encoding="utf-8")) if s.strip()]
    for name, spec in icp["signals"].items():
        for sentence in sentences:
            if any(re.search(p, sentence, re.I) for p in spec["patterns"]):
                result.facts.append(Fact(name, sentence, f"{company.domain} ({page.name})"))
                break  # one supporting sentence per signal is enough
    return result
