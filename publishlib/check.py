"""THE CHECK (design 3): whether a product is releasable, derived on every read from the product and what it rests on, and never
stored. A pure part: no clock, no environment, no file; the caller gives the fields of the product, of its template, the words
of the confidence standard, the computed state of the product and the input markings it was given.

`releasable` is a check of FORM and of a stated approval, never of truth: it says every reason a product is not ready, in the
design's exact words, in one order: the marking, the inputs that have no marking, the marking against the strictest input, the
required sections of the template, each statement in order, and last whether a person's approval is stated.
"""

from . import markings, norm, text
from .model import NAME_CAP

NO_TEMPLATE = "the template is not stored, so its required sections cannot be checked"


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


def _name(value):
    return text.shown(value, NAME_CAP)[0]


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


def run(f, template, words, state, supplied):
    """The Result of a product `f` (its stored fields) with its template's fields (None: not stored), the confidence words, its
    computed state and `supplied` ({ref: the marking word the strictest of the arguments and the overlay give})."""
    out = Result()
    reasons = out.reasons
    given = f["marking"]
    if not isinstance(given, str) or not given.strip():
        reasons.append("marking is missing")
    else:
        out.marking = markings.read(given.strip())
    seen = []
    for ref in inputs_of(f):
        if ref in supplied:
            word = markings.read(supplied[ref])
            out.inputs.append((ref, word))
            seen.append(word)
        else:
            out.inputs.append((ref, None))
            reasons.append(f"input {_name(ref)} has no marking supplied")
    out.floor = markings.strictest(seen)
    if out.marking is not None and out.floor is not None and markings.weaker(out.marking, out.floor):
        reasons.append(f"marking {out.marking} is weaker than the strictest input marking {out.floor}")
    if template is None:
        reasons.append(NO_TEMPLATE)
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
    if state != "approved-stated":
        reasons.append("product is not approved-stated")
    out.reasons = list(dict.fromkeys(reasons))     # a reason is said once, in the order it was found
    return out
