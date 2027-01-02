#!/usr/bin/env python3
"""Compare what a built-in sends with what a renderer prints, in the same repository.

Some of a built-in's text comes from what Claude Code reads in the repository,
such as the branches of a stack. cases.py cannot check a renderer's reading of
a repository, since it hands render() the answers. This runs both in one
scratch repository, for each of many repositories:

    in_repository.py --claude PATH --render RENDER.py [--skill NAME] [--jobs N] RUNS.json...

RUNS.json holds {"setups": {name: steps}, "runs": [run, ...]}. A run is
{"setup": name, "arguments": what is typed after the command}, and may have
"model", "agent" (false to run without the Agent tool) and "repository"
(options of capture.py's make_repository). The steps are run in that
repository in order: a list of git's arguments, or ["sh", command] for a
shell command. RENDER.py is run there as the skill runs it, with --model, with
--no-agent where the run has no Agent tool, and the arguments after "--".

Prints each run whose two texts differ, with the lines that differ and each
commit shown by the branches at it, then a count, and exits 1 if any differ.
MAINTAINING.md at the repository's root says where this fits.
"""

import argparse
import concurrent.futures
import difflib
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture  # noqa: E402

MODEL = "claude-sonnet-5-6"


def build(root, steps, **repository):
    """Make the scratch repository and run the steps in it; return its path."""
    repo, _ = capture.make_repository(root, **repository)
    for step in steps:
        if step[0] == "sh":
            subprocess.run(step[1], shell=True, cwd=repo, check=True, capture_output=True,
                           env={"PATH": os.environ["PATH"], "HOME": root, **capture.GIT_ENV})
        else:
            capture.git(repo, *step)
    return repo


def by_branch(repo, text):
    """`text` with each commit that a branch points at shown as <those branches>."""
    names = {}
    listed = capture.git(repo, "for-each-ref", "--format=%(objectname) %(refname:short)",
                         "refs/heads", "refs/remotes")
    for line in listed.splitlines():
        commit, name = line.split(" ", 1)
        names.setdefault(commit, []).append(name)
    for commit, branches in names.items():
        text = text.replace(commit, "<%s>" % "|".join(branches))
    return text


def differences(claude, render, skill, run, steps):
    """The lines by which the built-in's text differs from the renderer's, or an error; "" if none."""
    model, agent = run.get("model", MODEL), run.get("agent", True)
    with tempfile.TemporaryDirectory() as root:
        try:
            repo = build(root, steps, **run.get("repository", {}))
            requests, _ = capture.run(claude, ("/%s %s" % (skill, run["arguments"])).strip(), repo,
                                      model=model, agent=agent)
        except (RuntimeError, OSError, subprocess.SubprocessError) as error:
            return "failed: %s" % str(error)[-500:]
        command = [sys.executable, os.path.abspath(render), "--model=" + model]
        command += [] if agent else ["--no-agent"]
        rendered = subprocess.run(
            command + ["--", run["arguments"]], cwd=repo, capture_output=True, text=True,
            env={"PATH": os.environ["PATH"], "HOME": root, **capture.GIT_ENV})
        if rendered.returncode:
            return "the renderer failed: %s" % rendered.stderr[-500:]
        sent, printed = (by_branch(repo, text) for text in (capture.skill_text(requests[-1]), rendered.stdout))
    diff = difflib.unified_diff(printed.splitlines(), sent.splitlines(), "renderer", "built-in",
                                lineterm="", n=0)
    return "\n".join(diff)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--claude", required=True, help="path of the claude binary to run")
    parser.add_argument("--render", required=True, help="the renderer to run in each repository")
    parser.add_argument("--skill", default="code-review", help="the built-in's name")
    parser.add_argument("--jobs", type=int, default=6, help="runs at a time")
    parser.add_argument("runs", nargs="+")
    options = parser.parse_args(argv)
    todo = []
    for path in options.runs:
        with open(path, encoding="utf-8") as f:
            listed = json.load(f)
        todo += [(run, listed["setups"][run["setup"]]) for run in listed["runs"]]
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        found = list(pool.map(
            lambda item: differences(options.claude, options.render, options.skill, *item), todo))
    for (run, _), difference in zip(todo, found):
        if difference:
            print("== %s: %r %s\n%s\n" % (
                run["setup"], run["arguments"],
                json.dumps({name: run[name] for name in run if name not in ("setup", "arguments")}),
                difference))
    differing = sum(bool(difference) for difference in found)
    print("%d of %d runs differ" % (differing, len(todo)))
    sys.exit(1 if differing else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
