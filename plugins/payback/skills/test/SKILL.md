---
name: test
description: Tests whether a skill, plugin or CLAUDE.md saves money by running the same tasks with and without it
argument-hint: "<path to skill, plugin or CLAUDE.md>"
disable-model-invocation: true
---

Help the user test this: $ARGUMENTS

1. **Find what to test.** Use `--skill` for a folder with `SKILL.md`, `--plugin` for a folder with `.claude-plugin/plugin.json`, or `--claude-md` for an instructions file. If the skill only runs when called by name, also pass `--invoke "/its-name"`.
2. **Agree on tasks.** Write a `tasks.json` with 3 to 5 tasks like the user's real work, in the format of the example below. Give each one a `check` that proves the result is right, such as a test command. Without checks, a skill can look cheap by doing less. Show the file to the user.
3. **Say what it costs.** Tell them the number of runs, the model and the spending limit, and wait for a clear yes. Start with 5 runs and `--max-usd 5`.
4. **Run it** with `--yes` only after that yes. It can take a while, so use a long timeout or run it in the background.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run.py" test --skill PATH --tasks tasks.json --runs 5 --max-usd 5 --output payback-results.json --yes
```

```json
{
  "tasks": [
    {
      "name": "fix-bug",
      "prompt": "The tests in this project fail. Fix the code, not the tests.",
      "files": "path/to/a/small/project",
      "check": "{python} -m unittest -q",
      "allow": ["Read", "Edit", "Glob", "Grep"]
    }
  ]
}
```

`files` is copied to a temporary folder for every run, so the original never changes. The path is relative to `tasks.json`. In a check, `{python}` is the current Python and `{tasks}` is the folder of `tasks.json`. For questions, check the reply, which is saved in the file named by the `PAYBACK_REPLY` environment variable.

5. **Report the verdict exactly as printed,** including the interval and the checks. If it says "No clear difference", do not call the skill a saving, even if the average is lower. If it passed fewer checks, say that first.
