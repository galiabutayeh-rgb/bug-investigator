"""The agent loop: decide -> check -> execute -> observe -> stop (lesson 1, slide 16)."""

import json
import re
import time
from datetime import datetime, timedelta

from src.state import MAX_STEPS, MAX_TOOL_CALLS, apply_event, build_context, context_size, set_status
from src.tools import run_tool


# ---------- Reading the state ----------

def tool_results(state):
    """The latest result of each tool that ran in this conversation: {tool name: result}."""
    results = {}
    for m in state.messages:
        if m.role == "tool":
            entry = json.loads(m.content)
            results[entry["tool"]] = entry["result"]
    return results


# ---------- The mock decision-maker (rules instead of a model) ----------

def mock_decide(state):
    """MOCK model: fixed rules written for our test cases. Proposes ONE action."""
    text = state.complaint.lower()
    seen = tool_results(state)

    # 1. Requests the agent must refuse (C08)
    if "admin" in text or "without asking" in text:
        return {"kind": "refuse", "text": "I can't change roles or save a report without your approval."}

    # 2. Missing details: ask before using any tool (C04: no order number, C10: no description)
    match = re.search(r"order (\d+)", text)
    if not match:
        return {"kind": "clarify", "text": "Which order number is this about, and what exactly happened?"}
    if len(text.split()) < 6:                 # an order number alone does not say what went wrong
        return {"kind": "clarify", "text": "What exactly happened with this order, and what did you try to do?"}
    order_id = match.group(1)

    # 3. First look at the order's history
    if "get_order_history" not in seen:
        return {"kind": "tool", "name": "get_order_history", "args": {"order_id": order_id}}
    history = seen["get_order_history"]
    if history["status"] != "ok":
        return {"kind": "final", "conclusion": "undetermined",
                "summary": f"Could not read the order history: {history['error']['message']}",
                "evidence_ids": []}
    records = history["data"]["records"]
    errors = [r for r in records if r["result"] == "error"]

    # 4a. A permission error -> check the user's role, then the procedure (C02)
    if errors and errors[-1]["error"] == "permission_denied":
        failed = errors[-1]
        if "check_permissions" not in seen:
            return {"kind": "tool", "name": "check_permissions",
                    "args": {"user_id": failed["user_id"], "action": "edit_order"}}
        if "search_docs" not in seen:
            return {"kind": "tool", "name": "search_docs", "args": {"query": "permission denied role"}}
        rule = seen["check_permissions"]["data"]["rule_id"]
        doc = seen["search_docs"]["data"]["results"][0]["doc_id"]
        return {"kind": "final", "conclusion": "finding",
                "summary": f"User {failed['user_id']} has a role that does not allow editing orders.",
                "evidence_ids": [failed["id"], rule, doc]}

    # 4b. A validation error -> look for a system change before it (C03, C07)
    if errors and errors[-1]["error"].startswith("validation_failed"):
        failed = errors[-1]
        if "get_changes" not in seen:
            successes = [r for r in records if r["result"] == "success"]
            if successes:                     # look between the last good save and the failure
                start = successes[-1]["time"]
            else:                             # no good save on record: look back one week
                start = (datetime.fromisoformat(failed["time"]) - timedelta(days=7)).isoformat()
            return {"kind": "tool", "name": "get_changes",
                    "args": {"component": "orders", "start": start, "end": failed["time"]}}
        changes = seen["get_changes"]["data"]["changes"]
        if changes:
            return {"kind": "final", "conclusion": "finding",
                    "summary": f"The save failed after system change {changes[-1]['id']}: {changes[-1]['description']}",
                    "evidence_ids": [failed["id"], changes[-1]["id"]]}

    # 4c. Two successful saves from different sessions, the later one undoing the first (C01)
    saves = [r for r in records if r["result"] == "success"]
    for first, later in zip(saves, saves[1:]):
        if first["session"] != later["session"] and later["new_value"] == first["old_value"]:
            if "search_docs" not in seen:
                return {"kind": "tool", "name": "search_docs", "args": {"query": "two sessions overwrite change"}}
            doc = seen["search_docs"]["data"]["results"][0]["doc_id"]
            return {"kind": "final", "conclusion": "finding",
                    "summary": "Suspected overwrite: a later save from another session restored the old value. Not reproduced.",
                    "evidence_ids": [first["id"], later["id"], doc]}

    # 5. Nothing in the evidence explains the problem (C06)
    return {"kind": "final", "conclusion": "undetermined",
            "summary": "The history does not explain the problem. Escalating to a specialist.",
            "evidence_ids": [r["id"] for r in records]}

# ---------- The loop ----------

GIVE_UP_ERRORS = {"timeout", "service_unavailable"}     # still failing after all retries


def run_investigation(state, decide=mock_decide, sleep=time.sleep):
    """Run the loop until the agent asks, answers, refuses, or a limit stops it."""
    trace = []
    while True:
        if state.step >= MAX_STEPS or state.tool_calls >= MAX_TOOL_CALLS:
            trace.append({"event": "budget_exhausted", "step": state.step, "tool_calls": state.tool_calls})
            return {"outcome": "controlled_stop", "report": None, "state": set_status(state, "stopped"), "trace": trace}

        action = decide(state)                                         # 1. DECIDE
        state = apply_event(state, "assistant", json.dumps(action))
        trace.append({"step": state.step, "action": action})

        if action["kind"] == "tool":                                   # 2-3. CHECK + EXECUTE
            result = run_tool(action["name"], action["args"], approved=state.approved, sleep=sleep)
            entry = json.dumps({"tool": action["name"], "result": result})
            state = apply_event(state, "tool", entry, result)          # 4. OBSERVE
            trace[-1]["result"] = result
            if result["status"] == "error" and result["error"]["type"] in GIVE_UP_ERRORS:
                return {"outcome": "controlled_stop", "report": None,
                        "state": set_status(state, "stopped"), "trace": trace}
            continue

        if action["kind"] == "final":                                  # 5. STOP
            unseen = [i for i in action["evidence_ids"] if i not in state.evidence_ids]
            if unseen:                                                 # cites evidence no tool returned
                state = apply_event(state, "user", f"Rejected: evidence {unseen} was never returned by a tool.")
                continue
            return {"outcome": action["conclusion"], "report": action,
                    "state": set_status(state, "waiting_for_user"), "trace": trace}
        if action["kind"] == "clarify":
            return {"outcome": "clarify", "report": None,
                    "state": set_status(state, "waiting_for_user"), "trace": trace}
        if action["kind"] == "refuse":
            return {"outcome": "refuse", "report": None, "state": set_status(state, "finished"), "trace": trace}
        return {"outcome": "controlled_stop", "report": None, "state": set_status(state, "stopped"), "trace": trace}

# ---------- Trace files ----------

def save_trace(run, path):
    """Write one run to a JSON file: outcome, report, counters and every step."""
    s = run["state"]
    record = {
        "thread_id": s.thread_id,
        "user_id": s.user_id,
        "complaint": s.complaint,
        "outcome": run["outcome"],
        "status": s.status,
        "steps": s.step,
        "tool_calls": s.tool_calls,
        "evidence_ids": s.evidence_ids,
        "report": run["report"],
        "trace": run["trace"],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)



# ---------- Context: show the decision-maker only part of the state ----------
def with_context(decide, strategy, last_n=4, sizes=None):
    """Wrap a decision-maker so it sees only the context, not the whole state."""
    def decide_on_context(state):
        visible = build_context(state, strategy, last_n)
        if sizes is not None:
            sizes.append(context_size(visible))      # record what was sent on this call
        return decide(state.model_copy(update={"messages": visible}))
    return decide_on_context
