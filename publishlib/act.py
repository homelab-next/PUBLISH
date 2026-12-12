"""`approve` and `reject`: a person's decision on ONE template, standard or product, bound to its hash (design 1.5).

A decision is its own record and a typed name proves nothing: what is written is a CLAIM in a file, so every output that shows it
says `approved-stated` or `rejected-stated` and that it is not an authenticated record. A decision never edits the record it is
about. `--by` and `--date` are required (nothing here reads a clock), `--reason` too for a reject. Doing the same again is not
written again (design Q5). A superseded version is not decided: the person decides on the live one. Text is read as one printable
line and is screened when shown. Without `--data` nothing is written: the command says what it would do. Every write goes through
`write.guard` first.
"""

from . import contract, state, text, write
from .canon import dumps
from .library import Refusal
from .model import DECISION, FEEDBACK, NOTES, PRODUCT
from .serve import find

STATED = {"approve": "approved-stated", "reject": "rejected-stated"}


def _refuse(command, code, message, library, problems=(), nearest=()):
    document = contract.failure(command, code, message, problems=list(problems)[:20], nearest=nearest, private=library.private)
    return document, contract.exit_of(document)


def run_decide(library, root, command, ident, by, date, reason):
    """(the answer, the exit code) of `approve` or `reject`."""
    word = command
    if not text.is_date(date):
        return _refuse(command, "bad-input", "date must be a real calendar date written YYYY-MM-DD", library)
    by_line = text.one_line(by)[0] if isinstance(by, str) else ""
    if not by_line:
        return _refuse(command, "bad-input", "by must name who decides", library)
    why = text.one_line(reason)[0] if isinstance(reason, str) else ""
    if word == "reject" and not why:
        return _refuse(command, "bad-input", "reason is required to reject", library)
    try:
        target = find(library, ident)
    except Refusal as refusal:
        return _refuse(command, refusal.code, str(refusal), library, nearest=refusal.nearest)
    if not hasattr(target, "rid"):
        return _refuse(command, "unknown-id", f"{target.id} is a decision: a decision is made on a record", library)
    if target.kind == FEEDBACK:
        return _refuse(command, "unknown-id", f"{target.id} is a feedback record: a person approves or rejects a template, a "
                       "standard or a product", library)
    derived = library.derived
    if root is not None and library.store.duplicates:
        return _refuse(command, "rejected", "two files hold one record ID: nothing is written until a person removes one of them",
                       library)
    if target.private:
        return _refuse(command, "rejected", f"{target.rid} comes from the private folder: a decision is written for the data "
                       "folder's records only", library)
    if derived.superseded(target.rid):
        return _refuse(command, "rejected", f"{target.rid} is superseded by {', '.join(derived.replaced_by[target.rid])}: "
                       "decide on the live version", library)
    number = library.store.numbers["decision"] + 1
    current = derived.winner.get(target.rid)
    wins = current is None or (date, number) > (current.fields["date"], current.number)
    notes = [NOTES["stated"]]
    if current is not None and current.fields["decision"] == word:
        notes.append(f"{target.rid} is already {STATED[word]}: nothing was written")
        data = {"written": False, "unchanged": True, "id": current.id, "target": target.rid, "decision": word, "target_state": derived.state[target.rid], "stated": True, "counts": True,
                "text": f"{target.rid}: {STATED[word]} (a claim written in a file)"}
        return contract.answer(command, data, notes=notes, private=library.private), 0
    record = {"schema": DECISION, "id": f"DEC-{number:04d}", "target": target.rid,
              "target_sha256": target.bind,
              "template_sha256": state.template_bind(library.store, target) if target.kind == PRODUCT else None,
              "decision": word, "by": by_line, "date": date, "reason": why or None}
    written = False
    if root is not None:
        folder = None
        while True:
            record["id"] = f"DEC-{number:04d}"
            try:
                if folder is None:
                    write.guard(root, [("decisions", f"{record['id']}.json", dumps(record))])
                    folder = write.folder(root, "decisions")
                write.once(folder, f"{record['id']}.json", dumps(record))
                written = True
                break
            except FileExistsError:
                number += 1
            except write.Refused as refusal:
                return _refuse(command, "rejected", "the checker refuses what would be stored, so nothing was stored", library,
                               refusal.problems)
            except write.FolderError as error:
                return _refuse(command, "rejected", str(error), library)
            except OSError:
                return _refuse(command, "rejected", "a decision could not be written to the data folder", library)
    else:
        notes.append("nothing was stored: no --data folder was given; this is what would be written")
    state_after = STATED[word] if wins else derived.state[target.rid]
    data = {"written": written, "unchanged": False, "id": record["id"], "target": target.rid,
            "target_sha256": target.bind, "template_sha256": record["template_sha256"], "decision": word, "target_state": state_after, "stated": True, "counts": wins,
            "text": f"{record['id']}: {word} of {target.rid}; it is {state_after}, a claim written in a file"}
    if not wins:
        notes.append(f"{record['id']} is dated before the decision that counts, so it does not change the state")
    document = contract.answer(command, data, notes=notes, private=library.private)
    return document, contract.exit_of(document, library.incomplete())
