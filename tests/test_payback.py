import contextlib
import io
import json
import random
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "plugins/payback/scripts"))

from payback import cli, experiment, report
from payback.experiment import Run, SetupError, summarize
from payback.logs import Request, read_requests
from payback.pricing import model_key, price_for
from payback.stats import cost_change, t_quantile

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def request(number=1, model="claude-opus-5-6", **values):
    fields = dict(
        id=f"msg_{number}", stream="a", session="s", project="p", model=model, subagent=False,
        time=NOW + timedelta(minutes=number), input=0, write_5m=0, write_1h=0, read=0, output=0,
    )
    return Request(**{**fields, **values})


class PricingTest(unittest.TestCase):
    def test_model_names(self):
        self.assertEqual(model_key("claude-opus-4-20250514"), "opus-4")
        self.assertEqual(model_key("claude-opus-4-5-20251101"), "opus-4-5")
        self.assertEqual(model_key("us.anthropic.claude-haiku-4-5-20251001-v1:0"), "haiku-4-5")
        self.assertEqual(model_key("claude-sonnet-5-6[1m]"), "sonnet-5-6")

    def test_unknown_models_are_not_guessed(self):
        for name in ("claude-opus-4-9", "claude-opus-9", "gpt-6", "", None):
            self.assertIsNone(model_key(name), name)

    def test_worked_example_from_the_price_page(self):
        # 10,000 new input, 40,000 cached and 15,000 output tokens on Opus 5.6.
        costs = request(input=10_000, read=40_000, output=15_000).costs()
        self.assertAlmostEqual(costs["new input"], 0.04)
        self.assertAlmostEqual(costs["cache reads"], 0.008)
        self.assertAlmostEqual(costs["output"], 0.30)

    def test_special_prices(self):
        self.assertEqual(price_for("claude-haiku-5-5", 100_000).input, 0.10)
        self.assertEqual(price_for("claude-haiku-5-5", 100_001).input, 0.50)
        self.assertEqual(price_for("claude-opus-5-6", 1, fast=True).output, 40)
        self.assertAlmostEqual(request(output=1_000_000, us_only=True).cost(), 22)
        self.assertAlmostEqual(request(searches=3).cost(), 0.03)


class LogTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def write(self, name, *lines):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines), "utf-8")

    def line(self, number, output=10, **values):
        usage = {"input_tokens": 5, "cache_creation_input_tokens": 100, "output_tokens": output,
                 "cache_creation": {"ephemeral_1h_input_tokens": 60}}
        message = {"id": f"m{number}", "model": "claude-opus-5-6", "usage": usage}
        return {"type": "assistant", "sessionId": "s", "cwd": "/code/shop",
                "timestamp": "2026-12-01T10:00:00.000Z", "message": message, **values}

    def test_repeated_lines_and_copied_sessions_count_once(self):
        self.write("p/one.jsonl", self.line(1), self.line(1, output=90), self.line(2))
        self.write("p/branch.jsonl", self.line(1), self.line(3))
        self.write("p/one/subagents/agent-x.jsonl", self.line(4, isSidechain=True))
        found = {r.id: r for r in read_requests(self.folder)}
        self.assertEqual(sorted(found), ["m1", "m2", "m3", "m4"])
        self.assertEqual(found["m1"].output, 90)
        self.assertEqual((found["m1"].write_5m, found["m1"].write_1h, found["m1"].project), (40, 60, "shop"))
        self.assertTrue(found["m4"].subagent)

    def test_unexpected_lines_are_skipped(self):
        no_time = self.line(8)
        del no_time["timestamp"]
        self.write("p/one.jsonl", "not json", "[]", "null", {"type": "user", "message": {"content": "hi"}},
                   {"type": "assistant", "message": None}, no_time, "", self.line(1))
        self.assertEqual([r.id for r in read_requests(self.folder)], ["m1"])

    def test_since(self):
        self.write("p/one.jsonl", self.line(1))
        self.assertEqual(read_requests(self.folder, datetime(2026, 12, 2, tzinfo=timezone.utc)), [])


class ReportTest(unittest.TestCase):
    def limits(self, *requests):
        return {x["fix"]: x["saves"] for x in report.analyze(list(requests))["limits"]}

    def test_cache_rebuild(self):
        first = request(1, write_1h=50_000)
        warm = request(2, read=50_000, write_1h=1_000)
        cold = request(3, write_1h=52_000)
        self.assertEqual(self.limits(first, warm)["Fewer cache rebuilds"], 0)
        # 51,000 tokens written again at $8 instead of read at $0.20 per million.
        self.assertAlmostEqual(self.limits(first, warm, cold)["Fewer cache rebuilds"], 51_000 * 7.8 / 1e6)
        other = request(3, write_1h=52_000, stream="b")
        self.assertEqual(self.limits(first, warm, other)["Fewer cache rebuilds"], 0)

    def test_other_limits(self):
        limits = self.limits(request(read=200_000, output=10_000))
        self.assertAlmostEqual(limits["Shorter answers"], 0.1)
        self.assertAlmostEqual(limits["Shorter conversations"], 0.02)
        self.assertAlmostEqual(limits["A cheaper model"], 0.12)
        self.assertEqual(self.limits(request(model="claude-haiku-5-5", output=100))["A cheaper model"], 0)

    def test_unpriced_models_are_reported_not_hidden(self):
        text = report.render(report.analyze([request(output=100), request(2, model="mystery-1")]))
        self.assertIn("no known price: mystery-1", text)
        self.assertIn("mystery-1", report.render(report.analyze([request(model="mystery-1")])))
        self.assertIn("No priced", report.render(report.analyze([])))


class StatsTest(unittest.TestCase):
    def test_t_quantiles_match_published_tables(self):
        for df, expected in ((1, 12.706), (2, 4.303), (10, 2.228), (100, 1.984)):
            self.assertAlmostEqual(t_quantile(0.975, df), expected, places=3)

    def test_interval_covers_the_truth_about_95_percent_of_the_time(self):
        rng, hits = random.Random(1), 0
        for _ in range(300):
            draw = [[[m * k * rng.lognormvariate(0, 0.3) for _ in range(5)] for m in (1, 4)] for k in (1, 0.8)]
            change = cost_change(*draw)
            hits += change.low <= -0.2 <= change.high
        self.assertTrue(0.91 <= hits / 300 <= 0.98, hits / 300)

    def test_identical_runs(self):
        change = cost_change([[2.0, 2.0]], [[1.0, 1.0]])
        self.assertAlmostEqual(change.value, -0.5)


def runs(without, with_, passed=(True, True)):
    out = [Run("t", "without", c, passed[0], 1, 1.0) for c in without]
    return out + [Run("t", "with", c, passed[1], 1, 1.0) for c in with_]


class VerdictTest(unittest.TestCase):
    def test_verdicts(self):
        high, low = [1.0, 1.1, 0.9, 1.05], [0.5, 0.55, 0.45, 0.5]
        self.assertEqual(summarize(runs(high, low))["verdict"], "Saves money")
        self.assertEqual(summarize(runs(low, high))["verdict"], "Costs more")
        self.assertEqual(summarize(runs([1, 2, 0.5], [0.9, 1.9, 0.4]))["verdict"], "No clear difference in cost")
        self.assertIn("passed fewer checks", summarize(runs(high, low, (True, False)))["verdict"])

    def test_failed_runs_are_left_out_and_mentioned(self):
        broken = Run("t", "with", 0.0, None, 0, 0.0, "overloaded")
        summary = summarize([*runs([1, 1.1, 1], [1, 1.1, 1]), broken])
        self.assertEqual(summary["errors"], 1)
        self.assertIn("left out: 1", experiment.render(summary, 1.0))
        self.assertIn("Not enough", summarize([broken])["verdict"])


class ExperimentTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.notes = self.folder / "notes.md"
        self.notes.write_text("Be brief.")

    def experiment(self, max_usd=100.0, count=3):
        task = experiment.Task("t", "Do it", None, None, ["Read"])
        candidate = experiment.load_candidate("claude-md", self.notes)
        return experiment.Experiment([task], candidate, "m", count, max_usd, log=lambda line: None)

    def test_stops_at_the_limit(self):
        trial = self.experiment(max_usd=1.0)
        with mock.patch.object(experiment, "call_claude", return_value={"total_cost_usd": 0.2}) as call:
            trial.run()
        self.assertEqual(call.call_count, 5)
        self.assertIn("Stopped at the $1.00 limit after 3 of 6 runs", trial.stopped)

    def test_failing_setup_stops_before_the_runs(self):
        reply = {"is_error": True, "result": "Not logged in"}
        with mock.patch.object(experiment, "call_claude", return_value=reply) as call:
            with self.assertRaisesRegex(SetupError, "Not logged in"):
                self.experiment().run()
        self.assertEqual(call.call_count, 1)

    def test_bad_setups_are_explained(self):
        with self.assertRaisesRegex(SetupError, "at least 3"):
            self.experiment(count=2)
        with self.assertRaisesRegex(SetupError, "Not found"):
            experiment.load_candidate("skill", self.folder)
        tasks = self.folder / "tasks.json"
        for content in ("{}", '{"tasks": []}', '{"tasks": [{"name": "a"}]}',
                        '{"tasks": [{"name": "a", "prompt": "b", "files": "missing"}]}'):
            tasks.write_text(content)
            with self.assertRaises(SetupError):
                experiment.load_tasks(tasks)

    def test_example_checks_tell_done_from_not_done(self):
        tasks = {t.name: t for t in experiment.load_tasks(ROOT / "examples/tasks.json")}
        for name, task in tasks.items():
            work = self.folder / "work"
            experiment.prepare(work, task, None)
            self.assertFalse(experiment.check_result(task, work, "I looked at it."), name)

            if name == "fix-discount-bug":
                code = work / "shop/discounts.py"
                code.write_text(code.read_text().replace("in TIERS:", "in reversed(TIERS):"))
            elif name == "write-slugify":
                (work / "slugify.py").write_text(SLUGIFY)
            self.assertTrue(experiment.check_result(task, work, "It returns 76.0. Shipping is free."), name)


SLUGIFY = """
import re, unicodedata

def slugify(title, max_length=60):
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = re.sub("[^a-z0-9]+", "-", text).strip("-")
    if len(slug) > max_length:
        cut = slug[: max_length + 1]
        slug = cut.rsplit("-", 1)[0] if "-" in cut else slug[:max_length]
    return slug or "untitled"
"""


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_sample_report(self):
        logs = str(ROOT / "examples/sample-logs")
        code, text, _ = self.run_cli("report", "--logs", logs, "--days", "36500")
        self.assertEqual(code, 0)
        self.assertIn("The most each fix could save", text)
        _, text, _ = self.run_cli("report", "--logs", logs, "--days", "36500", "--project", "docs", "--json")
        self.assertEqual(list(json.loads(text)["project"]), ["docs-site"])

    def test_missing_logs(self):
        code, _, error = self.run_cli("report", "--logs", "/does/not/exist")
        self.assertEqual(code, 2)
        self.assertIn("No Claude Code logs found", error)

    def test_nothing_runs_without_a_yes(self):
        skill = str(ROOT / "plugins/payback/skills/delegate")
        with mock.patch("builtins.input", return_value=""), mock.patch.object(experiment, "call_claude") as call:
            code, text, _ = self.run_cli("test", "--skill", skill, "--tasks", str(ROOT / "examples/tasks.json"))
        self.assertEqual((code, call.call_count), (0, 0))
        self.assertIn("Not started", text)


if __name__ == "__main__":
    unittest.main()
