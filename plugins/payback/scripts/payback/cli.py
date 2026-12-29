"""Command line: payback report | payback test"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __doc__ as summary
from . import __version__, experiment, report
from .logs import default_log_dir, read_requests


def _parser():
    parser = argparse.ArgumentParser(prog="payback", description=summary)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    show = commands.add_parser("report", help="show where the money went, from local logs")
    show.add_argument("--days", type=int, default=30, help="how far back to look (default: 30)")
    show.add_argument("--project", help="only projects whose name contains this text")
    show.add_argument("--logs", type=Path, default=None, help="log folder (default: ~/.claude/projects)")
    show.add_argument("--json", action="store_true", help="print the numbers as JSON")

    test = commands.add_parser("test", help="test whether a skill saves money (uses your account)")
    what = test.add_mutually_exclusive_group(required=True)
    what.add_argument("--skill", help="skill folder that contains SKILL.md")
    what.add_argument("--plugin", help="plugin folder")
    what.add_argument("--claude-md", help="instructions file to test as CLAUDE.md")
    test.add_argument("--tasks", required=True, help="tasks file, see examples/tasks.json")
    test.add_argument("--invoke", default="", help='text to put before each prompt, such as "/my-skill"')
    test.add_argument("--model", default="claude-sonnet-5-6", help="model to use (default: %(default)s)")
    test.add_argument("--runs", type=int, default=5, help="runs per task and setup (default: 5)")
    test.add_argument("--max-usd", type=float, default=5.0, help="stop at this cost (default: 5)")
    test.add_argument("--output", type=Path, help="save every run to this JSON file")
    test.add_argument("--yes", action="store_true", help="start without asking")
    return parser


def _report(args):
    directory = args.logs or default_log_dir()
    if not directory.is_dir():
        raise experiment.SetupError(f"No Claude Code logs found at {directory}")
    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    requests = read_requests(directory, since)
    if args.project:
        requests = [r for r in requests if args.project.lower() in r.project.lower()]
    data = report.analyze(requests)
    print(json.dumps(data, indent=2, default=str) if args.json else report.render(data))


def _test(args):
    kind = "skill" if args.skill else "plugin" if args.plugin else "claude-md"
    candidate = experiment.load_candidate(kind, args.skill or args.plugin or args.claude_md, args.invoke)
    tasks = experiment.load_tasks(args.tasks)
    trial = experiment.Experiment(tasks, candidate, args.model, args.runs, args.max_usd)

    print(
        f"{len(tasks)} tasks x {args.runs} runs x 2 setups = {2 * args.runs * len(tasks)} runs on {args.model}, "
        f"plus 2 short warm-up calls.\nThis uses your Claude account and stops at about ${args.max_usd:.2f}. "
        "Checks in the tasks file run as commands on this computer."
    )
    if not args.yes and input("Start? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Not started.")
        return

    output = args.output.resolve() if args.output else None
    trial.run()
    outcome = experiment.summarize(trial.results)
    print("\n" + experiment.render(outcome, trial.spent, trial.stopped))
    if output:
        record = {
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "candidate": {"kind": kind, "name": candidate.path.name, "invoke": candidate.invoke},
            "model": args.model,
            "runs_per_setup": args.runs,
            "spent": trial.spent,
            "stopped": trial.stopped,
            "summary": outcome,
            "runs": [asdict(r) for r in trial.results],
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
        print(f"Saved to {output}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        (_report if args.command == "report" else _test)(args)
    except experiment.SetupError as error:
        print(f"payback: {error}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
        return 130
    return 0
