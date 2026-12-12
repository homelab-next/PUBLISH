"""Intake (design 2): `publish add FILE...` reads TOML or JSON files a person filled from a template, as HOSTILE input, and stores
them as `publish-template/1`, `publish-standard/1`, `publish-product/1` or `publish-feedback/1` records (and a
`publish-decision/1` file as a stated decision, when it names a stored record and its exact hash).

Nothing in a file is trusted. Each field is read by its own closed rule (`norm.Reading`): a field of the wrong type, missing, odd or
too long is a gap note or a default (design 2.5), never a refusal and never a traceback. A file is left out only when it cannot be
read at all (too large, a link, not a regular file, not there) or is one of the three unreadable cases of design 2.4: not valid
TOML or JSON, not a table, a `schema` that is not one of ours; a file with no `schema` is read as the kind its ID or its keys say,
and left out, named, when they say none. A template or a standard whose ID and version are already stored, or that a file earlier
in the same call holds, is not stored (a record is written once); one whose `replaces` would make a cycle is not stored either. A
product or a feedback record is given the next number (highest plus one, in the order of the sorted file names). The readable files
are stored, the rest named, exit 3; exit 2 when no file was readable; exit 1 when readable files were all refused. Records are
written once, whole, never over another (publishlib.write); the folder as it would be goes through
`checkhook.check_before_write` once, before anything is written.

The library reads the files it is given and writes its own records under the data folder, and nothing else.
"""

import hashlib
import json
import os
import re
import tomllib

from . import contract, norm, state as state_module, store as store_module, text, write
from .canon import dumps, sha256
from .files import Unreadable, read_file
from .model import (DECISION, DECISION_WORDS, DEFAULT_ROWS, FEEDBACK, FOLDER, GAP, GAP_NOTES_CAP, DEFAULTS_CAP, INTAKE_FILES_CAP,
                    KEYS, NOTE_CAP, NUMBERED, PRODUCT, REF_DEFAULT, REF_GAP, REF_REASON, RECORD_KINDS, ROWS_CAP, SCHEMAS,
                    STANDARD, TEMPLATE, VERSIONED)
from .snapshot import matches, split_reference

UNKNOWN_SHOWN = 5
KIND_OF_SCHEMA = {schema: kind for kind, schema in SCHEMAS.items()}
ID_PREFIX = (("tpl.", TEMPLATE), ("std.", STANDARD), ("PRD-", PRODUCT), ("FBK-", FEEDBACK))


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key twice")
    return found


def _no_constant(name):
    raise ValueError("a constant")


def parse(raw):
    """The table of a file, or Unreadable (the three unreadable cases of design 2.4). JSON or TOML."""
    try:
        said = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("is not valid TOML or JSON") from None
    document = None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        try:
            document = tomllib.loads(said)
        except (ValueError, RecursionError, OverflowError):
            raise Unreadable("is not valid TOML or JSON") from None
    if not isinstance(document, dict):
        raise Unreadable("is not a table")
    schema = document.get("schema")
    if "schema" in document and not (isinstance(schema, str) and (schema in KIND_OF_SCHEMA or schema == DECISION)):
        raise Unreadable("does not say the schema of one of PUBLISH's records: " + ", ".join([*SCHEMAS.values(), DECISION]))
    return document


def kind_of(row):
    """The kind a document is read as: its schema's, else its ID's prefix, else what its keys say; None where nothing says."""
    schema = row.get("schema")
    if isinstance(schema, str) and schema in KIND_OF_SCHEMA:
        return KIND_OF_SCHEMA[schema]
    ident = row.get("id")
    if isinstance(ident, str):
        for prefix, kind in ID_PREFIX:
            if ident.startswith(prefix):
                return kind
    for key, kind in (("template_id", PRODUCT), ("product_id", FEEDBACK), ("levels", STANDARD), ("family", TEMPLATE),
                      ("sections", PRODUCT)):
        if key in row:
            return kind
    return None


def _name(path):
    base = os.path.basename(os.fspath(path).rstrip("/")) or "?"
    return text.shown_class(base, 100)


def _name_key(path):
    return os.path.basename(os.fspath(path).rstrip("/"))


def _more(notes):
    if len(notes) <= NOTE_CAP:
        return notes
    return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes"]


def _refuse(command, code, message, library, problems=(), nearest=()):
    document = contract.failure(command, code, message, problems=list(problems)[:20], nearest=nearest, private=library.private)
    return document, contract.exit_of(document)


# ---- the check of the references against the snapshots --------------------------------------------------------------------------

def check_references(kind, fields, snaps):
    """(the rows of reference_checks, the gap notes, the defaults rows): one row per reference (design 2.6)."""
    rows, gaps, defaults = [], [], []
    for entry in norm.references(kind, fields):
        row = {"ref": entry, "checked": False, "catalogue": None, "item_sha256": None, "reason": None}
        rows.append(row)
        token, _ = split_reference(entry)
        if token is None or not text.TOKEN.fullmatch(token):
            defaults.append(REF_DEFAULT["no_reference"])
            row["reason"] = REF_REASON["no_reference"]
            continue
        label = text.safe_id(token)
        snap = snaps.get(token)
        if snap is None:
            defaults.append(REF_DEFAULT["no_snapshot"].format(t=label))
            row["reason"] = REF_REASON["no_snapshot"].format(t=label)
            continue
        ids = matches(snap, entry)
        if len(ids) == 1:
            row.update(checked=True, item_sha256=snap.ids[ids[0]],
                       catalogue={"library": snap.library, "version": snap.version, "content_sha256": snap.content_sha256})
        elif not ids:
            gaps.append(REF_GAP["none"].format(t=label))
            row["reason"] = gaps[-1]
        else:
            gaps.append(REF_GAP["many"].format(t=label, n=len(ids)))
            row["reason"] = gaps[-1]
    return rows, list(dict.fromkeys(gaps)), list(dict.fromkeys(defaults))


# ---- one document read as a record -------------------------------------------------------------------------------------------

def _digest_of(row):
    try:
        return hashlib.sha256(repr(sorted((str(k), repr(v)) for k, v in row.items())).encode("utf-8", "replace")).hexdigest()
    except RecursionError:
        return hashlib.sha256(b"unreadable").hexdigest()


def id_of(kind, row, title):
    """(the ID of a template or a standard, the gap notes about it): its own when it is `<prefix>.<slug>`, else one made from what
    it says, else from a hash of it (the same document is always the same ID)."""
    prefix = "tpl" if kind == TEMPLATE else "std"
    pattern = norm.TEMPLATE_ID if kind == TEMPLATE else norm.STANDARD_ID
    ident = row.get("id") if isinstance(row.get("id"), str) else None
    if ident is not None and pattern.fullmatch(ident) and not text.hides(ident):
        return ident, []
    rest = ident.split(".", 1)[1] if ident and "." in ident else ident
    slug = (norm.slug_of(rest) if rest else None) or norm.slug_of(title)
    made = f"{prefix}.{slug}" if slug else f"{prefix}.unnamed-{_digest_of(row)[:12]}"
    said = f"id not stated, made from the title: {made}" if ident is None else f"id not of the form {prefix}.<slug>, made: {made}"
    return made, [said]


def make_record(kind, row, snaps, date):
    """(the record as it is stored but for its ID and hash, the notes for the answer, the cuts, what is over a cap the check depends on): one document."""
    reading = norm.Reading(kind, row, date)
    f = dict(reading.f)
    notes = []
    rows, ref_gaps, ref_defaults = check_references(kind, f, snaps)
    every = list(dict.fromkeys(reading.gaps + ref_gaps))
    kept, dropped = every[:GAP_NOTES_CAP], max(0, len(every) - GAP_NOTES_CAP)
    cuts = []
    for item in reading.cuts:
        m = re.fullmatch(r"([0-9]+) (.+)", item)
        cuts.append(f"cut: {m.group(1)} {m.group(2)}" if m and not item.startswith("cut:") else item)
    cuts = list(dict.fromkeys(cuts))
    if dropped:
        cuts.append(f"cut: {dropped} gap notes not stored")
    f.update({"schema": SCHEMAS[kind], "gap_notes": kept, "reference_checks": rows,
              "defaults": list(dict.fromkeys(reading.defaults + ref_defaults))[:DEFAULTS_CAP]})
    f = {key: value for key, value in f.items() if key in KEYS[kind]}
    extra = reading.extra
    if extra:
        names = ", ".join(text.shown(str(k), 40)[0] for k in extra[:UNKNOWN_SHOWN])
        if len(extra) > UNKNOWN_SHOWN:
            names += f" and {len(extra) - UNKNOWN_SHOWN} more"
        notes.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} ignored: {names}")
    return f, notes, cuts, list(dict.fromkeys(reading.over))


def seal(f):
    """Fill in the content hash (the SHA-256 of every key but content_hash)."""
    f["content_hash"] = sha256({k: v for k, v in f.items() if k != "content_hash"})
    return f


def _targets(records, owner, value):
    if value is None:
        return []
    if value in records:
        return [value]
    if "@" in value or owner[0] in ("PRD",):
        return []
    oid, over = owner[1], owner[2]
    return [r for r in records if r.rsplit("@", 1)[0] == value and not (oid == value and int(r.rsplit("@", 1)[1]) >= over)]


def _would_cycle(rid, named, staged, library):
    """Whether a new record `rid` that says it replaces `named` would make a cycle of replaces with what is stored or staged."""
    records = {**{r.rid: r.fields.get("replaces") for r in library.store.records.values()}, **staged}

    def owner_of(key):
        if "@" in key:
            oid, over = key.rsplit("@", 1)
            return (oid.split(".")[0], oid, int(over))
        return ("PRD", key, 0)

    if named == rid:
        return True
    seen, queue = set(), _targets(records, owner_of(rid), named)
    while queue and len(seen) < 5000:
        current = queue.pop()
        if current == rid:
            return True
        if current in seen:
            continue
        seen.add(current)
        if current in records:
            queue += _targets(records, owner_of(current), records[current])
    return False


def _decision_from(row, library, staged, number):
    """(the decision fields, None) of a decision file, or (None, the reason it is left out)."""
    target, digest = row.get("target"), row.get("target_sha256")
    word, by, date, reason = row.get("decision"), row.get("by"), row.get("date"), row.get("reason")
    if not isinstance(target, str):
        return None, "names no record"
    held = library.store.records.get(target)
    bind = held.bind if held is not None and held.kind != FEEDBACK else staged.get(target)
    if bind is None:
        return None, "names a record that is not stored"
    if digest != bind:
        return None, "was written against a different version of the record"
    template_digest = row.get("template_sha256")
    if held is not None and held.kind == PRODUCT:
        if "template_sha256" not in row:
            return None, "names no template_sha256: a decision on a product binds the template it follows too"
        if template_digest != state_module.template_bind(library.store, held):
            return None, "was written against a different version of the template of the product"
    if not (isinstance(word, str) and text.fold(word) in DECISION_WORDS):
        return None, "does not say approve or reject"
    if not (isinstance(by, str) and text.one_line(by)[0]):
        return None, "names no one in by"
    if not text.is_date(date):
        return None, "has no date YYYY-MM-DD"
    why = text.one_line(reason)[0] if isinstance(reason, str) else ""
    if text.fold(word) == "reject" and not why:
        return None, "rejects with no reason"
    return {"schema": DECISION, "id": f"DEC-{number:04d}", "target": target, "target_sha256": digest,
            "template_sha256": template_digest if isinstance(template_digest, str) and text.HEX.fullmatch(template_digest) else None,
            "decision": text.fold(word), "by": text.one_line(by)[0], "date": date, "reason": why or None}, None


def run_add(library, root, files, date, snaps):
    """(the answer, the exit code). root is the data folder to write to, or None: then nothing is written."""
    if not text.is_date(date):
        return _refuse("add", "bad-input", "date must be a real calendar date written YYYY-MM-DD", library)
    if not files:
        return _refuse("add", "bad-input", "no file was given: name at least one file to read", library)
    if root is not None and library.store.duplicates:
        return _refuse("add", "rejected", "two files hold one record ID: nothing is written until a person removes one of them",
                       library)
    ordered = sorted(files, key=lambda path: (_name_key(path), os.fspath(path)))
    left = max(0, len(ordered) - INTAKE_FILES_CAP)
    ordered = ordered[:INTAKE_FILES_CAP]
    notes, rows, plan, decisions = list(snaps.notes), [], [], []
    staged_replaces, staged_bind, cut = {}, {}, bool(snaps.cut)
    taken = {r.rid for r in library.store.records.values()}
    numbers = dict(library.store.numbers)
    refused = 0
    for position, path in enumerate(ordered, 1):
        name, _, withheld = _name(path)
        if withheld:
            notes.append(f"withheld: the name of file {position} ({withheld})")
        label = f"file {position} ({name})"
        row = {"n": position, "file": name, "result": None, "id": None, "kind": None, "version": None, "reason": None}
        rows.append(row)
        try:
            document = parse(read_file(path))
        except Unreadable as bad:
            row.update(result="unreadable", reason=str(bad))
            notes.append(f"{label}: {bad}")
            continue
        if document.get("schema") == DECISION:
            decisions.append((row, label, document))
            continue
        kind = kind_of(document)
        if kind is None:
            row.update(result="unreadable", reason="names no kind of record it can be read as (no schema, no known ID prefix)")
            notes.append(f"{label}: {row['reason']}")
            continue
        f, more_notes, cuts, over = make_record(kind, document, snaps, date)
        if over:                    # what the check depends on is never cut: a fact with more sources than are read is not judged on the kept ones
            row.update(result="refused", reason="is longer than PUBLISH reads and would be cut: " + "; ".join(over)
                       + " (split it, or shorten it, and add it again)")
            notes.append(f"{label}: {row['reason']}")
            refused += 1
            continue
        notes += [f"{label}: {n}" for n in more_notes]
        notes += cuts
        row["cuts"] = cuts
        cut = cut or bool(cuts)
        if kind in VERSIONED:
            ident, id_gaps = id_of(kind, document, f["title"])
            f["id"] = ident
            f["gap_notes"] = list(dict.fromkeys([*id_gaps, *f["gap_notes"]]))[:GAP_NOTES_CAP]
            rid = f"{ident}@{f['version']}"
        else:
            word = "product" if kind == PRODUCT else "feedback"
            numbers[word] += 1
            ident = f"{NUMBERED[kind]}-{numbers[word]:04d}"
            f["id"] = ident
            rid = ident
            if kind == FEEDBACK and f["product_sha256"] is None and f["product_id"]:
                held = library.store.records.get(f["product_id"])
                bind = held.bind if held is not None and held.kind == PRODUCT else staged_bind.get(f["product_id"])
                if bind is not None:
                    f["product_sha256"] = bind
                    f["defaults"] = [*f["defaults"], "product_sha256: the hash of the product as stored (default)"][:DEFAULTS_CAP]
        f = seal({k: f[k] for k in KEYS[kind] if k in f})
        row.update(id=rid, kind=kind, version=f.get("version"))
        if rid in taken:
            row.update(result="duplicate", reason="is already stored: a record is written once, and a change is a new version")
            notes.append(f"{label}: {rid} {row['reason']}")
            refused += 1
            continue
        if f.get("replaces") is not None and _would_cycle(rid, f["replaces"], staged_replaces, library):
            if kind == PRODUCT:
                numbers["product"] -= 1
            row.update(result="refused", reason="names a record in its replaces that would make a cycle")
            notes.append(f"{label}: {rid} {row['reason']}")
            refused += 1
            continue
        taken.add(rid)
        staged_replaces[rid] = f.get("replaces")
        _, bind = store_module.hashes(kind, f)
        staged_bind[rid] = bind
        plan.append((row, kind, f))
        row["result"] = "would-store" if root is None else "stored"
        row["gaps"] = len(f["gap_notes"])
    number = library.store.numbers["decision"]
    kept_decisions = []
    for row, label, document in decisions:
        number += 1
        fields, why = _decision_from(document, library, staged_bind, number)
        if fields is None:
            number -= 1
            row.update(result="unreadable", reason=f"is a decision that {why}")
            notes.append(f"{label}: {row['reason']}")
            continue
        row.update(result="would-store" if root is None else "stored", id=fields["id"], kind="decision")
        kept_decisions.append((row, fields))
    readable = [r for r in rows if r["result"] != "unreadable"]
    unreadable = len(rows) - len(readable)
    if rows and not readable:
        problems = _more([f"file {r['n']} ({r['file']}): {r['reason']}" for r in rows])
        document = contract.failure("add", "bad-input", "no file could be read as a record", problems=problems,
                                    private=library.private, notes=[n for n in notes if n.startswith("withheld:")])
        return document, contract.exit_of(document)
    if not plan and not kept_decisions and refused:
        problems = _more([f"file {r['n']} ({r['file']}): {r['id']} {r['reason']}" for r in rows if r["result"] in ("duplicate", "refused")])
        document = contract.failure("add", "rejected", "nothing was stored: every readable file names a record that is stored "
                                    "already or that cannot be stored", problems=problems, private=library.private)
        return document, contract.exit_of(document)
    if root is not None and (plan or kept_decisions):
        planned = [(FOLDER[kind], f"{f['id']}@{f['version']}.json" if kind in VERSIONED else f"{f['id']}.json", dumps(f))
                   for _, kind, f in plan]
        planned += [("decisions", f"{d['id']}.json", dumps(d)) for _, d in kept_decisions]
        try:
            write.guard(root, planned)
        except write.Refused as refusal:
            return _refuse("add", "rejected", "the checker refuses what would be stored, so nothing was stored", library,
                           refusal.problems)
        failed = _write(root, planned)
        if failed:
            return _refuse("add", "rejected", failed, library)
    if left:
        notes.append(f"cut: {left} files not processed")
        cut = True
    if root is None:
        notes.append("nothing was stored: no --data folder was given; this is what would be stored")
    stored = len(plan) + len(kept_decisions)
    data = {"written": root is not None, "stored": stored, "refused": refused, "unreadable": unreadable, "total": len(rows),
            "files": rows[:ROWS_CAP], "more": left}
    data["text"] = "\n".join(f"{r['n']}  {r['result']}  {r['id'] or '-'}  {r['file']}" for r in rows[:ROWS_CAP])
    document = contract.answer("add", data, notes=_more(notes), cut=cut, private=library.private)
    incomplete = bool(unreadable) or bool(refused) or cut or snaps.problem or library.incomplete()
    return document, contract.exit_of(document, incomplete)


def _write(root, planned):
    """None when everything was written, else the reason it was not. A record is written once: a name found taken since the
    folder was read is not overwritten."""
    try:
        folders = {}
        for sub, name, body in planned:
            if sub not in folders:
                folders[sub] = write.folder(root, sub)
            write.once(folders[sub], name, body)
    except write.FolderError as error:
        return str(error)
    except FileExistsError:
        return "a record of that name was stored by someone else while this ran; nothing was overwritten"
    except OSError:
        return "a record could not be written to the data folder"
    return None
