# ersatz

A Claude Code marketplace holding one plugin, [`ersatz`](plugins/ersatz/README.md): lightly modified versions of tools built into the Claude Code harness.
`simplify` reports cleanups unless passed `--fix`, and `code-review` reproduces the built-in's prompt for each run.
[PROVENANCE.md](plugins/ersatz/PROVENANCE.md) says where each came from.

The plugin moved here from [aunger/dot-and-tilde](https://github.com/aunger/dot-and-tilde), where it was added in [aunger/dot-and-tilde#99](https://github.com/aunger/dot-and-tilde/pull/99).

## Installing

```
/plugin install ersatz --marketplace aunger/ersatz
```

That line needs Claude Code 2.1.275 or later. On earlier versions, run `/plugin marketplace add aunger/ersatz`, then `/plugin install ersatz@ersatz`.

## Testing

From the repository root. CI (`.github/workflows/test.yml`) runs the same commands, with the Claude Code version `tests/claude-code/package.json` pins.

```
claude plugin validate .
claude plugin validate plugins/ersatz
python3 -m unittest discover -s plugins/ersatz/tests
```
