# extracts

Close copies of tools built into the Claude Code harness.
[PROVENANCE.md](PROVENANCE.md) says where each came from and how it differs from the built-in.

Install it with `/plugin install extracts --marketplace aunger/ersatz`.

| Skill | Use it when |
| --- | --- |
| [`simplify`](skills/simplify/SKILL.md) | Reviewing changed code for reuse, simplification, efficiency and altitude cleanups, and applying the fixes, as the built-in does. |
| [`code-review`](skills/code-review/SKILL.md) | Reviewing a diff, pull request or merge request for bugs, at an effort level from `low` to `max`, with `--fix`, `--comment`, `--stack`, `--max-findings`, `--include-nits` and `--include-pre-existing`. A script assembles the built-in's prompt for each run. |
