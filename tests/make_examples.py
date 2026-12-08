"""Make the shipped example folder (publishlib/data/examples) BY RUNNING THE LIBRARY: nothing in it is hand-written.

    python3 -m tests.make_examples DEST      make the folder at DEST (a new or empty folder)
    python3 -m tests.make_examples --ship    replace the shipped folder with a fresh one

The inputs are the invented hand-in files and catalogue snapshots under publishlib/data. The sequence is the one a person would
type: add the four standards and the templates (the first version of the highlight card before its second), approve some of them,
add the products in the order of their file names, add the feedback, then the stated decisions. It covers every state and every
reason of the check: PRD-0001, PRD-0003, PRD-0008, PRD-0011 are approved and releasable with their markings; PRD-0002 is a draft with
a missing section, a fact with no basis, a statement with no kind and a judgement with no confidence word and nothing to rest on;
PRD-0004 is marked weaker than its input; PRD-0005 has no marking; PRD-0006 is model-drafted; PRD-0007 is replaced by PRD-0008;
PRD-0009 is rejected; PRD-0010 holds judgements that rest on themselves and on a statement that does not exist; the highlight card
template version 1 is superseded by version 2.
"""

import sys
from pathlib import Path

from .support import CATALOGUES, FOLDERS, INBOX, REPO, release, replace_tree, run, tmp

SHIPPED = REPO / "publishlib" / "data" / "examples"
SNAPS = [x for name in ("hunt", "clear", "assess", "learn", "harden") for x in ("--catalogue", CATALOGUES / f"{name}-example.json")]
HELD_BACK = ("product-weekly-status.toml",)


def inbox(*names):
    return [INBOX / n for n in names]


def steps():
    names = sorted(p.name for p in INBOX.iterdir() if p.suffix == ".toml")
    standards = [n for n in names if n.startswith("standard-")]
    firsts = [n for n in names if n.startswith("template-") and not n.endswith("-v2.toml")]
    seconds = [n for n in names if n.endswith("-v2.toml")]
    products = [n for n in names if n.startswith("prd-")]
    feedback = [n for n in names if n.startswith("feedback-")]
    out = [["add", *inbox(*standards, *firsts), "--date", "2026-01-02"]]
    out += [["approve", x, "--by", "A. Lead", "--date", "2026-01-03"] for x in
            ("std.analytic-confidence", "std.source-reliability", "std.information-credibility", "std.estimative-probability",
             "tpl.status-update", "tpl.threat-brief", "tpl.incident-report", "tpl.hunt-report", "tpl.assessment-report",
             "tpl.lessons-writeup", "tpl.highlight-card")]
    out += [["add", *inbox(*seconds), "--date", "2026-01-04"],
            ["approve", "tpl.highlight-card", "--by", "A. Lead", "--date", "2026-01-04"],
            ["add", *inbox(*products[:7]), *SNAPS, "--date", "2026-01-05"],
            ["approve", "PRD-0007", "--by", "A. Lead", "--date", "2026-01-10"],
            ["add", *inbox(*products[7:]), *SNAPS, "--date", "2026-02-02"],
            ["add", *inbox(*feedback), "--date", "2026-02-11"]]
    out += [["approve", x, "--by", "A. Lead", "--date", "2026-02-04"] for x in
            ("PRD-0001", "PRD-0003", "PRD-0004", "PRD-0005", "PRD-0008", "PRD-0010", "PRD-0011")]
    out += [["approve", "PRD-0009", "--by", "A. Lead", "--date", "2026-01-11"],
            ["reject", "PRD-0009", "--by", "B. Reviewer", "--date", "2026-01-15", "--reason", "The story names a lesson that is not stored."]]
    return out


def build(dest):
    """Make the folder at dest; every command must exit 0 or 3, else RuntimeError names it."""
    dest = Path(dest)
    dest.mkdir(exist_ok=True)
    for argv in steps():
        code, out, err = run([*argv, "--data", dest])
        if code not in (0, 3):
            raise RuntimeError(f"{argv[0]} exited {code}: {out[:400]} {err[:300]}")
    return dest


def main(argv):
    if argv == ["--ship"]:
        work = tmp()
        try:
            made = build(work / "examples")
            for kind in FOLDERS:
                replace_tree(made / kind, SHIPPED / kind)
        finally:
            release(work)
        return 0
    if len(argv) == 1 and not argv[0].startswith("-"):
        build(argv[0])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
