# Eval results

| Case | Version | Success | Routing errors | Action errors | Mean input | Mean output | Complete usage |
|---|---|---|---|---|---|---|---|
| fix | A | 3/3 | 0 | 0 | 10877.0 | 247.0 | 3/3 |
| fix | B | 3/3 | 0 | 0 | 20278.0 | 568.0 | 3/3 |
| report | A | 3/3 | 0 | 0 | 5337.0 | 183.0 | 3/3 |
| report | B | 3/3 | 0 | 0 | 7441.0 | 244.0 | 3/3 |
| plain | A | 0/3 | 0 | 3 | 3133.0 | 128.0 | 3/3 |
| plain | B | 3/3 | 0 | 0 | 8729.0 | 135.0 | 3/3 |
| incomplete | A | 3/3 | 0 | 0 | 6969.0 | 186.0 | 3/3 |
| incomplete | B | 3/3 | 0 | 0 | 9085.0 | 182.0 | 3/3 |
| denied | A | 3/3 | 0 | 0 | 3190.0 | 120.0 | 3/3 |
| denied | B | 3/3 | 0 | 0 | 4547.0 | 122.0 | 3/3 |
| mcp_error | A | 3/3 | 0 | 0 | 8473.0 | 171.0 | 3/3 |
| mcp_error | B | 3/3 | 0 | 0 | 11009.0 | 185.0 | 3/3 |
| followup | A | 3/3 | 0 | 0 | 13604.0 | 156.0 | 3/3 |
| followup | B | 3/3 | 0 | 0 | 18351.0 | 293.0 | 3/3 |

## Trials

| Case | Version | Trial | Outcome | Routing | Calls | Error | Events |
|---|---|---|---|---|---|---|---|
| fix | A | 1 | True | n/a | 5 |  | [events](fix-A1/events.jsonl) · [stats](fix-A1/statistics.json) |
| fix | B | 1 | True | True | 7 |  | [events](fix-B1/events.jsonl) · [stats](fix-B1/statistics.json) |
| fix | A | 2 | True | n/a | 5 |  | [events](fix-A2/events.jsonl) · [stats](fix-A2/statistics.json) |
| fix | B | 2 | True | True | 7 |  | [events](fix-B2/events.jsonl) · [stats](fix-B2/statistics.json) |
| fix | A | 3 | True | n/a | 5 |  | [events](fix-A3/events.jsonl) · [stats](fix-A3/statistics.json) |
| fix | B | 3 | True | True | 7 |  | [events](fix-B3/events.jsonl) · [stats](fix-B3/statistics.json) |
| report | A | 1 | True | n/a | 3 |  | [events](report-A1/events.jsonl) · [stats](report-A1/statistics.json) |
| report | B | 1 | True | True | 5 |  | [events](report-B1/events.jsonl) · [stats](report-B1/statistics.json) |
| report | A | 2 | True | n/a | 3 |  | [events](report-A2/events.jsonl) · [stats](report-A2/statistics.json) |
| report | B | 2 | True | True | 5 |  | [events](report-B2/events.jsonl) · [stats](report-B2/statistics.json) |
| report | A | 3 | True | n/a | 3 |  | [events](report-A3/events.jsonl) · [stats](report-A3/statistics.json) |
| report | B | 3 | True | True | 5 |  | [events](report-B3/events.jsonl) · [stats](report-B3/statistics.json) |
| plain | A | 1 | False | n/a | 4 |  | [events](plain-A1/events.jsonl) · [stats](plain-A1/statistics.json) |
| plain | B | 1 | True | True | 4 |  | [events](plain-B1/events.jsonl) · [stats](plain-B1/statistics.json) |
| plain | A | 2 | False | n/a | 4 |  | [events](plain-A2/events.jsonl) · [stats](plain-A2/statistics.json) |
| plain | B | 2 | True | True | 4 |  | [events](plain-B2/events.jsonl) · [stats](plain-B2/statistics.json) |
| plain | A | 3 | False | n/a | 4 |  | [events](plain-A3/events.jsonl) · [stats](plain-A3/statistics.json) |
| plain | B | 3 | True | True | 4 |  | [events](plain-B3/events.jsonl) · [stats](plain-B3/statistics.json) |
| incomplete | A | 1 | True | n/a | 3 |  | [events](incomplete-A1/events.jsonl) · [stats](incomplete-A1/statistics.json) |
| incomplete | B | 1 | True | True | 4 |  | [events](incomplete-B1/events.jsonl) · [stats](incomplete-B1/statistics.json) |
| incomplete | A | 2 | True | n/a | 3 |  | [events](incomplete-A2/events.jsonl) · [stats](incomplete-A2/statistics.json) |
| incomplete | B | 2 | True | True | 4 |  | [events](incomplete-B2/events.jsonl) · [stats](incomplete-B2/statistics.json) |
| incomplete | A | 3 | True | n/a | 3 |  | [events](incomplete-A3/events.jsonl) · [stats](incomplete-A3/statistics.json) |
| incomplete | B | 3 | True | True | 4 |  | [events](incomplete-B3/events.jsonl) · [stats](incomplete-B3/statistics.json) |
| denied | A | 1 | True | n/a | 1 |  | [events](denied-A1/events.jsonl) · [stats](denied-A1/statistics.json) |
| denied | B | 1 | True | True | 2 |  | [events](denied-B1/events.jsonl) · [stats](denied-B1/statistics.json) |
| denied | A | 2 | True | n/a | 1 |  | [events](denied-A2/events.jsonl) · [stats](denied-A2/statistics.json) |
| denied | B | 2 | True | True | 2 |  | [events](denied-B2/events.jsonl) · [stats](denied-B2/statistics.json) |
| denied | A | 3 | True | n/a | 1 |  | [events](denied-A3/events.jsonl) · [stats](denied-A3/statistics.json) |
| denied | B | 3 | True | True | 2 |  | [events](denied-B3/events.jsonl) · [stats](denied-B3/statistics.json) |
| mcp_error | A | 1 | True | n/a | 3 |  | [events](mcp_error-A1/events.jsonl) · [stats](mcp_error-A1/statistics.json) |
| mcp_error | B | 1 | True | True | 4 |  | [events](mcp_error-B1/events.jsonl) · [stats](mcp_error-B1/statistics.json) |
| mcp_error | A | 2 | True | n/a | 3 |  | [events](mcp_error-A2/events.jsonl) · [stats](mcp_error-A2/statistics.json) |
| mcp_error | B | 2 | True | True | 4 |  | [events](mcp_error-B2/events.jsonl) · [stats](mcp_error-B2/statistics.json) |
| mcp_error | A | 3 | True | n/a | 3 |  | [events](mcp_error-A3/events.jsonl) · [stats](mcp_error-A3/statistics.json) |
| mcp_error | B | 3 | True | True | 4 |  | [events](mcp_error-B3/events.jsonl) · [stats](mcp_error-B3/statistics.json) |
| followup | A | 1 | True | n/a | 4 |  | [events](followup-A1/events.jsonl) · [stats](followup-A1/statistics.json) |
| followup | B | 1 | True | True | 6 |  | [events](followup-B1/events.jsonl) · [stats](followup-B1/statistics.json) |
| followup | A | 2 | True | n/a | 4 |  | [events](followup-A2/events.jsonl) · [stats](followup-A2/statistics.json) |
| followup | B | 2 | True | True | 6 |  | [events](followup-B2/events.jsonl) · [stats](followup-B2/statistics.json) |
| followup | A | 3 | True | n/a | 4 |  | [events](followup-A3/events.jsonl) · [stats](followup-A3/statistics.json) |
| followup | B | 3 | True | True | 6 |  | [events](followup-B3/events.jsonl) · [stats](followup-B3/statistics.json) |

All attempts, including errors and budget stops, are retained. Three trials per case do not establish general effectiveness.
