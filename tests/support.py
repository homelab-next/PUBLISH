"""Helpers of the tests: temporary folders that are removed by their exact path, and a fresh process of the command."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "publishlib" / "data" / "examples"
INBOX = REPO / "publishlib" / "data" / "inbox"
CATALOGUES = REPO / "publishlib" / "data" / "catalogues"
FOLDERS = ("templates", "standards", "products", "feedback", "decisions")
_made = []


def place():
    """Where the test folders go: the folder TMPDIR names, else /dev/shm, else the default place."""
    return os.environ.get("TMPDIR") or ("/dev/shm" if os.path.isdir("/dev/shm") else None)


def tmp(test=None):
    """A new folder; removed by its exact path when `test` ends (else at the end of the process)."""
    path = Path(tempfile.mkdtemp(dir=place()))
    _made.append(path)
    if test is not None:
        test.addCleanup(release, path)
    return path


def remove(path):
    """Remove a folder this process made, by its exact path (the one place a test removes a folder)."""
    shutil.rmtree(path, ignore_errors=True)


def replace_tree(source, dest):
    """Make dest a copy of source: the folder dest is removed by its exact path first."""
    remove(dest)
    shutil.copytree(source, dest)


def release(path):
    remove(path)
    if path in _made:
        _made.remove(path)


atexit.register(lambda: [release(path) for path in list(_made)])


def write(folder, name, value):
    """A file `name` (a path under folder) holding value: JSON for a table or list, else the bytes/text given."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    elif isinstance(value, str):
        path.write_text(value, encoding="utf-8")
    else:
        path.write_text(json.dumps(value, indent=1, sort_keys=True), encoding="utf-8")
    return path


MARK_ORDER = ("TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED")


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


def checked(argv, document):
    """Every `--json` answer a test gets goes through the independent checker (publishlib.lint): the envelope, the states, no
    machine detail, a `check` answer equal to `derive_check` (releasable and every reason), a render through `check_render`, a
    feedback set through `check_feedback_set`. AssertionError with what the checker says. The folder is the one the command named,
    else the shipped examples; a folder a test damaged by hand is the checker's problem, not the answer's."""
    from publishlib import lint
    argv = [str(a) for a in argv]

    def after(flag):
        return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else None
    if not argv or argv[0] in ("describe", "scenarios", "template", "catalogue", "draft") or not isinstance(document, dict):
        return
    if document.get("schema") != "library-answer/1":
        return
    folder = after("--data") or str(EXAMPLES)
    if not os.path.isdir(folder) or "--context" in argv:
        return                       # a private overlay is not in the data folder: the checker cannot see it
    try:
        if lint.check_folder(folder)[0]:
            return
    except lint.FolderUnreadable:
        return
    marks = marking_arguments(argv)
    cats = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--catalogue"]
    found = lint.check_answer(document, folder, marks, cats)
    data = document.get("data") if document.get("ok") else None
    if argv[0] == "render" and isinstance(data, dict) and isinstance(data.get("text"), str):
        found += lint.check_render(data["text"], folder, data["id"], marks, data.get("format", "markdown"))
    if argv[0] == "export" and isinstance(data, dict):
        found += lint.check_feedback_set(data, folder, after("--as-of"))
    assert not found, f"the checker refuses the answer of {argv[0]}: {found[:4]}"


def inproc(argv):
    """(exit code, the parsed answer, standard error) of a command run in this process (much faster than a fresh one). The
    command is given --json; the answer is given to the independent checker (see `checked`)."""
    import io
    from unittest import mock
    from publishlib import cli
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
    with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
        code = cli.main([*map(str, argv), "--json"])
    out.flush()
    document = json.loads(out.buffer.getvalue().decode("utf-8"))
    checked(argv, document)
    return code, document, err.getvalue()


def examples_copy(test):
    """A copy of the shipped examples in a temporary folder that is removed when the test ends."""
    root = tmp(test)
    for kind in FOLDERS:
        if (EXAMPLES / kind).is_dir():
            shutil.copytree(EXAMPLES / kind, root / kind)
    return root


def run(argv, env=None, cwd=None):
    """(exit code, stdout, stderr) of a fresh process of the command."""
    base = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)}
    done = subprocess.run([sys.executable, "-B", "-m", "publishlib", *map(str, argv)], capture_output=True,
                          env={**base, **(env or {})}, cwd=cwd or REPO, timeout=300)
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def run_json(argv, **kw):
    """(exit code, the parsed answer, standard error) of a fresh process of the command, with --json."""
    code, out, err = run([*argv, "--json"], **kw)
    document = json.loads(out)
    checked(argv, document)
    return code, document, err
