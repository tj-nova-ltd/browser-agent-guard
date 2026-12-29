"""CLI helper for inspecting JS guard snippets and testing human-handoff transitions."""
from __future__ import annotations

import argparse
import json

from . import __version__
from .guard import (
    CHALLENGE_DETECT_JS,
    DISARM_BEFOREUNLOAD_JS,
    PRE_ARM_BEFOREUNLOAD_JS,
    ChallengeSnapshot,
    is_challenge_cleared,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="browser-agent-guard",
        description="Emit beforeunload-disarm JS payloads or evaluate compliant human-handoff state transitions.",
    )
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_js = sub.add_parser("print-js", help="Print a ready-to-inject JavaScript snippet for CDP / Playwright")
    g = p_js.add_mutually_exclusive_group(required=True)
    g.add_argument("--pre-arm", action="store_true", help="0ms addInitScript / addScriptToEvaluateOnNewDocument payload")
    g.add_argument("--disarm", action="store_true", help="Pre-close beforeunload disarm payload")
    g.add_argument("--detect", action="store_true", help="Read-only human verification gate detector payload")

    p_ev = sub.add_parser("eval-transition", help="Evaluate whether a human verification gate cleared between two JSON snapshots")
    p_ev.add_argument("--before", required=True, help="JSON object captured when gate appeared")
    p_ev.add_argument("--now", required=True, help="JSON object captured on passive poll")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "print-js":
        if args.pre_arm:
            print(PRE_ARM_BEFOREUNLOAD_JS)
        elif args.disarm:
            print(DISARM_BEFOREUNLOAD_JS)
        else:
            print(CHALLENGE_DETECT_JS)
        return 0

    if args.cmd == "eval-transition":
        b = ChallengeSnapshot.from_dict(json.loads(args.before))
        n = ChallengeSnapshot.from_dict(json.loads(args.now))
        cleared = is_challenge_cleared(b, n)
        print(json.dumps({"gated_before": b.is_gated, "cleared_by_human": cleared}))
        return 0 if cleared else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
