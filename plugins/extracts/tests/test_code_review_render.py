#!/usr/bin/env python3
"""The code-review skill's render.py prints what Claude Code's /code-review sends.

code_review_cases.json lists runs of the built-in /code-review in Claude Code
2.1.358: the arguments typed, what else the prompt depended on, and the
SHA-256 of the prompt it sent
(PROVENANCE.md in the plugin root says how they were captured). The first test
renders each one and compares hashes, so a change to render.py or to a file in
parts/ that alters any captured prompt fails here. The hashes stand in for the
prompts so that the text is kept once, in parts/.

The other tests cover what the cases cannot: reading the repository in the
current directory, and the command line.
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "code-review")

_spec = importlib.util.spec_from_file_location("render", os.path.join(SKILL, "render.py"))
render = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(render)

with open(os.path.join(HERE, "code_review_cases.json"), encoding="utf-8") as _f:
    CASES = json.load(_f)


def rendered(case):
    return render.render(case["arguments"].split(), **case["options"])


class CapturedPrompts(unittest.TestCase):
    def test_every_captured_prompt_is_reproduced(self):
        for case in CASES:
            with self.subTest(arguments=case["arguments"], options=case["options"]):
                digest = hashlib.sha256(rendered(case).encode("utf-8")).hexdigest()
                self.assertEqual(digest, case["sha256"])

    def test_no_fill_in_is_left_unfilled(self):
        for case in CASES:
            with self.subTest(arguments=case["arguments"], options=case["options"]):
                self.assertNotIn("{{", rendered(case))

    def test_every_part_is_used(self):
        with mock.patch.object(render, "part", wraps=render.part) as part:
            for case in CASES:
                rendered(case)
        used = {call.args[0] + ".md" for call in part.call_args_list}
        self.assertEqual(used, set(os.listdir(render.PARTS)))


class Arguments(unittest.TestCase):
    def test_stack_takes_two_branches_and_no_target(self):
        def stacked(arguments, layers):
            return "The change is a stack of" in render.render(arguments.split(), layers=layers)
        self.assertTrue(stacked("--stack", ["base", "one", "two"]))
        self.assertTrue(stacked("low --fix --stack", ["base", "one", "two"]))
        self.assertFalse(stacked("--stack", ["base", "one"]))
        self.assertFalse(stacked("--stack", None))
        self.assertFalse(stacked("", ["base", "one", "two"]))
        self.assertFalse(stacked("--stack a.py", ["base", "one", "two"]))
        self.assertEqual(render.render(["--stack"]), render.render([]))

    def test_stack_names_a_limit_for_each_branch_only_where_none_was_set(self):
        def names_it(arguments, **options):
            text = render.render(arguments.split(), layers=["base", "one", "two"], **options)
            return "counts for each branch on its own, up to 30 findings in all." in text
        for arguments in ("--stack", "--stack --max-findings default", "--stack --max-findings zzz"):
            with self.subTest(arguments=arguments):
                self.assertTrue(names_it(arguments))
        for arguments in ("--stack --max-findings 10", "--stack --max-findings 9",
                          "low --stack --max-findings 4", "--stack --max-findings all"):
            with self.subTest(arguments=arguments):
                self.assertFalse(names_it(arguments))
        self.assertFalse(names_it("--stack", last_max_findings=10))
        self.assertFalse(names_it("--stack --max-findings zzz", last_max_findings=10))
        self.assertTrue(names_it("--stack --max-findings default", last_max_findings=10))

    def test_stack_keeps_the_top_thirty_branches(self):
        layers = ["base"] + ["tip%02d" % number for number in range(1, 33)]
        text = render.render(["--stack"], layers=layers)
        self.assertIn("a stack of 30 branches", text)
        self.assertIn("1. `git diff base...tip03`\n2. `git diff tip03...tip04`", text)
        self.assertIn("30. `git diff tip31...tip32`\n", text)
        self.assertNotIn("tip02", text)
        self.assertIn("--points-at tip03 --points-at tip04", text)

    def test_one_layer_without_stack_or_target(self):
        def layer(arguments):
            text = render.render(arguments.split(), beneath=("below", "origin/main"),
                                 layers=["base", "below", "head"])
            return "Its diff is `git diff below...HEAD`" in text and "`git diff origin/main...below`" in text
        self.assertTrue(layer(""))
        self.assertTrue(layer("max --comment"))
        self.assertFalse(layer("--stack"))
        self.assertFalse(layer("a.py"))

    def test_flags_are_taken_out_of_the_target(self):
        typed = render.parse_arguments(
            "High --include-nits a.py --no-post --include-pre-existing --post b.py".split())
        self.assertEqual((typed.level, typed.target), ("high", "a.py b.py"))
        self.assertTrue(typed.nits and typed.pre_existing and typed.post and typed.no_post)
        self.assertFalse(typed.fix or typed.comment or typed.stack or typed.ultra)

    def test_a_flag_in_another_form_is_part_of_the_target(self):
        for word in ("--FIX", "--include-nits=1", "--stack=1", "-fix"):
            with self.subTest(word=word):
                typed = render.parse_arguments([word])
                self.assertEqual(typed.target, word)
                self.assertFalse(typed.fix or typed.nits or typed.stack)


class Model(unittest.TestCase):
    """hides_findings() against model names tried on Claude Code 2.1.358."""

    def test_models_whose_findings_are_hidden(self):
        for model in ("claude-fable-5-2", "claude-fable-5", "claude-fable-4-9", "claude-fable-6-0",
                      "claude-opus-5-5", "claude-opus-5-6", "claude-opus-5-7", "claude-opus-5-10",
                      "claude-opus-6", "claude-opus-6-0", "claude-opus-10-1", "claude-opus-55",
                      "claude-opus-5.6", "claude-opus-5-5-20261001", "claude-opus-5-5-fast",
                      "us.anthropic.claude-opus-5-6-v1:0", "anthropic/claude-opus-5-6",
                      "CLAUDE-OPUS-5-6"):
            with self.subTest(model=model):
                self.assertTrue(render.hides_findings(model))

    def test_models_whose_findings_are_not(self):
        for model in (None, "", "claude-opus-5-4", "claude-opus-5-0", "claude-opus-5",
                      "claude-opus-4-9", "claude-opus-4-8", "claude-opus-5-20270101",
                      "claude-3-opus-20240229", "claude-5-6-opus", "opus-5-6", "my-fable-proxy",
                      "claude-mythos-5-2", "mythos", "claude-sonnet-5-6", "claude-sonnet-6-0",
                      "claude-haiku-5-5", "gpt-5"):
            with self.subTest(model=model):
                self.assertFalse(render.hides_findings(model))


class OwnAddress(unittest.TestCase):
    """Which web addresses are inside the origin's repository, as Claude Code 2.1.358 had it."""

    def test_origins_it_reads(self):
        for origin, start in (
                ("https://github.com/a/b.git", "github.com/a/b/"),
                ("https://github.com/a/b", "github.com/a/b/"),
                ("http://user:token@GitHub.com/A/b.git/", "github.com/a/b/"),
                ("https://github.com:443/a/b.git", "github.com:443/a/b/"),
                ("https://www.github.com/a/b.git", "www.github.com/a/b/"),
                ("git@github.com:a/b.git", "github.com/a/b/"),
                ("ssh://git@github.com:22/a/b.git", "github.com/a/b/"),
                ("ssh://github.com/a/b.git", "github.com/a/b/"),
                ("git://github.com:9418/a/b.git", "github.com/a/b/"),
                ("https://github.com/a/b.git.git", "github.com/a/b.git/"),
                ("https://github.com/a/b.GIT", "github.com/a/b.git/"),
                ("https://ghe.example.com/a/b.git", "ghe.example.com/a/b/")):
            with self.subTest(origin=origin):
                self.assertEqual(render.own_address(origin, False), start)

    def test_origins_it_does_not_read(self):
        for origin in (None, "", "/srv/git/b.git", "github.com:a/b.git", "foo@github.com:a/b.git",
                       "git@github.com:/a/b.git", "git+ssh://git@github.com/a/b.git",
                       "https://github.com/a.git", "https://github.com/a//b.git",
                       "https://github.com/a/b/c.git", "https://gitlab.example.com/g/s/p.git"):
            with self.subTest(origin=origin):
                self.assertIsNone(render.own_address(origin, False))

    def test_a_gitlab_com_project_may_sit_in_groups(self):
        self.assertEqual(render.own_address("https://gitlab.com/g/s/p.git", True), "gitlab.com/g/s/p/")
        self.assertEqual(render.own_address("git@GitLab.com:g/s.git", True), "gitlab.com/g/s/")

    def test_review_md_stays_for_an_address_in_the_repository(self):
        def has_section(target, origin):
            text = render.render([target], review_md=("c0ffee", "REVIEW.md"), origin=origin)
            return "## REVIEW.md" in text
        origin = "git@github.com:a/b.git"
        for target in ("https://github.com/a/b/pull/3", "HTTP://GitHub.com/A/B/pull/3/files",
                       "https://github.com/a/b/issues/3", "https://github.com/a/b/"):
            with self.subTest(target=target):
                self.assertTrue(has_section(target, origin))
        for target in ("https://github.com/a/b", "https://github.com/a/bb/pull/3",
                       "https://github.com/x/y/pull/3", "https://www.github.com/a/b/pull/3",
                       "https://u@github.com/a/b/pull/3", "https://example.com/a/b/pull/3"):
            with self.subTest(target=target):
                self.assertFalse(has_section(target, origin))
        self.assertFalse(has_section("https://github.com/a/b/pull/3", None))


class Repository(unittest.TestCase):
    def setUp(self):
        # Keep the developer's git settings, such as commit signing, hooks or
        # rewritten URLs, out of the scratch repositories, and with them the
        # GIT_ variables a git hook sets, which name the hook's repository.
        kept = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        environment = mock.patch.dict(
            os.environ, {**kept, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
            clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.repo = os.path.join(self._dir.name, "repo")
        os.mkdir(self.repo)
        self._cwd = os.getcwd()
        self.addCleanup(os.chdir, self._cwd)
        os.chdir(self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit("a.txt", "a\n")

    def git(self, *args):
        return subprocess.run(
            ("git", "-c", "user.name=t", "-c", "user.email=t@example.com") + args,
            check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        with open(name, "w", encoding="utf-8") as f:
            f.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name)

    def with_default_branch(self):
        """Give the repository an origin whose default branch git knows."""
        origin = os.path.join(self._dir.name, "origin.git")
        self.git("clone", "-q", "--bare", self.repo, origin)
        self.git("remote", "add", "origin", origin)
        self.git("fetch", "-q", "origin")
        self.git("remote", "set-head", "origin", "main")

    def test_no_remote_and_no_review_md(self):
        self.assertEqual(render.inspect_repository(), (False, None))

    def test_gitlab_com_origin_over_https_and_ssh(self):
        for url in ("https://gitlab.com/a/b.git", "git@gitlab.com:a/b.git",
                    "https://user:token@gitlab.com/a/b.git", "ssh://gitlab.com/a/b.git",
                    "ssh://user@gitlab.com/a/b.git", "ssh://git@gitlab.com:22/a/b.git",
                    "https://gitlab.com:443/a/b.git", "git://gitlab.com/a/b.git",
                    "http://gitlab.com/a/b", "https://GitLab.com/a/b.git",
                    "https://www.gitlab.com/a/b.git", "git@GitLab.com:a/b.git",
                    "git@www.gitlab.com:a/b.git", "https://u@www.GITLAB.COM:8443/a/b"):
            with self.subTest(url=url):
                self.git("remote", "add", "origin", url)
                self.assertTrue(render.inspect_repository()[0])
                self.git("remote", "remove", "origin")

    def test_other_hosts_are_not_gitlab(self):
        for url in ("https://github.com/a/b.git", "https://gitlab.example.com/a/b.git",
                    "ssh://git@gitlab.corp.io:2222/a/b.git", "gl@gitlab.com:a/b.git",
                    "Git@gitlab.com:a/b.git", "gitlab.com:a/b.git", "HTTPS://gitlab.com/a/b.git",
                    "https://notgitlab.com/a/b.git", "https://gitlab.com.evil.com/a/b.git",
                    "ssh://git@gitlab.com:\u0662\u0662/a/b.git",
                    "https://gitlab.com:\u0664\u0664\u0663/a/b.git"):
            with self.subTest(url=url):
                self.git("remote", "add", "origin", url)
                self.assertFalse(render.inspect_repository()[0])
                self.git("remote", "remove", "origin")

    def test_origin_decides_over_another_remote(self):
        self.git("remote", "add", "upstream", "https://gitlab.com/a/b.git")
        self.assertTrue(render.inspect_repository()[0])
        self.git("remote", "add", "origin", "https://github.com/a/b.git")
        self.assertFalse(render.inspect_repository()[0])

    def test_origin_url_is_origins_or_else_the_first_remotes(self):
        self.assertIsNone(render.origin_url())
        self.git("remote", "add", "upstream", "https://github.com/u/p.git")
        self.assertEqual(render.origin_url(), "https://github.com/u/p.git")
        self.git("remote", "add", "origin", "git@github.com:a/b.git")
        self.assertEqual(render.origin_url(), "git@github.com:a/b.git")

    def branch(self, name, start=None):
        self.git("checkout", "-q", "-b", name, *([start] if start else []))
        self.commit(name + ".txt", name + "\n")
        return self.git("rev-parse", "HEAD")

    def stack(self, default="main"):
        """feat-a and feat-b on the default branch, feat-b checked out; returns the three tips."""
        return self.git("rev-parse", default), self.branch("feat-a"), self.branch("feat-b")

    def push_all(self, head="main"):
        origin = os.path.join(self._dir.name, "origin.git")
        self.git("clone", "-q", "--bare", self.repo, origin)
        self.git("remote", "add", "origin", origin)
        self.git("fetch", "-q", "origin")
        # A newer git sets origin/HEAD when it fetches; an older one leaves it unset.
        self.git("update-ref", "--no-deref", "-d", "refs/remotes/origin/HEAD")
        if head:
            self.git("remote", "set-head", "origin", head)

    def test_stack_layers_end_at_each_branch_between_the_default_branch_and_head(self):
        self.assertIsNone(render.stack_layers())
        main, a, b = self.stack()
        self.assertEqual(render.stack_layers(), [main, a, b])
        self.branch("feat-c")
        self.commit("more.txt", "feat-c's first commit now has no branch\n")
        top = self.git("rev-parse", "HEAD")
        self.git("branch", "twin", a)
        self.git("branch", "at-base", main)
        self.git("tag", "tagged", "feat-c~1")
        self.branch("side", a)
        self.git("checkout", "-q", "feat-c")
        self.assertEqual(render.stack_layers(), [main, a, b, top])
        self.git("checkout", "-q", "feat-a")
        self.assertEqual(render.stack_layers(), [main, a])

    def test_stack_layers_count_a_remote_branch_a_merged_one_and_a_detached_head(self):
        main, a, b = self.stack()
        self.push_all()
        self.git("branch", "-q", "-D", "feat-a")
        self.assertEqual(render.stack_layers(), [main, a, b])
        side = self.branch("side", main)
        self.git("checkout", "-q", "feat-b")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "side")
        merge = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach")
        self.commit("loose.txt", "loose\n")
        layers = render.stack_layers()
        self.assertEqual((layers[:2], set(layers[2:4]), layers[4:]),
                         ([main, a], {b, side}, [merge, self.git("rev-parse", "HEAD")]))

    def test_stack_starts_where_history_leaves_the_default_branch(self):
        main, a, b = self.stack()
        self.git("checkout", "-q", "main")
        self.commit("later.txt", "main moved on\n")
        self.git("checkout", "-q", "feat-b")
        self.assertEqual(render.stack_layers(), [main, a, b])
        self.push_all()
        self.git("branch", "-q", "-f", "main", main)
        self.assertEqual(render.stack_layers(), [main, a, b])
        self.git("branch", "-q", "-f", "main", a)
        self.assertEqual(render.stack_layers(), [a, b])
        self.git("update-ref", "refs/remotes/origin/main", b + "~0")
        self.assertIsNone(render.stack_layers())

    def test_default_branch(self):
        def found():
            return render.default_branch(True)[0], render.default_branch(False)[0]
        self.assertEqual(found(), ("main", "main"))
        self.git("branch", "-m", "main", "master")
        self.assertEqual(found(), ("master", None))
        self.git("branch", "-m", "master", "trunk")
        self.assertEqual(found(), (None, None))
        self.git("branch", "-m", "trunk", "master")
        self.push_all(head=None)
        self.assertEqual(found(), ("origin/master", "origin/master"))
        self.git("branch", "main")
        self.git("push", "-q", "origin", "main")
        self.assertEqual(found(), ("origin/main", "origin/main"))
        self.git("remote", "set-head", "origin", "master")
        self.assertEqual(found(), ("origin/master", "origin/master"))
        self.assertEqual(render.default_branch(True)[1],
                         ["refs/remotes/origin/master", "refs/heads/master"])
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
        self.assertEqual(found(), ("origin/main", "origin/main"))
        self.git("tag", "origin/main")
        self.assertEqual(render.default_branch(True),
                         ("origin/main", ["refs/remotes/origin/main", "refs/heads/main"]))
        self.git("remote", "rename", "origin", "upstream")
        self.assertEqual(found(), ("main", "main"))

    def test_git_town_names_the_branch_beneath(self):
        main, a, b = self.stack()
        self.assertIsNone(render.branch_beneath())
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        self.assertEqual(render.branch_beneath(), (a, "main"))
        self.git("branch", "twin")
        self.git("branch", "between", "feat-b~0")
        self.assertEqual(render.branch_beneath(), (a, "main"))
        for parent in ("main", "missing", "feat-b"):
            with self.subTest(parent=parent):
                self.git("config", "git-town-branch.feat-b.parent", parent)
                self.assertIsNone(render.branch_beneath())
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        self.git("checkout", "-q", "--detach")
        self.assertIsNone(render.branch_beneath())
        self.git("checkout", "-q", "feat-a")
        self.commit("moved.txt", "the branch beneath moved on\n")
        self.git("checkout", "-q", "feat-b")
        self.assertIsNone(render.branch_beneath())

    def test_tags_named_as_the_branches_change_nothing(self):
        main, a, b = self.stack()
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        self.git("tag", "feat-b", main)
        self.git("tag", "feat-a", main)
        self.assertEqual(render.branch_beneath(), (a, "main"))
        self.git("config", "--unset", "git-town-branch.feat-b.parent")
        self.git("update-ref", "refs/branch-metadata/feat-b", main)
        self.assertEqual(render.branch_beneath(), (a, "main"))
        self.assertEqual(render.stack_layers(), [main, a, b])

    def test_git_town_parent_on_origin_and_the_default_branch_there(self):
        main, a, b = self.stack()
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        self.push_all()
        self.assertEqual(render.branch_beneath(), (a, "origin/main"))
        self.git("branch", "-q", "-D", "feat-a")
        self.assertEqual(render.branch_beneath(), (a, "origin/main"))

    def test_graphite_makes_the_nearest_branch_the_one_beneath(self):
        main, a, b = self.stack()
        c = self.branch("feat-c")
        for mark in ("record", "repository"):
            with self.subTest(mark=mark):
                if mark == "record":
                    self.git("update-ref", "refs/branch-metadata/feat-c", main)
                else:
                    self.git("update-ref", "-d", "refs/branch-metadata/feat-c")
                    with open(os.path.join(".git", ".graphite_repo_config"), "w") as f:
                        f.write("{}")
                self.assertEqual(render.branch_beneath(), (b, "main"))
        self.git("config", "git-town-branch.feat-c.parent", "feat-a")
        self.assertEqual(render.branch_beneath(), (a, "main"))
        self.git("config", "git-town-branch.feat-c.parent", "missing")
        self.assertIsNone(render.branch_beneath())
        self.git("config", "--unset", "git-town-branch.feat-c.parent")
        self.git("branch", "twin")
        self.assertIsNone(render.branch_beneath())
        self.git("branch", "-q", "-D", "twin")
        self.push_all()
        self.assertEqual(render.branch_beneath(), (b, "origin/main"))
        self.git("branch", "-q", "-D", "feat-b")
        self.assertIsNone(render.branch_beneath())
        self.git("checkout", "-q", "feat-a")
        self.assertIsNone(render.branch_beneath())

    def test_no_branch_beneath_where_only_a_local_master_is_the_default(self):
        self.git("branch", "-m", "main", "master")
        self.stack("master")
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        self.assertIsNone(render.branch_beneath())
        self.assertEqual(len(render.stack_layers()), 3)

    def test_the_command_line_reads_the_stack(self):
        main, a, b = self.stack()
        self.git("config", "git-town-branch.feat-b.parent", "feat-a")
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            render.main(["--", "--stack"])
        self.assertEqual(out.getvalue(), render.render(["--stack"], layers=[main, a, b]))
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            render.main([])
        self.assertEqual(out.getvalue(), render.render([], beneath=(a, "main")))

    def test_review_md_on_the_default_branch_is_followed(self):
        self.commit("ReView.md", "rules\n")
        self.with_default_branch()
        commit = self.git("rev-parse", "origin/HEAD")
        self.assertEqual(render.inspect_repository(), (False, (commit, "ReView.md")))

    def test_review_md_off_the_default_branch_is_left_out(self):
        self.with_default_branch()
        self.commit("REVIEW.md", "rules\n")
        self.assertEqual(render.inspect_repository(), (False, None))

    def test_review_md_below_the_root_is_left_out(self):
        os.mkdir(".github")
        self.commit(os.path.join(".github", "REVIEW.md"), "rules\n")
        self.with_default_branch()
        self.assertEqual(render.inspect_repository(), (False, None))

    def test_review_md_is_read_from_the_root_in_a_subdirectory(self):
        os.mkdir("sub")
        self.commit(os.path.join("sub", "review.md"), "rules\n")
        self.commit("REVIEW.md", "rules\n")
        self.with_default_branch()
        os.chdir("sub")
        self.assertEqual(render.inspect_repository()[1][1], "REVIEW.md")

    def test_review_md_in_a_subdirectory_only_is_left_out(self):
        os.mkdir("sub")
        self.commit(os.path.join("sub", "REVIEW.md"), "rules\n")
        os.chdir("sub")
        self.assertEqual(render.inspect_repository(), (False, None))
        self.with_default_branch()
        self.assertEqual(render.inspect_repository(), (False, None))

    def test_committed_review_md_without_a_known_default_branch(self):
        self.commit("REVIEW.md", "rules\n")
        self.assertEqual(render.inspect_repository(), (False, "not followed"))

    def test_untracked_review_md_without_a_known_default_branch(self):
        with open("REVIEW.md", "w", encoding="utf-8") as f:
            f.write("rules\n")
        self.assertEqual(render.inspect_repository(), (False, None))

    def test_outside_a_repository(self):
        os.chdir(self._dir.name)
        self.assertEqual(render.inspect_repository(), (False, None))


class CommandLine(unittest.TestCase):
    def run_main(self, *argv, effort=None):
        out = io.StringIO()
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(out):
            os.environ.pop("CLAUDE_EFFORT", None)
            if effort:
                os.environ["CLAUDE_EFFORT"] = effort
            render.main(list(argv))
        return out.getvalue()

    def test_arguments_as_one_string_or_several(self):
        want = render.render(["low", "--fix", "a.py"])
        self.assertEqual(self.run_main("--no-git", "--", "low --fix a.py"), want)
        self.assertEqual(self.run_main("--no-git", "--", "low", "--fix", "a.py"), want)

    def test_options(self):
        self.assertEqual(
            self.run_main("--no-git", "--no-agent", "--session-effort=xhigh"),
            render.render([], agent=False, session_effort="xhigh"))

    def test_model(self):
        self.assertEqual(self.run_main("--no-git", "--model=claude-opus-5-6", "--", "--fix"),
                         render.render(["--fix"], model="claude-opus-5-6"))
        self.assertNotEqual(self.run_main("--no-git", "--model=claude-opus-5-6"),
                            self.run_main("--no-git", "--model=claude-sonnet-5-6"))
        self.assertEqual(self.run_main("--no-git"), self.run_main("--no-git", "--model=claude-sonnet-5-6"))

    def test_stack_without_a_repository_is_an_ordinary_review(self):
        self.assertEqual(self.run_main("--no-git", "--", "--stack"), render.render([]))

    def test_session_effort_only_from_the_option(self):
        self.assertEqual(self.run_main("--no-git", "--session-effort=low"),
                         render.render([], session_effort="low"))
        self.assertEqual(self.run_main("--no-git", effort="low"), render.render([]))
        self.assertEqual(self.run_main("--no-git", "--session-effort="), render.render([]))


if __name__ == "__main__":
    unittest.main()
