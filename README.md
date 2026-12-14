# Bug Investigator

An AI agent that helps support staff investigate faults in a fictional order system.
It asks focused questions, chooses which check to run next based on the evidence,
and produces a report that cites record IDs. All data is fictional.

AI Agents course, Yezreel Valley College, Semester A 2027.
Team: Ghali Abu Tayeh, Basel Awwad

## Run in Colab (recommended)

1. 1. Open the notebook: [notebooks/milestone2.ipynb](https://colab.research.google.com/github/galiabutayeh-rgb/bug-investigator/blob/main/notebooks/milestone2.ipynb) (Milestone 2, the LangGraph graph). The Milestone 1 notebook is still in [notebooks/milestone1.ipynb](https://colab.research.google.com/github/galiabutayeh-rgb/bug-investigator/blob/main/notebooks/milestone1.ipynb).
2. Run all cells (Runtime → Run all).

By default the agent uses a **mock model**: no API key is needed and the results are the same on every run.

To try the **real model** (Gemini): add a Colab Secret named `GEMINI_API_KEY`
(the key icon in the sidebar → Add new secret), turn on *Notebook access*, set `USE_GEMINI = True` in the notebook's switch cell, and run it again.
Never write the key inside a cell.

## Run locally

```
git clone https://github.com/galiabutayeh-rgb/bug-investigator.git
cd bug-investigator
pip install -r requirements.txt
pytest -v                  # all tests, no API key or network needed
python make_traces.py      # writes the two trace files to docs/traces/
python compare_context.py  # prints the full vs. reduced context table
```

## Project structure

| Path | Contents |
|---|---|
| `src/tools.py` | The 5 tools, their contracts, input validation, permissions, `run_tool` with timeout and retries |
| `src/state.py` | State schema, state updates, separate conversations, context builder |
| `src/agent.py` | The agent loop, the mock decision-maker, trace files |
| `src/gemini.py` | The real decision-maker (Gemini), used only when a key is set |
| `data/` | Fictional orders, history, users, roles, system changes, documents, and `cases.json` (test cases with expected results) |
| `tests/` | All tests (`pytest`) |
| `docs/traces/` | One normal run and one run with a temporary failure |
| `docs/` | Milestone documentation, AI usage appendix, contribution log |
| `notebooks/` | The Colab notebook |
