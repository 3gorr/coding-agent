---
name: investigate-test-failure
description: Diagnose and fix Python code when the user reports failing tests or incorrect function behavior, then verify the fix. Do not use for reports or plain file transformations.
---
Read the failing test and the implementation before editing. Form a concrete hypothesis about the mismatch. Change implementation only; preserve test expectations. Use the smallest change that handles the documented input boundaries, not a hardcoded answer for one fixture. Run the allowed unittest command after the final change. If a test fails, use its actual error to revise the hypothesis. Report the observed exit code; do not claim success from inspection alone.
