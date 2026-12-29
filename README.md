<p align="center"><img src="./assets/banner.png" alt="browser-agent-guard banner" width="100%" /></p>

# browser-agent-guard

> **Stop browser agents from hanging on `"Leave site?"` `beforeunload` dialogs — and coordinate strictly compliant Human-in-the-Loop handoffs when human verification appears.**

[![PyPI version](https://img.shields.io/pypi/v/browser-agent-guard.svg)](https://pypi.org/project/browser-agent-guard/)
[![CI](https://github.com/tj-nova-ltd/browser-agent-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/tj-nova-ltd/browser-agent-guard/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776ab.svg)](https://pypi.org/project/browser-agent-guard/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0-10b981.svg)](#install)
[![License: MIT](https://img.shields.io/badge/License-MIT-0f766e.svg)](./LICENSE)

---

## Two Real Production Bugs Every Browser Agent Hits

1. **The `beforeunload` Modal Deadlock**: Cloud notebooks (Colab/Jupyter), rich-text editors, and modern SPAs register `beforeunload` listeners. When your CDP / Chrome Extension / Playwright agent closes or navigates a temporary tab, Chrome pops up a native *"Leave site? Changes you made may not be saved"* modal that freezes subsequent CDP commands forever.
2. **Destructive Tab Closing on Human Verification**: When an automated workflow hits a *"Verify you are human"* challenge, naive scripts either crash, close the tab (destroying session state), or attempt prohibited workarounds. The right engineering pattern is **strictly compliant Human-in-the-Loop handoff**: pause automation, keep the live tab open, notify the human user, passively poll read-only state until the human clicks through, and defer gracefully to other tasks if the human is away.

## Install

```bash
pip install browser-agent-guard
```

Zero external dependencies — works with **raw Chrome DevTools Protocol (CDP)**, **Playwright (`page.add_init_script`)**, **Puppeteer**, or custom browser-extension bridges.

## Quickstart

### 1. Prevent `beforeunload` Hangs (CDP / Playwright)

```python
from browser_agent_guard import PRE_ARM_BEFOREUNLOAD_JS, arm_cdp_page, disarm_cdp_page

# With Playwright:
await context.add_init_script(PRE_ARM_BEFOREUNLOAD_JS)

# Or with any raw CDP sender function `cdp(method, params)`:
arm_cdp_page(cdp)
# ... run agent workflow ...
disarm_cdp_page(cdp, accept_open_dialog=True)
```

### 2. Compliant Human-in-the-Loop Handoff (Zero Bypass)

```python
from browser_agent_guard import CHALLENGE_DETECT_JS, HandoffStatus, poll_human_handoff

outcome = poll_human_handoff(
    inspect_fn=lambda: page.evaluate(CHALLENGE_DETECT_JS),
    notify_fn=lambda snap: print(f"[Action Needed] Please complete human check on {snap.url}"),
    wait_seconds=60.0,
    interval_seconds=10.0,
)

if outcome.status == HandoffStatus.CLEARED_BY_HUMAN:
    print("Human completed verification — resuming workflow!")
elif outcome.status == HandoffStatus.DEFERRED_HUMAN_BUSY:
    # Keep outcome.keep_tab_open == True! Move on to non-blocked tasks and report at the end.
    print("Human operator is busy — leaving tab open and continuing other tasks.")
```

## Compliance Guarantee

`browser-agent-guard` **never** clicks, solves, computes, or bypasses any CAPTCHA, Turnstile, hCaptcha, reCAPTCHA, or anti-bot mechanism. `CHALLENGE_DETECT_JS` performs strictly read-only DOM state inspection so agents stop immediately and hand control back to the human user.

## License

MIT License — Copyright (c) 2026 [TJ NOVA LTD](https://tjnovaltd.com). See [`LICENSE`](./LICENSE).
