"""The store: records and decisions read from a data folder (design 1.9).

Nothing computed is stored and nothing in a file is trusted: a record is read field by field from a closed list, each field with
its type (`norm.Reading`); a field that is missing or of the wrong type is read as its default and counted; a key that is not in
the list (a `state`, say) is reported and ignored. A file that cannot be read as a record, and every file of an ID (and version)
that two files hold, is left out and counted. A folder is read, never changed; no note holds a path, only a name inside the data
folder.

Two hashes, as family ruling 1 states them: a record's `sha` is the SHA-256 of the canonical JSON of every key its schema defines
except `content_hash`, and `bind` (what a decision and a feedback record bind to) is the same with `content_hash` included.
"""

import json
import os
import re

from . import norm, text
from .canon import sha256
from .model import (DECISION, DECISION_KEYS, DECISION_WORDS, FILE_BYTES, FILES_CAP, FOLDER, GAP_NOTES_CAP, KEYS, NUMBERED,
                    PREFIX, PRODUCT, RECORD_KINDS, SCHEMAS, TEMPLATE, VERSIONED, DEFAULTS_CAP)

UNKNOWN_SHOWN = 5
NAMES = {TEMPLATE: re.compile(r"(?P<id>tpl\.[a-z0-9][a-z0-9-]{0,59})@(?P<v>[0-9]{1,6})\.json"),
         "standard": re.compile(r"(?P<id>std\.[a-z0-9][a-z0-9-]{0,59})@(?P<v>[0-9]{1,6})\.json")}
ID_PATTERN = {TEMPLATE: norm.TEMPLATE_ID, "standard": norm.STANDARD_ID, PRODUCT: norm.PRODUCT_ID, "feedback": norm.FEEDBACK_ID}


class DataFolderError(Exception):
    """The data folder itself cannot be read."""


class _Bad(Exception):
    """A file that cannot be read as a record; the message is the reason that is said."""


def _no_constant(name):
    raise _Bad("not JSON")


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise _Bad("a key appears twice")
    return found


def hashes(kind, document):
    """(sha, bind) of a document: the hash without `content_hash` and the hash with it, over the keys its schema defines."""
    body = {key: document[key] for key in KEYS[kind] if key in document}
    return sha256({k: v for k, v in body.items() if k != "content_hash"}), sha256(body)


def _checks(value):
    """(rows, good): the reference_checks of a record, read by a closed rule; a claim of a check with nothing to show fails."""
    if value is None:
        return [], True
    if not isinstance(value, list) or len(value) > 1000:
        return [], False
    rows = []
    for row in value:
        if not (isinstance(row, dict) and isinstance(row.get("ref"), str) and isinstance(row.get("checked"), bool)):
            return [], False
        held, item, reason = row.get("catalogue"), row.get("item_sha256"), row.get("reason")
        if held is not None:
            ok = (isinstance(held, dict) and isinstance(held.get("library"), str) and isinstance(held.get("version"), str)
                  and isinstance(held.get("content_sha256"), str) and text.HEX.fullmatch(held["content_sha256"]))
            if not ok:
                return [], False
            held = {"library": held["library"], "version": held["version"], "content_sha256": held["content_sha256"]}
        if not ((item is None or (isinstance(item, str) and text.HEX.fullmatch(item)))
                and (reason is None or isinstance(reason, str))):
            return [], False
        if row["checked"] and (held is None or item is None):
            return [], False
        rows.append({"ref": row["ref"], "checked": row["checked"], "catalogue": held, "item_sha256": item, "reason": reason})
    return rows, True


class Record:
    """One stored record: the fields it is read as (never `state`, never anything unknown) and its hashes."""

    def __init__(self, kind, ident, version, fields, sha, bind, file, private=False):
        self.kind, self.id, self.version, self.fields, self.sha, self.bind, self.file = kind, ident, version, fields, sha, bind, file
        self.private = private
        self.over = []              # what the check depends on that was longer than a read cap: such a record is not judged

    @property
    def rid(self):
        """`<id>@<version>` of a template or a standard, the ID of a product or a feedback record."""
        return f"{self.id}@{self.version}" if self.version is not None else self.id


class Decision:
    def __init__(self, ident, fields, file):
        self.id, self.fields, self.file = ident, fields, file

    @property
    def number(self):
        return int(self.id[4:])


class Store:
    def __init__(self):
        self.over = {}              # rid -> what a record holds beyond the read caps, until its Record is made
        self.records = {}           # rid -> Record
        self.decisions = {}         # DEC id -> Decision
        self.notes = []
        self.left_out = 0
        self.duplicates = set()     # rids that two files hold
        self.numbers = {"product": 0, "feedback": 0, "decision": 0}      # the highest number met in a name or an ID

    def versions(self, ident):
        return sorted((r for r in self.records.values() if r.id == ident and r.version is not None), key=lambda r: r.version)

    def ids(self, kind):
        return sorted({r.id for r in self.records.values() if r.kind == kind})

    def live(self, ident):
        found = self.versions(ident)
        return found[-1] if found else None

    def find(self, given):
        """The record a given ID names: `<id>@<version>` exactly, or `<id>` (the highest version, or the numbered record)."""
        if not isinstance(given, str):
            return None
        if given in self.records:
            return self.records[given]
        if "@" in given:
            return None
        return self.live(given)

    def of_kind(self, kind):
        return sorted((r for r in self.records.values() if r.kind == kind), key=lambda r: (r.id, r.version or 0))

    def ordered(self):
        order = {k: n for n, k in enumerate(RECORD_KINDS)}
        return sorted(self.records.values(), key=lambda r: (order[r.kind], r.id, r.version or 0))

    def _left_out(self, name, why, count=1):
        self.notes.append(f"left out: {name}: {why}")
        self.left_out += count


def _name(name):
    return text.shown(name, 100)[0]


def load(path):
    """The parsed document of a file, or _Bad."""
    try:
        if os.path.getsize(path) > FILE_BYTES:
            raise _Bad("too large")
        with open(path, "rb") as handle:
            raw = handle.read(FILE_BYTES + 1)
    except OSError:
        raise _Bad("not readable") from None
    if len(raw) > FILE_BYTES:
        raise _Bad("too large")
    try:
        said = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise _Bad("not UTF-8") from None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except _Bad:
        raise
    except (ValueError, RecursionError):
        raise _Bad("not JSON") from None
    if not isinstance(document, dict):
        raise _Bad("not an object")
    return document


def _identify(kind, document):
    """(id, version, sha, bind) of a document, or _Bad."""
    if document.get("schema") != SCHEMAS[kind]:
        raise _Bad(f"its schema is not {SCHEMAS[kind]}")
    ident, version = document.get("id"), document.get("version")
    if not isinstance(ident, str) or not ID_PATTERN[kind].fullmatch(ident):
        raise _Bad("its id is not an id of its kind")
    if kind in VERSIONED:
        if type(version) is not int or not 1 <= version <= 999_999:
            raise _Bad("its version is not a whole number")
    else:
        version = None
    try:
        sha, bind = hashes(kind, document)
    except (ValueError, RecursionError):
        raise _Bad("it cannot be hashed") from None
    return ident, version, sha, bind


def _fields(store, kind, rid, document):
    reading = norm.Reading(kind, document, stored=True)
    f = dict(reading.f)
    f.update({"schema": SCHEMAS[kind], "id": document["id"]})
    store.over[rid] = list(dict.fromkeys(reading.over))
    if kind not in VERSIONED:
        f.pop("version", None)
    for key, cap in (("gap_notes", GAP_NOTES_CAP), ("defaults", DEFAULTS_CAP)):
        value = document.get(key)
        if value is None:
            f[key] = []
        elif isinstance(value, list) and all(isinstance(x, str) for x in value):
            f[key] = [text.one_line(x)[0] for x in value][:cap]
        else:
            f[key] = []
            store.notes.append(f"bad value: {key} of {rid}, read as its default")
    checks, good = _checks(document.get("reference_checks"))
    f["reference_checks"] = checks
    if not good:
        store.notes.append(f"bad value: reference_checks of {rid}, read as its default")
    f["content_hash"] = document.get("content_hash") if isinstance(document.get("content_hash"), str) else ""
    extra = reading.extra
    if extra:
        names = ", ".join(_name(str(key))[:40] for key in extra[:UNKNOWN_SHOWN])
        if len(extra) > UNKNOWN_SHOWN:
            names += f" and {len(extra) - UNKNOWN_SHOWN} more"
        store.notes.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} in {rid} ignored: {names}")
    return f


def _entries(store, path, label):
    """The sorted entries of a folder, or None where there is nothing to read (a note says why where it matters)."""
    if not os.path.lexists(path):
        return None
    if not os.path.isdir(path) or os.path.islink(path):
        store._left_out(label, "not a folder")
        return None
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name)
    except OSError:
        store._left_out(label, "not readable")
        return None
    if len(entries) > FILES_CAP:
        store.notes.append(f"cut: {len(entries) - FILES_CAP} files not read in {label}")
        store.left_out += len(entries) - FILES_CAP
        entries = entries[:FILES_CAP]
    return entries


def read_records(store, kind, path, private=False, known=None):
    """Read the record files of one folder into the store. `known`: IDs the store already holds, which a private folder never
    adds to (a private record cannot replace or supersede a public one)."""
    label = FOLDER[kind]
    entries = _entries(store, path, label)
    if entries is None:
        return
    found = {}
    for entry in entries:
        shown = f"{label}/{_name(entry.name)}"
        stem = re.fullmatch(r"(PRD|FBK)-([0-9]+)(?:\..*)?", entry.name)
        if stem and not private:
            word = "product" if stem.group(1) == "PRD" else "feedback"
            store.numbers[word] = max(store.numbers[word], int(stem.group(2)))
        if entry.name.startswith(".part-"):
            continue
        if not entry.is_file(follow_symlinks=False):
            store._left_out(shown, "not a regular file")
            continue
        if not entry.name.endswith(".json"):
            store._left_out(shown, "not a .json file")
            continue
        try:
            document = load(entry.path)
            ident, version, sha, bind = _identify(kind, document)
        except _Bad as bad:
            store._left_out(shown, str(bad))
            continue
        if kind not in VERSIONED and not private:
            word = "product" if kind == PRODUCT else "feedback"
            store.numbers[word] = max(store.numbers[word], int(ident[4:]))
        found.setdefault((ident, version), []).append((entry.name, document, sha, bind))
    for (ident, version), files in sorted(found.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0)):
        rid = f"{ident}@{version}" if version is not None else ident
        if len(files) > 1:
            store.notes.append(f"duplicate id: {rid} appears in {'two' if len(files) == 2 else len(files)} files")
            store.left_out += len(files)
            store.duplicates.add(rid)
            continue
        name, document, sha, bind = files[0]
        if private and known is not None and ident in known:
            store.notes.append(f"context: {rid} is an id the data folder holds, so the private record is not used")
            continue
        if rid in store.records:
            store.notes.append(f"duplicate id: {rid} appears in the data folder and the private folder")
            store.duplicates.add(rid)
            store.left_out += 1
            continue
        if name != f"{rid}.json":
            store.notes.append(f"file name differs from its id: {rid} in {label}/{_name(name)}")
        fields = _fields(store, kind, rid, document)
        if private:
            fields["replaces"] = None        # a private record supersedes nothing
        if fields["content_hash"] != sha:
            store.notes.append(f"hash: the content_hash of {rid} does not recompute")
        store.records[rid] = Record(kind, ident, version, fields, sha, bind, f"{label}/{name}", private)
        store.records[rid].over = store.over.pop(rid, [])


def _decision_fields(document):
    """(id, the fields of a decision as read), or _Bad."""
    if document.get("schema") != DECISION:
        raise _Bad(f"its schema is not {DECISION}")
    ident = document.get("id")
    if not isinstance(ident, str) or not text.DEC_ID.fullmatch(ident):
        raise _Bad("its id is not a DEC id")
    target, digest = document.get("target"), document.get("target_sha256")
    if not (isinstance(target, str) and norm.PRODUCT_ID.fullmatch(target) or isinstance(target, str)
            and norm.VERSIONED_REF.fullmatch(target) and "@" in target):
        raise _Bad("its target is not a record id")
    if not (isinstance(digest, str) and text.HEX.fullmatch(digest)):
        raise _Bad("its target_sha256 is not a sha256")
    word = document.get("decision")
    by, date, reason = document.get("by"), document.get("date"), document.get("reason")
    template_digest = document.get("template_sha256")
    fields = {"schema": DECISION, "id": ident, "target": target, "target_sha256": digest,
              "decision": word if isinstance(word, str) and word in DECISION_WORDS else "",
              "by": text.one_line(by)[0] if isinstance(by, str) else "",
              "date": date if text.is_date(date) else "",
              "reason": text.one_line(reason)[0] if isinstance(reason, str) else None}
    if "template_sha256" in document:       # absent: an older decision, which counts for nothing on a product
        fields["template_sha256"] = template_digest if isinstance(template_digest, str) and text.HEX.fullmatch(template_digest) else None
    return ident, fields


def read_decisions(store, path):
    entries = _entries(store, path, "decisions")
    if entries is None:
        return
    found = {}
    for entry in entries:
        shown = f"decisions/{_name(entry.name)}"
        stem = re.fullmatch(r"DEC-([0-9]+)(?:\..*)?", entry.name)
        if stem:
            store.numbers["decision"] = max(store.numbers["decision"], int(stem.group(1)))
        if entry.name.startswith(".part-"):
            continue
        if not entry.is_file(follow_symlinks=False):
            store._left_out(shown, "not a regular file")
            continue
        if not entry.name.endswith(".json"):
            store._left_out(shown, "not a .json file")
            continue
        try:
            ident, fields = _decision_fields(load(entry.path))
        except _Bad as bad:
            store._left_out(shown, str(bad))
            continue
        store.numbers["decision"] = max(store.numbers["decision"], int(ident[4:]))
        found.setdefault(ident, []).append((entry.name, fields))
    for ident in sorted(found, key=lambda i: (int(i[4:]), i)):
        files = found[ident]
        if len(files) > 1:
            store.notes.append(f"duplicate id: {ident} appears in {'two' if len(files) == 2 else len(files)} files")
            store.left_out += len(files)
            continue
        name, fields = files[0]
        if name != f"{ident}.json":
            store.notes.append(f"file name differs from its id: {ident} in decisions/{_name(name)}")
        store.decisions[ident] = Decision(ident, fields, f"decisions/{name}")


def read(root, overlay_templates=None):
    """The Store of a data folder (and, as private records, of the overlay's `templates/` folder). DataFolderError where the
    folder itself cannot be read."""
    if not os.path.isdir(root):
        raise DataFolderError("the data folder cannot be read")
    store = Store()
    for kind in RECORD_KINDS:
        read_records(store, kind, os.path.join(root, FOLDER[kind]))
    read_decisions(store, os.path.join(root, "decisions"))
    if overlay_templates is not None:
        read_records(store, TEMPLATE, overlay_templates, private=True, known={r.id for r in store.records.values()})
    return store
