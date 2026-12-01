"""Create the two trace files for Milestone 1: a normal run and a run with a temporary failure."""

from pathlib import Path

from src import tools
from src.agent import run_investigation, save_trace
from src.state import AgentState

TRACES = Path(__file__).parent / "docs" / "traces"
C01 = "I changed the delivery address of order 104 and saved, but now the old address is back."

# 1. A normal run (case C01)
run = run_investigation(AgentState(thread_id="trace-normal", user_id="dana", complaint=C01))
save_trace(run, TRACES / "normal_run.json")

# 2. The same case, but the history service fails twice before it works
real_history = tools.TOOLS["get_order_history"]
calls = {"count": 0}


def flaky_history(args):               # MOCK: fails twice, then works
    calls["count"] += 1
    if calls["count"] < 3:
        raise tools.TransientError("history service unavailable")
    return real_history(args)


tools.TOOLS["get_order_history"] = flaky_history
run = run_investigation(AgentState(thread_id="trace-transient", user_id="dana", complaint=C01))
tools.TOOLS["get_order_history"] = real_history
save_trace(run, TRACES / "transient_failure_run.json")

print("Saved docs/traces/normal_run.json and docs/traces/transient_failure_run.json")
