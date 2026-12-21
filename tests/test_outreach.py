import json
from pathlib import Path

import pytest

from outreach import approval as approval_mod
from outreach.approval import ApprovalQueue
from outreach.drafting import OPT_OUT, Draft, check, make_draft
from outreach.models import Company, Contact, Fact, Research
from outreach.pipeline import load_suppression, run
from outreach.research import load_companies, load_icp, research
from outreach.scoring import score


@pytest.fixture
def icp():
    return load_icp()


@pytest.fixture
def companies():
    return {c.id: c for c in load_companies()}


def test_research_records_verbatim_sentences_with_sources(icp, companies):
    r = research(companies["c1"], icp)
    signals = {f.signal for f in r.facts}
    assert signals == {"whatsapp", "hiring_support", "support_volume"}
    page = Path("data/pages/c1.txt").read_text()
    for f in r.facts:
        assert f.text in page and "c1.txt" in f.source


def test_score_is_explainable_and_sums(icp, companies):
    s = score(research(companies["c1"], icp), icp)
    assert s.total == sum(s.breakdown.values()) == 95
    assert "signal:whatsapp +20" in s.explain()


def test_no_facts_means_no_generic_email(icp, companies):
    with pytest.raises(ValueError, match="no researched facts"):
        make_draft(research(companies["c5"], icp))


def test_draft_passes_checks_and_quotes_sources(icp, companies):
    d = make_draft(research(companies["c6"], icp))
    assert check(d, {}) == []
    assert OPT_OUT in d.body and "Adil Hussain" in d.body
    for f in d.cited:
        assert f.text.rstrip(".") in d.body


def test_check_catches_invented_number_and_spam(icp, companies):
    d = make_draft(research(companies["c1"], icp))
    d.body = d.body.replace("I build", "We cut response time by 80% and I build")
    probs = check(d, {})
    assert any("80" in p for p in probs)
    d.body += "\nAct now, limited time!"
    assert any("act now" in p for p in check(d, {}))


def test_suppression_list_blocks_drafting_and_sending(icp, companies, tmp_path):
    d = make_draft(research(companies["c1"], icp))
    sup = {"emails": [], "domains": ["saffron-courier.example"]}
    assert "recipient is on the suppression list" in check(d, sup)
    q = ApprovalQueue(tmp_path, sup)
    with pytest.raises(ValueError):
        q.submit(d)


def test_pipeline_never_sends_and_queues_only_qualified_leads(tmp_path):
    q, reports = run(tmp_path)
    assert all(i.status == "pending" for i in q.items)
    assert not any((tmp_path / "outbox").iterdir())
    by_name = {r.company: r.outcome for r in reports}
    assert by_name["Northline Steel"].startswith("skipped")
    assert by_name["Saffron Courier"].startswith("queued")


def test_send_without_approval_writes_nothing(tmp_path):
    q, _ = run(tmp_path)
    assert q.send_approved() == []
    assert [i.status for i in q.items] == ["pending"] * len(q.items)


def test_approval_requires_named_reviewer(tmp_path):
    q, _ = run(tmp_path)
    with pytest.raises(ValueError):
        q.approve(1, "  ")


def test_only_approved_items_are_written(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    q.reject(2, "Adil", "no")
    written = q.send_approved()
    assert [p.name for p in written] == ["001-c1.eml"]
    eml = written[0].read_text()
    assert "X-Approved-By: Adil" in eml and "To: hina@saffron-courier.example" in eml
    assert {i.id: i.status for i in q.items} == {1: "sent", 2: "rejected", 3: "pending"}


def test_change_after_approval_blocks_send(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    q.items[0].draft.subject = "Different subject"  # bypasses edit(), as tampering would
    assert q.send_approved() == []
    assert q.items[0].status == "pending"


def test_edit_resets_approval(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    q.edit(1, "Adil", subject="Quick idea for Saffron Courier")
    assert q.items[0].status == "pending" and q.items[0].approved_hash is None


def test_sent_items_are_not_sent_twice(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    assert len(q.send_approved()) == 1
    assert q.send_approved() == []


def test_daily_cap(tmp_path):
    q, _ = run(tmp_path)
    q.daily_cap = 1
    q.approve(1, "Adil")
    q.approve(3, "Adil")
    assert len(q.send_approved()) == 1
    assert q.items[2].status == "approved"  # waits for tomorrow


def test_audit_log_records_every_step(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    q.send_approved()
    events = [json.loads(l)["event"] for l in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert events.count("submitted") == 3 and "approved" in events and "sent_to_outbox" in events


def test_queue_persists_between_cli_sessions(tmp_path):
    q, _ = run(tmp_path)
    q.approve(1, "Adil")
    q.save()
    q2 = ApprovalQueue.load(tmp_path, load_suppression())
    assert q2.items[0].status == "approved"
    assert len(q2.send_approved()) == 1


def test_no_network_or_smtp_in_send_path():
    src = Path(approval_mod.__file__).read_text()
    assert "smtplib" not in src and "urllib" not in src and "requests" not in src


def test_cli_end_to_end(tmp_path, capsys):
    from outreach.cli import main
    wd = str(tmp_path)
    main(["run", "--workdir", wd])
    main(["send", "--workdir", wd])
    assert "0 approved message(s)" in capsys.readouterr().out
    main(["approve", "1", "--reviewer", "Adil", "--workdir", wd])
    main(["send", "--workdir", wd])
    assert "1 approved message(s)" in capsys.readouterr().out
