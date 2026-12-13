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
