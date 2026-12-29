"""Read token usage from Claude Code's local session logs.

The log format is internal to Claude Code and can change. Anything that does not
look like a model reply with usage is skipped.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PureWindowsPath

from .pricing import WEB_SEARCH, price_for


@dataclass
class Request:
    id: str
    stream: str  # one conversation: a session, or one subagent inside it
    session: str
    project: str
    model: str
    time: datetime
    subagent: bool
    input: int
    write_5m: int
    write_1h: int
    read: int
    output: int
    searches: int = 0
    fast: bool = False
    us_only: bool = False

    @property
    def prompt(self):
        return self.input + self.write_5m + self.write_1h + self.read

    def price(self, model=None):
        return price_for(model or self.model, self.prompt, self.fast and model is None)

    def costs(self, model=None):
        """Dollars by category, or None if the model has no known price."""
        price = self.price(model)
        if price is None:
            return None
        scale = (1.1 if self.us_only else 1) / 1_000_000
        return {
            "new input": self.input * price.input * scale,
            "cache writes": (self.write_5m * price.write_5m + self.write_1h * price.write_1h) * scale,
            "cache reads": self.read * price.read * scale,
            "output": self.output * price.output * scale,
            "web searches": self.searches * WEB_SEARCH,
        }

    def cost(self, model=None):
        costs = self.costs(model)
        return None if costs is None else sum(costs.values())


def default_log_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def _project_name(cwd, path):
    if not cwd:
        return path.parent.name
    return (PureWindowsPath(cwd) if "\\" in cwd else Path(cwd)).name or cwd


def _parse(line, path):
    entry = json.loads(line)
    message = entry.get("message") if isinstance(entry, dict) else None
    if not isinstance(message, dict) or entry.get("type") != "assistant":
        return None
    usage, model = message.get("usage"), message.get("model")
    if not isinstance(usage, dict) or not message.get("id") or not model or model == "<synthetic>":
        return None

    written = usage.get("cache_creation_input_tokens") or 0
    split = usage.get("cache_creation") or {}
    one_hour = split.get("ephemeral_1h_input_tokens") or 0
    return Request(
        id=message["id"],
        stream=str(path),
        session=entry.get("sessionId") or path.stem,
        project=_project_name(entry.get("cwd"), path),
        model=model,
        time=datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")),
        subagent=bool(entry.get("isSidechain")),
        input=usage.get("input_tokens") or 0,
        write_5m=max(written - one_hour, 0),
        write_1h=one_hour,
        read=usage.get("cache_read_input_tokens") or 0,
        output=usage.get("output_tokens") or 0,
        searches=(usage.get("server_tool_use") or {}).get("web_search_requests") or 0,
        fast=usage.get("speed") == "fast",
        us_only=usage.get("inference_geo") == "us",
    )


def read_requests(directory, since=None):
    """Return every model request once, oldest first.

    Claude Code writes one line per content block and repeats the usage on each,
    and resumed or branched sessions copy earlier lines. Both would be counted
    twice without removing repeated message IDs.
    """
    found = {}
    for path in sorted(Path(directory).rglob("*.jsonl")):
        with open(path, encoding="utf-8", errors="replace") as file:
            for line in file:
                try:
                    request = _parse(line, path)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if request is None or (since and request.time < since):
                    continue
                seen = found.get(request.id)
                if seen is None:
                    found[request.id] = request
                else:
                    seen.output = max(seen.output, request.output)
    return sorted(found.values(), key=lambda r: r.time)
