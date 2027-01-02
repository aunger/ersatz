# Provenance

Where each member of this plugin came from, and how it differs from the Claude Code built-in it copies.
[MAINTAINING.md](../../MAINTAINING.md) says how to repeat the capture for a newer Claude Code.

## `simplify`

[`skills/simplify/`](skills/simplify/SKILL.md) copies the built-in `/simplify` skill.

### Source

The same binary as `code-review` below: Claude Code 2.1.358 from npm, SHA-256 `b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5`.
The text was first captured from Claude Code 2.1.340 on 2026-12-09, and 2.1.358 sends the same two texts, byte for byte.

### How it was obtained

The binary holds the skill as fragments that it assembles when the skill runs, not as one text, so the text was captured from the request the binary sends.
[`tools/capture`](../../tools/capture/) ran `claude -p /simplify` in a scratch git repository with uncommitted changes, with `ANTHROPIC_BASE_URL` pointing at a local stub that recorded each request to the Messages API and answered with a minimal reply.
The skill's text is the last text block of the user message that request carries.

Two inputs were found to change that text:

- **Whether the Agent tool is available.** With it, the text fans the review out to four agents.
  With `--disallowedTools Agent`, it does the four angles in one pass itself, and says so in its summary.
- **Arguments.** Any text after `/simplify` adds a first line, ``Review target: `<arguments>` ``, with the arguments as typed, and the rest of the text is unchanged.

On 2.1.358, four models (`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` and `claude-haiku-5-5`), the session's effort level, a `gitlab.com` remote and a `REVIEW.md` on the default branch left the text unchanged.
On 2.1.340, so did permission modes `default`, `acceptEdits`, `plan` and `bypassPermissions`, and removing the Bash tool or the Edit and Write tools.
Server-side feature flags could not be tested against the stub, so a variant gated by one would not have shown up.
The `description` in the frontmatter is the built-in's, as the skill listing in the same request gives it.

### How it is kept

`SKILL.md` holds the text sent when the Agent tool is available, above a line, and `single-agent.md` the text sent when it is not.
[`tests/test_simplify.py`](tests/test_simplify.py) checks both, with and without arguments, against the SHA-256 hashes in `tests/simplify_cases.json`.
`tools/capture/cases.py drift` runs those cases against a Claude Code binary and reports the ones whose text has changed.

### Modifications

- **Who chooses the text.** Claude Code chooses between the two texts, and adds the first line, before the skill starts.
  A plugin skill is fixed text, so `SKILL.md` ends with a few lines, below the line and not Claude Code's, that tell an agent without the Agent tool to follow `single-agent.md` instead, and give the arguments.
- **The skill's name.** The text's first line names the command `/simplify`; the plugin's is `/extracts:simplify`.

## `code-review`

[`skills/code-review/`](skills/code-review/SKILL.md) copies the built-in `/code-review` skill.

### Source

Claude Code 2.1.358, the `latest` and `next` tags on npm on 2027-01-01.
`npm install @anthropic-ai/claude-code@2.1.358` installed it on Linux x64, where the package is a wrapper around a native binary (`bin/claude.exe`, SHA-256 `b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5`).

The copy was first made from Claude Code 2.1.340 on 2026-12-09 (SHA-256 `cbb5466c580f0d0dbff671571eba215867736d43af8e7b894446fd4393aac5b4`), and brought to 2.1.358 on 2027-01-01.

### How it was obtained

The binary assembles this prompt at run time, from many inputs, so the text was captured from the requests the binary sends.
[`tools/capture`](../../tools/capture/) ran `claude -p "/code-review ..."` in a scratch git repository, with `ANTHROPIC_BASE_URL` pointing at a local stub that recorded each request to the Messages API and answered with a minimal reply.
The prompt is the last text block of the first user message of that request.

- **2.1.340:** about 280 runs, each varying one input.
  The ones about what a session remembers ran in one interactive `claude` process driven through a pseudo-terminal.
  One run in a signed-in session, at the default level, sent the same text as the stub runs.
- **2.1.358:** the tools first repeated the 207 runs of 2.1.340 that need no interactive session on the 2.1.340 binary, and every one matched its recorded hash.
  On 2.1.358, 190 of those 207 sent a different text with the default model.
  The inputs behind the differences were then varied together, not one at a time, over 1,102 distinct runs on five models.
  A review of this copy then led to about 2,600 more runs, with the origin remote's URL as a new input, of which 561 are kept as cases.
  What was typed last turned out to be two values in Claude Code's settings file, which a run with `-p` reads: 910 runs with those values set are all as `render.py` had them from 2.1.340, and 591 are kept as cases.
  For stacks of branches, about 300 runs in repositories of about 100 shapes were each compared with what `render.py` printed in the same repository, and 240 runs in four fixed shapes are kept as cases.

The built-in runs as a forked `general-purpose` subagent, and sets that subagent's reasoning effort to the review's level.
Its prompt was found to depend on:

- **The effort level**: the first word if it is `low`, `medium`, `high`, `xhigh` or `max`, in any letter case; otherwise the level typed last in an interactive session, with a note saying so; otherwise the session's effort level.
  Claude Code keeps that level in `~/.claude.json`, as `codeReviewLastEffort`, so it holds for every later session of the user.
  `medium` sends the `high` text.
  `ultra` sends the `max` text under a note that cloud review is unavailable, or, with `--fix`, a note that a local review is running and applying its findings.
- **Whether the Agent tool is available**, at `max` only.
- **`--max-findings`**: a whole number above zero, `all` or `default`, which changes the limit wherever the text names it and, at `high` and `xhigh`, the fewest findings it asks for.
  Any other value adds a note that it was ignored.
  An interactive session saves the value, as `codeReviewLastMaxFindings` in the same file, and a review that gives none reuses it with a note.
- **`--fix` and `--comment`**, each adding a section, and each changing what the text says to do when a pull request's diff cannot be read.
- **The model**, below `max`.
  Claude Code hides findings graded `nit` or `pre_existing` from a review by a model whose ID has `claude-fable` in it, or `claude-opus-` followed by version 5.5 or later.
  For those models the text gains a paragraph on the `security` and `review-md` categories, which are never hidden, and a line on what to write beside the list; with `--fix` or `--comment` it also says which findings the user is not shown, and `--fix` no longer says to fix findings "whatever its kind or severity".
  Every other model tried, `claude-mythos-5-2` among them, gets the text without these.
- **`--include-nits` and `--include-pre-existing`**, for those models: each takes its grade out of the sentence on what the user is not shown, and both together take the additions away, but for one line on a diff that could not be read.
- **`--post`**, which adds a note that it applies only to the cloud review.
  `--no-post` is taken out of the arguments without a note.
- **A stack of branches.**
  `--stack`, with no target, puts a section before everything but the notes: a `git diff` command for each layer of the stack, and how to review layers.
  Every commit between the default branch and `HEAD` that a branch points at, local or on a remote, ends a layer, and `HEAD` ends the last, on a branch or not.
  A tag, a branch at the commit where the stack starts, and what git-town or Graphite say of the branches count for nothing there.
  The stack starts where `HEAD`'s history leaves the default branch: origin's, by `origin/HEAD` where the branch it names is there, or else as `origin/main` or `origin/master`, or the local branch of the same name, whichever is nearer to `HEAD`; with none on origin, the local `main`, or else the local `master`.
  Fewer than two layers get no section, and more than 30 keep the top 30, the lowest of which then holds the rest.
  The section is the same at every level, but for a sentence on the limit for each branch, which goes when `--max-findings` or a saved limit sets one, even the level's usual one, and with `--comment` the posting section is another one, for GitHub or for GitLab by the origin.
- **The checked-out branch as one layer.**
  Without `--stack` and without a target, a repository that says the branch is stacked on another gets a shorter section, which names the last commit of the branch beneath and the default branch, and which `--comment` adds one sentence to.
  git-town says so with a `git-town-branch.<branch>.parent` setting, and the branch beneath is the one it names, local or else origin's.
  Graphite says so with a record for the branch under `refs/branch-metadata/`, or with its repository file, `.graphite_repo_config` in the git directory; the branch beneath is then the nearest commit below `HEAD` that a branch points at, and counts only if a local branch does.
  Nothing is added when that commit is not between the default branch and `HEAD`, when Graphite is what marks the stack and another local branch points at `HEAD`, when `HEAD` is on no branch, when git-town names a branch that is missing (even if Graphite's marks are there), or when the default branch is only a local `master`.
  A target takes away both sections, `--stack` or not.
- **The target**, which is everything else typed, with any backtick removed, and a leading `#` and the spaces after it.
  A number, `#`number or `!`number, or the URL of a GitHub pull request, a pull request on another GitHub host or a GitLab merge request, as its first word adds instructions for fetching that diff.
  A pull request URL is github.com's when its host is `github.com` or `www.github.com` in any letter case, with or without a port; a host that ends in `:` with no port makes the word an ordinary target.
  Any other target adds instructions for reading a branch, tag, commit or range that is not checked out, unless `--fix` is passed.
- **The repository**: a remote on `gitlab.com` or `www.gitlab.com` (`origin`, or the first remote without one; an `http`, `https`, `ssh` or `git` URL with any user and port, or a `git@` address, as `render.py` describes) turns a bare number into a merge request and `--comment` into a GitLab note, which names the target's first word when that word is only letters, digits, `.`, `_`, `/` and `-` and starts with a letter or digit; a `REVIEW.md` at the root of origin's default branch, in any letter case, adds a section telling the reviewer to read it, and one committed where git does not know origin's default branch adds a note that it is not followed.
  A target that starts with `http://` or `https://`, in any letter case, gets the GitHub form of `--comment` unless it names a merge request.
  It also takes the `REVIEW.md` section and note away, even an address that names no pull or merge request, unless the address is inside the origin's own repository: after its scheme it starts, in any letter case, with the origin's host, path and a `/`.
  The origin counts when it is an `http`, `https`, `ssh` or `git` URL or a `git@` address whose path, less one closing `/` and one `.git`, is an owner and a name, or on gitlab.com any number of groups and a name.
  An `http` or `https` origin keeps its port as part of the host, and an `ssh` or `git` one loses it.

The feature flags cached in a signed-in session against none, and `-p` against an interactive session, left the text of 2.1.340 unchanged, except that every run after the first in one interactive session ended with one more newline.
Neither was tried again on 2.1.358.

### What Claude Code does outside the prompt

Four things the built-in does are not in its prompt, so no copy of the prompt carries them:

- It sets the reviewer's reasoning effort to the review's level.
- An interactive session saves the level and the `--max-findings` value typed last in `~/.claude.json`, and takes them out again for `--max-findings default`.
  `ultra` is not saved as a level, and a session run with `-p` reads the two values and saves nothing.
  A saved level other than the five, in lower case, and a saved limit other than a whole number above zero or `all`, are passed over as if nothing were saved.
- On the models named above, it removes the hidden findings from the reviewer's reply before the user sees it.
  With the stub answering a review with a list of six graded findings, `claude -p "/code-review"` on `claude-opus-5-6` printed four: the `important` one, and the three whose category was `security` or `review-md`.
  With `--include-nits --include-pre-existing`, at `max`, or on `claude-sonnet-5-6`, it printed all six.
- With `--stack`, or where the checked-out branch has a Graphite or git-town parent, it works out the stack's branches and their commits before the review starts, and puts them in the prompt.
  `render.py` does the same from the repository, by the rules above.

### Not captured, or not reproduced

- **Stacks as the tools themselves make them.**
  Neither git-town nor Graphite was run: the settings, the record and the repository file were written by hand, in the forms named above, and the record's contents turned out not to matter.
  What Graphite or git-town write besides, and a stack made by either in a repository with worktrees, were not tried.
- **Branches that are not in a line.**
  Where two branches that neither holds the other were merged below `HEAD`, both end a layer; the order the built-in gives them was not pinned down, and `render.py` takes git's.
- **A default branch that is neither origin's nor a local `main` or `master`**, such as one on another remote alone, got no section from the built-in; other names were not tried.
- **A second review in one interactive session, on 2.1.358.**
  On 2.1.340 every run after the first in one interactive session ended with one more newline.
  An interactive 2.1.358 session runs the review as a background agent, and the pseudo-terminal driver could not get it to start a second review, so that was not seen again.
- **Models without a level.**
  `claude-opus-4-5` got the `high` text for `xhigh` and `max`.
  `render.py` gives each level its own text whatever the model.
- **Which remote counts as the origin for a web address.**
  Only a remote named `origin` was tried. `render.py` falls back to the first remote, as it does when it looks for gitlab.com, which is a guess.
  Origins were tried on github.com, gitlab.com and two invented hosts; upper-case schemes and other odd forms were not.
- **Which models have findings hidden.**
  The rule above fits the 50 or so model names tried, real and invented, and is a guess beyond them.
- **Other output formats.**
  The binary holds an output format that reports through the `ReportFindings` tool.
  Every captured prompt says not to call it.
- **Variants that other collections list.**
  [Piebald-AI/claude-code-system-prompts](https://github.com/Piebald-AI/claude-code-system-prompts) lists a minimal mode, a three-state verify pass and a `ReportFindings` format, and [asgeirtj/system_prompts_leaks](https://github.com/asgeirtj/system_prompts_leaks) holds a `medium` text that is a single careful pass.
  None appeared in these runs, where `medium` sent the `high` text on all five models.
  A variant gated by a server-side feature flag would not show against the stub.
- **`@` lines in `REVIEW.md`.**
  The `REVIEW.md` section says its commands also print files that `REVIEW.md` names on a line of their own after `@`.
  On 2.1.340, a `REVIEW.md` with such lines still got one command; it was not tried again.

### How it is kept

[`parts/`](skills/code-review/parts/) holds the text, cut from the captures, with a `{{NAME}}` wherever a run fills something in.
[`render.py`](skills/code-review/render.py) puts the parts together for one run.
[`tests/test_code_review_render.py`](tests/test_code_review_render.py) checks that it reproduces each captured prompt, by the SHA-256 hashes in `tests/code_review_cases.json`.
`tools/capture/cases.py drift` runs those cases against a Claude Code binary and reports the ones whose text has changed.

### Modifications

- **Who assembles the prompt.** Claude Code assembles it before the reviewer starts.
  A plugin skill is fixed text, so `SKILL.md`, which is not Claude Code's text, has the forked reviewer run `render.py` and follow what it prints.
  The reviewer says whether it has the Agent tool, and which model it is if its instructions say; `render.py` reads the repository and takes the session's effort level from `SKILL.md`.
- **The description.** It says the level defaults to the session's, not to the one typed last, and leaves out that `--max-findings` is remembered.
  Where the built-in's says that nits and earlier bugs are left out on some models, it says that `--fix` and `--comment` leave them alone, which is the part a plugin can keep.
- **Nothing is remembered.** `render.py`'s `render()` can add the notes for a remembered level or limit (its `last_level` and `last_max_findings` parameters, which the cases test), but its command line does not take them, and it does not read `~/.claude.json`, where Claude Code keeps them.
- **The reviewer's reasoning effort** stays the session's, since a skill cannot set it per run.
- **No finding is hidden.** The reviewer's whole list reaches the session, on every model.
- **The extra newline** of later runs in one interactive session is left out.
