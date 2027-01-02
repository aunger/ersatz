#!/usr/bin/env python3
"""Print the code-review instructions for one run, assembled from parts/.

Claude Code builds its /code-review prompt at run time from the effort level,
the options, the review target and the repository. This script does the same
from prompts captured from Claude Code (PROVENANCE.md in the plugin root says
how), so that what it prints for a given run is the text the built-in sends.

    render.py [--no-agent] [--session-effort LEVEL] [--model MODEL] [--no-git]
              -- ARGUMENTS...

ARGUMENTS are what the user typed after the command, as one string or several.
"""

import argparse
import os
import re
import subprocess
import sys
import types

PARTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts")

LEVELS = ("low", "medium", "high", "xhigh", "max")
# The body each level uses and its usual limit on findings. Claude Code
# 2.1.358 sends the high body for medium.
BODY = {"low": "low", "medium": "high", "high": "high", "xhigh": "xhigh", "max": "max"}
USUAL_LIMIT = {"low": 4, "high": 10, "xhigh": 15, "max": 15}
# The most findings the "Target at least" line asks for, where a body has one.
FLOOR = {"high": 5, "xhigh": 7}

NOTE_ULTRA = (
    "(ultra (cloud review) isn't available in this environment — see "
    "https://code.claude.com/docs/en/ultrareview. Falling back to a local "
    "max-effort review.)"
)
NOTE_ULTRA_FIX = "(Running a local max-effort review and applying its findings.)"
NOTE_POST = (
    "(The typed `--post` applies only to the `/code-review ultra` cloud review "
    "and was ignored — this local review will not post to GitHub; `--comment` "
    "is the flag that posts local findings as inline PR comments. Tell the "
    "user this in one short line.)"
)
NOTE_LAST_LEVEL = (
    "(No effort level given — reusing {level}, the level the user typed last "
    "time. Open your report with one short line telling the user this, and "
    "that typing a level (for example `/code-review high`) changes it; that "
    "opening line reaches them with the findings.)"
)
MAX_IGNORED = (
    "`--max-findings` was ignored: type a whole number above zero, `all`, or "
    "`default` after it. "
)
MAX_USUAL = (
    "Using the usual limit. Open your report with one short line telling the "
    "user this; that opening line reaches them with the findings."
)
MAX_LAST_NUMBER = (
    "Reporting up to {findings}, the limit the user set last time with "
    "`--max-findings`. "
)
MAX_LAST_ALL = (
    "Reporting every finding, as the user chose last time with "
    "`--max-findings all`. "
)
MAX_LAST_TAIL = (
    "Open your report with one short line telling the user this, and that "
    "passing `--max-findings default` goes back to the usual limit; that "
    "opening line reaches them with the findings."
)
NO_DIFF_READ = (
    "Only if you could not get the diff, put this line for the user above the "
    "list: \"Couldn't get the diff. Reviewed <what> instead.\""
)
NO_DIFF_TARGET = (
    "Where the review target has no diff, there is no change for a bug to "
    "predate: grade its bugs `important` or `nit`."
)
HIDDEN = (
    "The user is not shown the findings graded {grades}, other "
    "than those whose category is `security` or `review-md`. Act only on the "
    "findings that are shown. Do not post, fix, count or mention the others "
    "beside the list, not even as skipped. After the list, say briefly what "
    "you posted or fixed."
)
WHATEVER = ", whatever its kind or severity"
FIX_ONLY = (
    " Apply a fix only to a file that already has the diff's added lines, "
    "and list every other finding as skipped."
)

GITHUB_COM_PULL = re.compile(
    r"^https?://((?i:(?:www\.)?github\.com)(?::[0-9]+)?)/([^/\s]+)/([^/\s]+)/pull/([0-9]+)(?:[/?#].*)?$"
)
OTHER_HOST_PULL = re.compile(
    r"^https?://([^/\s:]+(?::[0-9]+)?)/([^/\s]+)/([^/\s]+)/pull/([0-9]+)(?:[/?#].*)?$"
)
GITLAB_MERGE_REQUEST = re.compile(
    r"^(https?://[^/\s]+/[^?#\s]+?)/-/merge_requests/([0-9]+)(?:[/?#].*)?$"
)
# The built-in reads a remote as gitlab.com's when it is a URL with a lower-case
# http, https, ssh or git scheme, any user and any port, or a git@host: address,
# and the host is gitlab.com or www.gitlab.com in any letter case.
GITLAB_COM_REMOTE = re.compile(
    r"^(?:(?:https?|ssh|git)://(?:[^@/]*@)?(?i:(?:www\.)?gitlab\.com)(?::[0-9]+)?/"
    r"|git@(?i:(?:www\.)?gitlab\.com):)")


# A version after the model's family: a major number, then a minor one of one
# or two digits. More digits are a date, as in claude-opus-5-20270101.
# The three forms of origin URL from which the built-in works out which web
# addresses are this repository's own. An http or https URL keeps its port as
# part of the host; an ssh or git URL loses it.
OWN_REMOTES = (
    re.compile(r"^https?://(?:[^@/]*@)?([^/@]+)/(.+)$"),
    re.compile(r"^(?:ssh|git)://(?:[^@/]*@)?([^/:@]+)(?::[0-9]+)?/(.+)$"),
    re.compile(r"^git@([^/:]+):(.+)$"),
)
OPUS = re.compile(r"claude-opus-([0-9]+)(?:[-.]([0-9]{1,2})(?![0-9]))?")


# `--stack` reviews at most this many branches, the top ones, and the lowest
# of them then holds everything beneath it.
STACK_BRANCHES = 30
LAYER_COMMENT = " This branch's own pull or merge request is still where `--comment` posts."
STACK_LIMIT = (
    " A limit on how many findings a list holds counts for each branch on its own, "
    "up to 30 findings in all."
)


def hides_findings(model):
    """Whether Claude Code hides nits and pre-existing bugs from this model's reviews.

    It does for a model ID with `claude-fable` in it, and for `claude-opus-`
    followed by version 5.5 or later, in any letter case and after any prefix.
    """
    model = (model or "").lower()
    if "claude-fable" in model:
        return True
    match = OPUS.search(model)
    if not match:
        return False
    major, minor = int(match.group(1)), int(match.group(2) or 0)
    return major > 5 or (major == 5 and minor >= 5)


def part(name, **values):
    with open(os.path.join(PARTS, name + ".md"), encoding="utf-8") as f:
        text = f.read().strip("\n")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def parse_max_findings(value):
    """Return "default", "all", a whole number above zero, or None if invalid."""
    lowered = value.lower()
    if lowered in ("default", "all"):
        return lowered
    if re.fullmatch(r"[0-9]+", value) and int(value) > 0:
        return int(value)
    return None


# The options that are one word and either there or not.
FLAGS = {"--fix": "fix", "--comment": "comment", "--post": "post", "--no-post": "no_post",
         "--stack": "stack", "--include-nits": "nits", "--include-pre-existing": "pre_existing"}


def parse_arguments(words):
    """Split what the user typed into level, options and target.

    Returns them as attributes: `level` (None if none was typed), `ultra`,
    one for each of FLAGS, `max_findings` and `target`.
    """
    typed = types.SimpleNamespace(**dict.fromkeys(FLAGS.values(), False))
    max_findings = "unset"  # "unset", "ignored", "default", "all" or a number
    rest = []
    i = 0
    while i < len(words):
        word = words[i]
        i += 1
        if word in FLAGS:
            setattr(typed, FLAGS[word], True)
        elif word == "--max-findings":
            if i < len(words) and not words[i].startswith("--"):
                max_findings = parse_max_findings(words[i]) or "ignored"
                i += 1
            else:
                max_findings = "ignored"
        elif word.startswith("--max-findings="):
            max_findings = parse_max_findings(word.split("=", 1)[1]) or "ignored"
        else:
            rest.append(word)
    typed.level, typed.ultra, typed.max_findings = None, False, max_findings
    if rest and rest[0].lower() in LEVELS:
        typed.level = rest.pop(0).lower()
    elif rest and rest[0].lower() == "ultra":
        rest.pop(0)
        typed.level, typed.ultra = "max", True
    target = " ".join(rest).replace("`", "")
    if target.startswith("#"):
        target = target[1:].lstrip()
    typed.target = target
    return typed


# What the instructions call a request on each host.
NOUN = {"github": "pull request", "gitlab": "merge request"}


def glab_note(number=None, project=None):
    """The command the GitLab comment section names for posting a note."""
    args = "".join(" " + a for a in (number, project and "-R " + project) if a)
    note = '`glab mr note%s -m "<body>"`' % args
    return note if project else note + " from inside that project's checkout"


def note_word(target):
    """The target's first word, where the GitLab note command names it."""
    first = target.split(" ", 1)[0]
    return first if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", first) else None


def read_target(target, gitlab_repo):
    """Describe a pull or merge request named by the target's first word."""
    first = target.split(" ", 1)[0] if target else ""
    if re.fullmatch(r"[0-9]+", first) and not gitlab_repo:
        return {
            "host": "github", "other_repo": False,
            "what": "GitHub pull request " + first,
            "command": "gh pr diff " + first,
            "api": ("{owner}/{repo}", first),
        }
    number = re.fullmatch(r"!?([0-9]+)", first)
    if number and (first.startswith("!") or gitlab_repo):
        n = number.group(1)
        return {
            "host": "gitlab", "other_repo": False,
            "what": "GitLab merge request " + n,
            "command": "glab mr diff " + n,
            "note": glab_note(n),
        }
    match = GITHUB_COM_PULL.match(first)
    if match:
        host, owner, repo, n = match.groups()
        return {
            "host": "github", "other_repo": True,
            "what": "GitHub pull request https://%s/%s/%s/pull/%s" % (host, owner, repo, n),
            "command": "gh pr diff %s -R %s/%s" % (n, owner, repo),
            "api": ("%s/%s" % (owner, repo), n),
        }
    match = GITLAB_MERGE_REQUEST.match(first)
    if match:
        project, n = match.groups()
        return {
            "host": "gitlab", "other_repo": True,
            "what": "GitLab merge request " + n,
            "command": "glab mr diff %s -R %s" % (n, project),
            "note": glab_note(n, project),
        }
    match = OTHER_HOST_PULL.match(first)
    if match:
        url = "https://%s/%s/%s/pull/%s" % match.groups()
        return {
            "host": "github", "other_repo": True,
            "what": "GitHub pull request " + url,
            "command": "gh pr diff " + url,
        }
    return None


def target_block(target, request, fix, comment):
    out = ["Review target: `%s`" % target]
    if request:
        values = {"WHAT": request["what"], "CMD": request["command"]}
        out.append(part(
            "target",
            OTHER_REPO=", or of another repository" if request["other_repo"] else "",
            FIX_ONLY=FIX_ONLY if fix else "",
            **values))
        if "api" in request:
            out.append(part("target-gh-api", REPO=request["api"][0], NUMBER=request["api"][1]))
        if request["other_repo"] or fix:
            out.append(part("target-failed-stop", **values))
        elif comment:
            out.append(part("target-failed-comment", **values))
        else:
            out.append(part("target-failed-review-branch", NOUN=NOUN[request["host"]], **values))
        out.append(part("target-quoted-words"))
    elif not fix:
        out.append(part("target-not-checked-out"))
    return out


def findings(n):
    return "%d %s" % (n, "finding" if n == 1 else "findings")


def limit_values(body, limit):
    """Fill-ins for the places a body names the limit on findings."""
    if limit == "all":
        floor = FLOOR.get(body)
        label, low_count = "all findings", "**every finding**"
        size = "with one object for every finding that survives, no maximum"
        keep = "Keep every finding that survives. There is no maximum. "
    else:
        floor = min(FLOOR[body], max(1, limit // 2)) if body in FLOOR else None
        label = "≤" + findings(limit)
        low_count = "at most **%s**" % findings(limit)
        size = "of at most %d %s" % (limit, "object" if limit == 1 else "objects")
        keep = "If more than %d survive, keep the %d most\nsevere. " % (limit, limit)
    values = {"LIMIT_LABEL": label, "LOW_COUNT": low_count, "ARRAY_SIZE": size, "KEEP": keep}
    if floor:
        values["FLOOR"] = findings(floor)
    return values


def own_address(origin, gitlab_repo):
    """How every web address in the origin's repository starts, or None.

    In lower case and without its scheme, such as "github.com/owner/name/".
    The built-in takes a repository to be an owner and a name, and on
    gitlab.com any number of groups before the name.
    """
    match = next(filter(None, (form.match(origin or "") for form in OWN_REMOTES)), None)
    if not match:
        return None
    host, path = match.groups()
    path = path[:-1] if path.endswith("/") else path
    path = path[:-len(".git")] if path.endswith(".git") else path
    names = path.split("/")
    if "" in names or len(names) < 2 or (len(names) > 2 and not gitlab_repo):
        return None
    return ("%s/%s/" % (host, path)).lower()


def render(words, agent=True, session_effort=None, last_level=None, last_max_findings=None,
           gitlab_repo=False, review_md=None, model=None, origin=None, beneath=None,
           layers=None):
    """Return the instructions for one run.

    review_md is None, "not followed", or (commit, file name) for a REVIEW.md
    on the default branch. model is the reviewer's model ID, if known, and
    origin the URL of the origin remote. beneath is (commit, default branch)
    where the checked-out branch is one layer of a stack: the tip of the
    branch beneath it, and the default branch's name. layers is the commits
    that `--stack` reviews between: where the branches leave the default
    branch, then the last commit of each, bottom first.
    """
    typed = parse_arguments(words)
    fix, comment, max_findings, target = typed.fix, typed.comment, typed.max_findings, typed.target
    level = typed.level
    notes = []
    if typed.ultra:
        notes.append(NOTE_ULTRA_FIX if fix else NOTE_ULTRA)
    if typed.post:
        notes.append(NOTE_POST)
    if level is None and last_level:
        level = last_level
        notes.append(NOTE_LAST_LEVEL.format(level=level))
    if level is None:
        level = session_effort if session_effort in LEVELS else "high"
    body = BODY[level]

    if max_findings in ("unset", "ignored") and last_max_findings:
        limit = last_max_findings
        last = MAX_LAST_ALL if limit == "all" else MAX_LAST_NUMBER.format(findings=findings(limit))
        ignored = MAX_IGNORED if max_findings == "ignored" else ""
        notes.append("(" + ignored + last + MAX_LAST_TAIL + ")")
    elif max_findings == "ignored":
        limit = USUAL_LIMIT[body]
        notes.append("(" + MAX_IGNORED + MAX_USUAL + ")")
    elif max_findings in ("unset", "default"):
        limit = USUAL_LIMIT[body]
    else:
        limit = max_findings
    usual_limit = max_findings in ("unset", "ignored", "default") and not (
        max_findings != "default" and last_max_findings)

    request = read_target(target, gitlab_repo)
    if target:
        notes.extend(target_block(target, request, fix, comment))

    # A stack's section goes before everything but the notes. `--stack` needs
    # two branches at least, and a target turns both kinds of section off.
    tips = (layers or [])[1:][-STACK_BRANCHES:]
    stack = typed.stack and not target and len(tips) > 1
    section = ""
    if stack:
        commits = [layers[0]] + tips
        section = part(
            "stack", BASE=layers[0], COUNT=str(len(tips)),
            COMMANDS="\n".join("%d. `git diff %s...%s`" % (number, below, tip)
                               for number, (below, tip) in enumerate(zip(commits, tips), 1)),
            POINTS=" ".join("--points-at " + tip for tip in tips),
            LIMIT=STACK_LIMIT if usual_limit else "") + "\n\n"
    elif beneath and not target:
        section = part("stack-layer", BENEATH=beneath[0], DEFAULT=beneath[1],
                       COMMENT=LAYER_COMMENT if comment else "") + "\n\n"

    name = "max-no-agent" if body == "max" and not agent else body
    out = "".join(note + "\n\n" for note in notes) + section
    out += part(name, **limit_values(body, limit)) + "\n"
    # Claude Code hides nits and pre-existing bugs from some models' reviews
    # below max, unless a flag asks for them; the text then says what the
    # user is not shown.
    filters = body != "max" and hides_findings(model)
    hidden = [grade for grade, shown in (("`nit`", typed.nits), ("`pre_existing`", typed.pre_existing))
              if filters and not shown]
    if hidden:
        out += "\n" + part("categories") + "\n"
        if target and not request:
            out += NO_DIFF_TARGET + "\n"
    if filters and not target:
        out += NO_DIFF_READ + "\n"

    # A REVIEW.md belongs to this checkout. The built-in leaves it out when
    # the target starts with a web address, in any letter case, that is not
    # inside the origin's repository, whether or not that address names a
    # pull or merge request.
    web_address = re.match(r"https?://", target, re.IGNORECASE)
    own = own_address(origin, gitlab_repo)
    elsewhere = web_address and not (
        own and target[web_address.end():].lower().startswith(own))
    if review_md and not elsewhere:
        if review_md == "not followed":
            out += "\n" + part("review-md-not-followed") + "\n"
        else:
            out += "\n" + part("review-md", COMMIT=review_md[0], NAME=review_md[1]) + "\n"
    if comment:
        if request:
            host = request["host"]
        else:
            host = "gitlab" if gitlab_repo and not web_address else "github"
        if stack:
            out += "\n\n" + part("comment-%s-stack" % host) + "\n"
        elif host == "gitlab":
            note = request["note"] if request else glab_note(note_word(target))
            out += "\n\n" + part("comment-gitlab", GLAB_NOTE=note) + "\n"
        else:
            out += "\n\n" + part("comment-github") + "\n"
    if fix:
        out += "\n\n" + part("fix", WHATEVER="" if hidden else WHATEVER) + "\n"
    if hidden and (fix or comment):
        out += HIDDEN.format(grades=" or ".join(hidden)) + "\n"
    return out


def git(*args):
    try:
        done = subprocess.run(("git",) + args, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def root_review_md(commit):
    """The name of REVIEW.md at the root of a commit, in whatever letter case."""
    names = git("ls-tree", "--full-tree", "--name-only", commit)
    for name in (names or "").splitlines():
        if name.lower() == "review.md":
            return name
    return None


def origin_url():
    """The URL of origin, or of the first remote where there is no origin, or None."""
    remotes = (git("remote") or "").split()
    remote = "origin" if "origin" in remotes else (remotes[0] if remotes else None)
    return git("remote", "get-url", remote) if remote else None


def inspect_repository():
    """Read what the instructions depend on from the repository in the current directory."""
    url = origin_url()
    gitlab_repo = bool(url and GITLAB_COM_REMOTE.match(url))

    review_md = None
    default_branch = git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD^{commit}")
    if default_branch:
        name = root_review_md(default_branch)
        if name:
            review_md = (default_branch, name)
    elif root_review_md("HEAD"):
        review_md = "not followed"
    return gitlab_repo, review_md


def branch_commits():
    """Each commit that a branch points at, local or on a remote, with those branches' refs."""
    listed = git("for-each-ref", "--format=%(objectname) %(symref) %(refname)",
                 "refs/heads", "refs/remotes")
    commits = {}
    for line in (listed or "").splitlines():
        commit, symref, ref = line.split(" ", 2)
        if not symref:  # origin/HEAD names a branch and is not one
            commits.setdefault(commit, []).append(ref)
    return commits


def default_branch(local_master):
    """The default branch as the built-in finds it: its name, and the refs that hold it.

    origin's, by origin/HEAD where the branch it names is there, or else as
    origin/main or origin/master, together with the local branch of the same
    name; without one on origin, the local main, or the local master where
    `local_master` allows it.
    """
    def exists(ref):
        return git("rev-parse", "--verify", "--quiet", ref + "^{commit}") is not None

    # Whole refs throughout: a short name that a tag shares would be ambiguous.
    remotes = "refs/remotes/"
    named = git("symbolic-ref", "--quiet", remotes + "origin/HEAD") or ""
    remote = next((ref for ref in (named, remotes + "origin/main", remotes + "origin/master")
                   if ref.startswith(remotes + "origin/") and exists(ref)), None)
    if remote:
        name = remote[len(remotes):]
        local = "refs/heads/" + name.split("/", 1)[1]
        return name, [remote] + ([local] if exists(local) else [])
    for name in ("main", "master") if local_master else ("main",):
        if exists("refs/heads/" + name):
            return name, ["refs/heads/" + name]
    return None, []


def is_ancestor(commit, of):
    return git("merge-base", "--is-ancestor", commit, of) is not None


def branching_point(refs):
    """Where HEAD's history leaves the default branch: the nearest commit that any of `refs` holds."""
    nearest = None
    for ref in refs:
        commit = git("merge-base", "HEAD", ref)
        if commit and (nearest is None or is_ancestor(nearest, commit)):
            nearest = commit
    return nearest


def stack_layers():
    """What render() takes as `layers`, or None: the stack `--stack` would review.

    Every commit between the default branch and HEAD that a branch points at
    ends a layer, whatever git-town or Graphite say, and HEAD ends the last.
    """
    base = branching_point(default_branch(local_master=True)[1])
    above = (git("rev-list", "--topo-order", "--reverse", "%s..HEAD" % base) or "").split() if base else []
    if not above:
        return None
    pointed_at = branch_commits()
    return [base] + [commit for commit in above[:-1] if commit in pointed_at] + above[-1:]


def branch_beneath():
    """What render() takes as `beneath`, or None: the checked-out branch as one layer of a stack.

    git-town's parent setting for the branch names the branch beneath. A
    Graphite record for the branch, or a Graphite repository, makes it the
    nearest commit below HEAD that a branch points at, which counts only if a
    local branch does. Either way it has to lie between the default branch
    and HEAD.
    """
    local = "refs/heads/"
    current = (git("symbolic-ref", "--quiet", "HEAD") or "")[len(local):]
    name, refs = default_branch(local_master=False)
    base = branching_point(refs)
    head = git("rev-parse", "HEAD")
    if not current or not base:
        return None
    parent = git("config", "--get", "git-town-branch.%s.parent" % current)
    if parent:
        tip = (git("rev-parse", "--verify", "--quiet", "refs/heads/%s^{commit}" % parent)
               or git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/%s^{commit}" % parent))
    elif (git("rev-parse", "--verify", "--quiet", "refs/branch-metadata/" + current)
          or os.path.exists(os.path.join(git("rev-parse", "--git-common-dir") or "", ".graphite_repo_config"))):
        pointed_at = branch_commits()
        if any(ref.startswith(local) and ref != local + current for ref in pointed_at.get(head, ())):
            return None
        below = (git("rev-list", "--topo-order", "%s..HEAD" % base) or "").split()[1:]
        tip = next((commit for commit in below if commit in pointed_at), None)
        if tip and not any(ref.startswith(local) for ref in pointed_at[tip]):
            return None
    else:
        return None
    if not tip or tip == head or not is_ancestor(tip, head) or is_ancestor(tip, base):
        return None
    return tip, name


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--no-agent", action="store_true",
                        help="the Agent tool is not available to the reviewer")
    parser.add_argument("--session-effort",
                        help="the session's effort level, used when no level is typed")
    parser.add_argument("--model", help="the reviewer's model ID")
    parser.add_argument("--no-git", action="store_true",
                        help="do not read the repository in the current directory")
    parser.add_argument("arguments", nargs="*")
    options = parser.parse_args(argv)
    words = " ".join(options.arguments).split()
    gitlab_repo, review_md = (False, None) if options.no_git else inspect_repository()
    origin, beneath, layers = (
        (None, None, None) if options.no_git else (origin_url(), branch_beneath(), stack_layers()))
    sys.stdout.write(render(
        words, agent=not options.no_agent, session_effort=options.session_effort,
        gitlab_repo=gitlab_repo, review_md=review_md, model=options.model, origin=origin,
        beneath=beneath, layers=layers))


if __name__ == "__main__":
    main(sys.argv[1:])
