# lead-research-agent

A sales-outreach assistant that researches leads, scores them against an ideal-customer profile, and drafts a personalised first email. **It never sends anything by itself.** Every message waits in an approval queue until a named person approves that exact text, and even then it is written to an outbox folder as an `.eml` file, not sent to a mail server.

Offline, Python standard library only. No API keys, no paid data providers, no scraping in demo mode. All companies and people in `data/` are fictional (`.example` domains).

## What it does

1. **Research**: reads each company's page snapshot (`data/pages/`) and records facts as **verbatim sentences with their source**. Nothing is inferred or paraphrased into a claim.
2. **Score**: an explainable ICP score (`data/icp.json`). Every point comes from a named rule, e.g. `industry:logistics +25, signal:whatsapp +20`.
3. **Draft**: only for leads above the threshold, and only if there is at least one researched fact. There is no generic fallback email.
4. **Guardrails** on every draft (run again before sending):
   - every number in the email must appear in a cited source sentence (no invented stats)
   - each cited fact is quoted exactly
   - banned pushy phrases ("guarantee", "act now", "risk-free", ...)
   - an opt-out line and the sender's real name are required
   - suppression list of opted-out people and domains
5. **Approval gate**: `pending -> approved -> sent`, or `rejected`. An approval records the reviewer and a SHA-256 hash of the exact recipient, subject and body. If the text changes after approval, sending is blocked and the draft goes back to pending.
6. **Send to outbox** (the only send path): approved and unchanged drafts are written to `outbox/*.eml`, with a daily cap. No SMTP, HTTP or email API is imported anywhere in that path, and a test checks this.
7. **Audit log**: every submit, approve, reject, edit, block and outbox write is appended to `audit.jsonl`.

## Run the demo

```bash
git clone https://github.com/adilhosayn/lead-research-agent
cd lead-research-agent
python -m outreach.demo           # Python 3.10+, no setup
```

Real output is in [`docs/demo-output.txt`](docs/demo-output.txt). An excerpt:

```text
Saffron Courier    score  95  facts 3  -> queued for approval #1
                   why: industry:logistics +25, size_in_range +15, city:Lahore +5, signal:whatsapp +20, ...
Northline Steel    score   0  facts 0  -> skipped: score below 50

=== send attempt before any approval ===
messages written: 0

#1 approved by Adil
#2 rejected: wrong timing
#3 approved, then its body was changed after approval

written to outbox: ['001-c1.eml']
statuses: {1: 'sent', 2: 'rejected', 3: 'pending'}
```

### Review workflow from the command line

```bash
python -m outreach.cli run --workdir work                     # research, score, draft, queue
python -m outreach.cli list --workdir work
python -m outreach.cli show 1 --workdir work                  # draft + the sources it quotes
python -m outreach.cli approve 1 --reviewer "Adil" --workdir work
python -m outreach.cli reject 2 --reviewer "Adil" --note "not now" --workdir work
python -m outreach.cli send --workdir work                    # writes work/outbox/001-c1.eml
```

## Tests

```bash
pip install pytest
python -m pytest -q      # 18 tests
```

They cover: facts are verbatim and sourced, score explanations add up, no facts means no email, invented numbers and spam phrases are caught, the suppression list blocks drafting and sending, the pipeline never sends, sending without approval writes nothing, approval needs a named reviewer, only approved items are written, a change after approval blocks the send, edits reset approval, no double sends, the daily cap, the audit log, persistence between CLI runs, no network/SMTP code in the send path, and the CLI end to end.

## Architecture

```mermaid
flowchart LR
    P[(Page snapshots)] --> R[Research: verbatim facts + sources]
    C[(Companies + contacts with source)] --> R
    R --> S[ICP score, explained]
    S -->|below threshold| X[Skip]
    S -->|above| D[Draft from cited facts only]
    D --> G{Guardrails + suppression}
    G -->|fail| X
    G -->|pass| Q[(Approval queue)]
    H((Human reviewer)) -->|approve / reject / edit| Q
    Q -->|approved and hash unchanged| O[Outbox .eml files, daily cap]
    Q -.every step.-> A[(audit.jsonl)]
```

```
outreach/
  research.py   facts from page snapshots, one verbatim sentence per signal
  scoring.py    explainable ICP score
  drafting.py   email from cited facts + guardrail checks
  approval.py   approval queue, content hashing, the only send path, audit log
  pipeline.py   research -> score -> draft -> queue (stops before sending)
  cli.py        run / list / show / approve / reject / send
  demo.py       scripted end-to-end run
data/           fictional companies, ICP, page snapshots, suppression list
```

## Honest limits

- Research reads local snapshots. A live version would need a fetcher that respects robots.txt and site terms; none is included.
- Signals are regex patterns. They find literal mentions and miss anything phrased differently.
- Drafts come from templates, so they read similar to each other. A local model could reword them, but every claim would still need to pass the "cited facts only" check, which is not built for free-form text yet.
- The outbox is the end of the line. Sending real email needs a mail provider, a verified domain, and compliance with the anti-spam and data-protection rules where the recipients are.
- The daily cap is counted from the audit log on one machine; there is no multi-user locking.
- No real leads, emails, replies or conversion rates. This is a demo of the workflow and its safety rules, not a measured sales result.
