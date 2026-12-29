"""Show where the money went and the most each kind of fix could save."""
from __future__ import annotations

from collections import defaultdict

from .pricing import CHECKED, model_key

LONG_PROMPT = 100_000
CHEAPER_MODEL = "claude-sonnet-5-6"


def _cache_rebuilds(requests):
    """Extra cost of writing context to the cache again after it was lost.

    A rebuild is a request that reads less than half of the previous prompt in
    the same conversation from the cache. Typical causes are a long break,
    compaction, or switching model.
    """
    extra, count, previous = 0.0, 0, {}
    for r in requests:
        before = previous.get(r.stream, 0)
        previous[r.stream] = r.prompt
        price = r.price()
        written = r.write_5m + r.write_1h
        if price is None or before < 10_000 or r.read >= before / 2 or not written:
            continue
        rewritten = min(before - r.read, written)
        average = (r.write_5m * price.write_5m + r.write_1h * price.write_1h) / written
        extra += rewritten * (average - price.read) / 1_000_000
        count += 1
    return extra, count


def _long_prompts(requests):
    """Input cost of the part of each prompt beyond LONG_PROMPT tokens."""
    extra, count = 0.0, 0
    for r in requests:
        if r.prompt > LONG_PROMPT:
            costs = r.costs()
            paid = costs["new input"] + costs["cache writes"] + costs["cache reads"]
            extra += paid * (1 - LONG_PROMPT / r.prompt)
            count += 1
    return extra, count


def _cheaper_model(requests):
    return sum(max(r.cost() - r.cost(CHEAPER_MODEL), 0) for r in requests)


def analyze(requests):
    priced = [r for r in requests if r.costs() is not None]
    total = sum(r.cost() for r in priced)
    groups = {name: defaultdict(float) for name in ("category", "model", "project", "session")}
    for r in priced:
        for category, cost in r.costs().items():
            groups["category"][category] += cost
        groups["model"][f"{model_key(r.model)}{' (fast)' if r.fast else ''}"] += r.cost()
        groups["project"][r.project] += r.cost()
        groups["session"][r.session] += r.cost()

    rebuilds, rebuild_count = _cache_rebuilds(priced)
    long_cost, long_count = _long_prompts(priced)
    limits = [
        {
            "fix": "Shorter answers",
            "saves": groups["category"]["output"] / 2,
            "why": "if every reply, including thinking and code, were half as long",
        },
        {
            "fix": "Shorter conversations",
            "saves": long_cost,
            "why": f"if no prompt went over {LONG_PROMPT:,} tokens ({long_count} did)",
        },
        {
            "fix": "Fewer cache rebuilds",
            "saves": rebuilds,
            "why": f"if context never had to be cached again ({rebuild_count} times)",
        },
        {
            "fix": "A cheaper model",
            "saves": _cheaper_model(priced),
            "why": f"if {CHEAPER_MODEL} did the same work with the same tokens",
        },
    ]
    return {
        "requests": len(priced),
        "sessions": len(groups["session"]),
        "total": total,
        "subagents": sum(r.cost() for r in priced if r.subagent),
        "first": min((r.time for r in priced), default=None),
        "last": max((r.time for r in priced), default=None),
        "unpriced": sorted({r.model for r in requests if r.costs() is None}),
        "limits": sorted(limits, key=lambda x: -x["saves"]),
        **{name: dict(sorted(g.items(), key=lambda x: -x[1])) for name, g in groups.items()},
    }


def _table(title, rows, total, top=6):
    lines = [title]
    rows = [(name, cost) for name, cost in rows if cost > 0]
    width = max(16, *(len(name) for name, _ in rows[:top]))
    for name, cost in rows[:top]:
        share = cost / total
        amount, bar = f"${cost:,.2f}", "█" * round(share * 24)
        lines.append(f"  {name:<{width}}  {amount:>10}  {share:>4.0%}  {bar}".rstrip())
    if len(rows) > top:
        lines.append(f"  and {len(rows) - top} more")
    return lines


def render(data):
    if not data["requests"]:
        missing = f" Models without a known price: {', '.join(data['unpriced'])}." if data["unpriced"] else ""
        return f"No priced Claude Code usage found.{missing}"

    total = data["total"]
    out = [
        f"${total:,.2f} at list price, {data['first']:%d %b %Y} to {data['last']:%d %b %Y}",
        f"{data['requests']:,} requests in {data['sessions']:,} sessions, "
        f"{data['subagents'] / total:.0%} of the cost from subagents",
        "",
        *_table("What you paid for", data["category"].items(), total),
        "",
        *_table("By model", data["model"].items(), total),
        "",
        *_table("By project", data["project"].items(), total),
        "",
        *_table("Most expensive sessions", ((k[:8], v) for k, v in data["session"].items()), total, top=3),
        "",
        "The most each fix could save",
    ]
    for item in data["limits"]:
        out.append(f"  {item['fix']:<22}{item['saves'] / total:>5.0%}  {item['why']}")
    out += [
        "  These overlap, so do not add them up. Real savings will be lower.",
        "",
        f"Prices checked {CHECKED}. On a subscription this is not your bill, but it shows what uses your limits.",
    ]
    if data["unpriced"]:
        out.append(f"Not counted, no known price: {', '.join(data['unpriced'])}")
    return "\n".join(out)
