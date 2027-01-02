# Maintaining

How text gets from the Claude Code harness into this repository's two plugins, and how to do it again.
This is a living document: whoever repeats a step, and finds that it has changed, changes it here in the same pull request.
Each dated claim says when it was last checked, so a reader can tell what to check again.

## The flow

```text
Claude Code binary        the harness: it assembles each built-in skill's text at run time
   |  tools/capture       run the built-in against a stub API and keep what it sends
   v
plugins/extracts          close copies: the captured text, the least glue a plugin needs,
   |                      and tests that hold the text to the captures' hashes
   |  tools/derive.py     apply plugins/ersatz/tweaks/<skill>.patch
   v
plugins/ersatz            the copies with the owner's changes, such as a simplify
                          that reports its findings unless passed --fix
```

Three rules keep the flow one-way:

- **`extracts` changes only to follow the harness.**
  Its text is cut from captures, never written here, and each thing a plugin cannot do as the harness does is listed under "Modifications" in [its PROVENANCE.md](plugins/extracts/PROVENANCE.md).
- **`ersatz` changes only through a patch.**
  A skill in `plugins/ersatz/skills` is the `extracts` skill of the same name with one patch applied, and [`tests/test_tweaks.py`](plugins/ersatz/tests/test_tweaks.py) fails when it is not.
  [Its PROVENANCE.md](plugins/ersatz/PROVENANCE.md) says in words what each patch changes.
- **A preference goes in `ersatz`, a correction in `extracts`.**
  If `extracts` differs from the built-in and PROVENANCE.md does not say why, that is a bug in `extracts`.

## Where the text can be found

Checked on 2027-01-01, against Claude Code 2.1.358.
The first copies were made from 2.1.340 on 2026-12-09, and most of what this section says had changed in the month between.

### What changed since the first baseline

- **The binaries are compiled ahead of time.**
  Since 2.1.339 (2026-12-07) Claude Code's binaries hold compiled code, not a JavaScript bundle, and the tools that read prompts out of the bundle stopped working.
  The built-ins' text survives in the binary only as fragments, split wherever a run fills something in.
  `strings` and `strings -el` (some fragments are UTF-16) recover short pieces such as argument hints and notes, and nothing of how they are put together.
- **The collections fell behind, then changed method.**
  [Piebald-AI/claude-code-system-prompts](https://github.com/Piebald-AI/claude-code-system-prompts) extracted from the bundle through 2.1.337, went quiet for ten days, and since 2.1.339 compares the text stored in each build.
  It now calls its coverage partial, and its pages arrive in batches some days after a release.
- **`/code-review` changed in most releases.**
  The [official changelog](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) has entries for it in 2.1.341, 345, 346, 347, 348, 349, 352 and 354.
  `/simplify` has none in that range, and its text did not change.
- **The text now depends on the model.**
  Since 2.1.348 some models get a different `/code-review` text, and Claude Code filters their reviews, so a capture on one model no longer stands for all.

### Sources, by what each is good for

**The text itself:** only a capture from a running binary gives the whole text for known inputs.
The next section says how.

**Leads on what to capture** (none is a source of text to copy):

| Source | What it gives | State on 2027-01-01 |
| --- | --- | --- |
| [Official changelog](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) | New options and behavior, by version. The first place to look for inputs to vary. | Current. It left out `--base` until a fix for it appeared in 2.1.354. |
| [Commands](https://code.claude.com/docs/en/commands), [local code review](https://code.claude.com/docs/en/code-review-local) and [skills](https://code.claude.com/docs/en/skills) docs | What each built-in is meant to do, and what a plugin skill can substitute (`${CLAUDE_SKILL_DIR}`, `${CLAUDE_EFFORT}`, `$ARGUMENTS`). | Current. No prompt text. |
| The skill listing in a captured request | Each built-in's description and `when_to_use`, as the model sees them. | Always as current as the binary. |
| `strings` on the binary | Option names, argument hints, and whether a phrase is still present. Also the names the harness uses for what it keeps and what it looks for: `codeReviewLastEffort` and `refs/branch-metadata/` were found this way, and each opened a gap that had been written off. | Fragments only, and no logic. |
| [Piebald-AI/claude-code-system-prompts](https://github.com/Piebald-AI/claude-code-system-prompts) | Fragment pages with names that hint at variants: for `/code-review`, a minimal mode, a verify pass, a `ReportFindings` format, stacked branches, hidden findings. | At 2.1.358, partial, days late. |
| [Piebald-AI/real-claude-code-changelog](https://github.com/Piebald-AI/real-claude-code-changelog) | Changes the official changelog leaves out, from diffs of the builds, such as a 30-branch limit on `--stack`. | At 2.1.358. |
| [asgeirtj/system_prompts_leaks](https://github.com/asgeirtj/system_prompts_leaks) | Assembled texts for `code-review`, `simplify` and `security-review`, dated 2026-12-27. Its method and version are not stated, and its `medium` text did not appear in this repository's captures. | Active, unverified. |
| [marckrenn/cc-mvp-prompts](https://github.com/marckrenn/cc-mvp-prompts) | Main system prompts by version. | At 2.1.358, without these skills. |

**No longer useful for current versions:**

- [Piebald-AI/tweakcc](https://github.com/Piebald-AI/tweakcc): its last prompts are for 2.1.337, and its issues 1105 and 1107 report it broken by the compiled binaries.
- [badlogic/cchistory](https://github.com/badlogic/cchistory), which needs the JavaScript bundle, and [Yuyz0112/claude-code-reverse](https://github.com/Yuyz0112/claude-code-reverse): both stopped in 2025.
- The source map that shipped with 2.1.88 in March 2026: it predates today's `/code-review` and `/simplify`, and the version is gone from npm.
- The npm package: since 2.1.113 it is a wrapper around a per-platform binary, with no readable JavaScript.
- The `code-review` plugin in [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official): an older, different design, not the built-in.

**Other ways to capture, not yet tried here:**

- `OTEL_LOG_RAW_API_BODIES=file:<dir>` ([monitoring docs](https://code.claude.com/docs/en/monitoring-usage)) writes whole request bodies from a signed-in session.
  It is the most promising way to see a variant that a server-side feature flag turns on, which the stub never shows.
- `HTTPS_PROXY` with `NODE_EXTRA_CA_CERTS` lets a recording proxy sit between Claude Code and the real API.
  [liaohch3/claude-tap](https://github.com/liaohch3/claude-tap) is a maintained one; `claude-trace` fails on the native binaries.

### Repeating the survey

Do this before each re-baseline, and write what changed into this section with the new date.

1. Read the official changelog from the last baseline's version to the new one, and list every entry that names a built-in this repository copies, or one worth copying.
2. Check that a capture still works at all: `capture.py` on `/simplify` should print the text in `plugins/extracts/skills/simplify/SKILL.md`.
   If it does not, the harness's way of talking to the API has changed, and that is the first thing to fix.
3. For each source in the tables above, note its newest version and date, and whether its method still works.
   Search for new ones: collections of Claude Code prompts, tools that unpack the binary, and any new leak.
4. Skim the collections' page names and the real changelog for the built-ins, and list each variant or option that PROVENANCE.md does not mention.
   These are leads for step 4 of the re-baseline, not text to copy.
5. Treat every clone and download as untrusted: read it, and run nothing from it.

## Capturing a built-in's text

[`tools/capture`](tools/capture/) holds four scripts, and [`tests/test_capture_tools.py`](tests/test_capture_tools.py) covers what they do short of running Claude Code.

- [`stub_api.py`](tools/capture/stub_api.py) stands in for the Messages API: it records each request and answers with a fixed reply.
- [`capture.py`](tools/capture/capture.py) runs `claude -p` once in a scratch git repository, with a scratch `HOME`, its own git settings, nothing of the caller's environment but `PATH`, a made-up API key and `ANTHROPIC_BASE_URL` at the stub, and prints the skill's text.
  The run is not signed in, and its requests to the Messages API go to the stub.
- [`cases.py`](tools/capture/cases.py) does the same for a file of cases, and compares, records and re-checks them.
- [`in_repository.py`](tools/capture/in_repository.py) runs a built-in and a renderer in the same scratch repository, for each of many repositories, and prints where the two texts differ.
  It is for what the harness reads from the repository, which `cases.py` hands to `render()` as given.

A built-in's text is the last text block of the first user message of the last request Claude Code makes.
`/code-review` runs as a forked subagent, so its text is in the subagent's request, not the session's.

```bash
(cd tests/claude-code && npm ci)
claude=tests/claude-code/node_modules/.bin/claude
python3 tools/capture/capture.py --claude "$claude" -- "/simplify"
python3 tools/capture/capture.py --claude "$claude" --model claude-opus-5-6 --gitlab -- "/code-review low --comment 12"
```

`npm ci` there installs the version CI validates with.
Install any other version beside it with `npm install --prefix <directory> @anthropic-ai/claude-code@<version>`.

What a capture can vary: the prompt, the model, the session's effort level, whether the Agent tool is available, the origin remote's URL, a `REVIEW.md` on the default branch or off it, the level and limit typed last, which Claude Code keeps in its settings file, and a stack of three branches, recorded as git-town or Graphite would or not at all.
`in_repository.py` takes any repository that a list of git commands can make.
`capture.py --reply` makes the stub answer with a given text and shows what Claude Code prints, which is how to see what the harness does to a skill's reply.
`--dump` keeps every request the stub gets, whole, for reading the system prompt, the tool list and the skill listing, and keeps them when the run fails.

What it cannot do:

- **Feature flags.** The stub run is not signed in, so a variant gated by a server-side flag does not show.
- **An interactive session.** `claude -p` runs one prompt and exits, so whatever only a second prompt in one live session shows is not seen.
  So far that is one newline: on 2.1.340 every review after the first in a session ended with one more.
- **A real pull request.** The scratch repository has no GitHub or GitLab behind it; the text for a pull request target is captured, and whatever the harness would fetch is not.

## Re-baselining `extracts`

This is the procedure that took `code-review` from 2.1.340 to 2.1.358 on 2027-01-01.
`simplify` needed only a comparison: 2.1.358 sends the two texts that 2.1.340 did.

1. **Survey**, as above.
2. **Check the tools on the old version.**
   Install the version PROVENANCE.md names and run the drift check (below) against it.
   Every case should match.
   If one does not, the tools or the machine differ from last time, and a difference on the new version would mean nothing.
3. **Run the drift check on the new version**, with `--out` to keep the changed texts.
   No change means the work is to update the version in PROVENANCE.md and stop.
4. **Find the inputs behind each change.**
   Diff a changed text against the old one.
   Take candidate inputs from the changelog, the skill's description and argument hint in the new binary, `strings`, and the survey's leads, and try each with `capture.py`.
   Also try the texts on more than one model: a difference by model was the largest change of this round and no option named it.
5. **Vary the inputs together.**
   Write a cases file that crosses the inputs, and run `cases.py capture`.
   In this round, what one sentence said depended on the model, two options, `--fix`, `--comment` and whether a target was given, and runs that varied one input at a time had missed most of that.
6. **Fit the copy to the captures.**
   For a skill with one or two texts, replace the files.
   For `code-review`, cut the new text into [`parts/`](plugins/extracts/skills/code-review/parts/), teach [`render.py`](plugins/extracts/skills/code-review/render.py) the rule, and run `cases.py compare` until every captured case is reproduced.
   `compare` groups the differences, most common first, so each fix clears a group.
   Copy text out of the captures; do not retype it.
7. **Look outside the prompt.**
   Ask what the harness now does that is not text: with `--reply`, with the changelog, and by reading the whole request.
   Each such thing goes under "What Claude Code does outside the prompt" or "Not captured, or not reproduced" in PROVENANCE.md, and is tried again at the next baseline.
   Before calling one of them out of reach, ask the two questions under "Reaching what the harness does" below.
8. **Record the cases** with `cases.py record`, replacing the cases file.
9. **Update the words**: the skill's description and argument hint, PROVENANCE.md's source, inputs, gaps and modifications, and the README's table.
10. **Carry the change into `ersatz`**, as the next section says.
11. **Run `in_repository.py`** on `plugins/extracts/tests/code_review_repositories.json` (the command is under "Watching for drift"), and fix `render.py`'s reading of the repository where the two differ.
12. **Run the tests** as the README's "Testing" section says, and check that `tests/claude-code/package.json` pins the version PROVENANCE.md names, or say in PROVENANCE.md why it does not.

```bash
python3 tools/capture/cases.py capture --claude "$claude" --skill code-review new-cases.json > corpus.json
python3 tools/capture/cases.py compare plugins/extracts/skills/code-review/render.py corpus.json
python3 tools/capture/cases.py record corpus.json > plugins/extracts/tests/code_review_cases.json
```

## Reaching what the harness does

Twice, something the harness does around `/code-review` was written down as beyond a capture, and twice it was not.
Both times the way in was one of these questions.

**Where does it keep that?**
What `/code-review` reuses from last time looked like a session's memory, so the first captures drove an interactive session through a pseudo-terminal, and when that stopped working the cases were left as they were.
The binary's strings held two names, `codeReviewLastEffort` and `codeReviewLastMaxFindings`.
Writing them into a scratch `~/.claude.json` and running `claude -p "/code-review"` gave the note at once: the "memory" is a saved setting that every session reads.
So, for anything the harness remembers or is configured by:

1. Search the binary's strings for a name: `strings -n 8` and `strings -n 8 -el`, then `grep -i` for the feature's words.
2. Write the name into each file the harness reads (`~/.claude.json`, `~/.claude/settings.json`, the project's `.claude/settings.local.json`) in a scratch `HOME`, and see which one changes the text.
3. Run the feature once in an interactive session and read the files afterwards, to learn what writes the value and what values it takes.
   One prompt is enough, and a pseudo-terminal can drive that much even where a second prompt fails; no such driver is kept here.
4. Try values the harness would never write, to learn what it passes over.

Resuming a session with `claude -p --resume` was tried first and showed nothing, because a run with `-p` reads the two settings and never saves them.

**What does it read from the repository?**
For a stack of branches the harness works out commits before the review starts, which a copy of the prompt cannot carry and `cases.py` cannot check.
The strings named what it looks for (`git-town-branch.`, `refs/branch-metadata/`, a Graphite repository file), and the rules came from repositories:

1. Make the harness's marks by hand where the tool that makes them is not installed, and say so in PROVENANCE.md.
   The Graphite record and repository file were guessed from the strings, and the first guess worked.
2. Change one thing about the repository at a time and read what the built-in sends: a branch moved, a remote added, the default branch renamed.
   About a hundred repositories mapped the rules for stacks, each a few git commands.
3. Write the rule into the renderer's reading of the repository, then run `in_repository.py` over every repository tried so far.
   The first such run agreed on all but one of 115, and that one was a sentence `--comment` adds.
4. Keep the repositories, as `code_review_repositories.json` does, so the next baseline can run them again, and keep a few fixed shapes as cases so that the drift check sees them.

Where the built-in does nothing, find out what it needs: with a default branch named `trunk` it found no stack at all, and with only a local `master` it found one for `--stack` and none for a single layer.

## Carrying a change into `ersatz`

[`tools/derive.py`](tools/derive.py) keeps the two plugins in step.

- **After `extracts` changes:** `python3 tools/derive.py apply` rewrites each `ersatz` skill from `extracts`' and its patch, and then the patch, whose line numbers and file IDs would otherwise be those of the old text.
  If a patch no longer applies, the built-in changed the very lines the patch touches.
  Read the new text, decide whether the tweak still makes sense, edit the `ersatz` skill by hand, then `record`.
- **After editing an `ersatz` skill by hand:** `python3 tools/derive.py record` rewrites the patches.
  Say what changed in `ersatz`'s PROVENANCE.md.
- **To give `ersatz` a tweaked copy of another `extracts` skill:** copy the skill's directory into `plugins/ersatz/skills`, edit it, and `record`.
- **`python3 tools/derive.py check`** is what the test runs: it fails unless each patch is exactly the difference between the two plugins' skills.

A patch that applies cleanly can still be wrong: `apply` keeps the tweak's lines and takes everything else from the new text.
After `apply`, read the `ersatz` skill through and ask whether each tweak still fits what surrounds it.

`ersatz`'s `code-review` has an empty patch: it is `extracts`' copy, kept so that `/ersatz:code-review` goes on working and a tweak has somewhere to go.
Only `extracts`' tests check its prompts against the captures.
While the patch is empty that covers both copies; a patch that changes `render.py` or `parts/` needs tests of its own in `plugins/ersatz/tests`.

## Copying another built-in

`security-review` and the other bundled skills are not copied yet.
For a new one:

1. Capture it with no arguments, then vary what the changelog, the docs and its description suggest, and the inputs in "What a capture can vary" above.
2. If a handful of texts cover it, keep them as files, as [`simplify`](plugins/extracts/skills/simplify/) does.
   If the text is assembled from many inputs, keep parts and a renderer, as [`code-review`](plugins/extracts/skills/code-review/) does.
3. Add the glue a plugin needs below the captured text or in `SKILL.md`, and keep it short and apart from the text, so a reader can tell whose words are whose.
4. Record cases, add a test that holds the skill to their hashes, and write its PROVENANCE.md section under the same headings as the others.
5. Teach `cases.py` any new option a case needs.

## Watching for drift

```bash
python3 tools/capture/cases.py drift --claude "$claude" --skill simplify plugins/extracts/tests/simplify_cases.json
python3 tools/capture/cases.py drift --claude "$claude" --skill code-review --out changed plugins/extracts/tests/code_review_cases.json
```

Each prints the cases whose text no longer has the recorded hash, then a count, and exits 1 if any changed.
No case is skipped: each is run again, with the model, the settings and the repository it names.

```bash
python3 tools/capture/in_repository.py --claude "$claude" --render plugins/extracts/skills/code-review/render.py plugins/extracts/tests/code_review_repositories.json
```

This one prints the repositories where `render.py` and the built-in no longer read the same stack, and exits 1 if there are any.

Each Monday, Dependabot proposes a bump of the Claude Code version that `tests/claude-code` pins, once a release is three days old, and that pull request is the signal to run the check: the pin went 2.1.346, 351, 352, 358 in December 2026.
CI does not run the check yet.
On 2027-01-02 the three commands ran Claude Code 2,867 times in about three and a half minutes, eight at a time on four cores, so a job on that pull request, or a scheduled one that opens an issue, is affordable; neither has been written.
Until one is, the copies can fall behind without any test failing, since the tests compare the copies with the recorded hashes, not with a binary.

## Known gaps

Each is described where it belongs, under "Not captured, or not reproduced" in [`extracts`' PROVENANCE.md](plugins/extracts/PROVENANCE.md).
In short, as of 2.1.358, each with the issue that tracks it:

- The removal of hidden findings from a review's reply, which is the harness's doing and not the prompt's ([#14](https://github.com/aunger/ersatz/issues/14)).
- The level and `--max-findings` typed last, which `render.py` could read from Claude Code's settings and does not, and the reviewer's effort, which a skill cannot set ([#15](https://github.com/aunger/ersatz/issues/15)).
- Anything behind a server-side feature flag, which needs a signed-in session ([#16](https://github.com/aunger/ersatz/issues/16)).
- Which models get which text, known only for the names tried, and a few other inputs left untried, among them `REVIEW.md` files in folders, which the binary's strings mention and no capture has tried ([#17](https://github.com/aunger/ersatz/issues/17)).
- The drift check, which CI does not run ([#18](https://github.com/aunger/ersatz/issues/18)).
- The other built-ins ([#19](https://github.com/aunger/ersatz/issues/19)).

## Lessons

From the commits, pull requests and issues listed under History.

- **Capture, do not reconstruct.**
  The first `code-review` was assembled from 192 captures, and later commits in the same pull request still fixed rules it had guessed wrong, each by more captures: which remotes count as `gitlab.com` (21 URLs tried), that only ASCII digits make a number, and that any web address as a target drops the `REVIEW.md` section.
  When the copy and the built-in might differ, run the built-in.
- **A hash per case is enough of a test, and the cases are the specification.**
  Each of those fixes came with the captured cases that failed without it.
- **One input at a time misses interactions.**
  See step 5 of the re-baseline.
- **A capture shows only what its scratch repository lets it.**
  Every scratch repository had a local origin or gitlab.com's, never both a real-looking origin and a `REVIEW.md`, so for three weeks, and through two rounds of captures, the copy held the rule that a web address as a target always drops `REVIEW.md`.
  The built-in keeps it for an address in the origin's own repository, which showed the first time a repository had both, and the same runs showed that `github.com` in a pull request's URL is matched in any letter case and with a port.
  When a rule is stated as "always", ask which input the captures never varied.
- **Have the copies review the work.**
  Running `ersatz`'s `simplify` and `code-review` on the pull request that added this document found the relative-path failure in the capture tools, the git variables a hook leaks into them, and, by way of the mislabeled GitLab case, the `REVIEW.md` rule above.
  Run on the stack support, `code-review` found three places where `render.py` and the built-in read a repository differently, none of them among a hundred repositories already tried: a tag that shares a branch's name, an `origin/HEAD` that names a branch no longer there, and a typed limit equal to the usual one.
  Each was settled by asking the built-in, and the repositories went into `code_review_repositories.json`.
- **Check the tools before trusting a difference.**
  See step 2.
- **The harness does things a prompt cannot.**
  It sets the reviewer's effort, remembers options, filters replies and computes stacks.
  A copy of the prompt carries none of these, so PROVENANCE.md has to say so, or the copy claims more than it does.
- **"Cannot be captured" is a claim about the harness, and may be wrong.**
  The remembered level was filed as needing an interactive session, then a signed-in one, and 14 cases stood on an older version for it.
  It is a line in a settings file.
  The stack handling was filed as a day of reimplementation with Graphite as its risk, and the Graphite part was two marks on disk.
  Before filing a gap, spend an hour on "Reaching what the harness does".
- **A renderer that reads the repository needs checking in the repository.**
  Hashes of `render()`'s output say nothing of whether `render.py` finds the same stack as the built-in.
  `in_repository.py` does, and it found on its first run what the hashes never would have.
- **A copy goes stale in days.**
  [aunger/dot-and-tilde#151](https://github.com/aunger/dot-and-tilde/issues/151) set `ersatz:code-review` aside three weeks after it was made, because it copied 2.1.340 and lacked two options added since.
- **The text is Anthropic's.**
  The npm package reserves all rights, so the plugins' manifests offer no license for it ([`1047f67`](https://github.com/aunger/dot-and-tilde/commit/1047f67)).
- **The built-ins contradict each other.**
  The built-in `/simplify` runs `git diff @{upstream}...HEAD`, which the built-in `/code-review` says must never be written because it needs permission ([`240beed`](https://github.com/aunger/dot-and-tilde/commit/240beed)).
  `extracts` keeps the contradiction, and `ersatz` fixes it.
- **Tests that make commits must not read the developer's git settings.**
  Commit signing or hooks there made 12 tests fail ([`c43cf1d`](https://github.com/aunger/dot-and-tilde/commit/c43cf1d)); the tests and the capture tools now set their own.
- **Git itself differs between machines.**
  A test of the default branch passed on git 2.43 and failed in CI on git 2.56, which sets `origin/HEAD` on the first fetch where the older one leaves it unset.
  A scratch repository should set or remove what the test is about, and not rely on what git does by default.
- **Options nothing passes are dead weight.**
  `render.py` lost its `--last-level` and `--last-max-findings` options and its reading of `CLAUDE_EFFORT`, since the forked reviewer could supply none of them ([`1e9b812`](https://github.com/aunger/dot-and-tilde/commit/1e9b812), [`1235966`](https://github.com/aunger/dot-and-tilde/commit/1235966)).
- **Claude Code's command line has edges.**
  `--disallowedTools Agent` takes the next word as another tool's name, so write `--disallowedTools=Agent` and put the prompt last.

## History

| When | What | Where |
| --- | --- | --- |
| 2026-12-07 | Claude Code 2.1.339 ships compiled binaries. | [Changelog](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) |
| 2026-12-09 | `simplify` is captured from 2.1.340, unedited, as two texts. | [`7a425f4`](https://github.com/aunger/dot-and-tilde/commit/7a425f4) |
| 2026-12-09 | It is edited: one file for both modes, then `--fix` and `--no-fix`, and moved into a new `ersatz` plugin with a PROVENANCE.md. | [`3322f24`](https://github.com/aunger/dot-and-tilde/commit/3322f24), [`de2e3fc`](https://github.com/aunger/dot-and-tilde/commit/de2e3fc), [`161e569`](https://github.com/aunger/dot-and-tilde/commit/161e569), [`76df318`](https://github.com/aunger/dot-and-tilde/commit/76df318) |
| 2026-12-09 | `code-review` is added: parts, `render.py`, and 192 captured cases. | [`3341b78`](https://github.com/aunger/dot-and-tilde/commit/3341b78), [`409f312`](https://github.com/aunger/dot-and-tilde/commit/409f312) |
| 2026-12-09 and 10 | Later commits fix places where the copy and the built-in part ways: `REVIEW.md` from a subdirectory, `gitlab.com` remotes, non-ASCII digits, web-address targets. | [`64ab113`](https://github.com/aunger/dot-and-tilde/commit/64ab113), [`d63f887`](https://github.com/aunger/dot-and-tilde/commit/d63f887), [`bf13877`](https://github.com/aunger/dot-and-tilde/commit/bf13877), [`b84f5af`](https://github.com/aunger/dot-and-tilde/commit/b84f5af), [`311c61f`](https://github.com/aunger/dot-and-tilde/commit/311c61f) |
| 2026-12-10 | Those 24 commits merge as one. | [aunger/dot-and-tilde#99](https://github.com/aunger/dot-and-tilde/pull/99), now [`82d8ba1`](https://github.com/aunger/ersatz/commit/82d8ba1) here |
| 2026-12-19 and 20 | The plugin moves to this repository, which becomes its marketplace. dot-and-tilde pins it. | [`af40c02`](https://github.com/aunger/ersatz/commit/af40c02), [aunger/dot-and-tilde#139](https://github.com/aunger/dot-and-tilde/pull/139) |
| 2026-12-20 | CI arrives, with a pinned Claude Code for validation, then the cloud-session plugins and the orchestrate settings. | [#1](https://github.com/aunger/ersatz/pull/1), [#2](https://github.com/aunger/ersatz/pull/2) |
| 2026-12-20 to 29 | Dependabot moves the Claude Code pin from 2.1.346 to 2.1.358 in three steps. The copies stay at 2.1.340. | [#3](https://github.com/aunger/ersatz/pull/3), [#6](https://github.com/aunger/ersatz/pull/6), [#8](https://github.com/aunger/ersatz/pull/8) |
| 2027-01-01 | A suggestion to review with the built-in `/code-review` sets the copy aside as out of date. | [aunger/dot-and-tilde#151](https://github.com/aunger/dot-and-tilde/issues/151) |
| 2027-01-01 | The capture tools are written down, `extracts` is split from `ersatz`, `code-review` is brought to 2.1.358, `ersatz` is derived by patch, and this document starts. | [#12](https://github.com/aunger/ersatz/pull/12) |
| 2027-01-02 | What `/code-review` reuses from last time is found in Claude Code's settings file, and the last cases from 2.1.340 are replaced. Stacks of branches are reproduced, and checked in the repository. | [#13](https://github.com/aunger/ersatz/issues/13) |

The rest of this repository's pull requests and its one issue ([#4](https://github.com/aunger/ersatz/pull/4), [#5](https://github.com/aunger/ersatz/pull/5), [#7](https://github.com/aunger/ersatz/pull/7), [#9](https://github.com/aunger/ersatz/issues/9), [#10](https://github.com/aunger/ersatz/pull/10), [#11](https://github.com/aunger/ersatz/pull/11)) are about CI, labels and the plugins' pin, not about the copies.

## Keeping this document

- After a survey: the date and the tables in "Where the text can be found".
- After a re-baseline: the versions named here, any step that went differently, and a History row.
- After a gap closes or opens: "Known gaps" and its issue, and the capture section's list of what it cannot do.
- When a lesson cost time: one entry in "Lessons", with the commit or issue that shows it.
