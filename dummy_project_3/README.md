# dummy_project_3

A small event-ticketing service (SQLite storage, box office, accounts, sales reports and
front-end helpers), written as the **held-out** test project for the repair pipeline.

It was written after the pipeline was frozen (`v2/reports/freeze/pipeline-20261128-010625.json`,
2026-11-28 01:06) and is run with that pipeline exactly once. Nothing in the pipeline was
tuned on it; `dummy_project` and `dummy_project_2` were the projects used for tuning.

Like those projects it works, its tests pass, and it breaks coding guidelines on purpose.
It also contains kinds of code the tuning projects did not: SQL built from strings,
`pickle` snapshots, a hand-written JWT, a prototype-based class, `global` state, unclosed
files, a lost exception chain, switch fall-through, `delete` on an array, `apply`,
`Object.assign`, `substr` and an unsalted SHA-1 password hash.

The tests check what callers rely on, not the exact algorithm or file format, so a secure
replacement keeps passing.

Run the tests:

```powershell
python -m pytest -q
node --test tests/web.test.js
```
