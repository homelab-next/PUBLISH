"""One record as it may be shown: every text from a record is read as one printable line, with limits, and then screened
(design 'Text is hostile'). The sections of an item, its title, its status line and its safe form are made here; nothing else
reads a record's text for showing.
"""

from . import text
from .model import DECISION_KIND, FEEDBACK, LIST_CAP, NAME_CAP, PRODUCT, STANDARD, TEMPLATE, TEXT_CAP

TITLES = {"summary": "Summary", "sections": "Sections", "standards": "Standards", "levels": "Levels", "usage": "Usage",
          "statements": "Statements", "notes": "Notes", "gaps": "Gaps and defaults", "references": "References",
          "reason": "Reason"}
SECTIONS = {
    TEMPLATE: ("summary", "sections", "standards", "references", "gaps"),
    STANDARD: ("summary", "levels", "usage", "references", "gaps"),
    PRODUCT: ("summary", "statements", "references", "gaps"),
    FEEDBACK: ("summary", "notes", "references", "gaps"),
    DECISION_KIND: ("summary", "reason"),
}
ALL_SECTIONS = tuple(sorted({s for names in SECTIONS.values() for s in names}))


class Shown:
    """Reads texts as lines and keeps the notes that say what was cut or withheld. A note is said once."""

    def __init__(self):
        self.notes = []

    def note(self, said):
        if said not in self.notes:
            self.notes.append(said)

    def line(self, value, label, cap=TEXT_CAP):
        line, cut, withheld = text.shown_class(value, cap)
        if cut:
            self.note(f"cut: {label} is longer than {cap} characters")
        if withheld:
            self.note(f"withheld: {label} ({withheld})")
        return line

    def lines(self, values, label, cap=TEXT_CAP):
        """The entries of a list, each one line; no more than LIST_CAP of them."""
        if len(values) > LIST_CAP:
            self.note(f"cut: {label} has {len(values)} entries; {LIST_CAP} are shown")
        return [self.line(value, label, cap) for value in values[:LIST_CAP]]

    def value(self, value, label):
        """A field's value in a form that holds only lines, whole numbers, booleans and nothing."""
        if isinstance(value, str):
            return self.line(value, label)
        if isinstance(value, list):
            if len(value) > LIST_CAP:
                self.note(f"cut: {label} has {len(value)} entries; {LIST_CAP} are shown")
            return [self.value(inner, label) for inner in value[:LIST_CAP]]
        if isinstance(value, dict):
            return {self.line(key, label, 100): self.value(inner, label) for key, inner in sorted(value.items())}
        return value


def title(record, shown):
    return shown.line(record.fields["title"], f"the title of {record.id}") or "(no title)" if record.kind != FEEDBACK \
        else shown.line(record.fields["question_id"], f"the question of {record.id}") or "(no question)"


def decision_title(decision, shown):
    f = decision.fields
    return f"{f['decision'] or 'an unknown decision'} of {shown.line(f['target'], 'target', 100)}"


def reference_lines(shown, ident, checks):
    out = []
    for row in checks:
        said = shown.line(row["ref"], f"reference of {ident}", 200)
        if row["checked"]:
            c = row["catalogue"]
            out.append(f"{said} checked against: {shown.line(c['library'], f'catalogue of {ident}', 100)} "
                       f"{shown.line(c['version'], f'catalogue of {ident}', 100)}; catalogue_sha256: {c['content_sha256']}; "
                       f"item_sha256: {row['item_sha256']}")
        elif row["reason"]:
            out.append(f"{said} not checked: {shown.line(row['reason'], f'references of {ident}')}")
    return out


def statement_lines(shown, ident, f):
    """The numbered statements of a product, section by section, each as lines."""
    out, number = [], 0
    for section in f["sections"]:
        out.append(f"section: {shown.line(section['name'], f'a section of {ident}', NAME_CAP)}")
        for st in section["statements"]:
            number += 1
            kind = st["kind"] if st["kind"] in ("fact", "judgement") else "unstated"
            label = f"statement {number} of {ident}"
            out.append(f"  {number}. {kind}: {shown.line(st['text'], label)}")
            if st["basis"]:
                out.append("     basis: " + "; ".join(shown.lines(st["basis"], label)))
            if st["confidence"]:
                out.append("     confidence: " + shown.line(st["confidence"], label, NAME_CAP))
            if st["rests_on"]:
                out.append("     rests on: " + ", ".join(str(n) for n in st["rests_on"]))
    return out


def sections(record, derived, shown, holders=None):
    """{section name: the lines of it} for the sections the record has something under, in the order of SECTIONS."""
    f, ident, kind = record.fields, record.id, record.kind
    out = {}

    def say(name, key, value, cap=TEXT_CAP):
        out.setdefault(name, []).append(f"{key}: {shown.line(value, f'{key} of {ident}', cap)}")

    say("summary", "kind", kind)
    if record.version is not None:
        say("summary", "version", str(record.version))
    if derived.state[record.rid] is not None:
        say("summary", "state", derived.state[record.rid])
    if f.get("created"):
        say("summary", "created", f["created"])
    if f.get("replaces"):
        say("summary", "replaces", f["replaces"])
    if kind == TEMPLATE:
        say("summary", "family", f["family"])
        say("summary", "audience", f["audience"])
        say("summary", "marking", f["marking"] or "")
    elif kind == PRODUCT:
        say("summary", "template", f"{f['template_id'] or ''}@{f['template_version']}")
        say("summary", "audience", f["audience"])
        say("summary", "marking", f["marking"] or "")
        say("summary", "by", f["by"])
        say("summary", "date", f["date"] or "")
        say("summary", "by_model", "true" if f["by_model"] else "false")
        who = (holders or {}).get(text.fold(f["audience"]))
        if who:
            say("summary", "audience_held_by", ", ".join(who))
    elif kind == FEEDBACK:
        for key in ("product_id", "product_sha256", "question_id", "answered", "by", "date"):
            say("summary", key, f[key] or "", 200)
    if record.private:
        say("summary", "private", "yes")
    if kind == TEMPLATE:
        for number, s in enumerate(f["sections"], 1):
            line = f"{number}. {shown.line(s['name'], f'a section of {ident}', NAME_CAP)} ({'required' if s['required'] else 'optional'})"
            if s["description"]:
                line += ": " + shown.line(s["description"], f"description of a section of {ident}")
            out.setdefault("sections", []).append(line)
            if s["inputs"]:
                out["sections"].append("   inputs: " + ", ".join(shown.lines(s["inputs"], f"inputs of {ident}", 200)))
        for item in shown.lines(f["standards"], f"standards of {ident}", 200):
            out.setdefault("standards", []).append(item)
    elif kind == STANDARD:
        for number, level in enumerate(f["levels"], 1):
            out.setdefault("levels", []).append(
                f"{number}. {shown.line(level['label'], f'a level of {ident}', NAME_CAP)}: "
                f"{shown.line(level['definition'], f'a level of {ident}')}")
        if f["usage"]:
            out["usage"] = [shown.line(f["usage"], f"usage of {ident}")]
    elif kind == PRODUCT:
        lines = statement_lines(shown, ident, f)
        if lines:
            out["statements"] = lines
    elif kind == FEEDBACK and f["notes"]:
        out["notes"] = [shown.line(f["notes"], f"notes of {ident}")]
    refs = reference_lines(shown, ident, f["reference_checks"])
    if refs:
        out["references"] = refs
    for key, name in (("gap_notes", "gap"), ("defaults", "default")):
        for item in shown.lines(f[key], f"{key} of {ident}"):
            out.setdefault("gaps", []).append(f"{name}: {item}")
    return {name: out[name] for name in SECTIONS[kind] if name in out}


def decision_sections(decision, derived, shown):
    f = decision.fields
    out = {"summary": []}
    for key in ("target", "decision", "by", "date"):
        out["summary"].append(f"{key}: {shown.line(str(f[key]), f'{key} of {decision.id}', 200)}")
    out["summary"].append(f"standing: {derived.standing[decision.id]}")
    if f["reason"]:
        out["reason"] = [shown.line(f["reason"], f"reason of {decision.id}")]
    return out


def safe_record(record, shown):
    """The record as a form that holds only lines, numbers and booleans."""
    fields = {key: shown.value(value, f"{key} of {record.id}") for key, value in sorted(record.fields.items())}
    fields["id"] = record.id
    return fields


def status_line(status, state=None, standing=None):
    if state is not None:
        return f"status: {status}; state: {state}"
    if standing is not None:
        return f"status: {status}; standing: {standing}"
    return f"status: {status}"
