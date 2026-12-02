# Rules

- Keep text concise; no verbosity, AI filler, irrelevant footnotes, or repetition.
- Do only what the user asks; focus on real rooted chroot for device operations, mentioning proot only as a note.
- From the repository root in the chroot-distro Debian environment, run `./android --check` on first connection and `./android COMMAND [ARGS...]` for native commands. Use `./app PACKAGE` to launch an app and `./app PACKAGE list` for its verified flows.
- After confirmed device tasks, add reusable shortcuts and corrections to the relevant skill reference when they save a repeated step or prevent a misleading result; avoid unsolicited repo edits during read-only checks.
- Prefer the current Debian's `apt` for general Linux tools; reuse existing bridges for native Android commands and Termux:API.
- Commit only project files; never commit keys, tokens, personal data, phone data, or real device identifiers.
- Stage files individually and inspect their contents; audit git history before first public release instead of relying solely on `.gitignore`.
- Stop committing immediately if private data is found; keep the original file and do not print secrets.
- Reuse existing SSH setups; never rewrite history or force-push without explicit authorization.
