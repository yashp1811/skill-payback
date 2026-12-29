# skill-payback

[![Tests](https://github.com/yashp1811/skill-payback/actions/workflows/tests.yml/badge.svg)](https://github.com/yashp1811/skill-payback/actions/workflows/tests.yml)

**Does that token-saving skill really save you money?** Find out where your Claude Code money goes, then test any skill, plugin or CLAUDE.md with and without it.

![Report showing cost by category and the most each fix could save](docs/report.png)

*Made-up sample data. Your own report comes from logs that are already on your computer.*

## Quick start

See your own report, with nothing to install except [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/yashp1811/skill-payback payback report
```

Or add it to Claude Code as a plugin:

```
/plugin marketplace add yashp1811/skill-payback
/plugin install payback@skill-payback
```

| Skill | What it does |
| --- | --- |
| `/payback:report` | Shows what you spend on and which fixes are worth your time |
| `/payback:test <path>` | Tests whether a skill, plugin or CLAUDE.md saves money without hurting results |
| `/payback:delegate <task>` | Splits a big task and hands the simple parts to subagents on Haiku and Sonnet |

It needs Python 3.10 or later and no other packages.

## Why the report shows limits

Many skills promise big savings by making replies shorter. That mostly shrinks one part of your bill, the output. If output is 14% of your cost, cutting it in half saves about 7% directly, plus a little because later requests carry less text.

So the report works out the most each kind of fix could save **on your own usage**: shorter answers, shorter conversations, fewer cache rebuilds or a cheaper model. Start with the biggest one.

## Test a skill

```bash
payback test --skill ~/.claude/skills/my-skill --tasks examples/tasks.json --runs 5 --max-usd 5
```

This uses your Claude account. It shows the number of runs, asks before it starts, and stops at about your limit. The result looks like this (made-up numbers):

```
No clear difference in cost
Cost change: -6% (95% interval -21% to +12%)

Task                Without       With
fix-discount-bug  $  0.0612  $  0.0570
write-slugify     $  0.0488  $  0.0465
answer-question   $  0.0301  $  0.0282

Checks passed: without 15 of 15, with 14 of 15
```

What keeps the comparison fair:

- **Same conditions.** Both setups run without your personal settings, skills, memory or MCP servers, in a fresh copy of the project each time.
- **Random order,** after one uncounted call per setup to fill the prompt cache.
- **Quality counts.** Each task has a check, such as a test command. A skill that is cheaper but passes fewer checks is flagged.
- **No verdict from noise.** Agent costs vary a lot between runs. It only says "Saves money" if the whole 95% interval is below zero.

Write [your own tasks](examples/tasks.json) that look like your real work. The included examples are small and only meant to get you started.

### How many runs do you need?

From 48,000 simulated comparisons with 4 tasks and a known answer ([code](benchmarks/calibrate.py)). This is how often it correctly says "Saves money":

| Real saving | 5 runs, steady costs | 10 runs, steady costs | 5 runs, uneven costs | 10 runs, uneven costs |
| --- | --- | --- | --- | --- |
| None (false alarm) | 3% | 3% | 3% | 3% |
| 10% | 22% | 45% | 9% | 16% |
| 20% | 76% | 97% | 24% | 48% |
| 40% | 100% | 100% | 84% | 99% |

Small savings are hard to prove. If someone claims 10% from a handful of runs, be sceptical.

## Results

None published yet. [Add yours](results/README.md) or [suggest a skill to test](https://github.com/yashp1811/skill-payback/issues/new?template=skill-to-test.md).

`/payback:delegate` has not been measured either. Subagents have to read files again, so delegating can cost more. Try it on your own work with `--plugin plugins/payback --invoke "/payback:delegate"`, and add `"Agent"` to `allow` in the tasks file.

## How it is tested

- The real Claude Code runs against a fake API with known token counts. This confirms that the two setups are isolated and that the costs match Claude Code's own figure.
- Requests are counted once. Claude Code writes the same usage on several log lines, so adding up the lines gives a total that is too high.
- Models without a known price are listed, never guessed.

## Privacy

`report` reads local files and sends nothing anywhere. It never prints your prompts or code. `test` runs Claude Code, which sends the task files to Anthropic like any other session.

## Limits

- Dollar amounts are estimates at list price. On a subscription they are not your bill, but they show what uses up your limits.
- The log format is internal to Claude Code and can change. If your report looks wrong, please open an issue.
- Claude Code deletes logs after 30 days by default, so older usage is missing.

## Similar tools

- [ccusage](https://github.com/ryoppippi/ccusage) is better for daily and monthly totals, and supports more tools.
- `/usage` in Claude Code shows your plan limits and gives its own suggestions.
- `claude plugin eval` compares the quality of a plugin's results in depth. Use it if quality is your main question. This project is about cost.

This is an independent project and is not affiliated with Anthropic.

## License

[MIT](LICENSE)
