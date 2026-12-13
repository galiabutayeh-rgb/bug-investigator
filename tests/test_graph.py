import json
from pathlib import Path

from langgraph.types import Command

from src import tools
from src.graph import build_graph, new_input

CASES_FILE = Path(__file__).parent.parent / "data" / "cases.json"
CASES = {c["case_id"]: c for c in json.load(open(CASES_FILE, encoding="utf-8"))}


def no_wait(seconds):
    pass


def start(graph, case_id, thread_id=None):
    """Start one investigation on its own thread; return the state and the config."""
    case = CASES[case_id]
    config = {"configurable": {"thread_id": thread_id or case_id}, "recursion_limit": 100}
    state = graph.invoke(new_input(case["user_id"], case["message"]), config)
    return state, config


# ---------- path 1: success (C01) ----------

def test_success_waits_for_approval_then_saves():
    tools.TICKETS.clear()
    graph = build_graph(sleep=no_wait)
    state, config = start(graph, "C01")

    assert state["outcome"] == "finding"
    assert graph.get_state(config).next == ("ask_approval",)   # paused before saving
    assert len(tools.TICKETS) == 0

    state = graph.invoke(Command(resume=True), config)          # the user says yes
    assert state["ticket_id"] != ""
    assert len(tools.TICKETS) == 1


def test_no_approval_means_no_ticket():
    tools.TICKETS.clear()
    graph = build_graph(sleep=no_wait)
    state, config = start(graph, "C01")

    state = graph.invoke(Command(resume=False), config)         # the user says no
    assert state["ticket_id"] == ""
    assert len(tools.TICKETS) == 0


# ---------- path 2: missing information (C04) ----------

def test_missing_info_asks_then_continues():
    graph = build_graph(sleep=no_wait)
    state, config = start(graph, "C04")

    assert graph.get_state(config).next == ("ask_user",)        # paused with a question
    assert state["tool_calls"] == 0                             # nothing was run on a guess

    answer = "It is order 104: I changed the delivery address and saved, but now the old address is back."
    state = graph.invoke(Command(resume=answer), config)
    assert state["outcome"] == "finding"
    assert "H-104-2" in state["evidence_ids"]


# ---------- path 3: temporary failure ----------

def test_temporary_failure_is_retried_and_recovers(monkeypatch):
    calls = {"n": 0}
    real_tool = tools.TOOLS["get_order_history"]

    def flaky(args):                   # MOCK: fails once, then works
        calls["n"] += 1
        if calls["n"] == 1:
            raise tools.TransientError("service unavailable")
        return real_tool(args)

    monkeypatch.setitem(tools.TOOLS, "get_order_history", flaky)
    graph = build_graph(sleep=no_wait)
    state, config = start(graph, "C01")

    assert calls["n"] == 2                                      # one failure + one retry
    assert state["outcome"] == "finding"


def test_failure_that_never_clears_stops_the_run(monkeypatch):
    def always_down(args):             # MOCK: this tool never works (C05)
        raise tools.TransientError("service unavailable")

    monkeypatch.setitem(tools.TOOLS, CASES["C05"]["simulate_failure"], always_down)
    graph = build_graph(sleep=no_wait)
    state, config = start(graph, "C05")

    assert state["outcome"] == "controlled_stop"
    assert graph.get_state(config).next == ()                   # ended, not paused


# ---------- path 4: budget used up ----------

def test_endless_decider_is_stopped_by_budget():
    def endless_decide(state):         # MOCK: never stops asking for tools
        return {"kind": "tool", "name": "search_docs", "args": {"query": "overwrite"}}

    graph = build_graph(decide=endless_decide, sleep=no_wait)
    state, config = start(graph, "C01")

    assert state["outcome"] == "controlled_stop"
    assert state["step"] <= 10 and state["tool_calls"] <= 12


# ---------- the checkpointer keeps threads apart ----------

def test_two_threads_do_not_mix():
    graph = build_graph(sleep=no_wait)
    state_a, config_a = start(graph, "C01", thread_id="dana-1")
    state_b, config_b = start(graph, "C04", thread_id="dana-2")

    assert graph.get_state(config_a).next == ("ask_approval",)
    assert graph.get_state(config_b).next == ("ask_user",)
    assert "H-104-1" in graph.get_state(config_a).values["evidence_ids"]
    assert graph.get_state(config_b).values["evidence_ids"] == []
