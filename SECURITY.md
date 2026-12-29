# Security & Compliance Policy

`browser-agent-guard` strictly enforces **Human-in-the-Loop compliance**:
- It **never** attempts to solve, click, compute, or bypass CAPTCHAs, proof-of-work challenges, or anti-bot gates.
- Its challenge detector (`CHALLENGE_DETECT_JS`) is 100% read-only DOM inspection used solely to pause automation, preserve the open tab, and let the human user complete verification directly.

Report security issues via GitHub Security Advisories or `info@tjnovaltd.com`.
