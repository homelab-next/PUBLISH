"""The answers (design 'Commands'): get, list, gaps, check, render and export over a data folder of stored records. The command
line and the MCP server both answer with these, so a question gets one answer wherever it is asked. Nothing is written, sent or
fetched; state, trust, staleness and the check are derived here on every call from the records present.
"""

import re

from . import answer as view, check as checks, contract, markings as marks, norm, render, snapshot, store, text
from .canon import sha256
from .library import Library, Refusal
from .model import (ANSWERED, FEEDBACK, FEEDBACK_SET, FOR_WORDS, FORMATS, NOTES, PRODUCT, RECORD_KINDS, ROWS_CAP, STANDARD,
                    STATES, TEMPLATE, TOKEN, TRUST_WORDS, MARKING_ARGS_CAP)
from . import __version__

QUERY_CAP = 200
QUERY_WORDS = 10
KIND_WORDS = (*RECORD_KINDS, "decision")
NO_DATES = "dates were not judged: no --as-of date was given"
STALE_PRODUCT = "stale: the feedback was written against a different version of the product"


def _token(value, name):
    if not isinstance(value, str) or not text.TOKEN.fullmatch(value):
        raise Refusal("bad-input", f"{name} must be a plain token: letters, digits and . _ : @ - (at most 100)")
    return value


def _limit(value):
    if value is None:
        return ROWS_CAP
    if type(value) is not int or not 1 <= value <= ROWS_CAP:
        raise Refusal("bad-input", f"limit must be a whole number from 1 to {ROWS_CAP}")
    return value


def _query(value):
    if not isinstance(value, str) or not value.strip() or len(value) > QUERY_CAP:
        raise Refusal("bad-input", f"query must be a text of 1 to {QUERY_CAP} characters")
    words = re.findall(r"[a-z0-9]+", text.fold(value))
    if not words:
        raise Refusal("bad-input", "query holds no letter or digit")
    return sorted(set(words))[:QUERY_WORDS]


def check_date(value, name="as-of"):
    """None, or a real calendar date YYYY-MM-DD; else a Refusal."""
    if value is not None and not text.is_date(value):
        raise Refusal("bad-input", f"{name} must be a real calendar date written YYYY-MM-DD")
    return value


def parse_markings(given):
    """{ref: [words]} of `--marking <token>:<id>=WORD` arguments, or a Refusal. The ref is a `<token>:<id>` reference."""
    out = {}
    if given is None:
        return out
    if not isinstance(given, (list, tuple)) or len(given) > MARKING_ARGS_CAP:
        raise Refusal("bad-input", f"markings must be a list of at most {MARKING_ARGS_CAP} words <token>:<id>=WORD")
    for entry in given:
        ref, equals, word = entry.partition("=") if isinstance(entry, str) else ("", "", "")
        if not equals or norm.basis_kind(ref) != "ref":
            raise Refusal("bad-input", "a marking is written <token>:<id>=WORD, for example hunt:HNT-0001=TLP:AMBER")
        words = out.setdefault(ref, [])
        if word.strip():                 # a blank word is no marking supplied (decisions: an input with none is never read as weak)
            words.append(word.strip())
    return out


def _notes(library, extra=()):
    return library.folder_notes() + library.overlay.notes + list(extra)


def _unknown(library, ident):
    near = library.nearest(ident)
    word = "ID" if len(near) == 1 else "IDs"
    return Refusal("unknown-id", f"unknown ID {text.safe_id(ident)}" + (f"; nearest valid {word}: {', '.join(near)}" if near else ""),
                   near)


def find(library, ident):
    """The record or decision an ID names, or a Refusal."""
    ident = _token(ident, "id")
    found = library.store.decisions.get(ident) if text.DEC_ID.fullmatch(ident) else library.store.find(ident)
    if found is None:
        if any(d == ident or d.startswith(ident + "@") for d in library.store.duplicates):
            raise Refusal("rejected", f"{ident} is in more than one file, so none is served until a person removes one",
                          notes=library.folder_notes())
        raise _unknown(library, ident)
    return found


def find_product(library, ident):
    found = find(library, ident)
    if not hasattr(found, "kind") or found.kind != PRODUCT:
        raise Refusal("unknown-id", f"{text.safe_id(ident)} is not a product (PRD-NNNN)", library.nearest(ident))
    return found


def stated_notes(library, found):
    """The notes a record or decision with a stated decision carries: always the word `stated` and what it means (P13)."""
    derived, extra = library.derived, []
    if isinstance(found, store.Decision):
        if found.fields["decision"] in ("approve", "reject"):
            extra.append(NOTES["stated"])
        if derived.standing[found.id] == "stale":
            extra.append(NOTES["stale"])
    else:
        if derived.stale_decisions(found.rid):
            extra.append(NOTES["stale"])
        if derived.state[found.rid] in ("approved-stated", "rejected-stated"):
            extra.append(NOTES["stated"])
        if derived.state[found.rid] == "superseded":
            extra.append(f"superseded: {', '.join(derived.replaced_by[found.rid])} supersedes this record; its decisions count "
                         "for nothing")
    return extra


def get(library, ident, section=None, snaps=None):
    """(the answer, whether it is served incomplete)."""
    snaps = snaps or snapshot.load([])
    found = find(library, ident)
    item = library.item(found)
    if section is not None:
        if not isinstance(section, str) or section not in view.SECTIONS[item.kind]:
            raise Refusal("unknown-section", f"unknown section for {text.safe_id(ident)}; the sections of a {item.kind} are: "
                          f"{', '.join(view.SECTIONS[item.kind])}", view.SECTIONS[item.kind])
        body = item.texts.get(section, "")
        missing = [] if section in item.texts else [section]
    else:
        body = "\n\n".join(f"{view.TITLES[name]}\n" + "\n".join(f"  {line}" for line in item.sections[name])
                           for name in item.sections)
        missing = []
    derived, related, stale, staleness = library.derived, [], False, "not-applicable"
    extra = stated_notes(library, found)
    if item.kind == "decision":
        target = library.store.records.get(found.fields["target"])
        if target is not None:
            related.append({"id": target.rid, "kind": target.kind, "word": derived.state[target.rid]})
        stale = item.standing == "stale"
    else:
        for d in derived.decisions_of.get(found.rid, []):
            related.append({"id": d, "kind": "decision", "word": derived.standing[d]})
        for r in derived.replaced_by.get(found.rid, []):
            related.append({"id": r, "kind": library.store.records[r].kind, "word": "superseded-by"})
        stale = bool(derived.stale_decisions(found.rid))
        word, said = snaps.staleness(found.fields)
        staleness = word
        if said:
            extra.append(said)
        stale = stale or word == "stale"
        if found.private:
            extra.append("private: this record comes from the private folder and is always a draft")
    data = {"id": item.id, "kind": item.kind, "title": item.title, "section": section, "text": body, "missing": missing,
            "state": item.state, "standing": item.standing, "sections": list(item.sections), "related": related,
            "staleness": staleness, "sha256": item.sha256, "record": item.fields}
    notes = _notes(library, snaps.notes + list(dict.fromkeys(extra)) + item.notes)
    return contract.answer("get", data, trust=contract.trust(item.status, None, item.line), notes=notes,
                           private=library.private or getattr(found, "private", False)), \
        stale or snaps.problem or library.incomplete() or library.overlay.problem


def list_(library, kind=None, state=None, query=None, limit=None, snaps=None):
    snaps = snaps or snapshot.load([])
    kind = None if kind is None else _token(kind, "kind")
    if kind is not None and text.fold(kind) not in KIND_WORDS:
        raise Refusal("bad-input", f"kind must be one of: {', '.join(KIND_WORDS)}", KIND_WORDS)
    if state is not None and (not isinstance(state, str) or state not in (*STATES, *TRUST_WORDS)):
        raise Refusal("bad-input", f"state must be one of: {', '.join((*STATES, *TRUST_WORDS))}", (*STATES, *TRUST_WORDS))
    words = None if query is None else _query(query)
    limit = _limit(limit)
    rows = []
    pool = [*library.records(), *(library.store.decisions[d] for d in sorted(library.store.decisions))]
    for record in pool:
        item = library.item(record)
        if kind is not None and text.fold(kind) != item.kind:
            continue
        if state is not None and state not in (item.state, item.status):
            continue
        matched = None
        if words is not None:
            f = record.fields
            hay = text.fold(" ".join([item.id, item.kind, f.get("title", ""), *(
                str(v) for k, v in f.items() if isinstance(v, str) and k not in ("content_hash", "schema")),
                *(x for v in f.values() if isinstance(v, list) for x in v if isinstance(x, str))]))
            matched = [w for w in words if w in hay]
            if len(matched) != len(words):
                continue
        rows.append((item, matched))
    shown = []
    for item, matched in rows[:limit]:
        row = {"id": item.id, "kind": item.kind, "title": item.title, "status": item.status, "state": item.state}
        if item.kind != "decision":
            row["version"] = item.record.version
        else:
            row["standing"] = item.standing
        if matched is not None:
            row["matched"] = matched
        shown.append(row)
    more = len(rows) - len(shown)
    notes = _notes(library, snaps.notes + [n for item, _ in rows[:limit] for n in item.notes])
    stale, unknown = False, 0
    for item, _ in rows[:limit]:
        if item.kind == "decision":
            continue
        word, said = snaps.staleness(item.record.fields)
        if word == "stale":
            notes.append(f"{item.id}: {said}")
            stale = True
        unknown += word == "not-known"
    if unknown:
        notes.append(f"staleness not known for {unknown} checked {'record' if unknown == 1 else 'records'}: no catalogue "
                     "snapshot was supplied for the library, so none is shown as fresh")
    if any(row["state"] in ("approved-stated", "rejected-stated") or row.get("standing") == "counts" for row in shown):
        notes.append(NOTES["stated"])
    data = {"total": len(rows), "items": shown, "more": more}
    return contract.answer("list", data, notes=list(dict.fromkeys(notes)), cut=more > 0, private=library.private), \
        stale or snaps.problem or library.incomplete() or library.overlay.problem


def computed_gaps(library, record):
    """[(a gap, whether it is a stale reference)] a record has beyond what was written on it: what it names that is not stored."""
    f, store_, out = record.fields, library.store, []
    if record.kind == TEMPLATE:
        for entry in f["standards"]:
            token, rest = snapshot.split_reference(entry)
            if token == TOKEN and rest and "@" not in rest and store_.live(rest) is None:
                out.append((f"names standard {text.safe_id(rest)}, which is not stored", False))
    elif record.kind == PRODUCT:
        if f["template_id"] and library.template_of(record) is None:
            out.append((f"names template {f['template_id']}@{f['template_version']}, which is not stored", False))
        if f["replaces"] and f["replaces"] not in store_.records:
            out.append((f"replaces {f['replaces']}, which is not stored", False))
    elif record.kind == FEEDBACK and f["product_id"]:
        product = store_.records.get(f["product_id"])
        if product is None:
            out.append((f"names product {f['product_id']}, which is not stored", False))
        elif f["product_sha256"] and f["product_sha256"] != product.bind:
            out.append((STALE_PRODUCT, True))
    return out


def gaps(library, limit=None, snaps=None):
    """The records that have a gap: what was missing or defaulted when it was written, what they name that is not stored, a
    stale reference. A list of gaps alone is exit 0 (family ruling 10); a stale reference is exit 3."""
    snaps = snaps or snapshot.load([])
    limit = _limit(limit)
    found, stale, notes = [], False, []
    for record in library.records():
        if library.derived.superseded(record.rid):
            continue
        shown = view.Shown()
        lines = [shown.line(g, "a gap") for g in record.fields["gap_notes"]]
        lines += [shown.line(g, "a gap") for g, _ in computed_gaps(library, record)]
        word, said = snaps.staleness(record.fields)
        if word == "stale":
            lines.append(shown.line(said, "a gap"))
            stale = True
        if any(bad for _, bad in computed_gaps(library, record)):
            stale = True
        lines = list(dict.fromkeys(lines))
        if lines:
            item = library.item(record)
            found.append({"id": item.id, "kind": item.kind, "title": item.title, "state": item.state, "gaps": lines})
            notes += shown.notes
    rows = found[:limit]
    more = len(found) - len(rows)
    for row in rows:
        notes += library.item(library.store.records[row["id"]]).notes
    if any(row["state"] in ("approved-stated", "rejected-stated") for row in rows):
        notes.append(NOTES["stated"])
    data = {"total": len(found), "items": rows, "more": more}
    return contract.answer("gaps", data, notes=_notes(library, snaps.notes + list(dict.fromkeys(notes))), cut=more > 0,
                           private=library.private), stale or snaps.problem or library.incomplete() or library.overlay.problem


def derive_check(library, product, arguments, snaps):
    """(the Result of the check, the notes, whether it is served incomplete): THE CHECK of one product over the records present."""
    template = library.template_of(product)
    given, notes = library.supplied(product, arguments)
    result = checks.run(product.fields, template.fields if template is not None else None,
                        library.confidence_words(template), library.derived.state[product.rid], given, over=product.over,
                        template_over=template.over if template is not None else ())
    stale = False
    if template is not None and library.derived.superseded(template.rid):
        notes.append(f"template {template.rid} is superseded by {', '.join(library.derived.replaced_by[template.rid])}: "
                     "that is a note, not a reason")
    if template is not None and template.private:
        notes.append(f"private: the template {template.rid} comes from the private folder")
    word, said = snaps.staleness(product.fields)
    if said:
        notes.append(said)
    stale = word == "stale"
    return result, notes + stated_notes(library, product), stale


def check(library, ident, arguments=None, snaps=None):
    """(the answer, whether it is served incomplete): `releasable: yes|no` with every reason."""
    snaps = snaps or snapshot.load([])
    product = find_product(library, ident)
    result, extra, stale = derive_check(library, product, arguments or {}, snaps)
    item = library.item(product)
    shown = view.Shown()
    inputs = [{"ref": shown.line(ref, "an input", 200), "marking": word} for ref, word in result.inputs]
    reasons = result.reasons
    data = {"id": product.rid, "releasable": "yes" if result.releasable else "no", "reasons": reasons,
            "state": item.state, "marking": result.marking, "strictest_input_marking": result.floor, "inputs": inputs,
            "template": f"{product.fields['template_id']}@{product.fields['template_version']}"
                        if product.fields["template_id"] else None,
            "sha256": product.bind,
            "text": f"releasable: {'yes' if result.releasable else 'no'}\n" + "".join(f"reason: {r}\n" for r in reasons).rstrip("\n")}
    data["text"] = data["text"].rstrip("\n")
    extra += ["releasable is a check of form and of a stated approval, not of truth: the host keeps the release gate"]
    notes = _notes(library, snaps.notes + list(dict.fromkeys(extra + result.notes)) + item.notes + shown.notes)
    return contract.answer("check", data, trust=contract.trust(item.status, None, item.line), notes=notes,
                           private=library.private), stale or snaps.problem or library.incomplete() or library.overlay.problem


def render_(library, ident, fmt="markdown", arguments=None, snaps=None):
    """(the answer, whether it is served incomplete): the product as text, with NOT RELEASABLE and its reasons first when the
    check says no."""
    if fmt not in FORMATS:
        raise Refusal("bad-input", f"format must be one of: {', '.join(FORMATS)}", FORMATS)
    snaps = snaps or snapshot.load([])
    product = find_product(library, ident)
    result, extra, stale = derive_check(library, product, arguments or {}, snaps)
    shown = view.Shown()
    body = render.build(product.fields, result, fmt, shown)
    item = library.item(product)
    data = {"id": product.rid, "format": fmt, "releasable": "yes" if result.releasable else "no", "reasons": result.reasons,
            "state": item.state, "sha256": product.bind, "text": body}
    extra += ["nothing was written or sent: this is a printing of the product, and the host keeps the release gate"]
    notes = _notes(library, snaps.notes + list(dict.fromkeys(extra + result.notes)) + shown.notes)
    return contract.answer("render", data, trust=contract.trust(item.status, None, item.line), notes=notes,
                           private=library.private), stale or snaps.problem or library.incomplete() or library.overlay.problem


def export(library, target, as_of=None, snaps=None):
    """(the answer, incomplete): the feedback as `publish-feedback-set/1`, for a library that reads it (asq or learn)."""
    snaps = snaps or snapshot.load([])
    if not isinstance(target, str) or target not in FOR_WORDS:
        raise Refusal("bad-input", f"--for must be one of: {', '.join(FOR_WORDS)}", FOR_WORDS)
    check_date(as_of)
    entries, notes, stale, left = [], [], False, 0
    for record in library.store.of_kind(FEEDBACK):
        f, shown = record.fields, view.Shown()
        if as_of is not None and (f["date"] or "") > as_of:
            left += 1
            continue
        product = library.store.records.get(f["product_id"]) if f["product_id"] else None
        digest = f["product_sha256"] or (product.bind if product is not None else "")
        if product is not None and f["product_sha256"] and f["product_sha256"] != product.bind:
            notes.append(f"{record.id}: {STALE_PRODUCT}")
            stale = True
        if target == "asq":
            entries.append({"question_id": shown.line(f["question_id"], f"question of {record.id}", 200),
                            "product_id": f["product_id"] or "", "product_sha256": digest, "answered": f["answered"],
                            "notes": shown.line(f["notes"], f"notes of {record.id}"), "by": shown.line(f["by"], f"by of {record.id}"),
                            "date": f["date"] or ""})
        else:
            if f["answered"] == "yes":
                continue
            entries.append({"product_id": f["product_id"] or "", "product_sha256": digest,
                            "missing": shown.line(f["notes"], f"notes of {record.id}"),
                            "by": shown.line(f["by"], f"by of {record.id}"), "date": f["date"] or ""})
        notes += shown.notes
    if left:
        notes.append(f"{left} feedback records dated after {as_of} were left out")
    if as_of is None:
        notes.append(NO_DATES)
    data = {"schema": FEEDBACK_SET, "library": target, "version": __version__, "generated": as_of, "as_of": as_of,
            "entries": entries, "more": 0}
    notes.append("nothing was written: this is a document for a person or the host to place; PUBLISH writes into no library")
    document = contract.answer("export", data, notes=_notes(library, snaps.notes + list(dict.fromkeys(notes))),
                               private=library.private)
    return document, stale or bool(left) or snaps.problem or library.incomplete() or library.overlay.problem


def run(lib, command, snaps=None, **arguments):
    """(the answer, the exit code) of a command over a library; a Refusal becomes a failure answer."""
    try:
        if command == "get":
            document, incomplete = get(lib, arguments.get("id"), arguments.get("section"), snaps)
        elif command == "list":
            document, incomplete = list_(lib, arguments.get("kind"), arguments.get("state"), arguments.get("query"),
                                         arguments.get("limit"), snaps)
        elif command == "gaps":
            document, incomplete = gaps(lib, arguments.get("limit"), snaps)
        elif command == "check":
            document, incomplete = check(lib, arguments.get("id"), parse_markings(arguments.get("markings")), snaps)
        elif command == "render":
            document, incomplete = render_(lib, arguments.get("id"), arguments.get("format") or "markdown",
                                           parse_markings(arguments.get("markings")), snaps)
        elif command == "export":
            document, incomplete = export(lib, arguments.get("target"), arguments.get("as_of"), snaps)
        else:
            raise ValueError(command)
    except Refusal as refusal:
        document, incomplete = contract.failure(command, refusal.code, str(refusal), nearest=refusal.nearest,
                                                notes=refusal.notes, private=lib.private), False
    return document, contract.exit_of(document, incomplete)
