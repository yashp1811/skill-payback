---
name: delegate
description: Plans a larger coding task and hands the simple, separate parts to subagents on cheaper models. Use when the user asks to orchestrate, delegate or split up work, or to do a big task for less.
argument-hint: "<task>"
---

Task: $ARGUMENTS

You are the lead. Keep the thinking and hand out the legwork. Every subagent starts with an empty context and has to read what it needs, so delegating small jobs costs more than doing them yourself.

## Decide

Hand a part over only if all of these are true:

- It can be described in a few sentences without the conversation so far.
- The result is short, even if the work is not.
- It means reading more than about five files, going through long output, or making a well-defined change.

Keep everything else, especially design decisions, unclear requirements, changes that touch many parts at once, and anything you have already read the files for. If nothing qualifies, say so in one line and do the task yourself.

## Hand over

- `payback:scout` (Haiku, read-only): find where something is, list usages, summarize logs or unfamiliar code.
- `payback:builder` (Sonnet): make a specified change, write tests for defined behavior, apply a repeated edit.

Give each one the goal, the exact files or folders, what to return, and how to check the work. Start independent parts together, and do not run two builders on the same files. Use as few subagents as the task needs, usually one to three.

## Check

- Read the diff of every change before you accept it, and run the tests once at the end.
- If a subagent gets it wrong, fix it yourself or send one precise correction. Do not start the same job a third time.

Finish with what changed, what you checked and what you handed over. Do not claim savings, because nothing here measures them. `/payback:test` can.
