"""Run the same tasks with and without a skill, and compare the cost and the results."""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .stats import cost_change

DEFAULT_TOOLS = ["Read", "Edit", "Write", "Glob", "Grep"]
SETUPS = ("without", "with")
MIN_RUNS = 3


class SetupError(ValueError):
    """The experiment is not set up correctly."""


@dataclass
class Task:
    name: str
    prompt: str
    files: Path | None
    check: str | None
    allow: list


@dataclass
class Candidate:
    """What is being tested: a skill folder, a plugin folder or a CLAUDE.md file."""

    kind: str
    path: Path
    invoke: str = ""  # put before the prompt, such as "/my-skill"


@dataclass
class Run:
    task: str
    setup: str
    cost: float
    passed: bool | None
    turns: int
    seconds: float
    error: str | None = None


def load_tasks(path):
    path = Path(path).resolve()
    try:
        entries = json.loads(path.read_text("utf-8"))["tasks"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SetupError(f"Could not read tasks from {path}: {error!r}") from error

    tasks = []
    for entry in entries:
        if not entry.get("name") or not entry.get("prompt"):
            raise SetupError("Every task needs a name and a prompt")
        files = (path.parent / entry["files"]).resolve() if entry.get("files") else None
        if files and not files.is_dir():
            raise SetupError(f"Task {entry['name']!r}: folder not found: {files}")
        tasks.append(
            Task(
                entry["name"], entry["prompt"], files,
                _fill_in(entry.get("check"), path.parent), entry.get("allow", DEFAULT_TOOLS),
            )
        )
    if not tasks or len({t.name for t in tasks}) != len(tasks):
        raise SetupError("Tasks need unique names, and there must be at least one")
    return tasks


def _fill_in(check, folder):
    """Replace {python} and {tasks}, so checks work the same on every system."""
    if not check:
        return None
    return check.replace("{python}", f'"{sys.executable}"').replace("{tasks}", folder.as_posix())


def load_candidate(kind, path, invoke=""):
    path = Path(path).expanduser().resolve()
    expected = {"skill": path / "SKILL.md", "plugin": path, "claude-md": path}[kind]
    if not expected.exists():
        raise SetupError(f"Not found: {expected}")
    return Candidate(kind, path, invoke)


def prepare(folder, task, candidate):
    """Reset the working folder. The path stays the same so prompts stay cacheable."""
    if folder.exists():
        shutil.rmtree(folder)
    if task and task.files:
        shutil.copytree(task.files, folder)
    else:
        folder.mkdir(parents=True)
    if candidate and candidate.kind == "skill":
        shutil.copytree(candidate.path, folder / ".claude" / "skills" / candidate.path.name)
    elif candidate and candidate.kind == "claude-md":
        target = folder / "CLAUDE.md"
        existing = target.read_text("utf-8") + "\n\n" if target.exists() else ""
        target.write_text(existing + candidate.path.read_text("utf-8"), "utf-8")


def command(prompt, allow, candidate, model, budget):
    """The claude command, without the user's own settings, skills or MCP servers."""
    args = [
        "claude", "-p", "--output-format", "json", "--model", model,
        "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
        "--permission-mode", "dontAsk", "--max-budget-usd", f"{budget:.2f}",
    ]
    if candidate and candidate.kind == "plugin":
        args += ["--plugin-dir", str(candidate.path)]
    # Skill is allowed in both setups. Without it, the tested skill could never load.
    args += ["--allowedTools", ",".join([*allow, "Skill"])]
    if candidate and candidate.invoke:
        prompt = f"{candidate.invoke} {prompt}"
    return args, prompt


def call_claude(args, prompt, folder, timeout):
    """Run claude once and return its JSON result. The prompt goes in through stdin."""
    program = shutil.which("claude")
    if not program:
        raise SetupError("Claude Code is not installed, or `claude` is not on your PATH")
    done = subprocess.run(
        [program, *args[1:]], input=prompt, cwd=folder, capture_output=True, text=True,
        encoding="utf-8", timeout=timeout,
    )
    try:
        return json.loads(done.stdout)
    except ValueError:
        detail = (done.stderr or done.stdout).strip()[-300:]
        raise RuntimeError(detail or f"claude exited with code {done.returncode}") from None


def check_result(task, folder, reply="", timeout=120):
    """Run the check in the working folder. PAYBACK_REPLY names a file with Claude's reply."""
    if not task.check:
        return None
    reply_file = folder.parent / "reply.txt"
    reply_file.write_text(reply, "utf-8")
    environment = {**os.environ, "PAYBACK_REPLY": str(reply_file)}
    try:
        done = subprocess.run(
            task.check, shell=True, cwd=folder, env=environment, capture_output=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


class Experiment:
    def __init__(self, tasks, candidate, model, runs, max_usd, timeout=600, seed=0, log=print):
        if runs < MIN_RUNS:
            raise SetupError(f"Use at least {MIN_RUNS} runs. Costs vary too much to compare fewer.")
        self.tasks, self.candidate, self.model = tasks, candidate, model
        self.runs, self.max_usd, self.timeout, self.log = runs, max_usd, timeout, log
        self.random = random.Random(seed)
        self.spent = 0.0
        self.results = []
        self.stopped = None

    def plan(self):
        """Every task in both setups, in a random order within each round."""
        for _ in range(self.runs):
            for task in self.random.sample(self.tasks, len(self.tasks)):
                for setup in self.random.sample(SETUPS, 2):
                    yield task, setup

    def _once(self, folder, prompt, allow, candidate):
        started = time.monotonic()
        args, prompt = command(prompt, allow, candidate, self.model, self.max_usd - self.spent)
        reply = call_claude(args, prompt, folder, self.timeout)
        cost = float(reply.get("total_cost_usd") or 0)
        self.spent += cost
        text = "\n\n".join([*(reply.get("earlier_results") or []), str(reply.get("result") or "")])
        error = (text.strip() or str(reply.get("subtype")))[:200] if reply.get("is_error") else None
        return cost, int(reply.get("num_turns") or 0), time.monotonic() - started, text, error

    def _warm_up(self, folder):
        """One small uncounted call per setup, so neither pays to fill the prompt cache."""
        for candidate in (None, self.candidate):
            prepare(folder, None, candidate)
            plain = candidate and Candidate(candidate.kind, candidate.path)
            *_, error = self._once(folder, "Reply with OK.", DEFAULT_TOOLS, plain)
            if error:
                raise SetupError(f"Claude Code could not run: {error}")

    def run(self):
        total = 2 * self.runs * len(self.tasks)
        with tempfile.TemporaryDirectory(prefix="payback-") as temporary:
            folder = Path(temporary).resolve() / "project"
            self._warm_up(folder)
            for number, (task, setup) in enumerate(self.plan(), 1):
                if self.spent >= self.max_usd - 0.01:
                    self.stopped = f"Stopped at the ${self.max_usd:.2f} limit after {number - 1} of {total} runs"
                    break
                candidate = self.candidate if setup == "with" else None
                prepare(folder, task, candidate)
                try:
                    cost, turns, seconds, reply, error = self._once(
                        folder, task.prompt, task.allow, candidate
                    )
                except (RuntimeError, subprocess.TimeoutExpired) as problem:
                    cost, turns, seconds, reply, error = 0.0, 0, 0.0, "", str(problem)[:200]
                passed = None if error else check_result(task, folder, reply)
                self.results.append(Run(task.name, setup, cost, passed, turns, seconds, error))
                state = "error" if error else {True: "passed", False: "failed check", None: "done"}[passed]
                self.log(f"[{number}/{total}] {task.name}, {setup}: ${cost:.4f}, {state}")
        return self.results


def summarize(results):
    """Work out the verdict from a list of runs."""
    good = [r for r in results if not r.error]
    names = list(dict.fromkeys(r.task for r in good))
    costs = {s: {n: [r.cost for r in good if r.task == n and r.setup == s] for n in names} for s in SETUPS}
    usable = [n for n in names if all(len(costs[s][n]) >= 2 and sum(costs[s][n]) > 0 for s in SETUPS)]

    checked = {s: [r.passed for r in good if r.setup == s and r.passed is not None] for s in SETUPS}
    summary = {
        "tasks": [
            {"name": n, **{s: sum(costs[s][n]) / len(costs[s][n]) for s in SETUPS}} for n in usable
        ],
        "passed": {s: [sum(checked[s]), len(checked[s])] for s in SETUPS},
        "errors": sum(1 for r in results if r.error),
    }
    if not usable:
        return {**summary, "verdict": "Not enough finished runs to compare", "change": None}

    change = cost_change([costs["without"][n] for n in usable], [costs["with"][n] for n in usable])
    if change.high < 0:
        verdict = "Saves money"
    elif change.low > 0:
        verdict = "Costs more"
    else:
        verdict = "No clear difference in cost"

    rate = {s: sum(v) / len(v) if v else None for s, v in checked.items()}
    if None not in rate.values() and rate["with"] < rate["without"]:
        verdict += ", but passed fewer checks"
    return {**summary, "verdict": verdict, "change": asdict(change)}


def render(summary, spent, stopped=None):
    out = [summary["verdict"]]
    change = summary["change"]
    if change:
        out.append(
            f"Cost change: {change['value']:+.0%} (95% interval {change['low']:+.0%} to {change['high']:+.0%})"
        )
        width = max(len("Task"), *(len(t["name"]) for t in summary["tasks"]))
        out += ["", f"{'Task':<{width}}  {'Without':>9}  {'With':>9}"]
        out += [f"{t['name']:<{width}}  ${t['without']:>8.4f}  ${t['with']:>8.4f}" for t in summary["tasks"]]
    out.append("")
    if any(total for _, total in summary["passed"].values()):
        parts = [f"{s} {ok} of {total}" for s, (ok, total) in summary["passed"].items()]
        out.append(f"Checks passed: {', '.join(parts)}")
    else:
        out.append("No checks were set, so this says nothing about quality")
    if summary["errors"]:
        out.append(f"Runs with errors, left out: {summary['errors']}")
    if change and change["low"] <= 0 <= change["high"]:
        out.append("The difference is too small or too uneven to call. More runs or tasks would narrow it.")
    if stopped:
        out.append(stopped)
    out.append(f"Spent on this test: ${spent:.2f} at list price")
    return "\n".join(out)
