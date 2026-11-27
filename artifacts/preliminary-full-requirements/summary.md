# Eval results

| Case | Version | Success | Routing errors | Action errors | Mean input | Mean output | Complete usage |
|---|---|---|---|---|---|---|---|
| fix | A | 3/3 | 0 | 0 | 10877.0 | 247.0 | 3/3 |
| fix | B | 3/3 | 0 | 0 | 20278.0 | 568.0 | 3/3 |

## Trials

| Case | Version | Trial | Outcome | Routing | Calls | Error | Events |
|---|---|---|---|---|---|---|---|
| fix | A | 1 | True | n/a | 5 |  | [events](fix-A1/events.jsonl) · [stats](fix-A1/statistics.json) |
| fix | B | 1 | True | True | 7 |  | [events](fix-B1/events.jsonl) · [stats](fix-B1/statistics.json) |
| fix | A | 2 | True | n/a | 5 |  | [events](fix-A2/events.jsonl) · [stats](fix-A2/statistics.json) |
| fix | B | 2 | True | True | 7 |  | [events](fix-B2/events.jsonl) · [stats](fix-B2/statistics.json) |
| fix | A | 3 | True | n/a | 5 |  | [events](fix-A3/events.jsonl) · [stats](fix-A3/statistics.json) |
| fix | B | 3 | True | True | 7 |  | [events](fix-B3/events.jsonl) · [stats](fix-B3/statistics.json) |

All attempts, including errors and budget stops, are retained. Three trials per case do not establish general effectiveness.
