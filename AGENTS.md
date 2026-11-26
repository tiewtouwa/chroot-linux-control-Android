# Rules

- Keep text concise; no verbosity, AI filler, irrelevant footnotes, or repetition.
- Do only what the user asks; focus on real rooted chroot for device operations, mentioning proot only as a note.
- Prefer the current Debian's `apt` for general Linux tools; reuse existing bridges for native Android commands and Termux:API.
- Commit only project files; never commit keys, tokens, personal data, phone data, or real device identifiers.
- Stage files individually and inspect their contents; audit git history before first public release instead of relying solely on `.gitignore`.
- Stop committing immediately if private data is found; keep the original file and do not print secrets.
- Reuse existing SSH setups; never rewrite history or force-push without explicit authorization.
