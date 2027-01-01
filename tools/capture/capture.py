#!/usr/bin/env python3
"""Capture the text a Claude Code built-in skill sends to the model.

Runs `claude -p` in a scratch git repository and a scratch HOME, with
ANTHROPIC_BASE_URL pointing at stub_api.py's stand-in for the Messages API,
and prints the skill's text: the last text block of the first user message of
the last request Claude Code made.

    capture.py --claude PATH [--no-agent] [--effort LEVEL] [--model MODEL]
               [--gitlab] [--review-md NAME | --review-md-not-followed]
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
import threading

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


def git(cwd, *args):
    return subprocess.run(
        ("git", "-c", "init.defaultObjectFormat=sha1") + args, cwd=cwd, check=True,
        capture_output=True, text=True, env={**os.environ, **GIT_ENV}).stdout.strip()


def make_repository(root, gitlab=False, review_md=None):
    """Make a scratch repository in `root` with one commit and one uncommitted change.

    gitlab gives it an origin on gitlab.com. review_md is None, "not followed"
    (a committed REVIEW.md where git does not know origin's default branch),
    or the name of a file to commit to origin's default branch. Returns the
    repository's path and, in the last case, origin/HEAD's commit.
    """
    repo = os.path.join(root, "repo")
    os.mkdir(repo)
    git(repo, "init", "-q", "-b", "main")
    pathlib.Path(repo, "a.py").write_text('print("a")\n', encoding="utf-8")
    if review_md:
        name = "REVIEW.md" if review_md == "not followed" else review_md
        pathlib.Path(repo, name).write_text("Check spelling.\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a")
    commit = None
    if review_md and review_md != "not followed":
        origin = os.path.join(root, "origin.git")
        git(repo, "clone", "-q", "--bare", repo, origin)
        git(repo, "remote", "add", "origin", origin)
        git(repo, "fetch", "-q", "origin")
        git(repo, "remote", "set-head", "origin", "main")
        commit = git(repo, "rev-parse", "origin/HEAD")
    elif gitlab:
        git(repo, "remote", "add", "origin", "https://gitlab.com/a/b.git")
    with open(os.path.join(repo, "a.py"), "a", encoding="utf-8") as f:
        f.write('print("b")\n')
    return repo, commit


def skill_text(request):
    """The last text block of a recorded request's first user message."""
    content = request["body"]["messages"][0]["content"]
    if isinstance(content, str):
        return content
    return [block["text"] for block in content if block.get("type") == "text"][-1]


def run(claude, prompt, cwd, agent=True, effort=None, model=None, reply="ok", timeout=300):
    """Run one prompt through `claude -p` against the stub.

    Returns the Messages requests Claude Code made and what it printed.
    """
    server = stub_api.serve(reply=reply)
    threading.Thread(target=server.serve_forever, daemon=True).start()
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
            command = [claude]
            if not agent:
                command.append("--disallowedTools=Agent")
            if effort:
                command += ["--effort", effort]
            if model:
                command += ["--model", model]
            command += ["-p", prompt]
            done = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=timeout)
            if done.returncode:
                raise RuntimeError("claude exited with %d: %s"
                                   % (done.returncode, (done.stderr or done.stdout)[-2000:]))
    finally:
        server.shutdown()
        server.server_close()
    return [r for r in server.requests if stub_api.is_messages(r)], done.stdout


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--claude", required=True, help="path of the claude binary to run")
    parser.add_argument("--no-agent", action="store_true", help="run without the Agent tool")
    parser.add_argument("--effort", help="the session's effort level")
    parser.add_argument("--model", help="the session's model")
    parser.add_argument("--gitlab", action="store_true", help="give the repository a gitlab.com origin")
    parser.add_argument("--review-md", metavar="NAME", help="commit this file to origin's default branch")
    parser.add_argument("--review-md-not-followed", action="store_true",
                        help="commit a REVIEW.md where git does not know origin's default branch")
    parser.add_argument("--reply", help="answer with this text, and write what claude prints to standard error")
    parser.add_argument("--dump", metavar="DIR", help="also write every recorded request here as JSON")
    parser.add_argument("prompt")
    options = parser.parse_args(argv)
    review_md = "not followed" if options.review_md_not_followed else options.review_md
    with tempfile.TemporaryDirectory() as root:
        repo, _ = make_repository(root, gitlab=options.gitlab, review_md=review_md)
        requests, printed = run(options.claude, options.prompt, repo, agent=not options.no_agent,
                                effort=options.effort, model=options.model, reply=options.reply or "ok")
    if options.dump:
        os.makedirs(options.dump, exist_ok=True)
        for number, request in enumerate(requests, 1):
            with open(os.path.join(options.dump, "%05d.json" % number), "w", encoding="utf-8") as f:
                json.dump(request, f, indent=1, ensure_ascii=False)
    if not requests:
        sys.exit("no request was recorded")
    if options.reply:
        sys.stderr.write(printed)
    sys.stdout.write(skill_text(requests[-1]))


if __name__ == "__main__":
    main(sys.argv[1:])
