# Instructions for agents

- This repository holds two plugins, each with its tests in its own `tests` directory: `extracts` under `plugins/extracts`, close copies of Claude Code's built-in tools, and `ersatz` under `plugins/ersatz`, lightly modified ones.
  Each plugin's PROVENANCE.md says where its skills came from.
  The built-in text the skills copy is captured from a Claude Code binary, not written here: change `extracts`' copied text only to match a new capture, or note the change in PROVENANCE.md's "Modifications".
  Each `ersatz` skill is the `extracts` skill of the same name with `plugins/ersatz/tweaks/<skill>.patch` applied: after editing either, run `tools/derive.py` as MAINTAINING.md says.
- [MAINTAINING.md](MAINTAINING.md) says how a built-in's text is captured, how the copies are brought to a newer Claude Code, and what was learned doing it.
  Update it in the same change when a step it describes goes differently.
- The development cycle for an issue or PR is the `orchestrate` plugin from [aunger/dot-and-tilde](https://github.com/aunger/dot-and-tilde), which the user starts with `/orchestrate <issue-number>`.
  Its settings for this repository are in `.claude/orchestrate.json`.
- `.claude/install-plugins.sh` installs the plugins `.claude/ersatz-tools` pins, by running dot-and-tilde's install script fetched at that pin; the session-start hook runs it in cloud sessions.
  If a plugin skill is missing and your working directory is outside this repository, ask the user for a session with only this repository attached; otherwise run the script and pass on what its one line of output asks: `/reload-skills`, or a restart for a plugin it moved.
  Without plugins, the skills' text is in dot-and-tilde's `plugins/agent-citizenship/skills/`.
- Use the `agent-citizenship` skills: `pr-creation` for PRs, `code-edit` for code, and `writing` for issues and comments.
  The README's "Testing" section says how to run the tests as CI does; there are no linters.
- Read check-runs with the orchestrate plugin's CI Monitor (`scripts/ci_monitor/ci_monitor.py --once --config .claude/orchestrate.json`), not by hand.

## Prose style

These rules apply to prose in documents, code comments, and text output.

- In Markdown and other auto-flowed text, split prose at sentence breaks.
- Prefer ASCII where there is a choice: no em-dashes (use commas, semicolons, parentheses or `--`), no ellipsis character (use `...`), and straight quotes only.
  Characters chosen for their meaning in code or markup are exempt.
- Write double-hyphens without surrounding spaces--like this.
- Cite code as `path/to/file.py:59`, linked to that line where the surface renders links.
