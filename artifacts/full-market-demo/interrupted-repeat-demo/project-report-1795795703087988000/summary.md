# Eval results

| Case | Version | Success | Routing errors | Action errors | Mean input | Mean output | Complete usage |
|---|---|---|---|---|---|---|---|
| fix | A | 2/2 | 0 | 0 | 20278.0 | 568.0 | 2/2 |
| fix | B | 1/1 | 0 | 0 | 20278.0 | 568.0 | 1/1 |

## Trials

| Case | Version | Trial | Outcome | Routing | Calls | Error | Events |
|---|---|---|---|---|---|---|---|
| fix | A | 1 | True | True | 7 |  | [events](fix-A1/events.jsonl) · [stats](fix-A1/statistics.json) |
| fix | B | 1 | True | True | 7 |  | [events](fix-B1/events.jsonl) · [stats](fix-B1/statistics.json) |
| fix | A | 2 | True | True | 7 |  | [events](fix-A2/events.jsonl) · [stats](fix-A2/statistics.json) |

All attempts, including errors and budget stops, are retained. Three trials per case do not establish general effectiveness.
