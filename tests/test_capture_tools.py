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
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools", "capture"))
import capture  # noqa: E402
import cases  # noqa: E402
import stub_api  # noqa: E402


class StubApi(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.out = stub_api.pathlib.Path(self._dir.name)
        self.server = stub_api.serve(out=self.out, reply="hello")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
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
        recorded = cases.record(self.CORPUS) + [
            {"arguments": "", "options": {"last_level": "low"}, "sha256": "0"}]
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
        self.assertIn("failed: boom: 'c' {}", report)
        self.assertIn("not recorded: 'e' {}", report)
        self.assertIn("3 of 4 cases changed; skipped as interactive: 1", report)

    def test_interactive_cases_are_the_ones_with_a_remembered_value(self):
        self.assertTrue(cases.interactive({"options": {"last_level": "low"}}))
        self.assertTrue(cases.interactive({"options": {"last_max_findings": 3}}))
        self.assertFalse(cases.interactive({"options": {"last_level": None, "agent": False}}))


if __name__ == "__main__":
    unittest.main()
