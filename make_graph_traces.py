"""Create one trace file per path for Milestone 2, using graph.stream (one entry per node that ran)."""

import json
from pathlib import Path

from langgraph.types import Command

from src import tools
from src.graph import build_graph, new_input

TRACES = Path(__file__).parent / "docs" / "traces"
C01 = "I changed the delivery address of order 104 and saved, but now the old address is back."
C04 = "It doesn't work."
C04_ANSWER = "It is order 104: I changed the delivery address and saved, but now the old address is back."


def no_wait(seconds):
    pass


def record(graph, thread_id, inputs, file_name):
    """Run the graph once per input (the first starts it, the rest resume it) and save every node's update."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 100}
    trace = []
    for value in inputs:
        if trace:
            trace.append({"node": "(user answers)", "update": value.resume})
        for chunk in graph.stream(value, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":                 # the graph paused and is waiting for a person
                    trace.append({"node": "(paused)", "update": update[0].value})
                else:
                    trace.append({"node": node, "update": update})
    final = graph.get_state(config).values
    trace.append({"node": "(end)", "update": {"outcome": final["outcome"], "step": final["step"],
                                              "tool_calls": final["tool_calls"], "ticket_id": final["ticket_id"]}})
    (TRACES / file_name).write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{file_name}: {len(trace)} entries, outcome = {final['outcome']}")


# 1. Success: C01, then the user approves the save
record(build_graph(sleep=no_wait), "trace-success",
       [new_input("dana", C01), Command(resume=True)], "graph_success.json")

# 2. Missing information: C04 asks a question, the user answers, then approves
record(build_graph(sleep=no_wait), "trace-missing-info",
       [new_input("dana", C04), Command(resume=C04_ANSWER), Command(resume=True)], "graph_missing_info.json")

# 3. Temporary failure: the history service fails twice, then works
real_history = tools.TOOLS["get_order_history"]
calls = {"count": 0}


def flaky_history(args):               # MOCK: fails twice, then works
    calls["count"] += 1
    if calls["count"] < 3:
        raise tools.TransientError("history service unavailable")
    return real_history(args)


tools.TOOLS["get_order_history"] = flaky_history
record(build_graph(sleep=no_wait), "trace-transient",
       [new_input("dana", C01), Command(resume=True)], "graph_transient_failure.json")
tools.TOOLS["get_order_history"] = real_history


# 4. Budget used up: a decision-maker that never stops asking for tools
def endless_decide(state):             # MOCK: never stops
    return {"kind": "tool", "name": "search_docs", "args": {"query": "overwrite"}}


record(build_graph(decide=endless_decide, sleep=no_wait), "trace-budget",
       [new_input("dana", C01)], "graph_budget.json")
