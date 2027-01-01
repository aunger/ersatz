#!/usr/bin/env python3
"""The simplify skill holds the text that Claude Code's /simplify sends.

simplify_cases.json lists runs of the built-in /simplify in Claude Code
2.1.358: the arguments typed, what else was varied, and the SHA-256 of the
text it sent (PROVENANCE.md in the plugin root says how they were captured).
The built-in sends one of two texts, by whether the Agent tool is available,
under a first line naming the arguments if there are any. The skill keeps the
first text in SKILL.md, above a line, and the second in single-agent.md; the
test puts the first line on and compares hashes.
"""

import hashlib
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "simplify")
RULE = "\n---\n"

with open(os.path.join(HERE, "simplify_cases.json"), encoding="utf-8") as _f:
    CASES = json.load(_f)


def read(name):
    with open(os.path.join(SKILL, name), encoding="utf-8") as f:
        return f.read()


def skill_parts():
    """SKILL.md's frontmatter, the built-in's text, and this copy's own text below the line."""
    _, frontmatter, body = read("SKILL.md").split("---\n", 2)
    text, own = body.lstrip("\n").split(RULE, 1)
    return frontmatter, text, own


def sent(case):
    """What the built-in sends for a case, from the skill's files."""
    text = skill_parts()[1] if case["options"].get("agent", True) else read("single-agent.md")
    if case["arguments"]:
        text = "Review target: `%s`\n\n%s" % (case["arguments"], text)
    return text


class CapturedTexts(unittest.TestCase):
    def test_every_captured_text_is_reproduced(self):
        for case in CASES:
            with self.subTest(arguments=case["arguments"], options=case["options"]):
                digest = hashlib.sha256(sent(case).encode("utf-8")).hexdigest()
                self.assertEqual(digest, case["sha256"])

    def test_the_cases_cover_both_texts_with_and_without_arguments(self):
        kinds = {(bool(case["arguments"]), case["options"].get("agent", True)) for case in CASES}
        self.assertEqual(len(kinds), 4)


class OwnText(unittest.TestCase):
    def test_it_names_the_other_text_and_the_arguments(self):
        own = skill_parts()[2]
        self.assertIn("${CLAUDE_SKILL_DIR}/single-agent.md", own)
        self.assertIn("`$ARGUMENTS`", own)

    def test_the_built_ins_text_takes_no_arguments_itself(self):
        # Claude Code would fill a `$ARGUMENTS` in, in the copied text as anywhere else.
        self.assertNotIn("$ARGUMENTS", skill_parts()[1])
        self.assertNotIn("$", read("single-agent.md"))

    def test_the_description_is_the_built_ins(self):
        self.assertIn(
            "description: Review the changed code for reuse, simplification, efficiency, and "
            "altitude cleanups, then apply the fixes. Quality only — it does not hunt for bugs; "
            "use /code-review for that.\n", skill_parts()[0])


if __name__ == "__main__":
    unittest.main()
