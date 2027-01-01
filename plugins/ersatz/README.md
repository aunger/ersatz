# ersatz

Lightly modified versions of tools built into the Claude Code harness.
[PROVENANCE.md](PROVENANCE.md) says where each came from and how it differs from the built-in.

Install it with `/plugin install ersatz --marketplace aunger/ersatz`.

| Skill | Use it when |
| --- | --- |
| [`simplify`](skills/simplify/SKILL.md) | Reviewing changed code for reuse, simplification, efficiency and altitude cleanups. Reports findings unless passed `--fix`. |

`code-review` moved to the [`extract`](../extract/README.md) plugin, which holds close copies of the built-ins: this plugin never changed what it did.
