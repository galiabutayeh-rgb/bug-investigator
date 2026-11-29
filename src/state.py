"""State of one investigation conversation (lesson 3). Changed only by our code."""

from typing import Literal

from pydantic import BaseModel, Field

MAX_STEPS = 10        # model decisions per investigation (proposal, section 9)
MAX_TOOL_CALLS = 12   # tool runs per investigation, including retries


class Message(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str


class AgentState(BaseModel):
    """Everything the agent knows about ONE conversation."""
    thread_id: str                                          # which conversation
    user_id: str                                            # who owns it (from the session)
    complaint: str = ""                                     # the fault as the user described it
    details: dict[str, str] = Field(default_factory=dict)  # collected details, e.g. {"order_id": "104"}
    hypotheses: list[str] = Field(default_factory=list)    # current guesses, not facts
    messages: list[Message] = Field(default_factory=list)  # the history, including tool results
    evidence_ids: list[str] = Field(default_factory=list)  # IDs that tools really returned
    step: int = 0                                           # model decisions so far
    tool_calls: int = 0                                     # tool runs so far, including retries
    approved: bool = False                                  # set only when the user says yes
    status: Literal["running", "waiting_for_user", "finished", "stopped"] = "running"
