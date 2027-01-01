#!/usr/bin/env python3
"""Keep ersatz's skills in step with the extracts skills they change.

Each skill of plugins/ersatz is the extracts skill of the same name with a
patch applied: plugins/ersatz/tweaks/<skill>.patch. The patch is the record of
what ersatz changes, and the skill's directory is what it comes to. An empty
patch is a skill that ersatz carries unchanged.

    derive.py check     Fail unless each patch is the difference between
                        extracts' skill and ersatz's as they are checked in.
    derive.py apply     Rewrite ersatz's skills from extracts' and the
                        patches, and then the patches to fit: after
                        extracts' text has changed.
    derive.py record    Rewrite the patches from the two plugins' skills:
                        after editing an ersatz skill by hand.

`apply` reports a patch that no longer applies with git's message, and leaves
that skill as it was. Apply it by hand to a copy of extracts' skill, fix the
result in plugins/ersatz/skills, and `record`. MAINTAINING.md at the repository's root says where this fits.
"""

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
# The patches must come out the same whatever the user's git settings are, and
# the caller's GIT_ variables must not reach git: inside a git hook they name
# the repository the hook runs for, and the commands would act on that one.
GIT_ENV = {**{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cwd, *args):
    done = subprocess.run(("git",) + args, cwd=cwd, env=GIT_ENV, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), done.stderr.strip()))
    return done


def skills():
    """The names of ersatz's skills and of its patches, which should be the same."""
    patched = {name[:-len(".patch")] for name in os.listdir(TWEAKS) if name.endswith(".patch")}
    return sorted(patched | {name for name in os.listdir(ERSATZ)
                             if os.path.isdir(os.path.join(ERSATZ, name))})


def patch_path(skill):
    return os.path.join(TWEAKS, skill + ".patch")


def staged(work, skill):
    """Put extracts' skill in a scratch repository's index; return its directory there."""
    # The patches record file IDs, which must not depend on git's default format.
    git(work, "init", "-q", "--object-format=sha1")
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


def missing(skill, *parts):
    """Say which of the named parts of a skill is not there, or return None."""
    found = {
        "extracts": (os.path.isdir(os.path.join(EXTRACTS, skill)),
                     "extracts has no skill of that name"),
        "patch": (os.path.isfile(patch_path(skill)),
                  "plugins/ersatz/tweaks/%s.patch is missing" % skill),
        "ersatz": (os.path.isdir(os.path.join(ERSATZ, skill)),
                   "plugins/ersatz/skills/%s is missing" % skill),
    }
    return next((problem for there, problem in map(found.get, parts) if not there), None)


def check(skill):
    """Return what is wrong with the skill's patch, or None."""
    problem = missing(skill, "extracts", "patch", "ersatz")
    if problem:
        return problem
    with open(patch_path(skill), encoding="utf-8") as f:
        if f.read() != patch_text(skill):
            return ("the patch is not the difference between extracts' skill and ersatz's: "
                    "`apply` it if extracts' changed, `record` it if ersatz's did")
    return None


def apply(skill):
    """Rewrite ersatz's skill and its patch; return what stopped it, or None."""
    problem = missing(skill, "extracts", "patch")
    if problem:
        return problem
    with tempfile.TemporaryDirectory() as work:
        result = derived(work, skill)
        shutil.rmtree(os.path.join(ERSATZ, skill), ignore_errors=True)
        shutil.copytree(result, os.path.join(ERSATZ, skill))
    # The patch's line numbers and file IDs are those of extracts' old text.
    return record(skill)


def patch_text(skill):
    """The patch that turns extracts' skill into ersatz's skill as it is checked in."""
    with tempfile.TemporaryDirectory() as work:
        target = staged(work, skill)
        shutil.rmtree(target)
        shutil.copytree(os.path.join(ERSATZ, skill), target, ignore=IGNORED)
        # Mark new files as such, so that the diff shows them, and leave
        # removals unstaged, so that it shows those too.
        git(work, "add", "--intent-to-add", "--ignore-removal", ".")
        return git(work, "diff", "--no-color", "--no-ext-diff", "--no-renames", "--full-index",
                   "--binary").stdout


def record(skill):
    """Rewrite the skill's patch; return what stopped it, or None."""
    problem = missing(skill, "extracts", "ersatz")
    if problem:
        return problem
    patch = patch_text(skill)
    with open(patch_path(skill), "w", encoding="utf-8") as f:
        f.write(patch)


def main(argv):
    if len(argv) != 1 or argv[0] not in ("check", "apply", "record"):
        sys.exit(__doc__)
    action, done = {"check": (check, "in step"), "apply": (apply, "rewritten"),
                    "record": (record, "patch rewritten")}[argv[0]]
    failed = False
    for skill in skills():
        try:
            problem = action(skill)
        except RuntimeError as error:
            problem = str(error)
        print("%s: %s" % (skill, problem or done))
        failed = failed or bool(problem)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
