---
name: project-report
description: Produce a structured JSON status report from project task records, counting statuses and listing open task IDs. Use for task summaries and project status reports, not code debugging or unrelated file conversions.
---
Read the requested task data using the configured MCP read_data tool when the user specifies MCP; otherwise read the local file. Count each record once. Keep open IDs unique and sorted. Include only fields requested by the user. Do not invent tasks or treat closed tasks as open. Write valid JSON to the requested destination, then read the saved file back and compare counts and IDs against the source. A source error must be reported, not replaced by invented data.

When verification fails, report the mismatch explicitly.
