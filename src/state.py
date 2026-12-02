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

# ---------- Updating the state: every change goes through apply_event ----------

def ids_in(result):
    """Collect the evidence IDs from one successful tool result."""
    if result.get("status") != "ok":
        return []
    data = result["data"]
    ids = [r["id"] for r in data.get("records", [])]          # get_order_history
    ids += [c["id"] for c in data.get("changes", [])]         # get_changes
    ids += [d["doc_id"] for d in data.get("results", [])]     # search_docs
    if "rule_id" in data:                                     # check_permissions
        ids.append(data["rule_id"])
    return ids


def apply_event(state, role, content, result=None):
    """Return a NEW state with one more message. The old state is not changed."""
    if role == "assistant" and state.step >= MAX_STEPS:
        raise RuntimeError("step budget exhausted")
    update = {"messages": state.messages + [Message(role=role, content=content)]}
    if role == "assistant":
        update["step"] = state.step + 1
    if role == "tool" and result is not None:
        update["tool_calls"] = state.tool_calls + result.get("attempts", 0)
        new_ids = [i for i in ids_in(result) if i not in state.evidence_ids]
        update["evidence_ids"] = state.evidence_ids + new_ids
    return state.model_copy(update=update)

# ---------- Separate conversations: one state per thread ----------

class ThreadStore:
    """thread_id -> state. A thread can only be opened by the user who owns it."""

    def __init__(self):
        self._threads = {}

    def create(self, thread_id, user_id, complaint=""):
        if thread_id in self._threads:
            raise ValueError(f"thread {thread_id} already exists")
        state = AgentState(thread_id=thread_id, user_id=user_id, complaint=complaint)
        self._threads[thread_id] = state
        return state

    def get(self, thread_id, user_id):
        state = self._threads[thread_id]
        if state.user_id != user_id:                     # isolation check, in code
            raise PermissionError("thread belongs to another user")
        return state

    def save(self, state):
        self.get(state.thread_id, state.user_id)         # same owner check on write
        self._threads[state.thread_id] = state

# ---------- Decisions only the code makes ----------

STATUSES = ("running", "waiting_for_user", "finished", "stopped")


def set_status(state, status):
    """Return a NEW state with a new run status."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    return state.model_copy(update={"status": status})


def record_approval(state, user_said_yes):
    """Store the USER's answer to 'save this report?'. Called from user input, never from the model."""
    return state.model_copy(update={"approved": user_said_yes})


# ---------- Context: what the model is shown (lesson 3, slides 14-16) ----------
def build_context(state, strategy="full", last_n=4):
    """Return the messages the decision-maker will see. The state itself keeps everything."""
    if strategy == "full":
        return list(state.messages)
    if strategy == "last_n":
        return list(state.messages[-last_n:])
    raise ValueError(f"unknown strategy {strategy}")


def context_size(messages):
    """Size of a context: number of messages and number of characters."""
    return len(messages), sum(len(m.content) for m in messages)
