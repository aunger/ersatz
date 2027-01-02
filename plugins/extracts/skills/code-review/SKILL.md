---
name: code-review
description: Review the current diff, or a PR number/branch/path target, for correctness bugs (plus, from medium up on most models, broken CLAUDE.md rules; for cleanups, see /simplify) at the effort level given first, before any target (low|medium|high|xhigh|max: from few high-confidence findings to many, some uncertain); with no level given, it uses the session's effort level. Pass --comment to post findings as inline PR comments, or --fix to apply them to the working tree after the review. Pass --max-findings <n> to report up to n findings, or --max-findings all for every finding. On Fable and on Opus 5.5 or later, at every level but max, --fix and --comment leave nits and bugs that predate the change alone unless you pass --include-nits or --include-pre-existing.
when_to_use: Use the max level only when the user, or instructions such as CLAUDE.md or a skill, explicitly ask for it, never on your own judgment: it is the costliest level and starts many reviewer subagents. Pass --stack when asked to review a whole stack of branches.
argument-hint: "[low|medium|high|xhigh|max] [--fix] [--comment] [--stack] [<pr#>|<branch>|<path>] [--max-findings <n>|all] [--include-nits] [--include-pre-existing]"
context: fork
agent: general-purpose
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/render.py":*)
---

This review's instructions depend on the arguments, on the repository and on
your model, so a script assembles them. Before anything else, run this one
command from the repository's working directory, alone, with nothing chained,
piped or redirected:

```
python3 "${CLAUDE_SKILL_DIR}/render.py" --session-effort=${CLAUDE_EFFORT} -- '<arguments>'
```

- Replace `<arguments>` with the text between the backticks on the
  "Arguments" line below, copied exactly, keeping the single quotes around it.
  Write any single quote inside it as `'\''`. If that text is empty, leave out
  `-- '<arguments>'`.
- If you have no Agent tool, add `--no-agent` before `--`.
- If your instructions state your exact model ID, add `--model='<that ID>'`
  before `--`, keeping the single quotes. Leave the option out if they do not,
  or if the ID has any character other than letters, digits, `.`, `-`, `_`,
  `:`, `/`, `[` and `]`.

Arguments: `$ARGUMENTS`

What the command prints is the whole of this review's instructions: carry them
out exactly as if they were written here, and do not start reviewing before you
have them. If the command fails or is refused, report what it printed and stop.
