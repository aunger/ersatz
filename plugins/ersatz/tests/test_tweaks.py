#!/usr/bin/env python3
"""Each ersatz skill is an extracts skill with a recorded patch applied.

plugins/ersatz/tweaks/<skill>.patch is what ersatz changes in extracts' skill
of the same name, and tools/derive.py applies and records the patches. The
first tests hold the checked-in files to that; the rest cover derive.py on
scratch plugins.
"""

import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")

_spec = importlib.util.spec_from_file_location("derive", os.path.join(ROOT, "tools", "derive.py"))
derive = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(derive)


LINES = "".join("l%d\n" % n for n in range(1, 13))


class CheckedIn(unittest.TestCase):
    def test_every_skill_is_extracts_with_its_patch_applied(self):
        self.assertTrue(derive.skills())
        for skill in derive.skills():
            with self.subTest(skill=skill):
                self.assertIsNone(derive.check(skill))


class ScratchPlugins(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        paths = {name: os.path.join(self._dir.name, name.lower())
                 for name in ("EXTRACTS", "ERSATZ", "TWEAKS")}
        for name, path in paths.items():
            os.mkdir(path)
            patcher = mock.patch.object(derive, name, path)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.write(derive.EXTRACTS, "s/SKILL.md", LINES)
        self.write(derive.EXTRACTS, "s/other.md", "other\n")
        self.write(derive.ERSATZ, "s/SKILL.md", LINES.replace("l6\n", "six\n"))
        self.write(derive.ERSATZ, "s/new/added.md", "added\n")

    def write(self, base, name, text):
        path = os.path.join(base, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, base, name):
        with open(os.path.join(base, name), encoding="utf-8") as f:
            return f.read()

    def test_a_recorded_patch_checks_and_holds_each_kind_of_change(self):
        self.assertEqual(derive.check("s"), "plugins/ersatz/tweaks/s.patch is missing")
        derive.record("s")
        self.assertIsNone(derive.check("s"))
        patch = self.read(derive.TWEAKS, "s.patch")
        for line in ("-l6", "+six", "deleted file mode", "-other", "new file mode", "+added"):
            self.assertIn(line, patch)

    def test_an_unchanged_skill_has_an_empty_patch(self):
        self.write(derive.EXTRACTS, "same/SKILL.md", LINES)
        self.write(derive.ERSATZ, "same/SKILL.md", LINES)
        derive.record("same")
        self.assertEqual(self.read(derive.TWEAKS, "same.patch"), "")
        self.assertIsNone(derive.check("same"))
        self.write(derive.EXTRACTS, "same/SKILL.md", LINES + "more\n")
        self.assertIsNotNone(derive.check("same"))
        derive.apply("same")
        self.assertEqual(self.read(derive.ERSATZ, "same/SKILL.md"), LINES + "more\n")

    def test_a_hand_edit_without_a_new_patch_fails_the_check(self):
        derive.record("s")
        self.write(derive.ERSATZ, "s/SKILL.md", LINES.replace("l6\n", "six\n").replace("l7\n", "seven\n"))
        self.assertIn("is not the difference", derive.check("s"))

    def test_apply_carries_the_patch_onto_a_changed_extracts_skill(self):
        derive.record("s")
        self.write(derive.EXTRACTS, "s/SKILL.md", LINES.replace("l11\n", "l11\nnew in extracts\n"))
        self.assertIsNotNone(derive.check("s"))
        derive.apply("s")
        self.assertEqual(self.read(derive.ERSATZ, "s/SKILL.md"),
                         LINES.replace("l6\n", "six\n").replace("l11\n", "l11\nnew in extracts\n"))
        self.assertIsNone(derive.check("s"))
        self.assertFalse(os.path.exists(os.path.join(derive.ERSATZ, "s", "other.md")))
        self.assertEqual(self.read(derive.ERSATZ, "s/new/added.md"), "added\n")

    def test_a_patch_that_no_longer_applies_stops_apply(self):
        derive.record("s")
        self.write(derive.EXTRACTS, "s/SKILL.md", LINES.replace("l6\n", "changed in extracts\n"))
        self.assertIn("is not the difference", derive.check("s"))
        with self.assertRaises(RuntimeError):
            derive.apply("s")
        self.assertEqual(self.read(derive.ERSATZ, "s/SKILL.md"), LINES.replace("l6\n", "six\n"))

    def test_a_skill_without_a_counterpart_is_reported(self):
        self.write(derive.ERSATZ, "lonely/SKILL.md", "x\n")
        self.write(derive.ERSATZ, ".DS_Store", "not a skill\n")
        self.assertEqual(derive.skills(), ["lonely", "s"])
        for action in derive.check, derive.apply, derive.record:
            self.assertEqual(action("lonely"), "extracts has no skill of that name")
        self.assertFalse(os.path.exists(derive.patch_path("lonely")))

    def test_a_binary_file_survives_the_patch(self):
        data = bytes(range(256))
        with open(os.path.join(derive.ERSATZ, "s", "logo.png"), "wb") as f:
            f.write(data)
        derive.record("s")
        self.assertIsNone(derive.check("s"))
        os.remove(os.path.join(derive.ERSATZ, "s", "logo.png"))
        derive.apply("s")
        with open(os.path.join(derive.ERSATZ, "s", "logo.png"), "rb") as f:
            self.assertEqual(f.read(), data)

    def test_git_variables_of_the_caller_do_not_reach_git(self):
        self.assertFalse([key for key in derive.GIT_ENV
                          if key.startswith("GIT_") and not key.startswith("GIT_CONFIG_")])


if __name__ == "__main__":
    unittest.main()
