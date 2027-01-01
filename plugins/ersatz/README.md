# ersatz

Lightly modified versions of tools built into the Claude Code harness.
Each skill is the [`extracts`](../extracts/README.md) plugin's close copy of a built-in with one patch from [`tweaks/`](tweaks) applied.
[PROVENANCE.md](PROVENANCE.md) lists what each patch changes.

Install it with `/plugin install ersatz --marketplace aunger/ersatz`.

| Skill | Use it when |
| --- | --- |
| [`simplify`](skills/simplify/SKILL.md) | Reviewing changed code for reuse, simplification, efficiency and altitude cleanups. Reports findings unless passed `--fix`. |

`code-review` moved to the [`extracts`](../extracts/README.md) plugin, which holds close copies of the built-ins: this plugin never changed what it did.
