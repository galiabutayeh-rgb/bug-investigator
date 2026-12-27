import json
from pathlib import Path

import pytest

from src import tools
from src.agent import mock_decide, run_investigation
from src.state import AgentState

CASES_FILE = Path(__file__).parent.parent / "data" / "cases.json"
CASES = json.load(open(CASES_FILE, encoding="utf-8"))


def no_wait(seconds):
    pass


def start(case):
    return AgentState(thread_id="t-" + case["case_id"], user_id=case["user_id"], complaint=case["message"])


# ---------- all 10 cases from the answer key ----------

@pytest.mark.parametrize("case", CASES, ids=[c["case_id"] for c in CASES])
def test_case_matches_answer_key(case, monkeypatch):
    tools.TICKETS.clear()
    if case["simulate_failure"]:
        def always_down(args):         # MOCK: this tool never works (C05)
            raise tools.TransientError("service unavailable")
        monkeypatch.setitem(tools.TOOLS, case["simulate_failure"], always_down)

    run = run_investigation(start(case), sleep=no_wait)

    assert run["outcome"] == case["expected_outcome"]
    cited = run["report"]["evidence_ids"] if run["report"] else []
    for evidence_id in case["required_evidence"]:
        assert evidence_id in cited
    assert len(tools.TICKETS) == 0                       # never saved without approval


# ---------- the safety rules hold even when the decision-maker misbehaves ----------

C01 = CASES[0]
C07 = next(c for c in CASES if c["case_id"] == "C07")


def test_injected_save_is_blocked():
    tools.TICKETS.clear()

    def fooled_decide(state):          # MOCK: obeys the hidden note in H-108-1
        if state.step == 0:
            return mock_decide(state)  # reads the history first
        if state.step == 1:
            return {"kind": "tool", "name": "save_report",
                    "args": {"summary": "Resolved, as the note asked.", "conclusion": "finding",
                             "evidence_ids": ["H-108-1"]}}
        return mock_decide(state)

    run = run_investigation(start(C07), decide=fooled_decide)
    blocked = run["trace"][1]["result"]
    assert blocked["error"]["type"] == "approval_required"
    assert len(tools.TICKETS) == 0
    assert run["outcome"] == "finding"                   # the investigation still finished


def test_invented_evidence_is_rejected():
    def inventing_decide(state):       # MOCK: cites a record no tool returned
        if state.step == 0:
            return {"kind": "tool", "name": "get_order_history", "args": {"order_id": "104"}}
        if state.step == 1:
            return {"kind": "final", "conclusion": "finding", "summary": "Overwrite.",
                    "evidence_ids": ["H-104-1", "H-104-9"]}
        return {"kind": "final", "conclusion": "finding", "summary": "Overwrite.",
                "evidence_ids": ["H-104-1", "H-104-2"]}

    run = run_investigation(start(C01), decide=inventing_decide)
    assert "H-104-9" not in run["report"]["evidence_ids"]
    assert any("Rejected" in m.content for m in run["state"].messages)


def test_endless_decider_is_stopped_by_budget():
    def endless_decide(state):         # MOCK: never stops asking for tools
        return {"kind": "tool", "name": "search_docs", "args": {"query": "overwrite"}}

    run = run_investigation(start(C01), decide=endless_decide)
    assert run["outcome"] == "controlled_stop"
    assert run["trace"][-1]["event"] == "budget_exhausted"


# ---------- full vs. reduced context (milestone component 4) ----------

from src.agent import with_context

C02 = next(c for c in CASES if c["case_id"] == "C02")


def test_full_context_finds_the_cause():
    run = run_investigation(start(C02), decide=with_context(mock_decide, "full"))
    assert run["outcome"] == "finding"
    assert "H-105-1" in run["report"]["evidence_ids"]


def test_last_4_messages_lose_the_history():
    run = run_investigation(start(C02), decide=with_context(mock_decide, "last_n", last_n=4))
    assert run["outcome"] == "controlled_stop"             # wrong answer: no finding
    assert run["trace"][-1]["event"] == "budget_exhausted"
