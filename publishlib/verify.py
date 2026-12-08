"""An answer of the library held to the independent checker (publishlib/lint.py): what the tests and the scenarios use to judge
every `--json` answer. A `check` answer must equal `lint.derive_check` (releasable and every reason), a render must pass
`lint.check_render`, a feedback set `lint.check_feedback_set`, and any answer `lint.check_answer` (the envelope, the states shown,
nothing a machine would name). Nothing here reads a clock or the environment."""

import os

from . import lint

MARK_ORDER = lint.MARKINGS
# answers that are not a library-answer/1 about a folder: nothing for the checker to compare
SKIPPED = ("describe", "scenarios", "template", "catalogue", "draft")


def marking_arguments(argv):
    """{ref: the word} the `--marking <token>:<id>=WORD` arguments give: where one reference has several, the stricter (an
    unknown word is read as TLP:RED); an argument that is not of the form, or with no word, gives nothing."""
    said = {}
    for i, arg in enumerate(argv[:-1]):
        if arg != "--marking" or "=" not in argv[i + 1]:
            continue
        ref, word = argv[i + 1].split("=", 1)
        if ":" not in ref or not word.strip():
            continue
        word = word.strip() if word.strip() in MARK_ORDER else "TLP:RED"
        if ref not in said or MARK_ORDER.index(word) > MARK_ORDER.index(said[ref]):
            said[ref] = word
    return said


def problems(argv, document, folder):
    """What the checker says against the answer `document` of the command `argv` over the data folder `folder`: a list of lines,
    [] when it has nothing to say or when the folder is one the checker cannot judge an answer against (a private overlay it
    cannot see, a folder with a hard problem of its own, a folder it cannot read)."""
    argv = [str(a) for a in argv]

    def after(flag):
        return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else None
    if not argv or argv[0] in SKIPPED or not isinstance(document, dict) or document.get("schema") != "library-answer/1":
        return []
    if not os.path.isdir(folder) or "--context" in argv:
        return []
    try:
        if lint.check_folder(folder)[0]:
            return []
    except lint.FolderUnreadable:
        return []
    marks = marking_arguments(argv)
    cats = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--catalogue"]
    found = lint.check_answer(document, folder, marks, cats)
    data = document.get("data") if document.get("ok") else None
    if argv[0] == "render" and isinstance(data, dict) and isinstance(data.get("text"), str):
        found += lint.check_render(data["text"], folder, data["id"], marks, data.get("format", "markdown"))
    if argv[0] == "export" and isinstance(data, dict):
        found += lint.check_feedback_set(data, folder, after("--as-of"))
    return found
