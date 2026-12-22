# Paste this into Claude Code, opened in C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rAInism

Print your current working directory. It must be C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rAInism. If not, stop.

Read `CLAUDE.md` (especially "Resolved questions") and `BLUEPRINT.md` (especially section 0a "Run mode: CONTINUOUS") fully. They answer the setup questions: parent repo, `.claude/`, the regression fixture, reliability, the knee, the Python env and installs, the scaling settings, and the web server.

Then build everything from P0 to P9 in one continuous run:
- Don't stop at gates. Write each gate report to `docs/PROGRESS.md`, commit, and continue.
- For any detail not written down, copy the old research code's behaviour (read-only: C:\Users\Naim\Documents\rwh-ga-fyp) and log it in `docs/DECISIONS.md`. Don't ask.
- Stop ONLY for the hard stops listed in `BLUEPRINT.md` section 0a.
- At the end, give me the final summary table described in section 0a.

Read-only old copies: C:\Users\Naim\Documents\rwh-ga-fyp and C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rwh-ga-fyp\rwh-ga-fyp. Never run git in the parent FYP folder. Never open `.env`.
