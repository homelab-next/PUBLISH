"""One document read as one record: every field by its own closed rule (design 1, 2.5). Nothing in a document is trusted: a field
that is missing, of the wrong type, odd or too long is read as its default with a gap note (or a defaults row), never refused.

`Reading(kind, document, date, stored)` gives `.f` (the fields of the kind that the document itself carries, never `id`,
`schema`, `content_hash` or `reference_checks`, which the caller makes), `.gaps`, `.defaults`, `.cuts` and `.extra` (the keys
the schema does not define). `stored=True` reads a file that is already stored: the same rules, no notes about it.
"""

import re

from . import markings, text
from .model import (ANSWERED, BASIS_CAP, DEFAULT_ROWS, FAMILIES, GAP, GAP_NOTES_CAP, INPUTS_CAP, KEYS, KIND_WORDS, LEVELS_CAP,
                    NAME_CAP, OTHER, PRODUCT, RESTS_CAP, SECTIONS_CAP, STANDARD, STANDARDS_CAP, STATEMENTS_CAP, TEMPLATE,
                    TEXT_CAP, VERSION_MAX, FEEDBACK)

TEMPLATE_ID = re.compile(r"tpl\.[a-z0-9][a-z0-9-]{0,59}")
STANDARD_ID = re.compile(r"std\.[a-z0-9][a-z0-9-]{0,59}")
PRODUCT_ID = re.compile(r"PRD-[0-9]{4,}")
FEEDBACK_ID = re.compile(r"FBK-[0-9]{4,}")
VERSIONED_REF = re.compile(r"(?:tpl|std)\.[a-z0-9][a-z0-9-]{0,59}(@[0-9]{1,6})?")
QUESTION = re.compile(r"asq:ASQ-[0-9]{4,}")
REF_TOKEN = re.compile(r"[a-z][a-z0-9]{1,15}")
REF_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@-]{0,99}")
HASH_LOCATOR = re.compile(r"[0-9a-f]{64}#\S.*")


def slug_of(value):
    """A slug from a text: lower case letters and digits, the rest a dash; None where nothing is left."""
    said = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", text.fold(value) if isinstance(value, str) else "")).strip("-")[:60].strip("-")
    return said or None


def basis_kind(entry):
    """How a basis entry reads: `ref` (`<token>:<id>`), `hash` (64 hex digits, `#` and a locator) or `bad` (anything else: no
    basis, and left out of the stored record). The one rule of the reading of a basis; the check and the intake share it."""
    if not isinstance(entry, str):
        return "bad"
    if HASH_LOCATOR.fullmatch(entry):
        return "hash"
    token, colon, rest = entry.partition(":")
    if colon and REF_TOKEN.fullmatch(token) and REF_ID.fullmatch(rest):
        return "ref"
    return "bad"


class Reading:
    def __init__(self, kind, row, date=None, stored=False):
        self.kind, self.row, self.date, self.stored = kind, row, date, stored
        self.gaps, self.defaults, self.cuts, self.bad = [], [], [], []
        self.over = []          # lists longer than a cap that the check depends on: what was not read, said in words (a record with any is not judged)
        self.reads = {TEMPLATE: self.template, STANDARD: self.standard, PRODUCT: self.product, FEEDBACK: self.feedback}[kind]
        self.f = self.reads()
        self.extra = sorted(k for k in row if not (isinstance(k, str) and k in KEYS[kind]))
        self.gaps = list(dict.fromkeys(self.gaps))

    # ---- helpers ------------------------------------------------------------------------------------------------------
    def gap(self, said):
        self.gaps.append(said)

    def default(self, said):
        self.defaults.append(said)

    def line(self, value, label, cap=TEXT_CAP):
        """One printable line of a value that is a text, else ''. A cut is counted in `cuts`."""
        if not isinstance(value, str):
            return ""
        said, cut = text.one_line(value, cap)
        if cut:
            self.cuts.append(GAP["cut_text"].format(f=label, cap=cap))
        return said

    def text(self, key, absent, cap=TEXT_CAP):
        said = self.line(self.row.get(key), key, cap)
        if not said:
            self.gap(absent)
        return said

    def listing(self, key, cap, label, item_cap=TEXT_CAP):
        """(the entries that are texts, as lines; the whole list was missing). A cut is counted."""
        value = self.row.get(key)
        if not isinstance(value, list):
            return [], True
        if len(value) > cap:
            self.cuts.append(f"{len(value) - cap} {label}")
        out = [self.line(x, label, item_cap) for x in value[:cap] if isinstance(x, str)]
        return [x for x in out if x], False

    def tables(self, key, cap, label, judged=True):
        value = self.row.get(key)
        if not isinstance(value, list):
            return [], True
        if len(value) > cap:
            self.cuts.append(f"{len(value) - cap} {label}")
            if judged:      # levels of a standard are not: a cut one only leaves fewer confidence words, which is stricter
                self.over.append(f"{len(value)} {label.replace(' not stored', '')} where {cap} are read")
        return value[:cap], False

    def version(self, key="version"):
        value = self.row.get(key)
        if type(value) is int and 1 <= value <= VERSION_MAX:
            return value
        self.default(DEFAULT_ROWS[key])
        return 1

    def replaces(self, pattern):
        value = self.row.get("replaces")
        if isinstance(value, str) and pattern.fullmatch(value):
            return value
        if value not in (None, ""):
            self.gap("replaces is not a record id, left out")
        return None

    def marking(self):
        value = self.row.get("marking")
        if not isinstance(value, str) or not value.strip():
            self.gap(GAP["marking_absent"])
            return None
        said = value.strip()
        if markings.known(said):
            return said
        self.gap(GAP["marking_unknown"])
        return "TLP:RED"

    def when(self, key, absent):
        value = self.row.get(key)
        if text.is_date(value):
            return value
        self.gap(absent)
        return None

    def created(self):
        value = self.row.get("created")
        if text.is_date(value):
            return value
        if self.date is not None:
            self.default(DEFAULT_ROWS["created"].format(d=self.date))
        return self.date

    # ---- the four kinds -----------------------------------------------------------------------------------------------
    def template(self):
        f = {"version": self.version(), "family": self.family(), "title": self.text("title", GAP["title"]),
             "audience": self.text("audience", GAP["audience"]), "marking": self.marking()}
        rows, missing = self.tables("sections", SECTIONS_CAP, "sections not stored")
        f["sections"] = [self.template_section(n, r) for n, r in enumerate(rows, 1)]
        if missing or not rows:
            self.gap(GAP["no_sections"])
        standards, missing = self.listing("standards", STANDARDS_CAP, "standards not stored")
        f["standards"] = standards
        if not standards:
            self.gap(GAP["no_standards"])
        f["replaces"] = self.replaces(VERSIONED_REF)
        f["created"] = self.created()
        return f

    def family(self):
        value = self.row.get("family")
        said = text.fold(value) if isinstance(value, str) else ""
        if said in FAMILIES:
            return said
        self.gap(GAP["family"] if value is not None else GAP["field"].format(f="family"))
        return OTHER

    def template_section(self, number, row):
        if not isinstance(row, dict):
            self.gap(f"section {number} is not a table, kept empty")
            row = {}
        name = self.line(row.get("name"), "name of a section", NAME_CAP)
        if not name:
            self.gap(f"section {number} has no name")
        required = row.get("required")
        if type(required) is not bool:
            self.default(DEFAULT_ROWS["required"].format(n=number))
            required = True
        inputs = row.get("inputs")
        kept = []
        if isinstance(inputs, list):
            if len(inputs) > INPUTS_CAP:
                self.cuts.append(f"{len(inputs) - INPUTS_CAP} inputs not stored")
            kept = [x for x in (self.line(i, "input", 200) for i in inputs[:INPUTS_CAP] if isinstance(i, str)) if x]
        return {"name": name, "required": required, "description": self.line(row.get("description"), "description"),
                "inputs": kept}

    def standard(self):
        f = {"version": self.version(), "title": self.text("title", GAP["title"])}
        rows, missing = self.tables("levels", LEVELS_CAP, "levels not stored", judged=False)
        levels = []
        for number, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                self.gap(f"level {number} is not a table, left out")
                continue
            label = self.line(row.get("label"), "label of a level", NAME_CAP)
            if not label:
                self.gap(f"level {number} has no label")
            levels.append({"label": label, "definition": self.line(row.get("definition"), "definition of a level")})
        f["levels"] = levels
        if not levels:
            self.gap(GAP["no_levels"])
        f["usage"] = self.text("usage", GAP["no_usage"])
        f["replaces"] = self.replaces(VERSIONED_REF)
        f["created"] = self.created()
        return f

    def product(self):
        tid = self.row.get("template_id")
        if isinstance(tid, str) and TEMPLATE_ID.fullmatch(tid):
            template_id = tid
        else:
            template_id = None
            self.gap(GAP["no_template"])
        f = {"template_id": template_id, "template_version": self.version("template_version"),
             "title": self.text("title", GAP["title"]), "audience": self.text("audience", GAP["audience"]),
             "marking": self.marking()}
        rows, missing = self.tables("sections", SECTIONS_CAP, "sections not stored")
        sections, number = [], 0
        for row in rows:
            if not isinstance(row, dict):
                self.gap("a section is not a table, left out")
                continue
            name = self.line(row.get("name"), "name of a section", NAME_CAP)
            if not name:
                self.gap("a section has no name")
            statements, _ = self.tables_of(row.get("statements"))
            kept = []
            for statement in statements:
                number += 1
                kept.append(self.statement(number, statement))
            sections.append({"name": name, "statements": kept})
        f["sections"] = sections
        f["by"] = self.text("by", GAP["no_author"])
        f["date"] = self.when("date", GAP["no_date"])
        f["by_model"] = self.by_model()
        f["replaces"] = self.replaces(PRODUCT_ID)
        f["created"] = self.created()
        return f

    def tables_of(self, value):
        if not isinstance(value, list):
            return [], True
        if len(value) > STATEMENTS_CAP:
            self.cuts.append(f"{len(value) - STATEMENTS_CAP} statements not stored")
            self.over.append(f"{len(value)} statements in a section where {STATEMENTS_CAP} are read")
        return value[:STATEMENTS_CAP], False

    def by_model(self):
        value = self.row.get("by_model")
        if value is None:
            self.default(DEFAULT_ROWS["by_model"])
            return False
        if type(value) is bool:
            return value
        said = text.fold(value) if isinstance(value, str) else ""
        if said in ("false", "no", "0"):
            return False
        if said not in ("true", "yes", "1"):
            self.gap("by_model is not a boolean, read as true")
        return True

    def statement(self, number, row):
        where = f"statement {number}: "
        if not isinstance(row, dict):
            self.gap(where + "is not a table, kept empty")
            row = {}
        said = self.line(row.get("text"), "text of a statement")
        if not said:
            self.gap(where + "statement has no text")
        given = row.get("kind")
        kind = text.fold(given) if isinstance(given, str) else ""
        if kind in KIND_WORDS:
            stored_kind = kind
        elif given is None or (isinstance(given, str) and not given.strip()):
            stored_kind = None
            self.gap(where + GAP["kind_missing"])
        else:
            stored_kind = self.line(given if isinstance(given, str) else repr(given), "kind", 100) or None
            self.gap(where + GAP["kind_unknown"])
            kind = ""
        fact = kind == "fact"
        basis = row.get("basis")
        kept = None
        if isinstance(basis, list):
            if len(basis) > BASIS_CAP:
                self.cuts.append(f"{len(basis) - BASIS_CAP} basis entries not stored")
                self.over.append(f"{len(basis)} basis entries in a statement where {BASIS_CAP} are read")
            kept = [x for x in (self.line(b, "basis entry") for b in basis[:BASIS_CAP] if isinstance(b, str)) if x]
            # nothing honest is refused, and nothing that is neither a reference nor a hash with a locator is stored: such an
            # entry may be case data copied in (ruling R5)
            good = [b for b in kept if basis_kind(b) != "bad"]
            if len(good) < len(basis[:BASIS_CAP]):
                self.gap(where + GAP["bad_basis"])
            kept = good
        if fact and not kept:
            self.gap(where + GAP["no_basis"])
        confidence = self.line(row.get("confidence"), "confidence", NAME_CAP) or None
        rests = row.get("rests_on")
        numbers = None
        if isinstance(rests, list):
            if len(rests) > RESTS_CAP:
                self.cuts.append(f"{len(rests) - RESTS_CAP} rests_on entries not stored")
                self.over.append(f"{len(rests)} rests_on entries in a statement where {RESTS_CAP} are read")
            numbers = [n for n in rests[:RESTS_CAP] if type(n) is int and -10 ** 9 < n < 10 ** 9]
        if not fact:
            if confidence is None:
                self.gap(where + GAP["no_confidence"])
            if not numbers:
                self.gap(where + GAP["no_rests"])
        return {"text": said, "kind": stored_kind, "basis": kept, "confidence": confidence, "rests_on": numbers}

    def feedback(self):
        pid = self.row.get("product_id")
        product = pid if isinstance(pid, str) and PRODUCT_ID.fullmatch(pid) else None
        if product is None:
            self.gap(GAP["no_product"])
        digest = self.row.get("product_sha256")
        f = {"product_id": product,
             "product_sha256": digest if isinstance(digest, str) and text.HEX.fullmatch(digest) else None}
        question = self.line(self.row.get("question_id"), "question_id", 200)
        if not question:
            self.gap(GAP["no_question"])
        elif not QUESTION.fullmatch(question):
            self.gap(GAP["bad_question"])
        f["question_id"] = question
        word = self.row.get("answered")
        said = text.fold(word) if isinstance(word, str) else ""
        if said in ANSWERED:
            f["answered"] = said
        elif said:
            f["answered"] = self.line(word, "answered", 100)
            self.gap(GAP["answered"])
        else:
            f["answered"] = ""
            self.gap(GAP["field"].format(f="answered"))
        f["notes"] = self.line(self.row.get("notes"), "notes")
        f["by"] = self.text("by", GAP["no_role"])
        f["date"] = self.when("date", GAP["field"].format(f="date"))
        f["created"] = self.created()
        return f


def references(kind, fields):
    """The references of a record that are checked against a catalogue, in order, each once: the standards a template applies,
    the `<token>:<id>` entries of the basis of a fact, the question of a feedback record. An entry that is a hash with a
    locator is no reference. A standard of a template that is not of the form is kept, with the defaults row that says it was not
    checked."""
    out = []
    if kind == TEMPLATE:
        out = list(fields["standards"])
    elif kind == PRODUCT:
        for section in fields["sections"]:
            for statement in section["statements"]:
                for entry in statement["basis"] or []:
                    if basis_kind(entry) == "ref":
                        out.append(entry)
    elif kind == FEEDBACK and fields["question_id"]:
        out = [fields["question_id"]]
    return list(dict.fromkeys(out))
