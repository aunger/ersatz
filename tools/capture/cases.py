#!/usr/bin/env python3
"""Capture, compare and record many runs of a built-in skill.

A case is one run: {"arguments": what was typed after the command, "options":
what else the run depended on}. The options are `agent` (false to run without
the Agent tool), `session_effort`, `model`, `gitlab_repo` (true for an origin
on gitlab.com, https://gitlab.com/a/b.git unless `origin` names another),
`origin` (the origin's URL, which render() needs to tell whether a web address
is in the same repository), `review_md` ("not followed", or [commit, file
name] for a file on origin's default branch; the commit is filled in by the
capture), `last_level` and `last_max_findings` (what was typed last to
/code-review, as an interactive session saves it in ~/.claude.json), and
`layers` and `beneath`, which say what render() should find in a stack of
branches: a commit in them may be given as the name of its branch. A case may
also have `stack`, beside its options: how capture.py's stack of three
branches is recorded ("plain", "git-town", "graphite" or "graphite-repo").
A recorded case also has `sha256`, the hash of the text Claude Code sent.

    cases.py capture --claude PATH --skill NAME [--jobs N] CASES.json > CORPUS.json
        Run each case and write it out with the text Claude Code sent.
    cases.py compare RENDER.py CORPUS.json...
        For code-review: render each captured case with RENDER.py's render()
        and print the differences, grouped, most common first.
    cases.py record CORPUS.json... > CASES.json
        Write the captured cases with hashes in place of their texts.
    cases.py drift --claude PATH --skill NAME [--jobs N] [--out DIR] CASES.json
        Run each recorded case and report the ones whose text no longer has
        the recorded hash. With --out, write those texts there.

MAINTAINING.md at the repository's root says where this fits.
"""

import argparse
import concurrent.futures
import difflib
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture  # noqa: E402


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(paths):
    cases = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            cases.extend(json.load(f))
    return cases


def case_key(case):
    """What makes two cases the same run."""
    return json.dumps([case["arguments"], case["options"], case.get("stack")], sort_keys=True)


def shown(case):
    """A case as a report names it: its arguments, its options, and its stack if it has one."""
    stack = " in a %s stack" % case["stack"] if case.get("stack") else ""
    return "%r %s%s" % (case["arguments"], json.dumps(case["options"]), stack)


def named(case, **more):
    """A new case with the arguments, options and stack of `case`, and `more`."""
    kept = {name: case[name] for name in ("arguments", "options", "stack") if name in case}
    return {**kept, **more}


def run_case(claude, skill, case):
    """Run one case; return it with `text`, or with `error`."""
    options = dict(case["options"])
    case = named(case, options=options)
    review_md = options.get("review_md")
    name = review_md if review_md in (None, "not followed") else review_md[1]
    try:
        requests, _, commit, branches = capture.run_in_scratch(
            claude, ("/%s %s" % (skill, case["arguments"])).strip(),
            gitlab=bool(options.get("gitlab_repo")), review_md=name, origin=options.get("origin"),
            stack=case.get("stack"),
            agent=options.get("agent", True), effort=options.get("session_effort"),
            model=options.get("model"),
            settings=capture.remembered(options.get("last_level"), options.get("last_max_findings")))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        return named(case, error=str(error)[-500:])
    if commit:
        options["review_md"] = [commit, name]
    # A commit in these two may be given as the name of the branch it ends.
    if options.get("layers"):
        options["layers"] = [branches.get(commit, commit) for commit in options["layers"]]
    if options.get("beneath"):
        options["beneath"] = [branches.get(options["beneath"][0], options["beneath"][0]),
                              options["beneath"][1]]
    # The model Claude Code sent stands in for an alias such as "opus".
    if "model" in options:
        options["model"] = requests[-1]["body"].get("model", options["model"])
    return named(case, text=capture.skill_text(requests[-1]))


def run_cases(claude, skill, cases, jobs):
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(lambda case: run_case(claude, skill, case), cases))


def load_render(path):
    spec = importlib.util.spec_from_file_location("render", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.render


def changed_lines(want, got):
    diff = difflib.unified_diff(want.splitlines(), got.splitlines(), lineterm="", n=0)
    return "\n".join(line for line in diff if not line.startswith(("---", "+++", "@@")))


def compare(render, corpus, out=sys.stdout):
    """Print how render()'s text differs from each captured text; return how many differ."""
    groups, same = {}, 0
    for case in corpus:
        if "error" in case:
            groups.setdefault("capture failed: " + case["error"], []).append(case)
            continue
        want = render(case["arguments"].split(), **case["options"])
        if want == case["text"]:
            same += 1
        else:
            groups.setdefault(changed_lines(want, case["text"]), []).append(case)
    print("%d of %d reproduced" % (same, len(corpus)), file=out)
    for diff, cases in sorted(groups.items(), key=lambda item: -len(item[1])):
        examples = "; ".join(shown(case) for case in cases[:3])
        print("\n== %d cases, such as %s\n%s" % (len(cases), examples, diff), file=out)
    return len(corpus) - same


def record(corpus):
    """The captured cases with hashes in place of texts, without repeats or failures."""
    cases, seen = [], set()
    for case in corpus:
        if "text" in case and case_key(case) not in seen:
            seen.add(case_key(case))
            cases.append(named(case, sha256=sha256(case["text"])))
    return cases


def write_cases(cases, out):
    """Write cases as a JSON list with one case to a line."""
    lines = ",\n".join(json.dumps(case, ensure_ascii=False) for case in cases)
    out.write("[\n%s\n]\n" % lines)


def drift(cases, captured, out_dir=None, out=sys.stdout):
    """Report the captured cases whose hash is not the recorded one; return how many."""
    recorded = {case_key(case): case["sha256"] for case in cases}
    changed = 0
    for number, case in enumerate(captured):
        want = recorded.get(case_key(case))
        if "error" in case:
            status = "failed: " + case["error"]
        elif want is None:
            status = "not recorded"
        elif sha256(case["text"]) == want:
            continue
        else:
            status = "changed"
        changed += 1
        print("%s: %s" % (status, shown(case)), file=out)
        if out_dir and "text" in case:
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, "%04d.txt" % number), "w", encoding="utf-8") as f:
                f.write(case["text"])
    print("%d of %d cases changed" % (changed, len(captured)), file=out)
    return changed


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("capture", "drift"):
        command = commands.add_parser(name)
        command.add_argument("--claude", required=True, help="path of the claude binary to run")
        command.add_argument("--skill", required=True, help="the built-in's name, such as code-review")
        command.add_argument("--jobs", type=int, default=6, help="runs at a time")
        if name == "drift":
            command.add_argument("--out", metavar="DIR", help="write the changed texts here")
        command.add_argument("cases", nargs="+")
    command = commands.add_parser("compare")
    command.add_argument("render")
    command.add_argument("corpus", nargs="+")
    commands.add_parser("record").add_argument("corpus", nargs="+")
    options = parser.parse_args(argv)
    if options.command == "capture":
        corpus = run_cases(options.claude, options.skill, load(options.cases), options.jobs)
        json.dump(corpus, sys.stdout, indent=1, ensure_ascii=False)
    elif options.command == "compare":
        sys.exit(1 if compare(load_render(options.render), load(options.corpus)) else 0)
    elif options.command == "record":
        write_cases(record(load(options.corpus)), sys.stdout)
    else:
        cases = load(options.cases)
        captured = run_cases(options.claude, options.skill, cases, options.jobs)
        sys.exit(1 if drift(cases, captured, options.out) else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
