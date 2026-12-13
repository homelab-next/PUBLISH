"""`publish lint`: the independent checker (publishlib/lint.py) over a data folder, as a command. (The word `check` is the product
check, whether one product is releasable; this one checks the FOLDER.)

Exit 0 clean, 3 only notes, 1 a problem (a failed check: the problems are in the answer's error), 2 the folder cannot be read.
The checker imports nothing of this package; this file only runs it and puts what it says in an answer.
"""

import re

from . import contract, lint
from .model import NOTE_CAP, ROWS_CAP


def _said(line):
    """A checker line as the answer shows it: `<id>@<version>.json` is `<id>@<version>`, so that no output holds a text that
    reads as an e-mail address (contract part 9)."""
    return re.sub(r"(@\d+)\.json\b", r"\1", line)


def run(root, catalogues, as_of, private):
    """(the answer, the exit code)."""
    try:
        problems, notes = lint.check_folder(root, catalogues, as_of)
        problems, notes = [_said(p) for p in problems], [_said(n) for n in notes]
    except lint.FolderUnreadable:
        document = contract.failure("lint", "bad-input", "the data folder cannot be read", private=private)
        return document, contract.exit_of(document)
    if problems:
        shown = problems[:ROWS_CAP]
        if len(problems) > ROWS_CAP:
            shown.append(f"and {len(problems) - ROWS_CAP} more problems")
        document = contract.failure("lint", "rejected", f"the checker reports {len(problems)} "
                                    f"{'problem' if len(problems) == 1 else 'problems'}", problems=shown, private=private)
        return document, contract.exit_of(document)
    more = max(0, len(notes) - NOTE_CAP)
    data = {"problems": 0, "notes": len(notes), "more": more, "text": f"0 problems, {len(notes)} {'note' if len(notes) == 1 else 'notes'} from the checker"}
    shown = notes[:NOTE_CAP] + ([f"cut: {more} more notes"] if more else [])
    if as_of is None:
        shown.append("dates were not judged: no --as-of date was given")
    document = contract.answer("lint", data, notes=shown, cut=bool(more), private=private)
    return document, contract.exit_of(document, bool(notes))
