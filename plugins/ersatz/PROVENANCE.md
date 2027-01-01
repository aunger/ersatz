# Provenance

Where each member of this plugin came from, and how it differs from the Claude Code built-in it starts from.

Each skill here is the [`extracts`](../extracts/README.md) plugin's skill of the same name with one patch applied.
`extracts` holds the close copy of the built-in, and its [PROVENANCE.md](../extracts/PROVENANCE.md) says which Claude Code version the text came from and how it was captured.
The patch, `tweaks/<skill>.patch`, is the whole of what this plugin changes.
[`tools/derive.py`](../../tools/derive.py) applies the patches and records them, [`tests/test_tweaks.py`](tests/test_tweaks.py) fails when a skill is not its `extracts` skill with its patch applied, and [MAINTAINING.md](../../MAINTAINING.md) says how a new capture reaches this plugin.

## `simplify`

[`skills/simplify/SKILL.md`](skills/simplify/SKILL.md) is `extracts`' [`simplify`](../extracts/skills/simplify/SKILL.md) with [`tweaks/simplify.patch`](tweaks/simplify.patch) applied.

### Modifications


- **One file for both modes.** `extracts` keeps the built-in's two texts whole, the single-pass one in `single-agent.md`.
  Here `SKILL.md` keeps the fan-out text and ends with a "Single agent mode" section listing what changes when the Agent tool isn't available, and `single-agent.md` is gone.
  That section carries over the substance of the built-in's single-pass text.
- **`--fix` and `--no-fix`.** The built-in always edits the code it reviews, and has no options: it reads any argument as the review target.
  This skill takes `--fix` to apply the fixes as the built-in does, and `--no-fix`, the default, to leave the code under review as it is and report each finding with the change it names.
  The description, the first line, the introduction and Phase 2 say so, and an "Options" section and an `argument-hint` are added.
- **The skill's name.** The first line names the command `/ersatz:simplify`, the name the plugin gives it.
- **The review target.** `extracts` adds a closing line that hands the arguments over as the review target, as the built-in's first line does.
  Here that line is gone: Claude Code appends the arguments to a skill that has no place for them, the "Options" section says to take the two options out, and Phase 0 reads what is left as the target.
- **How Phase 0 gets the diff.** The built-in runs `git diff @{upstream}...HEAD`, a form the built-in `/code-review`'s own text says needs permission.
  Phase 0 instead takes the commands and the warning from `/code-review`'s Phase 0 in the same binary: `git diff origin/HEAD...HEAD` first, then the same fallbacks.

## `code-review`

[`skills/code-review/`](skills/code-review/SKILL.md) is `extracts`' [`code-review`](../extracts/skills/code-review/SKILL.md) with [`tweaks/code-review.patch`](tweaks/code-review.patch) applied.

### Modifications

None: the patch is empty.
The skill is here so that `/ersatz:code-review` keeps working, and so that a change to it has a place to go.
`extracts`' tests cover its text, and `tests/test_tweaks.py` holds it to `extracts`' copy.
