#!/usr/bin/env python3
"""The label tables the workflows pass to vcs-automation's actions agree.

Several of aunger/vcs-automation's label actions read the same table, and each
workflow passes its own copy as a `with:` input (vcs-automation's README,
"Label actions"), but for snooze-issues.yml, which takes the defaults of
vcs-automation's reusable workflow. These tests fail when two copies differ,
when a plugin in .claude-plugin/marketplace.json has no "plugin: <name>"
any-file rule in label-by-files.yml, when the any-file labels of
label-by-files.yml are not kept out of the other tables, when the orchestrate
label protocol's labels are not where vcs-automation's README section "The
merge gate and orchestrate's labels" puts them, or when the vcs-automation pins
differ. Adapted from aunger/dot-and-tilde's
tests/test_workflow_tables.py; tests/test_orchestrate_config.py checks
.claude/orchestrate.json.

Standard library only: a table is read as the JSON of a `key: |` block scalar,
the one form these workflows write their tables in, rather than by parsing the
YAML. Only the block of the key a test asks for is parsed, so other block
scalars, such as `run: |` steps, need not be JSON.
"""

import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
MARKETPLACE = os.path.join(ROOT, ".claude-plugin", "marketplace.json")

PROTOCOL_LABELS = {
    "orchestrate",
    "orchestrating",
    "verification needed",
    "verified",
    "changes requested",
    "changes done",
}
BLOCKING_LABELS = {"orchestrating", "verification needed", "changes requested", "changes done"}
PROTOCOL_SETS = [
    {"orchestrate", "orchestrating"},
    {"verification needed", "verified"},
    {"changes requested", "changes done"},
]
PROTOCOL_PREFIXES = {"model-author-", "model-reviewer-", "effort-author-", "effort-reviewer-"}
# The default snooze ladder of vcs-automation's reusable snooze workflow, which
# snooze-issues.yml calls without overriding it. It is not in this repository's
# files, so this copy is what the merge gate's sets are checked against; a
# vcs-automation release that changes it says so.
SNOOZE_LADDER = {
    "snooze 3 days",
    "snooze 7 days",
    "snooze 14 days",
    "snooze 30 days",
    "snooze 90 days",
    "snooze 180 days",
}


def read(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        return handle.read()


def table(name, key):
    """Parse the `key: |` block scalar in workflow *name* as JSON."""
    return parse_table(read(name), name, key)


def parse_table(text, name, key):
    """Parse the `key: |` block scalar in *text*, the workflow *name*, as JSON.

    Only *key*'s block is parsed; a block scalar under any other key, such as
    a `run: |` step, is skipped over.
    """
    lines = text.splitlines()
    bodies = []
    i = 0
    while i < len(lines):
        # A key may start a sequence entry (`- run: |`); its block is then
        # indented past the key's column, which the `- ` counts toward.
        match = re.fullmatch(r"( *(?:- +)*)([\w-]+): \|", lines[i])
        i += 1
        if not match:
            continue
        indent = len(match.group(1))
        body = []
        while i < len(lines) and (
            not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip(" ")) > indent
        ):
            body.append(lines[i])
            i += 1
        if match.group(2) == key:
            bodies.append(body)
    if not bodies:
        raise AssertionError("%s passes no %s block" % (name, key))
    if len(bodies) > 1:
        raise AssertionError("%s passes %s twice" % (name, key))
    try:
        return json.loads("\n".join(bodies[0]))
    except ValueError as error:
        raise AssertionError("%s: %s is not JSON: %s" % (name, key, error)) from error


def lowered(labels):
    return {label.lower() for label in labels}


def label_sets(sets):
    return sorted(sorted(lowered(s)) for s in sets)


class ParseTableTest(unittest.TestCase):
    TEXT = """\
steps:
  - run: |
      cat <<EOF
      wanted: |
        not JSON
      EOF
  - with:
      wanted: |
        {"a": [1, 2]}
      other: |
        also not JSON
"""

    def test_reads_only_the_key_asked_for(self):
        self.assertEqual(parse_table(self.TEXT, "w.yml", "wanted"), {"a": [1, 2]})

    def test_names_the_key_that_is_not_json(self):
        with self.assertRaisesRegex(AssertionError, r"\Aw\.yml: other is not JSON"):
            parse_table(self.TEXT, "w.yml", "other")

    def test_a_missing_key_fails(self):
        with self.assertRaisesRegex(AssertionError, r"\Aw\.yml passes no missing block\Z"):
            parse_table(self.TEXT, "w.yml", "missing")

    def test_a_repeated_key_fails(self):
        text = self.TEXT + "  - with:\n      wanted: |\n        []\n"
        with self.assertRaisesRegex(AssertionError, r"\Aw\.yml passes wanted twice\Z"):
            parse_table(text, "w.yml", "wanted")

    def test_a_key_inside_another_block_is_not_read(self):
        text = "run: |\n  wanted: |\n    oops\n"
        with self.assertRaisesRegex(AssertionError, r"\Aw\.yml passes no wanted block\Z"):
            parse_table(text, "w.yml", "wanted")

    def test_a_key_is_not_matched_as_a_suffix(self):
        text = "with:\n  not-wanted: |\n    oops\n"
        with self.assertRaisesRegex(AssertionError, r"\Aw\.yml passes no wanted block\Z"):
            parse_table(text, "w.yml", "wanted")


class SharedTablesTest(unittest.TestCase):
    def test_exclusive_tables_are_the_merge_gates(self):
        name, gate = "propagate-issue-labels.yml", "administrative-merge-holds.yml"
        self.assertEqual(
            label_sets(table(name, "exclusive-sets")),
            label_sets(table(gate, "exclusive-sets")),
        )
        self.assertEqual(
            lowered(table(name, "exclusive-prefixes")),
            lowered(table(gate, "exclusive-prefixes")),
        )

    def test_every_plugin_has_an_any_file_label(self):
        with open(MARKETPLACE, encoding="utf-8") as handle:
            plugins = json.load(handle)["plugins"]
        rules = table("label-by-files.yml", "rules")
        rules = {label.lower(): rule for label, rule in rules.items()}
        for plugin in plugins:
            with self.subTest(plugin=plugin["name"]):
                directory = os.path.normpath(plugin["source"]).replace(os.sep, "/")
                self.assertEqual(
                    rules.get("plugin: " + plugin["name"].lower()),
                    {"mode": "any-file", "paths": [directory + "/**"]},
                )

    def test_any_file_labels_are_kept_out_of_the_other_tables(self):
        rules = table("label-by-files.yml", "rules")
        any_file = lowered(label for label, rule in rules.items() if rule["mode"] == "any-file")
        self.assertTrue(any_file)
        self.assertEqual(lowered(table("label-by-title.yml", "skip-on-pull-requests")), any_file)
        titled = lowered(label for label in table("label-by-title.yml", "rules")
                         if label.lower().startswith("plugin: "))
        self.assertEqual(titled, any_file)
        excluded = lowered(table("propagate-issue-labels.yml", "excluded-labels"))
        self.assertLessEqual(any_file, excluded)

    def test_snooze_ladder_is_the_shared_default_and_exclusive(self):
        self.assertNotRegex(
            read("snooze-issues.yml"), r"(?m)^ *with:", "it overrides a shared table"
        )
        gate_sets = label_sets(table("administrative-merge-holds.yml", "exclusive-sets"))
        self.assertIn(sorted(SNOOZE_LADDER), gate_sets)


class ProtocolLabelsTest(unittest.TestCase):
    def test_gate_blocks_on_the_protocols_labels(self):
        gate = table("administrative-merge-holds.yml", "blocking-labels")
        self.assertEqual(lowered(gate), BLOCKING_LABELS)

    def test_protocol_pairs_are_separate_sets(self):
        gate_sets = label_sets(table("administrative-merge-holds.yml", "exclusive-sets"))
        for pair in PROTOCOL_SETS:
            with self.subTest(pair=sorted(pair)):
                self.assertIn(sorted(pair), gate_sets)
        prefixes = lowered(table("administrative-merge-holds.yml", "exclusive-prefixes"))
        self.assertLessEqual(PROTOCOL_PREFIXES, prefixes)

    def test_protocol_labels_are_never_propagated(self):
        excluded = lowered(table("propagate-issue-labels.yml", "excluded-labels"))
        self.assertLessEqual(PROTOCOL_LABELS, excluded)


class PinsTest(unittest.TestCase):
    def test_every_vcs_automation_use_is_pinned_to_one_release(self):
        uses = re.compile(r"uses: aunger/vcs-automation/[\w./-]+@(\S+)(.*)")
        pins = set()
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith(".yml"):
                continue
            for match in uses.finditer(read(name)):
                with self.subTest(workflow=name, pin=match.group(0)):
                    self.assertRegex(match.group(1), r"\A[0-9a-f]{40}\Z")
                    self.assertRegex(match.group(2), r"\A # v\d+\.\d+\.\d+\Z")
                pins.add((match.group(1), match.group(2)))
        self.assertEqual(len(pins), 1, sorted(pins))


if __name__ == "__main__":
    unittest.main()
