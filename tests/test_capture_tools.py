#!/usr/bin/env python3
"""tools/capture: the stub API, the scratch repository and the case bookkeeping.

None of these tests runs Claude Code. MAINTAINING.md says how the tools are
used against it.
"""

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools", "capture"))
import capture  # noqa: E402
import cases  # noqa: E402
import in_repository  # noqa: E402
import stub_api  # noqa: E402


class StubApi(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.out = stub_api.pathlib.Path(self._dir.name)
        self.server = stub_api.serve(out=self.out, reply="hello")
        stub_api.start(self.server)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def post(self, path, body):
        request = urllib.request.Request(
            self.url + path, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.headers["Content-Type"], response.read().decode()

    def test_a_streamed_request_gets_the_reply_as_events(self):
        kind, text = self.post("/v1/messages?beta=true", {"model": "m", "stream": True})
        self.assertEqual(kind, "text/event-stream")
        self.assertIn('"text": "hello"', text)
        self.assertTrue(text.rstrip().endswith('data: {"type": "message_stop"}'))

    def test_an_unstreamed_request_gets_the_reply_as_a_message(self):
        kind, text = self.post("/v1/messages", {"model": "m"})
        self.assertEqual(kind, "application/json")
        message = json.loads(text)
        self.assertEqual(message["content"], [{"type": "text", "text": "hello"}])
        self.assertEqual(message["model"], "m")

    def test_requests_are_kept_in_order_and_written_out(self):
        self.post("/v1/messages", {"model": "a"})
        self.post("/v1/messages/count_tokens", {"model": "b"})
        with self.assertRaises(urllib.error.HTTPError):
            self.post("/v1/other", {})
        self.assertEqual([r["body"].get("model") for r in self.server.requests], ["a", "b", None])
        self.assertEqual([stub_api.is_messages(r) for r in self.server.requests], [True, False, False])
        self.assertEqual(sorted(os.listdir(self.out)), ["00001.json", "00002.json", "00003.json"])
        with open(self.out / "00001.json", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["body"], {"model": "a"})


class ScratchRepository(unittest.TestCase):
    def make(self, **options):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        return capture.make_repository(root.name, **options)

    def test_one_commit_and_one_uncommitted_change(self):
        repo, commit = self.make()
        self.assertIsNone(commit)
        self.assertEqual(capture.git(repo, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(capture.git(repo, "status", "--short"), "M a.py")
        self.assertEqual(capture.git(repo, "remote"), "")

    def test_the_same_repository_has_the_same_commit_everywhere(self):
        first, second = self.make(review_md="REVIEW.md"), self.make(review_md="REVIEW.md")
        self.assertEqual(first[1], second[1])
        self.assertEqual(first[1], "81d988fc9dc41b427b1aa08f860612cc246dd7ca")
        self.assertNotEqual(first[1], self.make(review_md="review.md")[1])

    def test_review_md_on_the_default_branch(self):
        repo, commit = self.make(review_md="ReView.md")
        self.assertEqual(capture.git(repo, "rev-parse", "refs/remotes/origin/HEAD"), commit)
        self.assertIn("ReView.md", capture.git(repo, "ls-tree", "--name-only", commit))

    def test_review_md_not_followed_has_no_default_branch(self):
        repo, commit = self.make(review_md="not followed")
        self.assertIsNone(commit)
        self.assertIn("REVIEW.md", capture.git(repo, "ls-tree", "--name-only", "HEAD"))
        self.assertEqual(capture.git(repo, "remote"), "")

    def test_gitlab_origin(self):
        repo, _ = self.make(gitlab=True)
        self.assertEqual(capture.git(repo, "remote", "get-url", "origin"), "https://gitlab.com/a/b.git")

    def test_gitlab_origin_with_review_md_on_the_default_branch(self):
        repo, commit = self.make(gitlab=True, review_md="REVIEW.md")
        self.assertEqual(capture.git(repo, "remote", "get-url", "origin"), "https://gitlab.com/a/b.git")
        self.assertEqual(capture.git(repo, "rev-parse", "refs/remotes/origin/HEAD"), commit)

    def test_an_origin_url_with_and_without_a_default_branch(self):
        url = "git@github.com:a/b.git"
        repo, commit = self.make(origin=url, review_md="REVIEW.md")
        self.assertEqual(capture.git(repo, "remote", "get-url", "origin"), url)
        self.assertEqual(capture.git(repo, "rev-parse", "refs/remotes/origin/HEAD"), commit)
        repo, commit = self.make(origin=url, review_md="not followed")
        self.assertEqual(capture.git(repo, "remote", "get-url", "origin"), url)
        self.assertIsNone(commit)

    def test_a_stack_of_three_branches_recorded_in_each_way(self):
        tips = None
        for stack in capture.STACKS:
            with self.subTest(stack=stack):
                repo, _ = self.make(stack=stack)
                self.assertEqual(capture.git(repo, "symbolic-ref", "--short", "HEAD"), "b3")
                self.assertEqual(capture.git(repo, "rev-list", "--count", "main..b3"), "3")
                self.assertEqual(capture.git(repo, "status", "--short"), "M a.py")
                now = capture.git(repo, "rev-parse", "main", "b1", "b2", "b3")
                tips = tips or now
                self.assertEqual(now, tips)
                settings = capture.git(repo, "config", "--local", "--list").splitlines()
                marks = ("\n".join(line for line in settings if line.startswith("git-town-branch")),
                         capture.git(repo, "for-each-ref", "--format=%(refname)", "refs/branch-metadata"),
                         os.path.exists(os.path.join(repo, ".git", ".graphite_repo_config")))
                self.assertEqual(marks, {
                    "plain": ("", "", False),
                    "git-town": ("git-town-branch.b1.parent=main\ngit-town-branch.b2.parent=b1\n"
                                 "git-town-branch.b3.parent=b2", "", False),
                    "graphite": ("", "refs/branch-metadata/b3", False),
                    "graphite-repo": ("", "", True)}[stack])

    def test_an_unknown_kind_of_stack_is_refused(self):
        with self.assertRaisesRegex(ValueError, "gittown"):
            self.make(stack="gittown")

    def test_a_case_may_name_a_stacks_commits_by_their_branches(self):
        case = {"arguments": "", "stack": "plain",
                "options": {"layers": ["main", "b1", "0123"], "beneath": ["b2", "main"]}}
        with mock.patch.object(capture, "run_in_scratch", return_value=(
                [{"body": {"messages": [{"content": "text"}]}}], "", None, {"main": "m", "b1": "1", "b2": "2"})) as run:
            ran = cases.run_case("claude", "x", case)
        self.assertEqual(run.call_args.kwargs["stack"], "plain")
        self.assertEqual(ran, {"arguments": "", "stack": "plain", "text": "text",
                               "options": {"layers": ["m", "1", "0123"], "beneath": ["2", "main"]}})
        self.assertEqual(cases.record([ran])[0]["stack"], "plain")
        self.assertNotEqual(cases.case_key(ran), cases.case_key({**ran, "stack": "git-town"}))

    def test_the_callers_git_variables_and_default_format_are_left_out(self):
        with tempfile.TemporaryDirectory() as elsewhere, mock.patch.dict(os.environ, {
                "GIT_DIR": elsewhere, "GIT_INDEX_FILE": os.path.join(elsewhere, "index"),
                "GIT_DEFAULT_HASH": "sha256"}):
            _, commit = self.make(review_md="REVIEW.md")
            self.assertEqual(os.listdir(elsewhere), [])
        self.assertEqual(commit, "81d988fc9dc41b427b1aa08f860612cc246dd7ca")


class StandIn:
    """Puts a stand-in for claude, which makes one request and prints the reply, at bin/claude."""

    CLAUDE = """#!%s
import json, os, sys, urllib.request
if "--silent" in sys.argv:
    sys.exit(0)
said = " ".join(sys.argv[1:])
settings = os.path.join(os.environ["HOME"], ".claude.json")
if os.path.exists(settings):
    said += " with " + open(settings).read()
body = {"model": "m", "messages": [{"role": "user", "content": said}]}
request = urllib.request.Request(
    os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", data=json.dumps(body).encode())
print(json.load(urllib.request.urlopen(request))["content"][0]["text"])
sys.exit(3 if "--fail" in sys.argv else 0)
""" % sys.executable

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self._dir.name)
        os.mkdir("bin")
        with open("bin/claude", "w", encoding="utf-8") as f:
            f.write(self.CLAUDE)
        os.chmod("bin/claude", 0o755)


class Run(StandIn, unittest.TestCase):
    """capture.run() with the stand-in for claude."""

    def test_a_relative_path_to_claude_runs_in_the_scratch_repository(self):
        requests, printed, commit, branches = capture.run_in_scratch(
            "bin/claude", "/x y", review_md="REVIEW.md", agent=False, model="m2", reply="pong")
        self.assertEqual(branches, {"main": commit})
        self.assertEqual(capture.skill_text(requests[-1]), "--disallowedTools=Agent --model m2 -p /x y")
        self.assertEqual(printed, "pong\n")
        self.assertEqual(commit, "81d988fc9dc41b427b1aa08f860612cc246dd7ca")

    def test_a_run_without_a_request_or_with_a_failure_raises(self):
        with self.assertRaisesRegex(RuntimeError, "made no request"):
            capture.run_in_scratch("bin/claude", "--silent")
        with self.assertRaisesRegex(RuntimeError, "exited with 3"):
            capture.run_in_scratch("bin/claude", "--fail", dump="dump")
        self.assertEqual(os.listdir("dump"), ["00001.json"])

    def test_a_case_that_cannot_run_is_returned_with_its_error(self):
        case = {"arguments": "a", "options": {"model": "m"}}
        self.assertIn("No such file", cases.run_case("bin/missing", "x", case)["error"])
        self.assertEqual(cases.run_case("bin/claude", "x", case),
                         {"arguments": "a", "options": {"model": "m"}, "text": "--model m -p /x a"})


    def test_what_was_typed_last_is_in_claudes_settings_when_it_starts(self):
        self.assertEqual(capture.remembered(), {})
        self.assertEqual(capture.remembered("low", "all"),
                         {"codeReviewLastEffort": "low", "codeReviewLastMaxFindings": "all"})
        case = {"arguments": "", "options": {"last_level": "xhigh", "last_max_findings": 3}}
        self.assertEqual(
            cases.run_case("bin/claude", "x", case)["text"],
            '-p /x with {"codeReviewLastEffort": "xhigh", "codeReviewLastMaxFindings": 3}')
        case = {"arguments": "", "options": {"last_level": None, "last_max_findings": None}}
        self.assertEqual(cases.run_case("bin/claude", "x", case)["text"], "-p /x")


class InRepository(StandIn, unittest.TestCase):
    """in_repository.py with the stand-in for claude, and renderers that echo their arguments."""

    RENDER = "import sys\nprint('--model', sys.argv[1].split('=')[1], '-p /x', *sys.argv[3:], end='')\n"

    def setUp(self):
        super().setUp()
        for name, text in (("same.py", self.RENDER), ("other.py", self.RENDER.replace("/x", "/y")),
                           ("broken.py", "import sys\nsys.exit('no')\n")):
            with open(name, "w", encoding="utf-8") as f:
                f.write(text)

    def test_steps_are_run_in_the_scratch_repository(self):
        with tempfile.TemporaryDirectory() as root:
            repo = in_repository.build(root, [["checkout", "-q", "-b", "feat"],
                                              ["sh", "echo x > x.txt && git add -A && git commit -q -m x"]],
                                       origin="git@github.com:a/b.git")
            self.assertEqual(capture.git(repo, "log", "--format=%s", "main..feat"), "x")
            self.assertEqual(capture.git(repo, "remote", "get-url", "origin"), "git@github.com:a/b.git")
            commit = capture.git(repo, "rev-parse", "main")
            self.assertEqual(in_repository.by_branch(repo, "from %s on" % commit), "from <main> on")

    def test_a_renderer_is_compared_with_what_claude_sends_there(self):
        run = {"setup": "s", "arguments": "a b", "model": "m"}
        self.assertEqual(in_repository.differences("bin/claude", "same.py", "x", run, []), "")
        self.assertIn("+--model m -p /x a b",
                      in_repository.differences("bin/claude", "other.py", "x", run, []))
        self.assertIn("the renderer failed: no",
                      in_repository.differences("bin/claude", "broken.py", "x", run, []))
        self.assertIn("failed: ", in_repository.differences("bin/missing", "same.py", "x", run, []))
        self.assertIn("failed: ", in_repository.differences("bin/claude", "same.py", "x", run, [["no-such"]]))

    def test_the_command_counts_the_runs_that_differ(self):
        with open("runs.json", "w", encoding="utf-8") as f:
            json.dump({"setups": {"s": []}, "runs": [{"setup": "s", "arguments": "a", "model": "m"},
                                                     {"setup": "s", "arguments": "b", "model": "m"}]}, f)
        for render, count, status in (("same.py", "0 of 2 runs differ", 0), ("other.py", "2 of 2 runs differ", 1)):
            out = io.StringIO()
            with mock.patch("sys.stdout", out), self.assertRaises(SystemExit) as exit_:
                in_repository.main(["--claude", "bin/claude", "--render", render, "--skill", "x", "runs.json"])
            self.assertIn(count, out.getvalue())
            self.assertEqual(exit_.exception.code, status)


class SkillText(unittest.TestCase):
    def test_the_last_text_block_of_the_first_message(self):
        request = {"body": {"messages": [
            {"role": "user", "content": [{"type": "text", "text": "reminder"},
                                         {"type": "text", "text": "the skill"}]},
            {"role": "user", "content": "later"}]}}
        self.assertEqual(capture.skill_text(request), "the skill")

    def test_a_message_that_is_one_string(self):
        self.assertEqual(capture.skill_text({"body": {"messages": [{"content": "all"}]}}), "all")


def render(words, loud=False):
    return " ".join(words).upper() if loud else " ".join(words)


class Cases(unittest.TestCase):
    CORPUS = [
        {"arguments": "a b", "options": {}, "text": "a b"},
        {"arguments": "a b", "options": {"loud": True}, "text": "A B"},
        {"arguments": "c", "options": {}, "text": "see"},
        {"arguments": "c", "options": {}, "text": "see"},
        {"arguments": "d", "options": {}, "error": "boom"},
    ]

    def test_compare_counts_and_groups_the_differences(self):
        out = io.StringIO()
        self.assertEqual(cases.compare(render, self.CORPUS, out), 3)
        report = out.getvalue()
        self.assertIn("2 of 5 reproduced", report)
        self.assertIn("== 2 cases, such as 'c' {}", report)
        self.assertIn("-c\n+see", report)
        self.assertIn("capture failed: boom", report)

    def test_record_hashes_each_distinct_capture(self):
        recorded = cases.record(self.CORPUS)
        self.assertEqual([c["arguments"] for c in recorded], ["a b", "a b", "c"])
        self.assertEqual(recorded[0]["sha256"], cases.sha256("a b"))
        self.assertNotIn("text", recorded[0])

    def test_written_cases_read_back(self):
        out = io.StringIO()
        recorded = cases.record(self.CORPUS)
        cases.write_cases(recorded, out)
        self.assertEqual(json.loads(out.getvalue()), recorded)
        self.assertEqual(len(out.getvalue().splitlines()), len(recorded) + 2)

    def test_drift_reports_what_changed_failed_or_is_new(self):
        recorded = cases.record(self.CORPUS)
        captured = [
            {"arguments": "a b", "options": {}, "text": "a b"},
            {"arguments": "a b", "options": {"loud": True}, "text": "A B!"},
            {"arguments": "c", "options": {}, "error": "boom"},
            {"arguments": "e", "options": {}, "text": "e"},
        ]
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(cases.drift(recorded, captured, directory, out), 3)
            self.assertEqual(sorted(os.listdir(directory)), ["0001.txt", "0003.txt"])
        report = out.getvalue()
        self.assertIn("changed: 'a b' {\"loud\": true}", report)
        stacked = {"arguments": "", "options": {}, "stack": "graphite"}
        out = io.StringIO()
        cases.drift([{**stacked, "sha256": "0"}], [{**stacked, "text": "t"}], out=out)
        self.assertIn("changed: '' {} in a graphite stack", out.getvalue())
        self.assertIn("failed: boom: 'c' {}", report)
        self.assertIn("not recorded: 'e' {}", report)
        self.assertIn("3 of 4 cases changed", report)


if __name__ == "__main__":
    unittest.main()
