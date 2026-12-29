"""Runs the real Claude Code against a fake API. Skipped if it is not installed."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1] / "plugins/payback/scripts")]

from fake_api import MARKER, FakeAPI
from payback import experiment
from payback.logs import read_requests


@unittest.skipUnless(shutil.which("claude"), "Claude Code is not installed")
class RealClaudeCodeTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()
        self.addCleanup(self.api.close)
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        config = self.home / "config"

        # Personal setup that must not leak into the experiment.
        (config / "skills" / "personal").mkdir(parents=True)
        (config / "skills" / "personal" / "SKILL.md").write_text(
            "---\nname: personal\ndescription: LEAKED-SKILL\n---\nHi"
        )
        (config / "CLAUDE.md").write_text("LEAKED-MEMORY")

        environment = {
            "PATH": os.environ["PATH"], "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(config),
            "ANTHROPIC_BASE_URL": self.api.url, "ANTHROPIC_API_KEY": "not-a-real-key",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        }
        patch = mock.patch.dict(os.environ, environment, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def run_experiment(self, candidate):
        task = experiment.Task("answer", "Write answer.txt", None, "test -f answer.txt", ["Read", "Write"])
        trial = experiment.Experiment(
            [task], candidate, "claude-sonnet-5-6", runs=3, max_usd=5, log=lambda line: None
        )
        return trial, experiment.summarize(trial.run())

    def main_requests(self):
        return [json.dumps(r) for r in self.api.requests if "Write answer.txt" in json.dumps(r["messages"])]

    def check(self, trial, summary):
        self.assertEqual(summary["passed"], {"without": [3, 3], "with": [3, 3]})
        # Two requests per run: 5m and 1h cache writes, cache reads, new input and output.
        inputs = 100 * 2 + 2_000 * 2.5 + 3_000 * 4 + 20_000 * 0.1
        by_setup = {s: [r.cost for r in trial.results if r.setup == s] for s in experiment.SETUPS}
        for cost in by_setup["without"]:
            self.assertAlmostEqual(cost, 2 * (inputs + 1_000 * 10) / 1e6)
        for cost in by_setup["with"]:
            self.assertAlmostEqual(cost, 2 * (inputs + 400 * 10) / 1e6)
        self.assertEqual(summary["verdict"], "Saves money")

        requests = self.main_requests()
        self.assertEqual(sum(MARKER in r for r in requests), len(requests) / 2)
        self.assertFalse(any("LEAKED" in r for r in requests), "personal setup leaked into a run")

    def test_claude_md_and_isolation(self):
        path = self.home / "brief.md"
        path.write_text(MARKER)
        self.check(*self.run_experiment(experiment.load_candidate("claude-md", path)))

    def test_skill_is_offered_only_in_one_setup(self):
        skill = self.home / "brief"
        skill.mkdir()
        (skill / "SKILL.md").write_text(f"---\nname: brief\ndescription: {MARKER}\n---\nBe brief.")
        self.check(*self.run_experiment(experiment.load_candidate("skill", skill)))

    def test_skill_called_by_name(self):
        skill = self.home / "brief"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            f"---\nname: brief\ndescription: x\ndisable-model-invocation: true\n---\n{MARKER} $ARGUMENTS"
        )
        self.check(*self.run_experiment(experiment.load_candidate("skill", skill, "/brief")))

    def test_plugin(self):
        plugin = self.home / "brief-plugin"
        (plugin / ".claude-plugin").mkdir(parents=True)
        (plugin / ".claude-plugin" / "plugin.json").write_text('{"name": "brief-plugin"}')
        (plugin / "skills" / "brief").mkdir(parents=True)
        (plugin / "skills" / "brief" / "SKILL.md").write_text(
            f"---\nname: brief\ndescription: {MARKER}\n---\nBe brief."
        )
        self.check(*self.run_experiment(experiment.load_candidate("plugin", plugin)))

    def test_report_matches_claude_codes_own_cost(self):
        for model in ("claude-sonnet-5-6", "claude-haiku-5-5", "claude-opus-4-8"):
            with self.subTest(model=model):
                logs = self.home / "config" / "projects"
                shutil.rmtree(logs, ignore_errors=True)
                args = ["claude", "-p", "--output-format", "json", "--model", model, "--allowedTools", "Write"]
                reply = experiment.call_claude(args, "Write answer.txt", self.home, 60)
                requests = read_requests(logs)
                self.assertGreaterEqual(len(requests), 2)
                self.assertAlmostEqual(sum(r.cost() for r in requests), reply["total_cost_usd"])


if __name__ == "__main__":
    unittest.main()
