"""Command line workflow. Nothing is sent without `approve` by a named reviewer.

python -m outreach.cli run      --workdir work     # research, score, draft, queue
python -m outreach.cli list     --workdir work
python -m outreach.cli show 1   --workdir work
python -m outreach.cli approve 1 --reviewer "Adil" --workdir work
python -m outreach.cli reject 2 --reviewer "Adil" --note "not now" --workdir work
python -m outreach.cli send     --workdir work     # writes approved drafts to work/outbox/*.eml
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .approval import ApprovalQueue
from .pipeline import load_suppression, run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="outreach")
    ap.add_argument("command", choices=["run", "list", "show", "approve", "reject", "send"])
    ap.add_argument("item", nargs="?", type=int)
    ap.add_argument("--workdir", default="work")
    ap.add_argument("--reviewer")
    ap.add_argument("--note", default="")
    a = ap.parse_args(argv)
    wd = Path(a.workdir)

    if a.command == "run":
        _, reports = run(wd)
        for r in reports:
            print(f"{r.company:<18} score {r.score:>3}  {r.outcome}\n{'':<18} why: {r.why}")
        return 0

    q = ApprovalQueue.load(wd, load_suppression())
    if a.command == "list":
        for i in q.items:
            print(f"#{i.id} [{i.status}] {i.draft.to}  {i.draft.subject}")
    elif a.command == "show":
        i = q.get(a.item)
        print(f"To: {i.draft.to}\nSubject: {i.draft.subject}\n\n{i.draft.body}\n\nSources:")
        for f in i.draft.cited:
            print(f"  - \"{f.text}\"  ({f.source})")
    elif a.command == "approve":
        if not a.reviewer:
            ap.error("approve needs --reviewer")
        q.approve(a.item, a.reviewer)
        print(f"#{a.item} approved by {a.reviewer}")
    elif a.command == "reject":
        q.reject(a.item, a.reviewer or "unknown", a.note)
        print(f"#{a.item} rejected")
    elif a.command == "send":
        paths = q.send_approved()
        print(f"{len(paths)} approved message(s) written to {wd / 'outbox'} (not sent to any mail server)")
    q.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
