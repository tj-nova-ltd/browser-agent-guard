"""Zero-dependency JS payloads, CDP adapters, and compliant Human-in-the-Loop state machine.

Compliance Boundary:
  This library NEVER clicks, solves, computes, or bypasses any CAPTCHA or anti-bot gate.
  When an interactive verification challenge appears, `poll_human_handoff` strictly pauses
  automated actions, notifies the human operator to complete the check directly in a visible
  browser tab, and passively reads page state transitions until cleared or deferred.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Callable

# Injected at document creation (0ms via Page.addScriptToEvaluateOnNewDocument)
# so SPAs (editors, cloud notebooks, dashboards) cannot trap tab closure with modal dialogs.
PRE_ARM_BEFOREUNLOAD_JS = r"""(() => {
  try {
    if (!window.__bagNoBeforeUnloadArmed) {
      window.__bagNoBeforeUnloadArmed = true;
      const origAdd = EventTarget.prototype.addEventListener;
      EventTarget.prototype.addEventListener = function(type, listener, options) {
        if (String(type || '').toLowerCase() === 'beforeunload') return;
        return origAdd.call(this, type, listener, options);
      };
      try {
        Object.defineProperty(window, 'onbeforeunload', {
          configurable: true,
          get: () => null,
          set: () => {}
        });
      } catch (_) { window.onbeforeunload = null; }
      origAdd.call(window, 'beforeunload', function(e) {
        try { e.stopImmediatePropagation(); } catch (_) {}
        try { delete e.returnValue; } catch (_) {}
      }, true);
    }
  } catch (e) {}
})();"""

# Executed right before closing an existing tab to clear legacy handlers.
DISARM_BEFOREUNLOAD_JS = r"""(() => {
  try { window.onbeforeunload = null; } catch (_) {}
  try { if (document.body) document.body.onbeforeunload = null; } catch (_) {}
  try {
    Object.defineProperty(window, 'onbeforeunload', {
      configurable: true,
      get: () => null,
      set: () => {}
    });
  } catch (_) {}
  try {
    window.addEventListener('beforeunload', function(e) {
      try { e.stopImmediatePropagation(); } catch (_) {}
      try { delete e.returnValue; } catch (_) {}
    }, true);
  } catch (_) {}
  return true;
})()"""

# Strictly read-only DOM inspection expression to detect whether a human verification gate
# is currently visible or has been completed by the human user. Never mutates or clicks elements.
CHALLENGE_DETECT_JS = r"""(() => {
  const url = location.href || '';
  const title = document.title || '';
  const bodyText = (document.body ? document.body.innerText : '').slice(0, 1200);
  const hasIframe = !!document.querySelector(
    'iframe[src*="challenges.cloudflare.com"], iframe[src*="turnstile"], iframe[src*="hcaptcha.com"], iframe[src*="recaptcha"], iframe[title*="Cloudflare"], iframe[title*="reCAPTCHA"], iframe[title*="hCaptcha"]'
  );
  const turnstileResp = (document.querySelector('input[name="cf-turnstile-response"]') || {}).value || '';
  const recaptchaResp = (document.querySelector('textarea[name="g-recaptcha-response"]') || {}).value || '';
  const hcaptchaResp = (document.querySelector('textarea[name="h-captcha-response"]') || {}).value || '';
  const tokenReady = (turnstileResp.length > 10) || (recaptchaResp.length > 10) || (hcaptchaResp.length > 10);
  const isInterstitial = /Just a moment|Verify you are human|security check/i.test(title + ' ' + bodyText.slice(0, 400));
  return {
    url: url,
    title: title,
    hasIframe: hasIframe,
    tokenReady: tokenReady,
    isInterstitial: isInterstitial
  };
})()"""


@dataclass
class ChallengeSnapshot:
    url: str = ""
    title: str = ""
    hasIframe: bool = False
    tokenReady: bool = False
    isInterstitial: bool = False
    error: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ChallengeSnapshot":
        if not data or not isinstance(data, dict):
            return cls(error="empty_snapshot")
        return cls(
            url=str(data.get("url", "")),
            title=str(data.get("title", "")),
            hasIframe=bool(data.get("hasIframe", False)),
            tokenReady=bool(data.get("tokenReady", False)),
            isInterstitial=bool(data.get("isInterstitial", False)),
            error=str(data.get("error", "")),
        )

    @property
    def is_gated(self) -> bool:
        return (self.hasIframe or self.isInterstitial) and not self.tokenReady

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class HandoffStatus(str, Enum):
    NOT_GATED = "NOT_GATED"
    CLEARED_BY_HUMAN = "CLEARED_BY_HUMAN"
    DEFERRED_HUMAN_BUSY = "DEFERRED_HUMAN_BUSY"


@dataclass
class HandoffOutcome:
    status: HandoffStatus
    elapsed_seconds: float
    checks: int
    keep_tab_open: bool
    snapshot: ChallengeSnapshot

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


CdpSender = Callable[[str, dict[str, Any]], Any]


def arm_cdp_page(cdp_send: CdpSender) -> bool:
    """Register PRE_ARM_BEFOREUNLOAD_JS on a CDP session so new documents cannot block tab close."""
    ok = False
    try:
        cdp_send("Page.enable", {})
    except Exception:
        pass
    try:
        cdp_send("Page.addScriptToEvaluateOnNewDocument", {"source": PRE_ARM_BEFOREUNLOAD_JS})
        ok = True
    except Exception:
        pass
    try:
        cdp_send("Runtime.evaluate", {"expression": PRE_ARM_BEFOREUNLOAD_JS})
        ok = True
    except Exception:
        pass
    return ok


def disarm_cdp_page(cdp_send: CdpSender, accept_open_dialog: bool = True) -> None:
    """Clear beforeunload listeners on the active document and optionally accept an already-open unload prompt."""
    try:
        cdp_send("Page.enable", {})
    except Exception:
        pass
    if accept_open_dialog:
        try:
            cdp_send("Page.handleJavaScriptDialog", {"accept": True})
        except Exception:
            pass
    try:
        cdp_send("Runtime.evaluate", {"expression": DISARM_BEFOREUNLOAD_JS})
    except Exception:
        pass


def is_challenge_cleared(before: ChallengeSnapshot | dict[str, Any], now: ChallengeSnapshot | dict[str, Any]) -> bool:
    """Pure state-transition check determining whether a human operator completed the verification gate."""
    b = before if isinstance(before, ChallengeSnapshot) else ChallengeSnapshot.from_dict(before)
    n = now if isinstance(now, ChallengeSnapshot) else ChallengeSnapshot.from_dict(now)
    if n.error:
        return False
    # 1. Human action navigated past the gate to a non-interstitial URL
    if b.url and n.url and n.url != b.url and not n.isInterstitial:
        return True
    # 2. Challenge iframe disappeared and page is not an interstitial
    if b.hasIframe and not n.hasIframe and not n.isInterstitial:
        return True
    # 3. Human completed widget and response token was populated
    if not b.tokenReady and n.tokenReady:
        return True
    # 4. Full-page interstitial cleared
    if b.isInterstitial and not n.isInterstitial:
        return True
    return False


def poll_human_handoff(
    inspect_fn: Callable[[], dict[str, Any] | ChallengeSnapshot],
    notify_fn: Callable[[ChallengeSnapshot], None] | None = None,
    wait_seconds: float = 60.0,
    interval_seconds: float = 10.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
) -> HandoffOutcome:
    """Coordinate a strictly compliant Human-in-the-Loop handoff without closing the tab if the human is busy.

    - If the page is not gated, returns `NOT_GATED` immediately.
    - Otherwise invokes `notify_fn(initial_snapshot)` once (e.g. desktop toast / Slack / terminal bell),
      polls `inspect_fn` passively every `interval_seconds`, and returns `CLEARED_BY_HUMAN` as soon as
      the human completes it.
    - If `wait_seconds` elapses while the human is away, returns `DEFERRED_HUMAN_BUSY` with
      `keep_tab_open=True` so the agent preserves the live tab and moves on to non-blocked tasks.
    """
    raw0 = inspect_fn()
    snap0 = raw0 if isinstance(raw0, ChallengeSnapshot) else ChallengeSnapshot.from_dict(raw0)
    if not snap0.is_gated:
        return HandoffOutcome(HandoffStatus.NOT_GATED, 0.0, 1, False, snap0)

    if notify_fn is not None:
        notify_fn(snap0)

    t0 = clock_fn()
    checks = 1
    latest = snap0
    while True:
        elapsed = clock_fn() - t0
        if elapsed >= wait_seconds:
            return HandoffOutcome(
                status=HandoffStatus.DEFERRED_HUMAN_BUSY,
                elapsed_seconds=round(elapsed, 3),
                checks=checks,
                keep_tab_open=True,
                snapshot=latest,
            )
        step = min(interval_seconds, max(0.01, wait_seconds - elapsed))
        sleep_fn(step)
        raw_now = inspect_fn()
        latest = raw_now if isinstance(raw_now, ChallengeSnapshot) else ChallengeSnapshot.from_dict(raw_now)
        checks += 1
        if is_challenge_cleared(snap0, latest):
            return HandoffOutcome(
                status=HandoffStatus.CLEARED_BY_HUMAN,
                elapsed_seconds=round(clock_fn() - t0, 3),
                checks=checks,
                keep_tab_open=False,
                snapshot=latest,
            )
