"""The library over a data folder: the store, what is derived from it, and each record as it is shown. Nothing is written."""

import difflib

from . import answer as view, context, markings as marks, norm, state, store, text
from .canon import sha256
from .model import CONFIDENCE_FALLBACK, CONFIDENCE_STANDARD, NOTE_CAP, PRODUCT, STANDARD, MARKING_ARGS_CAP


class Refusal(Exception):
    """What a question is answered with when it cannot be answered: a code of the contract and what would be right."""

    def __init__(self, code, message, nearest=(), notes=()):
        super().__init__(message)
        self.code, self.nearest, self.notes = code, list(nearest), list(notes)


class Item:
    """A record or a decision as it is shown: its words, its sections as lines, its safe form and the notes of its cuts."""

    def __init__(self, library, record):
        derived = library.derived
        shown = view.Shown()
        self.record = record
        if isinstance(record, store.Decision):
            self.id = record.id
            self.kind = "decision"
            self.title = view.decision_title(record, shown)
            self.status, self.state = "drafted", None
            self.standing = derived.standing[record.id]
            self.sections = view.decision_sections(record, derived, shown)
            self.fields = {k: shown.value(v, f"{k} of {record.id}") for k, v in sorted(record.fields.items())}
            self.line = view.status_line(self.status, standing=self.standing)
            self.sha256 = sha256({"id": record.id, "fields": record.fields, "standing": self.standing})
        else:
            self.id, self.kind = record.rid, record.kind
            self.title = view.title(record, shown)
            self.status = derived.trust(record)
            self.state, self.standing = derived.state[record.rid], None
            self.sections = view.sections(record, derived, shown, library.overlay.holders)
            self.fields = view.safe_record(record, shown)
            self.line = view.status_line(self.status, state=self.state)
            self.sha256 = record.bind
        self.texts = {name: "\n".join(lines) for name, lines in self.sections.items()}
        self.notes = shown.notes


class Library:
    def __init__(self, folder, private, overlay=None):
        self.overlay = overlay if overlay is not None else context.Overlay()
        self.store = store.read(folder, self.overlay.templates)
        self.derived = state.derive(self.store)
        self.private = private or self.overlay.used
        self._items = {}

    def item(self, record):
        key = getattr(record, "rid", None) or record.id
        if key not in self._items:
            self._items[key] = Item(self, record)
        return self._items[key]

    def records(self):
        return self.store.ordered()

    def folder_notes(self):
        """What is odd about the folder, shown up to NOTE_CAP; the rest is counted."""
        notes = self.store.notes + self.derived.notes
        if len(notes) <= NOTE_CAP:
            return notes
        return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes about the data folder"]

    def incomplete(self):
        return bool(self.store.notes or self.derived.notes)

    def nearest(self, given):
        pool = [r.rid for r in self.store.records.values()] + sorted({r.id for r in self.store.records.values()}) \
            + sorted(self.store.decisions)
        return difflib.get_close_matches(given, pool, n=3, cutoff=0.5)

    # ---- what the check needs ------------------------------------------------------------------------------------------
    def template_of(self, product):
        """The template record a product follows (the version it names), or None."""
        f = product.fields
        if f["template_id"] is None:
            return None
        found = self.store.records.get(f"{f['template_id']}@{f['template_version']}")
        return found if found is not None and found.kind == "template" else None

    def confidence_words(self, template):
        """The words of the confidence standard: the labels of the highest live stored version of std.analytic-confidence, else the
        words of the shipped standard (low, moderate, high), which is also what a folder with no standard of its own is read with."""
        record = self.store.live(CONFIDENCE_STANDARD)
        if record is not None and record.kind == STANDARD and record.fields["levels"]:
            return [level["label"] for level in record.fields["levels"] if level["label"]]
        return list(CONFIDENCE_FALLBACK)

    def supplied(self, product, arguments):
        """({ref: the strictest marking word given for it}, the notes). `arguments`: {ref: [words]} from `--marking`; the overlay's
        marking of the same input is joined with the stricter (it can only make the required marking stricter)."""
        from . import check
        refs = check.inputs_of(product.fields)
        given, notes = {}, []
        for ref in refs:
            words = list(arguments.get(ref, []))
            held = self.overlay.marking_for(ref)
            if held is not None:
                words.append(held)
            if words:
                given[ref] = marks.strictest(words)
        for ref in sorted(arguments):
            if ref not in refs:
                notes.append(f"a marking was given for {text.safe_id(ref)}, which is no input of {product.rid}: it is not used")
        for ref, words in arguments.items():
            if not words:
                notes.append(f"the marking word for {text.safe_id(ref)} is blank: no marking is supplied for it")
            for word in words:
                if not marks.known(word):
                    notes.append(f"the marking word for {text.safe_id(ref)} is not a marking: it is read as TLP:RED")
        return given, list(dict.fromkeys(notes))
