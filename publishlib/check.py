"""THE CHECK (design 3): whether a product is releasable, derived on every read from the product and what it rests on, and never
stored. A pure part: no clock, no environment, no file; the caller gives the fields of the product, of its template, the words
of the confidence standard, the computed state of the product and the input markings it was given.

`releasable` is a check of FORM and of a stated approval, never of truth: it says every reason a product is not ready, in the
design's exact words, in one order: the template that is not stored, the required sections of the template, each statement in order, the marking, the
marking against the strictest input, the inputs that have no marking (sorted), and last whether a person's approval is stated.
"""

from . import markings, norm, text
from .model import NAME_CAP



def no_template(f, notes=None):
    """The reason for a template that is not stored (ruling R6): it names the template, so a reader knows which."""
    return f"template '{name_of(str(f.get('template_id')), notes)}@{f.get('template_version')}' is not stored, so its required sections cannot be checked"


class Result:
    def __init__(self):
        self.reasons = []
        self.inputs = []          # [(ref, the marking it was given, as read, or None)]
        self.marking = None       # the product's marking as read, or None
        self.floor = None         # the strictest input marking, or None
        self.notes = []

    @property
    def releasable(self):
        return not self.reasons


def name_of(value, notes=None):
    """A name as a reason may say it: one line, screened. A name the screen withheld is said in `notes` (which field)."""
    line, _, cls = text.shown_class(value, NAME_CAP)
    if cls is not None and notes is not None:
        notes.append(f"withheld: a name in a reason ({cls})")
    return line


def key(name):
    """A section name as it is matched: one line, lower case."""
    return text.fold(name) if isinstance(name, str) else ""


def statements(f):
    """[(number, section name, statement)] for every statement of the product, numbered from 1 across its sections in order."""
    out, number = [], 0
    for section in f["sections"]:
        for statement in section["statements"]:
            number += 1
            out.append((number, section["name"], statement))
    return out


def inputs_of(f):
    """The inputs of a product: every `<token>:<id>` reference in a basis list, each once, in order of appearance."""
    found = []
    for _, _, statement in statements(f):
        for entry in statement["basis"] or []:
            if norm.basis_kind(entry) == "ref" and entry not in found:
                found.append(entry)
    return found


def run(f, template, words, state, supplied, over=(), template_over=()):
    """The Result of a product `f` (its stored fields) with its template's fields (None: not stored), the confidence words, its
    computed state and `supplied` ({ref: the marking word the strictest of the arguments and the overlay give})."""
    out = Result()
    reasons = out.reasons

    def _name(value):
        return name_of(value, out.notes)

    given = f["marking"]
    marked = isinstance(given, str) and bool(given.strip())
    if marked:
        out.marking = markings.read(given.strip())
    refs = sorted(inputs_of(f))
    seen = []
    for ref in refs:
        if ref in supplied:
            word = markings.read(supplied[ref])
            out.inputs.append((ref, word))
            seen.append(word)
        else:
            out.inputs.append((ref, None))
    out.floor = markings.strictest(seen)
    for said in over:
        reasons.append(f"product is longer than it can be read ({_name(said)}), so it cannot be judged")
    for said in template_over:
        reasons.append(f"template is longer than it can be read ({_name(said)}), so its required sections cannot be checked")
    if template is None:
        reasons.append(no_template(f, out.notes))
    else:
        for required in (s for s in template["sections"] if s["required"]):
            wanted = key(required["name"])
            filled = any(key(s["name"]) == wanted and any(st["text"] for st in s["statements"]) for s in f["sections"])
            if not filled:
                reasons.append(f"required section '{_name(required['name'])}' is missing or empty")
    allowed = {text.fold(w) for w in words}
    total = len(statements(f))
    for number, section, statement in statements(f):
        where = f"in section '{_name(section)}' statement {number}"
        kind = statement["kind"] if statement["kind"] in ("fact", "judgement") else None
        if kind is None:
            reasons.append(f"statement {where} has kind missing, read as judgement")
        if kind == "fact":
            if not any(norm.basis_kind(b) in ("ref", "hash") for b in statement["basis"] or []):
                reasons.append(f"fact {where} has no basis")
        else:
            confidence = statement["confidence"]
            if not (isinstance(confidence, str) and text.fold(confidence) in allowed):
                reasons.append(f"judgement {where} has no confidence word")
            rests = [n for n in statement["rests_on"] or [] if type(n) is int]
            if not rests:
                reasons.append(f"judgement {where} rests on nothing")
            for n in dict.fromkeys(rests):
                if n == number:
                    reasons.append(f"judgement {where} rests on itself")
                elif not 1 <= n <= total:
                    reasons.append(f"judgement {where} rests on statement {n}, which does not exist")
        if f["by_model"]:
            reasons.append(f"statement {where} is suggested (model-drafted, not taken by a person)")
    if not marked:
        reasons.append("marking is missing")
    elif out.floor is not None and markings.weaker(out.marking, out.floor):
        reasons.append(f"marking {out.marking} is weaker than the strictest input marking {out.floor}")
    for ref in refs:
        if ref not in supplied:
            reasons.append(f"input {_name(ref)} has no marking supplied")
    if state != "approved-stated":
        reasons.append("product is not approved-stated")
    out.reasons = list(dict.fromkeys(reasons))     # a reason is said once, in the order it was found
    return out
