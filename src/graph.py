"""Milestone 2: the investigation agent as a LangGraph graph (lessons 4-5)."""

import json
import operator
import time
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from src.agent import mock_decide
from src.state import MAX_STEPS, MAX_TOOL_CALLS, AgentState, Message, ids_in
from src.tools import run_tool

GIVE_UP_ERRORS = {"timeout", "service_unavailable"}     # still failing after all retries


# ---------- 1. The state of the graph ----------

class GraphState(TypedDict):
    user_id: str
    complaint: str
    messages: Annotated[list[dict], operator.add]      # reducer: new messages are APPENDED
    evidence_ids: Annotated[list[str], operator.add]   # reducer: new evidence is APPENDED
    step: int                                          # model decisions so far
    tool_calls: int                                    # tool runs so far, including retries
    action: dict                                       # the latest proposal of the decision-maker
    approved: bool                                     # set only from the user's answer
    outcome: str                                       # how the run ended
    report: dict                                       # the accepted final report, if any
    ticket_id: str                                     # the saved ticket, if any


def new_input(user_id, complaint):
    """The first state of a new investigation."""
    return {"user_id": user_id, "complaint": complaint, "messages": [], "evidence_ids": [],
            "step": 0, "tool_calls": 0, "action": {}, "approved": False,
            "outcome": "", "report": {}, "ticket_id": ""}


def as_agent_state(s):
    """The decision-makers from Milestone 1 read an AgentState: build one from the graph state."""
    return AgentState(thread_id="graph", user_id=s["user_id"], complaint=s["complaint"],
                      messages=[Message(**m) for m in s["messages"]],
                      evidence_ids=s["evidence_ids"], step=s["step"], tool_calls=s["tool_calls"])

# ---------- 2. The graph ----------

def build_graph(decide=mock_decide, sleep=time.sleep, checkpointer=None):
    """Build and compile the investigation graph. `decide` is the mock or Gemini."""

    # ----- nodes: one job each -----

    def decide_node(s):
        action = decide(as_agent_state(s))
        return {"action": action, "step": s["step"] + 1,
                "messages": [{"role": "assistant", "content": json.dumps(action)}]}

    def tool_node(s):
        a = s["action"]
        result = run_tool(a["name"], a["args"], approved=s["approved"], sleep=sleep)
        new_ids = [i for i in ids_in(result) if i not in s["evidence_ids"]]
        return {"tool_calls": s["tool_calls"] + result.get("attempts", 0), "evidence_ids": new_ids,
                "messages": [{"role": "tool", "content": json.dumps({"tool": a["name"], "result": result})}]}

    def ask_user_node(s):
        answer = interrupt({"question": s["action"]["text"]})          # the graph stops here
        return {"complaint": s["complaint"] + " " + answer,
                "messages": [{"role": "user", "content": answer}]}

    def check_report_node(s):
        report = s["action"]
        unseen = [i for i in report["evidence_ids"] if i not in s["evidence_ids"]]
        if unseen:
            return {"messages": [{"role": "user",
                                  "content": f"Rejected: evidence {unseen} was never returned by a tool."}]}
        return {"report": report, "outcome": report["conclusion"]}

    def approval_node(s):
        answer = interrupt({"question": "Save this report as a ticket?", "report": s["report"]})
        return {"approved": answer is True}

    def save_node(s):
        r = s["report"]
        args = {"summary": r["summary"], "conclusion": r["conclusion"], "evidence_ids": r["evidence_ids"]}
        result = run_tool("save_report", args, approved=s["approved"], sleep=sleep)
        return {"ticket_id": result["data"]["ticket_id"] if result["status"] == "ok" else ""}

    def refuse_node(s):
        return {"outcome": "refuse"}

    def stop_node(s):
        return {"outcome": "controlled_stop"}

        # ----- conditional edges: where to go next -----

    def budget_left(s):
        return s["step"] < MAX_STEPS and s["tool_calls"] < MAX_TOOL_CALLS

    def after_decide(s):
        kind = s["action"].get("kind")
        return {"tool": "run_tool", "clarify": "ask_user", "final": "check_report",
                "refuse": "refuse"}.get(kind, "stop")

    def after_tool(s):
        last = json.loads(s["messages"][-1]["content"])["result"]
        if last["status"] == "error" and last["error"]["type"] in GIVE_UP_ERRORS:
            return "stop"
        return "decide" if budget_left(s) else "stop"

    def after_check(s):
        if s["outcome"]:
            return "ask_approval"
        return "decide" if budget_left(s) else "stop"

    def after_approval(s):
        return "save" if s["approved"] else END

    # ----- the graph itself -----

    g = StateGraph(GraphState)
    g.add_node("decide", decide_node)
    g.add_node("run_tool", tool_node)
    g.add_node("ask_user", ask_user_node)
    g.add_node("check_report", check_report_node)
    g.add_node("ask_approval", approval_node)
    g.add_node("save", save_node)
    g.add_node("refuse", refuse_node)
    g.add_node("stop", stop_node)

    g.add_edge(START, "decide")
    g.add_conditional_edges("decide", after_decide, ["run_tool", "ask_user", "check_report", "refuse", "stop"])
    g.add_conditional_edges("run_tool", after_tool, ["decide", "stop"])
    g.add_edge("ask_user", "decide")
    g.add_conditional_edges("check_report", after_check, ["ask_approval", "decide", "stop"])
    g.add_conditional_edges("ask_approval", after_approval, ["save", END])
    g.add_edge("save", END)
    g.add_edge("refuse", END)
    g.add_edge("stop", END)

    return g.compile(checkpointer=checkpointer or InMemorySaver())
