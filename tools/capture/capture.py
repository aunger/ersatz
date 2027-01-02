#!/usr/bin/env python3
"""Capture the text a Claude Code built-in skill sends to the model.

Runs `claude -p` in a scratch git repository and a scratch HOME, with
ANTHROPIC_BASE_URL pointing at stub_api.py's stand-in for the Messages API,
and prints the skill's text: the last text block of the first user message of
the last request Claude Code made.

    capture.py --claude PATH [--no-agent] [--effort LEVEL] [--model MODEL]
               [--gitlab | --origin URL] [--review-md NAME | --review-md-not-followed]
               [--last-level LEVEL] [--last-max-findings N] [--stack KIND]
               [--reply TEXT] [--dump DIR] -- PROMPT

PROMPT is what a user would type, such as "/simplify" or "/code-review low".
With --reply, the stub answers with that text and what claude prints is
written to standard error, which shows what Claude Code does to a skill's
reply before the user sees it.

MAINTAINING.md at the repository's root says where this fits.
"""

import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stub_api  # noqa: E402

# Fixed names, dates and settings, so that the same scratch repository has the
# same commit IDs on every machine: a captured prompt can name a commit.
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
}


GITLAB_URL = "https://gitlab.com/a/b.git"
STACKS = ("plain", "git-town", "graphite", "graphite-repo")
# Seconds one run of claude may take.
TIMEOUT = 300


def git(cwd, *args):
    # Without the caller's GIT_ variables: inside a git hook they name the
    # repository the hook runs for, and the commands would act on that one.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(("git",) + args, cwd=cwd, check=True, capture_output=True,
                          text=True, env={**env, **GIT_ENV}).stdout.strip()


def stack_branches(repo, stack):
    """Stack three branches on main, b1 to b3 with one commit each, and check out b3.

    `stack` is how the repository says that they are a stack: "git-town" by
    that tool's parent setting for each branch, "graphite" by a record of
    that tool's for b3, "graphite-repo" by that tool's repository file alone,
    and "plain" not at all.
    """
    if stack not in STACKS:
        raise ValueError("no such kind of stack: %r" % (stack,))
    below = "main"
    for name in ("b1", "b2", "b3"):
        git(repo, "checkout", "-q", "-b", name)
        pathlib.Path(repo, name + ".py").write_text('print("%s")\n' % name, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", name)
        if stack == "git-town":
            git(repo, "config", "git-town-branch.%s.parent" % name, below)
        below = name
    if stack == "graphite":
        record = pathlib.Path(repo, ".git", "record.json")
        record.write_text('{"parentBranchName": "b2"}', encoding="utf-8")
        git(repo, "update-ref", "refs/branch-metadata/b3", git(repo, "hash-object", "-w", str(record)))
        record.unlink()
    elif stack == "graphite-repo":
        pathlib.Path(repo, ".git", ".graphite_repo_config").write_text('{"trunk": "main"}', encoding="utf-8")


def make_repository(root, gitlab=False, review_md=None, origin=None, stack=None):
    """Make a scratch repository in `root` with one commit and one uncommitted change.

    origin is the URL to give its origin remote, and gitlab stands for one
    on gitlab.com. review_md is None, "not followed"
    (a committed REVIEW.md where git does not know origin's default branch),
    or the name of a file to commit to origin's default branch. stack, one of
    STACKS, adds the branches of stack_branches(). Returns the repository's
    path and, where review_md names a file, origin/HEAD's commit.
    """
    repo = os.path.join(root, "repo")
    os.mkdir(repo)
    git(repo, "init", "-q", "-b", "main", "--object-format=sha1")
    pathlib.Path(repo, "a.py").write_text('print("a")\n', encoding="utf-8")
    if review_md:
        name = "REVIEW.md" if review_md == "not followed" else review_md
        pathlib.Path(repo, name).write_text("Check spelling.\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a")
    commit, url = None, origin or (GITLAB_URL if gitlab else None)
    if review_md and review_md != "not followed":
        bare = os.path.join(root, "origin.git")
        git(repo, "clone", "-q", "--bare", repo, bare)
        git(repo, "remote", "add", "origin", bare)
        git(repo, "fetch", "-q", "origin")
        git(repo, "remote", "set-head", "origin", "main")
        commit = git(repo, "rev-parse", "origin/HEAD")
        if url:
            git(repo, "remote", "set-url", "origin", url)
    elif url:
        git(repo, "remote", "add", "origin", url)
    if stack:
        stack_branches(repo, stack)
    with open(os.path.join(repo, "a.py"), "a", encoding="utf-8") as f:
        f.write('print("b")\n')
    return repo, commit


def skill_text(request):
    """The last text block of a recorded request's first user message."""
    content = request["body"]["messages"][0]["content"]
    if isinstance(content, str):
        return content
    return [block["text"] for block in content if block.get("type") == "text"][-1]


def remembered(last_level=None, last_max_findings=None):
    """The settings in which Claude Code keeps what was last typed to /code-review.

    An interactive session writes them to ~/.claude.json, for every later
    session of the user; `claude -p` reads them and does not write them.
    """
    settings = {"codeReviewLastEffort": last_level, "codeReviewLastMaxFindings": last_max_findings}
    return {name: value for name, value in settings.items() if value is not None}


def run(claude, prompt, cwd, agent=True, effort=None, model=None, reply="ok", dump=None,
        settings=None):
    """Run one prompt through `claude -p` against the stub.

    Returns the Messages requests Claude Code made and what it printed. With
    `dump`, the stub writes every request it gets to that directory as it
    arrives, so they are there even when the run fails. `settings` is what
    the scratch HOME's .claude.json holds when claude starts.
    """
    # claude runs in `cwd`, where a relative path to it would not be found.
    if os.sep in claude:
        claude = os.path.abspath(claude)
    if dump:
        os.makedirs(dump, exist_ok=True)
    server = stub_api.serve(out=dump and pathlib.Path(dump), reply=reply)
    stub_api.start(server)
    try:
        with tempfile.TemporaryDirectory() as home:
            # Nothing of the caller's environment but PATH reaches claude: a
            # proxy, a key or a configuration directory would change the run.
            env = {
                "PATH": os.environ["PATH"], "HOME": home, **GIT_ENV,
                "ANTHROPIC_BASE_URL": "http://127.0.0.1:%d" % server.server_address[1],
                "ANTHROPIC_API_KEY": "sk-ant-stub",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            }
            if settings:
                with open(os.path.join(home, ".claude.json"), "w", encoding="utf-8") as f:
                    json.dump(settings, f)
            command = [claude]
            if not agent:
                command.append("--disallowedTools=Agent")
            if effort:
                command += ["--effort", effort]
            if model:
                command += ["--model", model]
            command += ["-p", prompt]
            done = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=TIMEOUT)
            if done.returncode:
                raise RuntimeError("claude exited with %d: %s"
                                   % (done.returncode, (done.stderr or done.stdout)[-2000:]))
    finally:
        server.shutdown()
        server.server_close()
    requests = [r for r in server.requests if stub_api.is_messages(r)]
    if not requests:
        raise RuntimeError("claude made no request to the Messages API")
    return requests, done.stdout


def run_in_scratch(claude, prompt, gitlab=False, review_md=None, origin=None, stack=None,
                   **options):
    """run() in a new scratch repository: make_repository() takes the options named here.

    Returns run()'s two values, make_repository()'s commit, and the commit of
    each local branch by the branch's name.
    """
    with tempfile.TemporaryDirectory() as root:
        repo, commit = make_repository(root, gitlab=gitlab, review_md=review_md, origin=origin,
                                       stack=stack)
        listed = git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
        branches = dict(line.split() for line in listed.splitlines())
        return run(claude, prompt, repo, **options) + (commit, branches)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--claude", required=True, help="path of the claude binary to run")
    parser.add_argument("--no-agent", action="store_true", help="run without the Agent tool")
    parser.add_argument("--effort", help="the session's effort level")
    parser.add_argument("--model", help="the session's model")
    parser.add_argument("--gitlab", action="store_true", help="give the repository a gitlab.com origin")
    parser.add_argument("--origin", metavar="URL", help="give the repository's origin this URL")
    parser.add_argument("--review-md", metavar="NAME", help="commit this file to origin's default branch")
    parser.add_argument("--review-md-not-followed", action="store_true",
                        help="commit a REVIEW.md where git does not know origin's default branch")
    parser.add_argument("--stack", choices=STACKS,
                        help="stack three branches on main, recorded as a stack in this way")
    parser.add_argument("--last-level", metavar="LEVEL",
                        help="the level typed last, as an interactive session would have saved it")
    parser.add_argument("--last-max-findings", metavar="N",
                        help="the --max-findings value typed last: a number, or all")
    parser.add_argument("--reply", help="answer with this text, and write what claude prints to standard error")
    parser.add_argument("--dump", metavar="DIR", help="also write every request the stub gets here as JSON")
    parser.add_argument("prompt")
    options = parser.parse_args(argv)
    review_md = "not followed" if options.review_md_not_followed else options.review_md
    limit = options.last_max_findings
    limit = int(limit) if limit and limit.isdigit() else limit
    try:
        requests, printed, _, _ = run_in_scratch(
            options.claude, options.prompt, gitlab=options.gitlab, review_md=review_md,
            origin=options.origin, stack=options.stack,
            agent=not options.no_agent, effort=options.effort, model=options.model,
            reply=options.reply or "ok", dump=options.dump,
            settings=remembered(options.last_level, limit))
    except (RuntimeError, OSError) as error:
        sys.exit(str(error))
    if options.reply:
        sys.stderr.write(printed)
    sys.stdout.write(skill_text(requests[-1]))


if __name__ == "__main__":
    main(sys.argv[1:])
