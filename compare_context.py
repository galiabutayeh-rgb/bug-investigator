"""Milestone 1, component 4: the same question with full history vs. only the last 4 messages."""

import json
from pathlib import Path

from src.agent import mock_decide, run_investigation, with_context
from src.state import AgentState

CASES_FILE = Path(__file__).parent / "data" / "cases.json"
case = next(c for c in json.load(open(CASES_FILE, encoding="utf-8")) if c["case_id"] == "C02")

print(f"Question ({case['case_id']}): {case['message']}\n")
print("| Context | Largest context (messages / characters) | Characters sent in total | Outcome | Correct? | Decisions | Tool runs |")
print("|---|---|---|---|---|---|---|")
for label, strategy in [("Full history", "full"), ("Last 4 messages", "last_n")]:
    sizes = []
    decide = with_context(mock_decide, strategy, last_n=4, sizes=sizes)
    start = AgentState(thread_id=f"compare-{strategy}", user_id=case["user_id"], complaint=case["message"])
    run = run_investigation(start, decide=decide)

    cited = run["report"]["evidence_ids"] if run["report"] else []
    correct = run["outcome"] == case["expected_outcome"] and all(e in cited for e in case["required_evidence"])
    largest_msgs, largest_chars = max(sizes)
    totalchars = sum(chars for _ , chars in sizes)
    print(f"| {label} | {largest_msgs} / {largest_chars} | {total_chars} | {run['outcome']} | "
          f"{'yes' if correct else 'no'} | {run['state'].step} | {run['state'].tool_calls} |")
