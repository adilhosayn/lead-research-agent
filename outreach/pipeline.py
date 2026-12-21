"""Research -> score -> draft -> submit for approval. Stops before any send."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .approval import ApprovalQueue
from .drafting import make_draft
from .research import DATA, load_companies, load_icp, research
from .scoring import score


@dataclass
class LeadReport:
    company: str
    score: int
    why: str
    facts: int
    outcome: str  # queued #n | skipped: reason


def load_suppression(path: Path = DATA / "suppression.json") -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run(workdir: Path) -> tuple[ApprovalQueue, list[LeadReport]]:
    icp, suppression = load_icp(), load_suppression()
    queue = ApprovalQueue(workdir, suppression)
    reports = []
    for company in load_companies():
        r = research(company, icp)
        s = score(r, icp)
        outcome: str
        if s.total < icp["min_score_to_draft"]:
            outcome = f"skipped: score below {icp['min_score_to_draft']}"
        else:
            try:
                item = queue.submit(make_draft(r))
                outcome = f"queued for approval #{item.id}"
            except ValueError as e:
                outcome = "skipped: " + str(e).split(": ", 1)[-1][:90]
        reports.append(LeadReport(company.name, s.total, s.explain(), len(r.facts), outcome))
    queue.save()
    return queue, reports
