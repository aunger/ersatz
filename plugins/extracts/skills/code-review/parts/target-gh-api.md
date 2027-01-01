Some sessions have a gh with no `pr diff` command, or refuse the GraphQL request that it makes. Only if the command fails with an error that says so, run this in its place, alone too:

```
gh api repos/{{REPO}}/pulls/{{NUMBER}} -H 'Accept: application/vnd.github.diff'
```
