"""Write made-up session logs, to try `payback report` without your own.

    python examples/make_sample_logs.py
    payback report --logs examples/sample-logs --days 36500
"""
import json
import random
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).with_name("sample-logs")
PROJECTS = {"web-shop": 5, "ml-pipeline": 3, "docs-site": 2}
TOOLS = 18_000  # tokens of system prompt and tools at the start of a session


def main():
    rng = random.Random(3)
    shutil.rmtree(OUT, ignore_errors=True)
    clock, number = datetime(2026, 12, 1, 9, tzinfo=timezone.utc), 0
    for project, sessions in PROJECTS.items():
        for _ in range(sessions):
            clock += timedelta(hours=rng.randint(6, 40))
            session = f"{rng.getrandbits(32):08x}-0000-4000-8000-000000000000"
            model = rng.choice(["claude-opus-5-6", "claude-opus-5-6", "claude-sonnet-5-6"])
            lines, now, cached, context = [], clock, 0, TOOLS
            for _ in range(rng.randint(12, 60)):
                pause = rng.random() < 0.04
                now += timedelta(minutes=90 if pause else rng.uniform(0.2, 3))
                read = 0 if pause else cached
                number += 1
                output = int(rng.lognormvariate(6.2, 0.8))
                usage = {
                    "input_tokens": rng.randint(2, 40),
                    "cache_read_input_tokens": read,
                    "cache_creation_input_tokens": context - read,
                    "cache_creation": {
                        "ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": context - read,
                    },
                    "output_tokens": output,
                }
                lines.append({
                    "type": "assistant", "sessionId": session, "isSidechain": False,
                    "cwd": f"/home/sample/{project}", "timestamp": now.isoformat(),
                    "message": {"id": f"msg_sample_{number}", "model": model, "usage": usage},
                })
                cached = context
                context += output + int(rng.lognormvariate(7.4, 1.1))
            path = OUT / project / f"{session}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines))


if __name__ == "__main__":
    main()
