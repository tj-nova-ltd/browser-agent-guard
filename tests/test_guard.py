from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from browser_agent_guard import (
    CHALLENGE_DETECT_JS,
    DISARM_BEFOREUNLOAD_JS,
    PRE_ARM_BEFOREUNLOAD_JS,
    ChallengeSnapshot,
    HandoffStatus,
    arm_cdp_page,
    disarm_cdp_page,
    is_challenge_cleared,
    poll_human_handoff,
)
from browser_agent_guard.cli import main as cli_main


class TestBrowserAgentGuard(unittest.TestCase):
    def test_js_payloads_present_and_read_only_detector(self) -> None:
        self.assertIn("beforeunload", PRE_ARM_BEFOREUNLOAD_JS)
        self.assertIn("onbeforeunload", DISARM_BEFOREUNLOAD_JS)
        self.assertIn("cf-turnstile-response", CHALLENGE_DETECT_JS)
        self.assertNotIn(".click(", CHALLENGE_DETECT_JS)

    def test_cdp_arm_and_disarm_calls(self) -> None:
        calls: list[tuple[str, dict]] = []
        ok = arm_cdp_page(lambda m, p: calls.append((m, p)))
        self.assertTrue(ok)
        methods = [c[0] for c in calls]
        self.assertIn("Page.enable", methods)
        self.assertIn("Page.addScriptToEvaluateOnNewDocument", methods)

        calls.clear()
        disarm_cdp_page(lambda m, p: calls.append((m, p)), accept_open_dialog=True)
        methods2 = [c[0] for c in calls]
        self.assertIn("Page.handleJavaScriptDialog", methods2)
        self.assertIn("Runtime.evaluate", methods2)

    def test_challenge_transitions(self) -> None:
        gated = ChallengeSnapshot(url="https://app.example/login", hasIframe=True, tokenReady=False)
        self.assertTrue(gated.is_gated)

        # Still waiting on human
        still = ChallengeSnapshot(url="https://app.example/login", hasIframe=True, tokenReady=False)
        self.assertFalse(is_challenge_cleared(gated, still))

        # Human clicked checkbox -> token populated
        solved = ChallengeSnapshot(url="https://app.example/login", hasIframe=True, tokenReady=True)
        self.assertTrue(is_challenge_cleared(gated, solved))

        # Human completed interstitial -> URL advanced
        inter = ChallengeSnapshot(url="https://app.example/verify", isInterstitial=True)
        after_nav = ChallengeSnapshot(url="https://app.example/dashboard", isInterstitial=False)
        self.assertTrue(is_challenge_cleared(inter, after_nav))

    def test_poll_human_handoff_cleared_and_deferred(self) -> None:
        # Case 1: Not gated
        out0 = poll_human_handoff(lambda: {"url": "https://ok.example", "hasIframe": False})
        self.assertEqual(out0.status, HandoffStatus.NOT_GATED)

        # Case 2: Human clicks on 2nd poll
        states = iter([
            {"url": "https://a.example", "hasIframe": True, "tokenReady": False},
            {"url": "https://a.example", "hasIframe": True, "tokenReady": False},
            {"url": "https://a.example", "hasIframe": True, "tokenReady": True},
        ])
        now_t = [0.0]
        notified = []
        out1 = poll_human_handoff(
            inspect_fn=lambda: next(states),
            notify_fn=lambda s: notified.append(s.url),
            wait_seconds=30.0,
            interval_seconds=10.0,
            sleep_fn=lambda dt: now_t.__setitem__(0, now_t[0] + dt),
            clock_fn=lambda: now_t[0],
        )
        self.assertEqual(out1.status, HandoffStatus.CLEARED_BY_HUMAN)
        self.assertEqual(notified, ["https://a.example"])
        self.assertFalse(out1.keep_tab_open)

        # Case 3: Human is busy -> defer without closing tab
        now_t2 = [0.0]
        out2 = poll_human_handoff(
            inspect_fn=lambda: {"url": "https://a.example", "isInterstitial": True},
            wait_seconds=20.0,
            interval_seconds=10.0,
            sleep_fn=lambda dt: now_t2.__setitem__(0, now_t2[0] + dt),
            clock_fn=lambda: now_t2[0],
        )
        self.assertEqual(out2.status, HandoffStatus.DEFERRED_HUMAN_BUSY)
        self.assertTrue(out2.keep_tab_open)

    def test_cli_eval_transition(self) -> None:
        b = json.dumps({"url": "https://x.example", "hasIframe": True, "tokenReady": False})
        n = json.dumps({"url": "https://x.example", "hasIframe": True, "tokenReady": True})
        self.assertEqual(cli_main(["eval-transition", "--before", b, "--now", n]), 0)


if __name__ == "__main__":
    unittest.main()
