# ersatz

A Claude Code marketplace holding two plugins of tools copied from the Claude Code harness:

- [`extracts`](plugins/extracts/README.md) copies built-in tools as closely as a plugin can.
  Its `simplify` is the built-in's text, and its `code-review` reproduces the built-in's prompt for each run.
- [`ersatz`](plugins/ersatz/README.md) holds lightly modified versions.
  Its `simplify` reports cleanups unless passed `--fix`.

Each plugin's PROVENANCE.md says where its skills came from: [extracts'](plugins/extracts/PROVENANCE.md), [ersatz's](plugins/ersatz/PROVENANCE.md).
[MAINTAINING.md](MAINTAINING.md) says how the text gets from Claude Code to `extracts` and on to `ersatz`, and how to bring both to a newer Claude Code.

The `ersatz` plugin moved here from [aunger/dot-and-tilde](https://github.com/aunger/dot-and-tilde), where it was added in [aunger/dot-and-tilde#99](https://github.com/aunger/dot-and-tilde/pull/99).

## Installing

```
/plugin install extracts --marketplace aunger/ersatz
/plugin install ersatz --marketplace aunger/ersatz
```

Those lines need Claude Code 2.1.275 or later. On earlier versions, run `/plugin marketplace add aunger/ersatz`, then `/plugin install extracts@ersatz` or `/plugin install ersatz@ersatz`.

## Testing

From the repository root, as CI does.
CI runs the tests through the `run-python-tests` action of [aunger/vcs-automation](https://github.com/aunger/vcs-automation), at the commit `.github/workflows/test.yml` pins, with the Claude Code version `tests/claude-code/package.json` pins for the validations.
The four commands after the three validations put a checkout of that repository beside this one at that commit, cloning it the first time, and run the tests through it, so discovery and skips match CI's.

```bash
claude plugin validate .
claude plugin validate plugins/extracts
claude plugin validate plugins/ersatz
sha=$(grep -o 'run-python-tests@[0-9a-f]\{40\}' .github/workflows/test.yml | cut -d@ -f2)
[ -d ../vcs-automation ] || git clone -q https://github.com/aunger/vcs-automation ../vcs-automation
git -C ../vcs-automation fetch -q origin "$sha" && git -C ../vcs-automation checkout -q "$sha"
TEST_PATHS=$'plugins\ntests' ../vcs-automation/run-python-tests/run_tests.sh
```

The action runs every `test_*.sh` and `test_*.py` under `plugins` and `tests`.
Run one plugin's tests alone with `python3 -m unittest discover -s plugins/extracts/tests`.
