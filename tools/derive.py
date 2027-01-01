#!/usr/bin/env python3
"""Keep ersatz's skills in step with the extracts skills they change.

Each skill of plugins/ersatz is the extracts skill of the same name with a
patch applied: plugins/ersatz/tweaks/<skill>.patch. The patch is the record of
what ersatz changes, and the skill's directory is what it comes to. An empty
patch is a skill that ersatz carries unchanged.

    derive.py check     Fail unless each patch, applied to extracts' skill,
                        gives ersatz's skill as it is checked in.
    derive.py apply     Rewrite ersatz's skills from extracts' and the
                        patches: after extracts' text has changed.
    derive.py record    Rewrite the patches from the two plugins' skills:
                        after editing an ersatz skill by hand.

A patch that no longer applies stops `apply` with git's message. Apply it by
hand to a copy of extracts' skill, fix the result in plugins/ersatz/skills,
and `record`. MAINTAINING.md at the repository's root says where this fits.
"""

import filecmp
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRACTS = os.path.join(ROOT, "plugins", "extracts", "skills")
ERSATZ = os.path.join(ROOT, "plugins", "ersatz", "skills")
TWEAKS = os.path.join(ROOT, "plugins", "ersatz", "tweaks")
IGNORED = shutil.ignore_patterns("__pycache__")
# The patches must come out the same whatever the user's git settings are.
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cwd, *args, check=True):
    done = subprocess.run(("git",) + args, cwd=cwd, env=GIT_ENV, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), done.stderr.strip()))
    return done


def skills():
    """The names of ersatz's skills and of its patches, which should be the same."""
    patched = {name[:-len(".patch")] for name in os.listdir(TWEAKS) if name.endswith(".patch")}
    return sorted(patched | set(os.listdir(ERSATZ)))


def patch_path(skill):
    return os.path.join(TWEAKS, skill + ".patch")


def staged(work, skill):
    """Put extracts' skill in a scratch repository's index; return its directory there."""
    git(work, "init", "-q")
    target = os.path.join(work, "skill")
    shutil.copytree(os.path.join(EXTRACTS, skill), target, ignore=IGNORED)
    git(work, "add", "-A")
    return target


def derived(work, skill):
    """Apply the skill's patch to extracts' skill; return the resulting directory."""
    target = staged(work, skill)
    # An empty patch is a skill ersatz does not change; git refuses to apply one.
    if os.path.getsize(patch_path(skill)):
        git(work, "apply", patch_path(skill))
    return target


def same(a, b):
    """Whether two directories hold the same files with the same contents."""
    compared = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if compared.left_only or compared.right_only or compared.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(a, b, compared.common_files, shallow=False)
    return not mismatch and not errors and all(
        same(os.path.join(a, name), os.path.join(b, name)) for name in compared.common_dirs)


def check(skill):
    """Return what is wrong with the skill's patch, or None."""
    if not os.path.isdir(os.path.join(EXTRACTS, skill)):
        return "extracts has no skill of that name"
    if not os.path.isfile(patch_path(skill)):
        return "plugins/ersatz/tweaks/%s.patch is missing" % skill
    if not os.path.isdir(os.path.join(ERSATZ, skill)):
        return "plugins/ersatz/skills/%s is missing" % skill
    with tempfile.TemporaryDirectory() as work:
        try:
            result = derived(work, skill)
        except RuntimeError as error:
            return "the patch does not apply to extracts' skill: %s" % error
        if not same(result, os.path.join(ERSATZ, skill)):
            return "the patch applied to extracts' skill does not give ersatz's skill"
    return None


def apply(skill):
    with tempfile.TemporaryDirectory() as work:
        result = derived(work, skill)
        shutil.rmtree(os.path.join(ERSATZ, skill), ignore_errors=True)
        shutil.copytree(result, os.path.join(ERSATZ, skill))


def patch_text(skill):
    """The patch that turns extracts' skill into ersatz's skill as it is checked in."""
    with tempfile.TemporaryDirectory() as work:
        target = staged(work, skill)
        shutil.rmtree(target)
        shutil.copytree(os.path.join(ERSATZ, skill), target, ignore=IGNORED)
        # Mark new files as such, so that the diff shows them, and leave
        # removals unstaged, so that it shows those too.
        git(work, "add", "--intent-to-add", "--ignore-removal", ".")
        return git(work, "diff", "--no-color", "--no-ext-diff", "--no-renames", "--full-index").stdout


def record(skill):
    patch = patch_text(skill)
    os.makedirs(TWEAKS, exist_ok=True)
    with open(patch_path(skill), "w", encoding="utf-8") as f:
        f.write(patch)


def main(argv):
    if len(argv) != 1 or argv[0] not in ("check", "apply", "record"):
        sys.exit(__doc__)
    failed = False
    for skill in skills():
        if argv[0] == "check":
            problem = check(skill)
            print("%s: %s" % (skill, problem or "in step"))
            failed = failed or bool(problem)
        else:
            {"apply": apply, "record": record}[argv[0]](skill)
            print("%s: %s" % (skill, "rewritten" if argv[0] == "apply" else "patch rewritten"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
