"""Computed state and trust (decisions.md, design 3.4, 5): derived on every read from the records present, never read from a file.

A hand-edited record cannot raise a state: only the stored records and the hashes decide it. `derive` has no clock and no
environment, and writes nothing.

The order of the state table: superseded, approved-stated, rejected-stated, draft. A template or a standard version is superseded
when a higher version of its ID is stored, and any record is superseded when another stored record names it in `replaces`. A
decision is valid when its `target_sha256` is the binding hash of the record it names and, for a product, its `template_sha256` is
the binding hash of the template the product follows (a decision with no such key is an older one: it counts for nothing); a decision that is not valid counts for
nothing and is reported as stale. Of the valid decisions on a record the later date wins, then the higher DEC number: the
winner's word gives the state. A feedback record has no state.
"""

from . import text
from .model import DECISION_WORDS, FEEDBACK, PRODUCT, STANDARD, TEMPLATE, VERSIONED


class Derived:
    def __init__(self, store):
        self.store = store
        self.notes = []
        self.replaced_by = {}        # rid -> [the rids that supersede it]
        self.standing = {}           # DEC id -> its standing (model.STANDINGS)
        self.winner = {}             # rid -> the decision that counts
        self.state = {}              # rid -> its state, None for a feedback record
        self.decisions_of = {}       # rid -> [DEC ids that name it]

    def superseded(self, rid):
        return rid in self.replaced_by

    def stale_decisions(self, rid):
        return [d for d in self.decisions_of.get(rid, []) if self.standing[d] == "stale"]

    def trust(self, record):
        """The trust word of a record: nothing is above `drafted` here, and `skeleton` is a record with no title and no content
        of its own. `reviewed` and `tested` wait for an authenticated record from the host, which a file cannot be."""
        f = record.fields
        if record.kind == PRODUCT:
            own = f["title"] or any(s["text"] for sec in f["sections"] for s in sec["statements"])
        elif record.kind == TEMPLATE:
            own = f["title"] or f["sections"]
        elif record.kind == STANDARD:
            own = f["title"] or f["levels"] or f["usage"]
        else:
            own = f["notes"] or f["answered"] or f["question_id"]
        return "drafted" if own else "skeleton"


def _targets(store, record):
    named = record.fields.get("replaces")
    if named is None:
        return []
    if record.kind == PRODUCT:
        found = store.records.get(named)
        return [found] if found is not None and found.kind == PRODUCT else []
    if "@" in named:
        found = store.records.get(named)
        return [found] if found is not None and found.kind == record.kind else []
    return [r for r in store.versions(named) if r.kind == record.kind and not (r.id == record.id and r.version >= record.version)]


def template_bind(store, product):
    """The binding hash of the template a product names, or None where it is not stored."""
    found = store.records.get(f"{product.fields.get('template_id')}@{product.fields.get('template_version')}")
    return found.bind if found is not None and found.kind == TEMPLATE else None


def _binds_template(store, product, fields):
    """Whether a decision on a product binds the template as it is stored now: the key is there and its hash is the template's."""
    return "template_sha256" in fields and fields["template_sha256"] == template_bind(store, product)


def derive(store):
    d = Derived(store)
    records = store.records
    for record in store.ordered():
        if record.kind in VERSIONED:
            for other in store.versions(record.id):
                if other.version < record.version:
                    d.replaced_by.setdefault(other.rid, []).append(record.rid)
    for record in store.ordered():
        named = record.fields.get("replaces")
        if named is None:
            continue
        targets = _targets(store, record)
        if named in (record.rid, record.id) and not targets:
            d.notes.append(f"{record.rid} names itself in replaces")
        # a replaces that names a record that is not stored is a gap (family ruling 4), said by `gaps`, not a note here
        for target in targets:
            if target.rid != record.rid:
                d.replaced_by.setdefault(target.rid, []).append(record.rid)
    valid = {}
    for decision in sorted(store.decisions.values(), key=lambda x: x.number):
        f = decision.fields
        record = records.get(f["target"])
        if record is None:
            d.standing[decision.id] = "orphan"
            d.notes.append(f"{decision.id} names {text.safe_id(f['target'])}, which is not stored")
            continue
        d.decisions_of.setdefault(record.rid, []).append(decision.id)
        if d.superseded(record.rid):
            d.standing[decision.id] = "superseded"
        elif f["decision"] not in DECISION_WORDS:
            d.standing[decision.id] = "unrecognised"
        elif f["target_sha256"] != record.bind:
            d.standing[decision.id] = "stale"
        elif record.kind == PRODUCT and not _binds_template(store, record, f):
            d.standing[decision.id] = "stale"
            d.notes.append(f"{decision.id} does not bind the template of {record.rid} as it is stored now (or was written before the "
                           "template was bound): a new decision is needed")
        else:
            d.standing[decision.id] = "outweighed"
            valid.setdefault(record.rid, []).append(decision)
    for rid, decisions in valid.items():
        best = max(decisions, key=lambda x: (x.fields["date"], x.number))
        d.winner[rid] = best
        d.standing[best.id] = "counts"
    for record in store.ordered():
        rid, won = record.rid, d.winner.get(record.rid)
        if record.kind == FEEDBACK:
            d.state[rid] = None
        elif d.superseded(rid):
            d.state[rid] = "superseded"
        elif won is not None:
            d.state[rid] = "approved-stated" if won.fields["decision"] == "approve" else "rejected-stated"
        else:
            d.state[rid] = "draft"
    d.notes = sorted(set(d.notes))
    return d
