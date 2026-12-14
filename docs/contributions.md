# Contribution log — Ghali Abu Tayeh, Basel Awwad

| Date | Who | What |
|---|---|---|
| 2026-11-24 | Ghali | Created repo, folder structure, README, AI usage and contribution files |
| 2026-11-24 | Basel | Fixed team name spelling in README and AI usage appendix |
| 2026-11-24 | Ghali | Fictional data: orders, order history, docs, users, roles, system changes |
| 2026-11-24 | Ghali | Test cases C01–C08 with root causes and required evidence (cases.json) and data tests |
| 2026-11-24 | Ghali | Tool framework: structured results, check(), run_tool with retries and timeout, search_docs and its tests |
| 2026-11-26 | Ghali | Tool contracts for all five tools; get_order_history and its tests |
| 2026-11-26 | Basel | check_permissions, get_changes and save_report (approval and idempotency) with their tests |
| 2026-11-29 | Ghali | State schema (AgentState) and apply_event |
| 2026-11-30 | Ghali | Separate conversations (ThreadStore), approval from state, memory between conversations, state tests |
| 2026-12-01 | Ghali | Agent loop, mock decision-maker, trace files (make_traces.py, docs/traces) |
| 2026-12-02 | Basel | Loop tests on all cases, context builder, full vs. reduced context comparison and its fixes |
| 2026-12-02 | Ghali | requirements.txt, Gemini decision-maker and its tests, README, Colab notebook, milestone1.md |
| 2026-12-13 | Ghali + Basel (pair) | Pinned langgraph 1.2.25 and google-genai 2.34.0 after Colab conflicts; checked in a fresh Colab |
| 2026-12-13 | Ghali + Basel (pair) | Graph state with reducers, the 8 nodes and the conditional edges (src/graph.py); interrupt for clarification and for approval |
| 2026-12-13 | Ghali + Basel (pair) | Tests for the four paths and the checkpointer (tests/test_graph.py); trace files per path (make_graph_traces.py) |
| 2026-12-14 | Ghali + Basel (pair) | milestone2.md: diagram, paths, comparison with Milestone 1, progress report |
| 2026-12-14 | Ghali + Basel (pair) | Milestone 2 Colab notebook and README update |
