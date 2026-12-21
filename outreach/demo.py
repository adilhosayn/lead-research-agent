"""End-to-end demo with a scripted reviewer: python -m outreach.demo"""
import tempfile
from pathlib import Path

from .pipeline import run


def main() -> None:
    wd = Path(tempfile.mkdtemp(prefix="outreach-demo-"))
    queue, reports = run(wd)
    print("=== research and scoring ===")
    for r in reports:
        print(f"{r.company:<18} score {r.score:>3}  facts {r.facts}  -> {r.outcome}\n{'':<18} why: {r.why}")

    print("\n=== first draft in the approval queue ===")
    first = queue.items[0]
    print(f"To: {first.draft.to}\nSubject: {first.draft.subject}\n\n{first.draft.body}\nSources:")
    for f in first.draft.cited:
        print(f"  - \"{f.text}\" ({f.source})")

    print("\n=== send attempt before any approval ===")
    print(f"messages written: {len(queue.send_approved())}")

    print("\n=== reviewer actions ===")
    queue.approve(1, "Adil")
    print("#1 approved by Adil")
    if len(queue.items) > 1:
        queue.reject(2, "Adil", "wrong timing")
        print("#2 rejected: wrong timing")
    if len(queue.items) > 2:
        queue.approve(3, "Adil")
        queue.items[2].draft.body += "\nP.S. we guarantee results!"  # tampering after approval
        print("#3 approved, then its body was changed after approval")

    sent = queue.send_approved()
    print(f"\n=== send ===\nwritten to outbox: {[p.name for p in sent]}")
    print("statuses:", {i.id: i.status for i in queue.items})
    print(f"audit log: {wd / 'audit.jsonl'}")


if __name__ == "__main__":
    main()
