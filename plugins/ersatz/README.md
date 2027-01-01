# ersatz

Lightly modified versions of tools built into the Claude Code harness.
Each skill is the [`extracts`](../extracts/README.md) plugin's close copy of a built-in with one patch from [`tweaks/`](tweaks) applied.
[PROVENANCE.md](PROVENANCE.md) lists what each patch changes.

Install it with `/plugin install ersatz --marketplace aunger/ersatz`.

| Skill | Use it when |
| --- | --- |
| [`simplify`](skills/simplify/SKILL.md) | Reviewing changed code for reuse, simplification, efficiency and altitude cleanups. Reports findings unless passed `--fix`. |
| [`code-review`](skills/code-review/SKILL.md) | Reviewing a diff, pull request or merge request for bugs, at an effort level from `low` to `max`. Unchanged from `extracts`' copy so far. |
