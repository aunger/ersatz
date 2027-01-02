## Posting to GitLab (--comment)

The `--comment` flag was passed, so posting is part of this review. Once you have the findings, and before your final reply, post each branch's findings as one general note on that branch's own merge request, and on no other. To find a layer's merge request, run `glab api projects/:id/repository/commits/<commit>/merge_requests` with the layer's last commit. Take the open one whose `source_branch` and `sha` are both the layer's. If the command lists none of the layer's branch but one that fits the next layer up, as with a backup branch, count the two as one layer, and post no finding that the upper one already fixes. Otherwise, unless exactly one fits, post nothing for that layer.

A merge request from a long-lived branch is a release merge request, not part of the stack: post nothing on it, or on any layer beneath it. A branch is long-lived if its name says so, as with `develop` or `release/1.2`, or if `glab api projects/:id/protected_branches` covers it and not the top layer's.

Post with `glab mr note <iid> -m "<body>"`: every finding with its file:line in the layer's own diff, the issue, and the suggested fix. Open each finding's text with its severity in words, never with an emoji:
"Important:", "Pre-existing (not from this change, not blocking):" or "Nit (optional):". Put no branch's name in posted text: say "a higher branch of this stack". Do not post a finding on uncommitted changes. Tell the user which findings were not posted, and why.
