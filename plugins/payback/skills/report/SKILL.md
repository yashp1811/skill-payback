---
name: report
description: Shows what the user's Claude Code usage costs and which fixes could save the most, from local session logs. Use when they ask where their tokens or money go, why they hit usage limits, or how to spend less.
argument-hint: "[days] [project]"
---

Run the report. Use `--days N` for a period other than 30 days and `--project NAME` for one project. If `python3` is missing, use `python`.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run.py" report
```

The user's request, if any: $ARGUMENTS

Show the report as printed, then add at most three suggestions, for the largest items under "The most each fix could save":

- **Shorter conversations:** `/clear` between unrelated tasks, `/compact` before a long one continues, and subagents for noisy work such as test output.
- **Fewer cache rebuilds:** finish a piece of work before a long break, and avoid switching models in the middle of a conversation.
- **A cheaper model:** `/model sonnet` for well-defined work, or `/payback:delegate`.
- **Shorter answers:** a lower `/effort` for simple work. Skills that make replies brief only touch this line.

Rules:

- Those figures are upper limits, not predictions, and they overlap. Never add them up or promise them.
- Do not suggest a fix worth less than 5%.
- The dollar amounts are at list price. On a subscription they are not the user's bill.
