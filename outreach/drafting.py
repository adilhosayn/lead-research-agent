"""Drafting: a personalised first email built ONLY from researched facts.

Guardrails run on every draft (and again before sending):
- every personalised line maps to a Fact with a source
- no invented numbers: every number in the body must appear in a cited fact
- banned pushy/spam phrases
- an opt-out line and the sender's real identity
- suppression list (opted-out people and domains)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Fact, Research

SENDER = {"name": "Adil Hussain", "title": "AI engineer", "signature_contact": "reply to this email"}
OPT_OUT = "If this isn't relevant, just reply \"no thanks\" and I won't contact you again."
BANNED = ["guarantee", "100%", "act now", "limited time", "risk-free", "no obligation", "urgent", "!!", "free money",
          "double your", "10x"]

HOOKS = {
    "whatsapp": "I saw that {company} handles customer messages on WhatsApp (\"{quote}\").",
    "support_volume": "Your site mentions \"{quote}\", which likely means a lot of customer questions to keep up with.",
    "hiring_support": "I noticed you're growing your support team (\"{quote}\").",
    "complaints_public": "You mention on your site that \"{quote}\", and you're already working on it.",
}
HOOK_ORDER = ["whatsapp", "support_volume", "hiring_support", "complaints_public"]


@dataclass
class Draft:
    company_id: str
    to: str
    subject: str
    body: str
    cited: list[Fact] = field(default_factory=list)


def make_draft(r: Research) -> Draft:
    c = r.company
    facts = {f.signal: f for f in r.facts}
    hooks = [s for s in HOOK_ORDER if s in facts][:2]
    if not hooks:
        raise ValueError(f"{c.name}: no researched facts to personalise with; not drafting a generic email")
    lines = [HOOKS[s].format(company=c.name, quote=facts[s].text.rstrip(".")) for s in hooks]
    first = c.contact.name.split()[-1] if c.contact.name.startswith("Dr.") else c.contact.name.split()[0]
    greeting = f"Hi {'Dr. ' + first if c.contact.name.startswith('Dr.') else first},"
    body = "\n\n".join([
        greeting,
        " ".join(lines),
        ("I build customer-support assistants that answer routine questions (order status, delivery, returns) "
         "and hand the conversation to a person when it needs one. Would a 15-minute call to see whether "
         "that fits your team be useful?"),
        OPT_OUT,
        f"{SENDER['name']}\n{SENDER['title']}",
    ])
    return Draft(c.id, c.contact.email, f"Support automation idea for {c.name}", body, [facts[s] for s in hooks])


def check(draft: Draft, suppression: dict) -> list[str]:
    """Return a list of problems. An empty list means the draft may go to a human for approval."""
    problems = []
    lower = draft.body.lower() + " " + draft.subject.lower()
    problems += [f"banned phrase: {p}" for p in BANNED if p in lower]
    if OPT_OUT not in draft.body:
        problems.append("missing opt-out line")
    if SENDER["name"] not in draft.body:
        problems.append("missing sender identity")
    if len(draft.subject) > 70:
        problems.append("subject too long")
    cited_text = " ".join(f.text for f in draft.cited)
    for num in re.findall(r"\d[\d,]*", draft.body):
        if num not in cited_text and num != "15":  # "15-minute call" is our own offer, not a claim about them
            problems.append(f"number not backed by a cited fact: {num}")
    for f in draft.cited:
        if f.text.rstrip(".") not in draft.body:
            problems.append(f"cited fact not quoted exactly: {f.text}")
    email = draft.to.lower()
    if email in {e.lower() for e in suppression.get("emails", [])} or \
            email.split("@")[-1] in {d.lower() for d in suppression.get("domains", [])}:
        problems.append("recipient is on the suppression list")
    return problems
