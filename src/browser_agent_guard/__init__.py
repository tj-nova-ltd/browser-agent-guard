"""browser-agent-guard: prevent beforeunload hangs & coordinate compliant human-in-the-loop handoffs."""
from .guard import (
    CHALLENGE_DETECT_JS,
    DISARM_BEFOREUNLOAD_JS,
    PRE_ARM_BEFOREUNLOAD_JS,
    ChallengeSnapshot,
    HandoffOutcome,
    HandoffStatus,
    arm_cdp_page,
    disarm_cdp_page,
    is_challenge_cleared,
    poll_human_handoff,
)

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "PRE_ARM_BEFOREUNLOAD_JS",
    "DISARM_BEFOREUNLOAD_JS",
    "CHALLENGE_DETECT_JS",
    "ChallengeSnapshot",
    "HandoffStatus",
    "HandoffOutcome",
    "arm_cdp_page",
    "disarm_cdp_page",
    "is_challenge_cleared",
    "poll_human_handoff",
]
