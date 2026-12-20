#!/usr/bin/env python3
"""Checks .claude/orchestrate.json.

Runs the orchestrate plugin's check_config.py, fetched at the commit
.claude/ersatz-tools pins, over the file; that case skips when the fetch
fails, except in CI. Also checks the file against this repository's workflows.

Standard library only: a workflow's job names are read with regular expressions,
not by parsing the YAML, so the tests need no package installed.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / ".claude" / "orchestrate.json"
MARKETPLACE = ROOT / ".claude" / "ersatz-tools" / ".claude-plugin" / "marketplace.json"
WORKFLOWS = ROOT / ".github" / "workflows"
MERGE_GATE = "Administrative merge holds (not failure)"
GIT_TIMEOUT_SECONDS = 120


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def check_names(text):
    """The check names the jobs of workflow *text* report to GitHub.

    A job reports its `name:` where one is set and its id otherwise. A name
    that interpolates one `matrix.<key>` is expanded once per `- <key>: value`
    entry of the job's `matrix: include:` list; any other expression in a name
    is refused, since this reading cannot evaluate it.
    """
    jobs = text.split("\njobs:\n", 1)[1]
    names = []
    for match in re.finditer(r"^  ([\w-]+):\n((?:(?:    .*)?\n)*)", jobs + "\n", re.M):
        job, body = match.groups()
        named = re.search(r"^    name: (.+)$", body, re.M)
        name = named.group(1).strip() if named else job
        expression = re.fullmatch(r"(.*)\$\{\{ matrix\.([\w-]+) \}\}(.*)", name)
        if expression:
            before, key, after = expression.groups()
            values = re.findall(r"^ +- %s: (\S+)$" % re.escape(key), body, re.M)
        else:
            before, after, values = name, "", [""]
        if "${{" in before + after or not values:
            raise AssertionError("cannot expand the check name %r of job %s" % (name, job))
        names.extend(before + value + after for value in values)
    if not names:
        raise AssertionError("no jobs found")
    return names


def workflow_check_names() -> set:
    """Return every job's check name across the workflows."""
    names = set()
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        names.update(check_names(path.read_text(encoding="utf-8")))
    return names


class FetchFailed(Exception):
    """The pinned commit could not be fetched."""


def pinned_check_config(directory: str) -> str:
    """Return check_config.py at the commit the marketplace pins for orchestrate."""
    marketplace = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    [source] = [p["source"] for p in marketplace["plugins"] if p["name"] == "orchestrate"]
    url = "https://github.com/%s.git" % source["url"]
    git = shutil.which("git")
    git_dir = os.path.join(directory, "pinned.git")

    def run(*args: str) -> str:
        # --git-dir, so an inherited GIT_DIR cannot redirect it.
        return subprocess.run(
            [git, "--git-dir", git_dir, *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout

    try:
        if git is None:
            raise FileNotFoundError("git is not on PATH")
        run("init", "-q", "--bare", git_dir)
        run("fetch", "-q", "--depth", "1", url, source["sha"])
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        detail = getattr(error, "stderr", None) or error
        raise FetchFailed(f"could not fetch {url} at {source['sha']}: {detail}") from error
    # A missing file fails the test rather than skipping it.
    return run("show", f"FETCH_HEAD:{source['path']}/scripts/check_config.py")


class TestCommittedConfig(unittest.TestCase):
    def test_check_config_accepts_it_without_warnings(self):
        with tempfile.TemporaryDirectory() as directory:
            try:
                script = pinned_check_config(directory)
            except FetchFailed as error:
                if os.environ.get("CI"):
                    self.fail(str(error))
                self.skipTest(str(error))
            check = os.path.join(directory, "check_config.py")
            with open(check, "w", encoding="utf-8") as handle:
                handle.write(script)
            completed = subprocess.run(
                [sys.executable, check, str(CONFIG)], capture_output=True, text=True, check=False
            )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertNotIn("warning:", completed.stdout)

    def test_every_named_check_is_a_workflow_job(self):
        missing = sorted(set(load_config()["named_checks"]) - workflow_check_names())
        self.assertEqual(missing, [], "named checks no workflow job produces")

    def test_the_merge_gate_is_ignored_and_not_a_named_check(self):
        config = load_config()
        self.assertIn(MERGE_GATE, workflow_check_names())
        self.assertNotIn(MERGE_GATE, config["named_checks"])
        self.assertIsNotNone(re.search(config["ignored_check_regex"], MERGE_GATE))

    def test_the_repository_is_this_one(self):
        self.assertEqual(load_config()["repository"], "aunger/ersatz")


class TestCheckNames(unittest.TestCase):
    def test_job_without_a_name_reports_its_id(self):
        self.assertEqual(check_names("on: push\njobs:\n  build:\n    runs-on: x\n"), ["build"])

    def test_name_overrides_the_id(self):
        text = "on: push\njobs:\n  build:\n    name: Build it\n    runs-on: x\n"
        self.assertEqual(check_names(text), ["Build it"])

    def test_matrix_include_expands_the_name(self):
        text = (
            "on: push\n"
            "jobs:\n"
            "  analyze:\n"
            "    name: Analyze (${{ matrix.language }})\n"
            "    strategy:\n"
            "      matrix:\n"
            "        include:\n"
            "          - language: actions\n"
            "          - language: python\n"
        )
        self.assertEqual(check_names(text), ["Analyze (actions)", "Analyze (python)"])

    def test_an_expression_it_cannot_evaluate_is_refused(self):
        with self.assertRaises(AssertionError):
            check_names("on: push\njobs:\n  a:\n    name: ${{ github.ref }}\n    runs-on: x\n")


if __name__ == "__main__":
    unittest.main()
