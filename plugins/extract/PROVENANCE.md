# Provenance

Where each member of this plugin came from, and how it differs from the Claude Code built-in it copies.

## `code-review`

[`skills/code-review/`](skills/code-review/SKILL.md) copies the built-in `/code-review` skill.

### Source

Claude Code 2.1.340, the `next` tag on npm on 2026-12-09.
`npm install @anthropic-ai/claude-code@2.1.340` installed it on Linux x64, where the package is a wrapper around a native binary (`bin/claude.exe`, SHA-256 `cbb5466c580f0d0dbff671571eba215867736d43af8e7b894446fd4393aac5b4`).

### How it was obtained

The binary assembles this prompt at run time, from many inputs, so the text was captured from about 280 runs against the same local stub of the Messages API, each varying one input.
Most ran as `claude -p "/code-review ..."` in a scratch git repository; the ones about what a session remembers ran in one interactive `claude` process driven through a pseudo-terminal.
One run in a signed-in session, at the default level, sent the same text as the stub runs.

The built-in runs as a forked `general-purpose` subagent, and sets that subagent's reasoning effort to the review's level.
Its prompt was found to depend on:

- **The effort level**: the first word if it is `low`, `medium`, `high`, `xhigh` or `max`, in any letter case; otherwise the level typed last in the same interactive session, with a note saying so; otherwise the session's effort level.
  `medium` sends the `high` text. `ultra` sends a note that cloud review is unavailable and the `max` text.
- **Whether the Agent tool is available**, at `max` only.
- **`--max-findings`**: a whole number above zero, `all` or `default`, which changes the limit wherever the text names it and, at `high` and `xhigh`, the fewest findings it asks for.
  Any other value adds a note that it was ignored.
  An interactive session remembers the last value and adds a note when it reuses it.
- **`--fix` and `--comment`**, each adding a section, and each changing what the text says to do when a pull request's diff cannot be read.
- **The target**, which is everything else typed.
  A number, `#`number or `!`number, or the URL of a GitHub pull request, a pull request on another GitHub host or a GitLab merge request, as its first word adds instructions for fetching that diff.
- **The repository**: a remote on `gitlab.com` or `www.gitlab.com` (`origin`, or the first remote without one; an `http`, `https`, `ssh` or `git` URL with any user and port, or a `git@` address, as `render.py` describes) turns a bare number into a merge request and `--comment` into a GitLab note; a `REVIEW.md` at the root of origin's default branch, in any letter case, adds a section telling the reviewer to read it, and one committed where git does not know origin's default branch adds a note that it is not followed. Neither appears when the target starts with `http://` or `https://`, in any letter case, even an address that names no pull or merge request.

The model (six were tried), the feature flags cached in a signed-in session against none, and `-p` against an interactive session left the text unchanged, except that every run after the first in one interactive session ended with one more newline.

Not captured, because nothing tried set it off:

- The binary holds an output format that reports through the `ReportFindings` tool. Every captured prompt says not to call it.
- [Piebald-AI/claude-code-system-prompts](https://github.com/Piebald-AI/claude-code-system-prompts), which publishes the fragments of earlier versions, lists other variants: finder angles for cleanups, a `medium` text of its own, and a verify pass at `high`.
- The `REVIEW.md` section says its commands also print files that `REVIEW.md` names on a line of their own after `@`. A `REVIEW.md` with such lines still got one command.
- Arguments were tried one family at a time, so `render.py`'s reading of an unusual mix of them is a guess.

### How it is kept

[`parts/`](skills/code-review/parts/) holds the text, cut from the captures, with a `{{NAME}}` wherever a run fills something in.
[`render.py`](skills/code-review/render.py) puts the parts together for one run.
[`tests/test_code_review_render.py`](tests/test_code_review_render.py) checks that it reproduces each distinct captured prompt, by the SHA-256 hashes in `tests/code_review_cases.json`.

### Modifications

- **Who assembles the prompt.** Claude Code assembles it before the reviewer starts. A plugin skill is fixed text, so `SKILL.md`, which is not Claude Code's text, has the forked reviewer run `render.py` and follow what it prints.
  The reviewer says whether it has the Agent tool; `render.py` reads the repository and takes the session's effort level from `SKILL.md`.
- **The description.** It no longer mentions cleanups, which no captured prompt looks for, or the remembered level and `--max-findings`.
- **Nothing is remembered.** `render.py`'s `render()` can add the notes for a remembered level or limit (its `last_level` and `last_max_findings` parameters, which the captured cases test), but its command line does not take them: the forked reviewer cannot see earlier turns.
- **The reviewer's reasoning effort** stays the session's, since a skill cannot set it per run.
- **The extra newline** of later runs in one interactive session is left out.
