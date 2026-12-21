"""Human approval gate and the only path to the outbox.

State machine per draft:  pending -> approved -> sent, or pending -> rejected.
Editing a draft (by anyone) after approval moves it back to pending.

`send_approved` is the ONLY function that writes an outgoing message, and it:
  1. sends only drafts whose status is "approved",
  2. re-hashes the exact subject+body and refuses if it differs from what the human approved,
  3. re-runs the guardrail checks and the suppression list,
  4. enforces a daily cap,
  5. writes an .eml file to the outbox directory. It does not talk to any mail server.
Every state change is appended to an audit log (JSON lines).
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from email.message import EmailMessage
from pathlib import Path

from .drafting import Draft, check
from .models import Fact


def content_hash(subject: str, body: str, to: str) -> str:
    return hashlib.sha256(f"{to}\n{subject}\n{body}".encode()).hexdigest()


@dataclass
class QueueItem:
    id: int
    draft: Draft
    status: str = "pending"            # pending | approved | rejected | sent
    approved_by: str | None = None
    approved_hash: str | None = None
    note: str | None = None


@dataclass
class ApprovalQueue:
    workdir: Path
    suppression: dict = field(default_factory=dict)
    daily_cap: int = 20
    items: list[QueueItem] = field(default_factory=list)

    def __post_init__(self):
        self.workdir = Path(self.workdir)
        (self.workdir / "outbox").mkdir(parents=True, exist_ok=True)

    # ---- audit ----
    def _log(self, event: str, item: QueueItem, **extra) -> None:
        rec = {"ts": time.time(), "event": event, "item": item.id, "to": item.draft.to, "status": item.status, **extra}
        with open(self.workdir / "audit.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")

    # ---- queue ----
    def submit(self, draft: Draft) -> QueueItem:
        problems = check(draft, self.suppression)
        if problems:
            raise ValueError(f"draft for {draft.to} failed checks: {problems}")
        item = QueueItem(len(self.items) + 1, draft)
        self.items.append(item)
        self._log("submitted", item)
        return item

    def get(self, item_id: int) -> QueueItem:
        return next(i for i in self.items if i.id == item_id)

    def approve(self, item_id: int, reviewer: str) -> QueueItem:
        if not reviewer or not reviewer.strip():
            raise ValueError("an approval needs a named human reviewer")
        item = self.get(item_id)
        if item.status != "pending":
            raise ValueError(f"item {item_id} is {item.status}, not pending")
        d = item.draft
        item.status, item.approved_by = "approved", reviewer
        item.approved_hash = content_hash(d.subject, d.body, d.to)
        self._log("approved", item, reviewer=reviewer, hash=item.approved_hash)
        return item

    def reject(self, item_id: int, reviewer: str, note: str = "") -> QueueItem:
        item = self.get(item_id)
        if item.status == "sent":
            raise ValueError("already sent")
        item.status, item.note = "rejected", note
        self._log("rejected", item, reviewer=reviewer, note=note)
        return item

    def edit(self, item_id: int, editor: str, subject: str | None = None, body: str | None = None) -> QueueItem:
        item = self.get(item_id)
        if item.status in ("sent", "rejected"):
            raise ValueError(f"cannot edit a {item.status} draft")
        if subject is not None:
            item.draft.subject = subject
        if body is not None:
            item.draft.body = body
        problems = check(item.draft, self.suppression)
        if problems:
            raise ValueError(f"edited draft failed checks: {problems}")
        item.status, item.approved_by, item.approved_hash = "pending", None, None  # needs a fresh approval
        self._log("edited", item, editor=editor)
        return item

    # ---- the only send path ----
    def send_approved(self) -> list[Path]:
        sent_today = self._sent_since(time.time() - 86400)
        written = []
        for item in self.items:
            if item.status != "approved":
                continue
            d = item.draft
            if content_hash(d.subject, d.body, d.to) != item.approved_hash:
                item.status = "pending"
                self._log("blocked_changed_after_approval", item)
                continue
            problems = check(d, self.suppression)
            if problems:
                self._log("blocked_checks", item, problems=problems)
                continue
            if sent_today >= self.daily_cap:
                self._log("blocked_daily_cap", item)
                break
            msg = EmailMessage()
            msg["To"], msg["Subject"] = d.to, d.subject
            msg["From"] = "Adil Hussain <outreach@example.invalid>"
            msg["X-Approved-By"] = item.approved_by or ""
            msg.set_content(d.body)
            path = self.workdir / "outbox" / f"{item.id:03d}-{d.company_id}.eml"
            path.write_bytes(bytes(msg))
            item.status = "sent"
            sent_today += 1
            written.append(path)
            self._log("sent_to_outbox", item, file=path.name)
        return written

    def _sent_since(self, since: float) -> int:
        log = self.workdir / "audit.jsonl"
        if not log.exists():
            return 0
        return sum(1 for l in log.read_text().splitlines() if l and json.loads(l)["event"] == "sent_to_outbox"
                   and json.loads(l)["ts"] >= since)

    # ---- persistence (so review can happen in a separate CLI session) ----
    def save(self) -> None:
        data = [{**asdict(i), "draft": {**asdict(i.draft), "cited": [asdict(f) for f in i.draft.cited]}} for i in self.items]
        (self.workdir / "queue.json").write_text(json.dumps(data, indent=2))

    @classmethod
    def load(cls, workdir: Path, suppression: dict, daily_cap: int = 20) -> "ApprovalQueue":
        q = cls(workdir, suppression, daily_cap)
        path = Path(workdir) / "queue.json"
        if path.exists():
            for raw in json.loads(path.read_text()):
                d = raw.pop("draft")
                draft = Draft(**{**d, "cited": [Fact(**f) for f in d["cited"]]})
                q.items.append(QueueItem(draft=draft, **raw))
        return q
