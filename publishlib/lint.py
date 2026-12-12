"""The independent checker of a PUBLISH data folder.

Written from the design (docs/design.md, its invariants P01 to P50, the family rulings) and docs/decisions.md alone. It
imports the standard library only and shares no code with the library it checks: the canonical JSON, the hashes, the
one-line reading of text, the IDs, the derived states and the derived check are all stated again here.

    check_folder(path, catalogues=(), as_of=None) -> (problems, notes)
    derive_states(path)                           -> {record key: state}
    derive_check(path, product_id, markings=None, catalogues=()) -> {"releasable": bool, "reasons": [...]}
    check_answer(document, path, markings=None, catalogues=()) -> problems
    check_render(text, path, product_id, markings=None, fmt="markdown") -> problems
    check_feedback_set(document, path, as_of=None) -> problems
    python3 -m publishlib.lint --data DIR [--catalogue FILE]... [--as-of D] [--json]

A problem is a break of something the decisions, the design or a family ruling say plainly. A note is a point they leave
open, an odd thing that is not forbidden, a gap the design says to store, or a stale reference: nothing a person must
fix. Each line starts with the invariant it concerns (`P06`) or with `FILE`, `SCHEMA`, `NOTE`.
Exit: 0 clean, 1 a problem, 3 only notes, 2 the folder cannot be read.
"""
import argparse
import datetime
import getpass
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata

# ---- the design's words, stated again -------------------------------------------------------------------------------

FAMILIES = ("update", "brief", "longform", "insight", "story", "highlight")
MARKINGS = ("TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED")
STATES = ("draft", "approved-stated", "rejected-stated", "superseded")
DECISION_WORDS = ("approve", "reject")
ANSWERED = ("yes", "partly", "no")
KIND_WORDS = ("fact", "judgement")
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")
LIBRARIES = ("hunt", "clear", "harden", "assess", "strat2task", "path", "case", "learn", "asq", "loadout", "goals", "plans",
             "publish", "detect", "dissect")
DANGER_CLASSES = ("fetch-and-run", "obscured", "instruction", "weakens-defence", "grants-access", "wipe", "command-shape")
COMPUTED_KEYS = ("state", "trust_status", "stale", "releasable", "reasons")
TEXT_CAP = 1000
NAME_CAP = 200
LIST_CAP = 100
GAP_CAP = 20
FILE_BYTES = 1 << 20
SNAPSHOT_ITEMS_CAP = 20000
CONF_STANDARD = "std.analytic-confidence"   # the one stated ID of the confidence standard (its highest stored version)
CONF_FALLBACK = ("low", "moderate", "high")
STATED_NOTE = "stated: this decision is a claim written in a file, not an authenticated record"
STALE_DECISION_NOTE = "stale: the decision was written against a different version of the record"
NOT_APPROVED = "product is not approved-stated"

TEMPLATE_KEYS = ("schema", "id", "version", "family", "title", "audience", "marking", "sections", "standards", "replaces",
                 "defaults", "gap_notes", "created", "content_hash", "reference_checks")
STANDARD_KEYS = ("schema", "id", "version", "title", "levels", "usage", "replaces", "defaults", "gap_notes", "created",
                 "content_hash", "reference_checks")
PRODUCT_KEYS = ("schema", "id", "template_id", "template_version", "title", "audience", "marking", "sections", "by", "date",
                "by_model", "replaces", "defaults", "gap_notes", "created", "content_hash", "reference_checks")
FEEDBACK_KEYS = ("schema", "id", "product_id", "product_sha256", "question_id", "answered", "notes", "by", "date",
                 "defaults", "gap_notes", "created", "content_hash", "reference_checks")
DECISION_KEYS = ("schema", "id", "target", "target_sha256", "template_sha256", "decision", "by", "date", "reason")
KEYS = {"template": TEMPLATE_KEYS, "standard": STANDARD_KEYS, "product": PRODUCT_KEYS, "feedback": FEEDBACK_KEYS,
        "decision": DECISION_KEYS}

KINDS = (("template", "templates", r"tpl\.[a-z0-9][a-z0-9._:-]{0,99}@\d+", "publish-template/1"),
         ("standard", "standards", r"std\.[a-z0-9][a-z0-9._:-]{0,99}@\d+", "publish-standard/1"),
         ("product", "products", r"PRD-\d{4,}", "publish-product/1"),
         ("feedback", "feedback", r"FBK-\d{4,}", "publish-feedback/1"),
         ("decision", "decisions", r"DEC-\d{4,}", "publish-decision/1"))
ID_RE = {"template": r"tpl\.[a-z0-9][a-z0-9._:-]{0,99}\Z", "standard": r"std\.[a-z0-9][a-z0-9._:-]{0,99}\Z",
         "product": r"PRD-\d{4,}\Z", "feedback": r"FBK-\d{4,}\Z", "decision": r"DEC-\d{4,}\Z"}
ID_CODE = {"template": "P01", "standard": "P02", "product": "P03", "feedback": "P04", "decision": "P05"}
HASH_CODE = {"template": "P06", "standard": "P07", "product": "P08", "feedback": "P09"}

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
TOKEN = re.compile(r"[a-z][a-z0-9]{1,15}\Z")
REF = re.compile(r"([a-z][a-z0-9]{1,15}):([A-Za-z0-9][A-Za-z0-9._:@-]{0,99})\Z")
# a hash with a locator: 64 hex digits (optionally `sha256:` first), one of # @ :, then a locator with no white space
HASHLOC = re.compile(r"[0-9a-f]{64}#\S[^\n]{0,1000}\Z")
ASQ = re.compile(r"asq:ASQ-\d{4,}\Z")

GAPS = {  # the gap notes of design 2.5 and 2.6, by wording
    "family": "family not in the known list, kept as other",
    "marking": "marking not stated", "marking_unknown": "marking not in the known list, read as TLP:RED",
    "title": "title not stated", "audience": "audience not stated",
    "no_sections": "template has no sections", "no_standards": "template names no standards",
    "no_levels": "standard has no levels", "no_usage": "standard states no usage",
    "no_by": "product names no author", "no_date": "product has no date",
    "kind": "statement kind not stated, read as judgement", "basis": "fact has no basis",
    "conf": "judgement has no confidence word", "rests": "judgement rests on nothing",
    "no_question": "feedback names no question", "answered": "answered word not in the known list, kept as stated",
    "no_role": "feedback names no role"}
GAP_PATTERNS = (r"required field missing: [a-z_]+\Z", r"product names no template\Z", r"feedback names no product\Z",
                r"question is not of the form asq:ASQ-NNNN\Z", r"replaces is not a record id, left out\Z",
                r"by_model is not a boolean, read as true\Z", r"section( \d+)? (is not a table, kept empty|has no name)\Z",
                r"a section (is not a table, left out|has no name)\Z", r"level \d+ (is not a table, left out|has no label)\Z",
                r"statement kind not in the known list, read as judgement\Z", r"statement has no text\Z",
                r"is not a table, kept empty\Z", r"a basis entry is not a <token>:<id> reference or a hash with a locator, "
                r"left out\Z", r"names no item of the [a-z0-9]+ catalogue\Z",
                r"names \d+ items of the [a-z0-9]+ catalogue: a person must choose\Z",
                r"stale: the item is no longer in the [a-z0-9]+ catalogue\Z", r"cut: [^\n]{1,200}\Z")
DEFAULT_PATTERNS = (r"by_model: false \(default\)\Z", r"references: not checked \(no catalogue for [a-z0-9]+\)\Z",
                    r"references: not checked \(an entry is not of the form <token>:<id>\)\Z", r"version: 1 \(default\)\Z",
                    r"template_version: 1 \(default\)\Z", r"created: \d{4}-\d{2}-\d{2} \(default, the date of the add\)\Z",
                    r"section \d+ required: true \(default\)\Z",
                    r"product_sha256: [0-9a-f]{64} \(default, the product as stored\)\Z")


class FolderUnreadable(Exception):
    """The data folder itself cannot be read (exit 2)."""


# ---- canonical JSON, hashes, the one-line reading -------------------------------------------------------------------

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def fold_line(text, cap=TEXT_CAP):
    """Family ruling 2: NFKC; format characters out; white space folded; other control characters and lone surrogates out;
    white space folded again; cut at the cap."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = " ".join(t.split())
    t = "".join(c for c in t if unicodedata.category(c) not in ("Cc", "Cs"))
    t = " ".join(t.split())
    return t[:cap]


def _hidden(text):
    return any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in text)


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _isstr(x):
    return isinstance(x, str)


def _date(x):
    if not (_isstr(x) and DATE.match(x)):
        return False
    try:
        datetime.date.fromisoformat(x)
    except ValueError:
        return False
    return True


def _strn(x):
    """A text, or null: the value of a field that was not stated (ruling R4: a missing marking, date or reference is null)."""
    return x is None or isinstance(x, str)


def _nat(key):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", key)]


def _number(rid):
    m = re.search(r"(\d+)\Z", rid)
    return int(m.group(1)) if m else -1


def _rank(word):
    """An unknown marking is read as TLP:RED."""
    return MARKINGS.index(word) if word in MARKINGS else len(MARKINGS) - 1


def _blank(x):
    return not _isstr(x) or not x.strip()


# ---- reading the folder ---------------------------------------------------------------------------------------------

class _Report:
    def __init__(self):
        self.problems = set()
        self.notes = set()

    def hard(self, code, where, message):
        self.problems.add(f"{code} {where}: {message}")

    def soft(self, where, message, code="NOTE"):
        self.notes.add(f"{code} {where}: {message}")


def _no_float(text):
    raise ValueError("a floating-point number (family ruling 1: no float)")


def _no_constant(text):
    raise ValueError("NaN or Infinity (not JSON)")


def _pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("a key twice: " + fold_line(str(key))[:40])
        seen[key] = value
    return seen


def _loads(raw):
    return json.loads(raw, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_constant)


def _key_of(kind, rec, base):
    rid = rec.get("id")
    if kind in ("template", "standard"):
        v = rec.get("version")
        return f"{rid}@{v}" if _isstr(rid) and _isint(v) else base
    return rid if _isstr(rid) else base


class _Folder:
    """The records of a data folder, read as data. `recs[kind]` maps a key (`id@version` for a template or a standard, the
    id of any other) to (file, record) for the first file by name."""

    def __init__(self, path, rep=None, view=None):
        self.path = path
        self.view = view          # None, or {"<folder>/<file name>": the text of the file}: the folder as it would be
        self.rep = rep or _Report()
        self.recs = {k[0]: {} for k in KINDS}
        self.files = {k[0]: [] for k in KINDS}
        try:
            if view is None and not os.path.isdir(path):
                raise FolderUnreadable("not a folder")
            if view is None:
                os.listdir(path)
        except OSError as e:
            raise FolderUnreadable(e.__class__.__name__)
        found = False
        for kind, sub, shape, schema in KINDS:
            base = os.path.join(path, sub)
            if view is not None:
                names = sorted(n.split("/", 1)[1] for n in view if n.startswith(sub + "/") and "/" not in n[len(sub) + 1:])
                if not names:
                    continue
                found = True
                for name in names:
                    self._file(kind, sub, shape, schema, base, name)
                continue
            if os.path.islink(base) or (os.path.exists(base) and not os.path.isdir(base)):
                self.rep.hard("FILE", sub, "not a folder of records")
                continue
            if not os.path.isdir(base):
                continue
            found = True
            try:
                names = sorted(os.listdir(base))
            except OSError:
                raise FolderUnreadable(sub)
            for name in names:
                self._file(kind, sub, shape, schema, base, name)
        if not found:
            self.rep.soft(".", "no record folder (templates, standards, products, feedback, decisions) is there")
        for kind in self.recs:
            for file, base, rec in self.files[kind]:
                key = _key_of(kind, rec, base)
                if key in self.recs[kind]:
                    first = self.recs[kind][key][0]
                    self.rep.hard(ID_CODE[kind], file, f"duplicate id: {key} appears in two files ({first})")
                else:
                    self.recs[kind][key] = (file, rec)

    def _file(self, kind, sub, shape, schema, base, name):
        file = f"{sub}/{name}"
        full = os.path.join(base, name)
        if not re.match(shape + r"\.json\Z", name):
            self.rep.soft(file, "a file that is not a record name of this folder, not read")
            return
        if self.view is None and (os.path.islink(full) or not os.path.isfile(full)):
            self.rep.hard("FILE", file, "not a regular file")
            return
        try:
            if self.view is not None:
                text = self.view[file]
            else:
                if os.path.getsize(full) > FILE_BYTES:
                    self.rep.hard("FILE", file, "larger than 1 MiB")
                    return
                with open(full, "rb") as fh:
                    text = fh.read().decode("utf-8")
            if text.startswith("﻿"):
                text = text[1:]
            rec = _loads(text)
        except (OSError, ValueError, RecursionError) as e:
            self.rep.hard("FILE", file, "unreadable: " + fold_line(e.__class__.__name__ + " " + str(e))[:120])
            return
        if not isinstance(rec, dict):
            self.rep.hard("FILE", file, "not a JSON object")
            return
        stem = name[:-5]
        self.files[kind].append((file, stem, rec))
        if rec.get("schema") != schema:
            self.rep.hard("SCHEMA", file, f"schema is not {schema}")
        if _key_of(kind, rec, stem) != stem:
            self.rep.hard(ID_CODE[kind], file, "id (and version) do not match the file name")
        rid = rec.get("id")
        if _isstr(rid) and not re.match(ID_RE[kind], rid):
            self.rep.hard(ID_CODE[kind], file, "id has the wrong shape")

    def keys(self, kind):
        return sorted(self.recs[kind], key=_nat)

    def get(self, kind, key):
        hit = self.recs[kind].get(key) if _isstr(key) else None
        return hit[1] if hit else None

    def ids(self, kind):
        """The bare ids of the records of a kind (templates and standards: the id without its version)."""
        return sorted({k.rsplit("@", 1)[0] if kind in ("template", "standard") else k for k in self.recs[kind]})

    def versions(self, kind, rid):
        return sorted((int(k.rsplit("@", 1)[1]) for k in self.recs[kind] if k.rsplit("@", 1)[0] == rid
                       and k.rsplit("@", 1)[1].isdigit()), key=int)


def _content_hash(kind, rec):
    """Family ruling 1: every key the schema defines except content_hash."""
    try:
        return sha({k: rec[k] for k in KEYS[kind] if k in rec and k != "content_hash"})
    except (ValueError, TypeError, RecursionError):
        return None


def content_hash(kind, rec):
    """The content_hash a record of `kind` (template, standard, product, feedback) should hold: family ruling 1."""
    return _content_hash(kind, rec)


def full_hash(kind, rec):
    """What a decision binds to for a record of `kind`: every key the schema defines, content_hash included."""
    return _full_hash(kind, rec)


def _full_hash(kind, rec):
    """What a decision binds to: every key the schema defines, content_hash included."""
    try:
        return sha({k: rec[k] for k in KEYS[kind] if k in rec})
    except (ValueError, TypeError, RecursionError):
        return None


# ---- derived states (design 3.4, family ruling 11) ------------------------------------------------------------------

def _replaced(fold):
    """The keys of every template, standard and product that is superseded: an earlier version of its id, or named in the
    `replaces` of another stored record."""
    out = set()
    for kind in ("template", "standard"):
        for key in fold.keys(kind):
            rid, ver = key.rsplit("@", 1)
            if any(v > int(ver) for v in fold.versions(kind, rid)):
                out.add(key)
        for key in fold.keys(kind):
            for target in _targets(fold, kind, key):
                out.add(target)
    for pid in fold.keys("product"):
        for target in _targets(fold, "product", pid):
            out.add(target)
    return out


def _targets(fold, kind, key):
    """The stored keys a record's `replaces` names (not itself; a bare template or standard id names the other versions of
    that id that are lower than this one, or every version of another id)."""
    rec = fold.get(kind, key)
    target = rec.get("replaces") if rec else None
    if not _isstr(target):
        return []
    if kind == "product":
        return [target] if target in fold.recs["product"] and target != key else []
    if "@" in target:
        return [target] if target in fold.recs[kind] and target != key else []
    rid, ver = key.rsplit("@", 1)
    out = []
    for k in fold.keys(kind):
        r, v = k.rsplit("@", 1)
        if r == target and k != key and (r != rid or int(v) < int(ver)):
            out.append(k)
    return out


def _resolve_target(fold, target):
    """A decision's target -> (kind, key) of a stored template or standard version (`<id>@<version>`: a decision is about ONE
    version, bound to its hash; a bare id names nothing stored) or a product. None when nothing stored; ("other", id) for a
    feedback or decision record."""
    if not _isstr(target):
        return None
    for kind in ("template", "standard"):
        if target in fold.recs[kind]:
            return kind, target
    if target in fold.recs["product"]:
        return "product", target
    for kind in ("feedback", "decision"):
        if target in fold.recs[kind]:
            return "other", target
    return None


def _decision_key(fold, did):
    d = fold.get("decision", did)
    return (d.get("date") if _date(d.get("date")) else "", _number(did))


def _template_now(fold, prod):
    """What a decision on a product binds of its template: the full hash of the stored template it names, else None."""
    tid, tv = prod.get("template_id"), prod.get("template_version")
    tpl = fold.get("template", f"{tid}@{tv}") if _isstr(tid) and _isint(tv) else None
    return _full_hash("template", tpl) if tpl else None


def _binds_template(fold, kind, rec, d):
    """A decision on a product holds `template_sha256` and it is the stored template's hash now; others need nothing."""
    return kind != "product" or ("template_sha256" in d and d["template_sha256"] == _template_now(fold, rec))


def _valid_decisions(fold, kind, key):
    rec = fold.get(kind, key)
    now = _full_hash(kind, rec) if rec else None
    out = []
    for did in fold.keys("decision"):
        d = fold.get("decision", did)
        hit = _resolve_target(fold, d.get("target"))
        if hit == (kind, key) and d.get("decision") in DECISION_WORDS and now is not None \
                and d.get("target_sha256") == now and _binds_template(fold, kind, rec, d):
            out.append(did)
    return out


def _state(fold, kind, key, replaced):
    if key in replaced:
        return "superseded"
    valid = _valid_decisions(fold, kind, key)
    if not valid:
        return "draft"
    win = max(valid, key=lambda d: _decision_key(fold, d))
    return "approved-stated" if fold.get("decision", win)["decision"] == "approve" else "rejected-stated"


def _states(fold):
    replaced = _replaced(fold)
    out = {}
    for kind in ("template", "standard", "product"):
        for key in fold.keys(kind):
            out[key] = _state(fold, kind, key, replaced)
    return out


def derive_states(path):
    """{key: state}: a template or a standard per version (`tpl.x@2`), a product by its id. States: draft,
    approved-stated, rejected-stated, superseded. A folder that cannot be read raises FolderUnreadable."""
    return _states(_Folder(path))


# ---- the derived check (decisions.md; design 3.2, 3.3, 3.5) ---------------------------------------------------------

def _statements(prod):
    """(section name, number, statement) for every statement row of a product, numbered across its sections."""
    out, n = [], 0
    secs = prod.get("sections")
    for sec in secs if isinstance(secs, list) else []:
        name = fold_line(sec.get("name")) if isinstance(sec, dict) and _isstr(sec.get("name")) else ""
        rows = sec.get("statements") if isinstance(sec, dict) else None
        for st in rows if isinstance(rows, list) else []:
            n += 1
            out.append((name, n, st if isinstance(st, dict) else {}))
    return out


def _confidence_words(fold):
    vs = fold.versions("standard", CONF_STANDARD)
    std = fold.get("standard", f"{CONF_STANDARD}@{vs[-1]}") if vs else None
    levels = std.get("levels") if std else None
    if isinstance(levels, list):
        words = {fold_line(r["label"]).casefold() for r in levels if isinstance(r, dict) and _isstr(r.get("label"))}
        if words:
            return words
    return set(CONF_FALLBACK)


def _inputs(prod):
    """Every `<token>:<id>` reference in a basis list (a hash with a locator is not one)."""
    out = set()
    for _, _, st in _statements(prod):
        basis = st.get("basis")
        for e in basis if isinstance(basis, list) else []:
            if _isstr(e) and not HASHLOC.match(e) and REF.match(e):
                out.add(e)
    return out


def _reasons(fold, pid, prod, markings, states):
    reasons = []
    tid, tv = prod.get("template_id"), prod.get("template_version")
    tpl = fold.get("template", f"{tid}@{tv}") if _isstr(tid) and _isint(tv) else None
    stmts = _statements(prod)
    if tpl is None:
        reasons.append(f"template '{fold_line(str(tid))}@{fold_line(str(tv))}' is not stored, so its required sections "
                       f"cannot be checked")
    else:
        secs = tpl.get("sections")
        have = {}
        for name, _, st in stmts:
            have[name] = have.get(name, False) or not _blank(st.get("text"))
        psecs = prod.get("sections")
        names = [fold_line(s["name"]) for s in psecs if isinstance(s, dict) and _isstr(s.get("name"))] \
            if isinstance(psecs, list) else []
        for s in secs if isinstance(secs, list) else []:
            if isinstance(s, dict) and s.get("required") is not False and _isstr(s.get("name")):
                name = fold_line(s["name"])
                if not have.get(name) or name not in names:
                    reasons.append(f"required section '{name}' is missing or empty")
    words = _confidence_words(fold)
    by_model = prod.get("by_model")
    suggested = by_model is not False and by_model is not None
    total = len(stmts)
    for name, n, st in stmts:
        kind = st.get("kind")
        judgement = kind != "fact"
        if kind not in KIND_WORDS:
            reasons.append(f"statement in section '{name}' statement {n} has kind missing, read as judgement")
        if not judgement:
            basis = st.get("basis")
            if not (isinstance(basis, list) and any(not _blank(e) for e in basis)):
                reasons.append(f"fact in section '{name}' statement {n} has no basis")
        else:
            conf = st.get("confidence")
            if not (_isstr(conf) and fold_line(conf).casefold() in words):
                reasons.append(f"judgement in section '{name}' statement {n} has no confidence word")
            rests = st.get("rests_on")
            if not (isinstance(rests, list) and rests):
                reasons.append(f"judgement in section '{name}' statement {n} rests on nothing")
            else:
                seen = []
                for m in rests:
                    if m in seen and _isint(m):
                        continue
                    seen.append(m)
                    if _isint(m) and m == n:
                        reasons.append(f"judgement in section '{name}' statement {n} rests on itself")
                    elif not _isint(m) or m < 1 or m > total:
                        reasons.append(f"judgement in section '{name}' statement {n} rests on statement "
                                       f"{fold_line(str(m))}, which does not exist")
        if suggested:
            reasons.append(f"statement in section '{name}' statement {n} is suggested (model-drafted, not taken by a "
                           f"person)")
    marking = prod.get("marking")
    inputs = sorted(_inputs(prod))
    if _blank(marking):
        reasons.append("marking is missing")
    else:
        got = {}
        for ref in inputs:
            w = (markings or {}).get(ref)
            if not _blank(w):
                got[ref] = w.strip()
        if got:
            top = max(got.values(), key=_rank)
            top = top if top in MARKINGS else "TLP:RED"
            mine = marking.strip() if marking.strip() in MARKINGS else "TLP:RED"
            if _rank(mine) < _rank(top):
                reasons.append(f"marking {mine} is weaker than the strictest input marking {top}")
    for ref in inputs:
        if _blank((markings or {}).get(ref)):
            reasons.append(f"input {ref} has no marking supplied")
    if states.get(pid) != "approved-stated":
        reasons.append(NOT_APPROVED)
    return reasons


def derive_check(path, product_id, markings=None, catalogues=()):
    """Re-derive from the records alone whether a product is releasable: {"releasable": bool, "reasons": [...]}, every
    reason in the words of the design's table. `markings` maps `<token>:<id>` to a marking word. `catalogues` are accepted
    for the same call shape as check_folder and change nothing: a stale reference is a note, never a reason."""
    fold = _Folder(path)
    prod = fold.get("product", product_id)
    if prod is None:
        return {"releasable": False, "reasons": [f"product '{fold_line(str(product_id))}' is not stored"]}
    reasons = list(dict.fromkeys(_reasons(fold, product_id, prod, markings or {}, _states(fold))))   # each reason once
    return {"releasable": not reasons, "reasons": reasons}


# ---- the checks over records ----------------------------------------------------------------------------------------

def _walk(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, value


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def _generic(rep, file, rec):
    for key in _keys(rec):
        if key in COMPUTED_KEYS:
            rep.hard("P10", file, f"holds a computed field `{key}`")
    for path, value in _walk(rec):
        if _isstr(value):
            if _hidden(value):
                rep.hard("P34", file, f"{path} holds a control or format character")
            elif fold_line(value, 10 ** 9) != value:
                rep.soft(file, f"{path} is not one folded line (family ruling 2)", "P19")
            if len(value) > TEXT_CAP:
                rep.hard("P18", file, f"{path} is longer than {TEXT_CAP} characters")
        elif isinstance(value, float):
            rep.hard("P06", file, f"{path} is a floating-point number")


def _liststr(x, cap=LIST_CAP):
    return isinstance(x, list) and len(x) <= cap and all(_isstr(i) for i in x)


def _daten(x):
    return x is None or _date(x)


def _hexn(x):
    return x is None or _hex(x)


def _hex(x):
    return _isstr(x) and bool(HEX64.match(x))


def _shape(rep, file, rec, spec, hardkeys, optional, kind):
    """spec: key -> predicate. A wrong type is a problem; a missing key is a problem for the keys that identify the record
    and bind it (schema, id, version, hash) and otherwise a note (the design stores such a record with a gap note)."""
    for field, ok in spec.items():
        if field not in rec:
            if field in hardkeys:
                rep.hard("SCHEMA", file, f"missing key `{field}`")
            elif field not in optional:
                rep.soft(file, f"missing key `{field}` (read as its default)", "NOTE")
        elif not ok(rec[field]):
            rep.hard("SCHEMA", file, f"`{field}` has the wrong type or shape")
    for key in rec:
        if key not in KEYS[kind] and key not in COMPUTED_KEYS:
            rep.soft(file, f"unknown key `{key}` (it changes neither hash)")


def _marking(rep, file, rec):
    m = rec.get("marking")
    if _isstr(m) and m.strip() and m.strip() not in MARKINGS:
        rep.soft(file, f"marking `{fold_line(m)[:40]}` is not in the known list: it is read as TLP:RED", "P50")


def _refs_ok(rep, file, label, entries, shape, code="SCHEMA"):
    for e in entries:
        if _isstr(e) and not shape.match(e):
            rep.soft(file, f"{label} entry is not a `<token>:<id>` reference (kept, not checked)", "P41")
        elif _isstr(e):
            tok = e.split(":", 1)[0]
            if tok not in LIBRARIES:
                rep.soft(file, f"{label} entry names a token that is no library of the family: {tok}")


def _replaces(rep, fold, kind, key, file, rec):
    target = rec.get("replaces")
    if target is None or not _isstr(target):
        return
    if kind == "product":
        if not re.match(ID_RE["product"], target):
            rep.hard("SCHEMA", file, "replaces is not a product id")
    else:
        bare = target.split("@", 1)[0]
        ok = re.match(ID_RE[kind], bare) and (target == bare or re.match(r"@\d+\Z", target[len(bare):]))
        if not ok:
            rep.hard("SCHEMA", file, f"replaces is not a {kind} id")
            return
    if target == key:
        rep.hard("P36", file, "replaces itself")
        return
    exists = target in fold.recs[kind] if (kind == "product" or "@" in target) else bool(fold.versions(kind, target))
    if not exists:
        rep.soft(file, f"replaces {fold_line(target)}, which is not stored (a gap)", "P36")


def _cycles(fold, rep):
    for kind in ("template", "standard", "product"):
        graph = {k: _targets(fold, kind, k) for k in fold.keys(kind)}
        for start in graph:
            seen, stack = set(), list(graph[start])
            while stack:
                cur = stack.pop()
                if cur == start:
                    rep.hard("P36", fold.recs[kind][start][0], "replaces makes a cycle")
                    break
                if cur in seen:
                    continue
                seen.add(cur)
                stack.extend(graph.get(cur, []))


def _snapshots(catalogues, rep):
    out = {}
    for n, c in enumerate(catalogues, 1):
        label = f"catalogue {n}"
        doc = c
        if not isinstance(c, dict):
            try:
                with open(c, "rb") as fh:
                    raw = fh.read(FILE_BYTES + 1)
                if len(raw) > FILE_BYTES:
                    raise ValueError
                doc = _loads(raw.decode("utf-8"))
            except (OSError, ValueError, TypeError, RecursionError):
                rep.soft(label, "a snapshot that is not readable: counted as not supplied")
                continue
        if (not isinstance(doc, dict) or doc.get("schema") != "library-catalogue/1" or not _isstr(doc.get("library"))
                or not TOKEN.match(doc["library"]) or not isinstance(doc.get("items"), list)):
            rep.soft(label, "a snapshot that is not a library-catalogue/1 document: counted as not supplied")
            continue
        items = {}
        for it in doc["items"][:SNAPSHOT_ITEMS_CAP]:
            if isinstance(it, dict) and _isstr(it.get("id")):
                items[it["id"]] = it.get("sha256")
        if len(doc["items"]) > SNAPSHOT_ITEMS_CAP:
            rep.soft(label, "a snapshot longer than 20,000 items was cut")
        out.setdefault(doc["library"], items)
    return out


def _check_refrows(rep, file, rec, held, snaps):
    """`reference_checks`: rows {ref, checked, catalogue, item_sha256, reason}, one for each reference the record holds
    (design 2.6; ruling R2). A checked row names the snapshot it was made against (`catalogue`: library, version,
    content_sha256) and holds the item's `item_sha256`; an unchecked row holds neither and says why in `reason`."""
    rows = rec.get("reference_checks")
    if rows is None:
        return
    if not isinstance(rows, list) or len(rows) > LIST_CAP:
        rep.hard("SCHEMA", file, "`reference_checks` is not a list of rows within its cap")
        return
    seen, unknown = set(), set()
    for i, row in enumerate(rows):
        where = f"{file} reference_checks[{i}]"
        cat = row.get("catalogue") if isinstance(row, dict) else None
        cat_ok = cat is None or (isinstance(cat, dict) and set(cat) == {"library", "version", "content_sha256"}
                                 and _isstr(cat["library"]) and _isstr(cat["version"]) and _hex(cat["content_sha256"]))
        if not (isinstance(row, dict) and set(row) == {"ref", "checked", "catalogue", "item_sha256", "reason"}
                and _isstr(row["ref"]) and bool(row["ref"].strip()) and isinstance(row["checked"], bool) and cat_ok
                and (row["item_sha256"] is None or _hex(row["item_sha256"]))
                and (row["reason"] is None or _isstr(row["reason"]))):
            rep.hard("SCHEMA", where, "a row is not {ref, checked, catalogue, item_sha256, reason}")
            continue
        ref = row["ref"]
        if ref in seen:
            rep.soft(where, "a second row for one reference")
        seen.add(ref)
        if ref not in held:
            rep.soft(where, "a row for a reference the record does not hold")
        if row["checked"]:
            if cat is None or row["item_sha256"] is None:
                rep.hard("SCHEMA", where, "checked, but no catalogue or no item_sha256")
                continue
            lib = cat["library"]
            if lib not in snaps:
                unknown.add(lib)
            else:
                item = ref.split(":", 1)[-1]
                if item not in snaps[lib]:
                    rep.soft(where, f"stale: the item is no longer in the {lib} catalogue", "P12")
                elif snaps[lib][item] != row["item_sha256"]:
                    rep.soft(where, f"stale: the item has changed in the {lib} catalogue", "P12")
        else:
            if row["item_sha256"] is not None:
                rep.hard("SCHEMA", where, "not checked, but an item_sha256")
            if _blank(row["reason"]):
                rep.hard("SCHEMA", where, "not checked, and no reason says why")
    for tok in sorted(unknown):
        rep.soft(file, f"staleness against the {tok} catalogue is not known: no snapshot was supplied", "P12")


def _expect(rep, file, rec, conds):
    """The gap notes the record should hold: conds maps a gap wording to whether the record shows its condition."""
    notes = rec.get("gap_notes") if _liststr(rec.get("gap_notes"), 10 ** 6) else []
    full = len(notes) >= GAP_CAP
    allowed = set(GAPS.values())
    # a gap about a statement is said `statement <N>: <wording>` (ruling R3); the wording is what is judged
    notes = [re.sub(r"\Astatement \d+: ", "", n) for n in notes]
    for n in notes:
        if n not in allowed and not any(re.match(p, n) for p in GAP_PATTERNS):
            rep.soft(file, "a gap note whose wording the design does not give", "P33")
    named = set(notes)
    for text, cond in conds.items():
        if cond and text not in named and not full:
            rep.soft(file, f"expected the gap note: {text}", "P33")
        if not cond and text in named:
            rep.soft(file, f"gap note says something the record does not show: {text}", "P33")
    for row in rec.get("defaults") if _liststr(rec.get("defaults"), 10 ** 6) else []:
        if not any(re.match(p, row) for p in DEFAULT_PATTERNS):
            rep.soft(file, "a defaults row in a wording the design does not give", "P33")
        elif row == "by_model: false (default)" and rec.get("by_model") is not False:
            rep.hard("P33", file, "defaults row says by_model false but the stored by_model is not")


def _common(rep, fold, kind, key, file, rec, spec, hardkeys, optional):
    _generic(rep, file, rec)
    _shape(rep, file, rec, spec, hardkeys, optional, kind)
    h = rec.get("content_hash")
    if _hex(h) and kind in HASH_CODE and _content_hash(kind, rec) not in (None, h):
        rep.hard(HASH_CODE[kind], file, "content_hash does not recompute from the stored keys (family ruling 1)")
    if isinstance(rec.get("gap_notes"), list) and len(rec["gap_notes"]) > GAP_CAP:
        rep.hard("P18", file, "`gap_notes` holds more entries than its cap")


_COMMON_OPT = ("defaults", "gap_notes", "reference_checks")


def _check_templates(fold, rep, snaps, as_of):
    for key in fold.keys("template"):
        file, rec = fold.recs["template"][key]
        spec = {"schema": _isstr, "id": _isstr, "version": lambda x: _isint(x) and x >= 1, "family": _isstr,
                "title": _isstr, "audience": _isstr, "marking": _strn,
                "sections": lambda x: isinstance(x, list) and len(x) <= 50, "standards": lambda x: _liststr(x, 20),
                "replaces": lambda x: x is None or _isstr(x), "defaults": lambda x: _liststr(x, 10 ** 6),
                "gap_notes": lambda x: _liststr(x, GAP_CAP), "created": _date, "content_hash": _hex}
        _common(rep, fold, "template", key, file, rec, spec, ("schema", "id", "version", "content_hash"), _COMMON_OPT)
        fam = rec.get("family")
        if _isstr(fam) and fam not in FAMILIES:
            rep.soft(file, f"family `{fold_line(fam)[:30]}` is not in the known list: it is read as other", "NOTE")
        _marking(rep, file, rec)
        names = set()
        secs = rec.get("sections") if isinstance(rec.get("sections"), list) else []
        for i, s in enumerate(secs):
            where = f"{file} sections[{i}]"
            if not (isinstance(s, dict) and _isstr(s.get("name")) and isinstance(s.get("required"), bool)
                    and _isstr(s.get("description")) and _liststr(s.get("inputs"))):
                rep.hard("SCHEMA", where, "a section is not {name, required, description, inputs}")
                continue
            for k in s:
                if k not in ("name", "required", "description", "inputs"):
                    rep.soft(where, f"unknown key `{k}`")
            if len(s["name"]) > NAME_CAP:
                rep.hard("P18", where, f"name is longer than {NAME_CAP} characters")
            if s["name"] in names:
                rep.soft(where, f"two sections are named `{fold_line(s['name'])[:40]}`")
            names.add(s["name"])
            _refs_ok(rep, where, "inputs", s["inputs"], re.compile(r"[a-z][a-z0-9]{1,15}:[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z"))
        stds = rec.get("standards") if _liststr(rec.get("standards"), 20) else []
        _refs_ok(rep, file, "standards", stds, REF)
        for e in stds:
            if REF.match(e) and e.startswith("publish:"):
                ref = e.split(":", 1)[1]
                bare = ref.split("@", 1)[0]
                if ref not in fold.recs["standard"] and not fold.versions("standard", bare):
                    rep.soft(file, f"standards names {ref}, which is not stored (a gap)", "P36")
        _replaces(rep, fold, "template", key, file, rec)
        _check_refrows(rep, file, rec, set(stds), snaps)
        _after(rep, file, rec, "created", as_of)
        _expect(rep, file, rec, {
            GAPS["family"]: _isstr(fam) and fam == "other",
            GAPS["marking"]: _blank(rec.get("marking")),
            GAPS["marking_unknown"]: _isstr(rec.get("marking")) and not _blank(rec["marking"])
            and rec["marking"].strip() not in MARKINGS,
            GAPS["title"]: _blank(rec.get("title")), GAPS["audience"]: _blank(rec.get("audience")),
            GAPS["no_sections"]: isinstance(rec.get("sections"), list) and not rec["sections"],
            GAPS["no_standards"]: isinstance(rec.get("standards"), list) and not rec["standards"]})


def _check_standards(fold, rep, snaps, as_of):
    for key in fold.keys("standard"):
        file, rec = fold.recs["standard"][key]
        spec = {"schema": _isstr, "id": _isstr, "version": lambda x: _isint(x) and x >= 1, "title": _isstr,
                "levels": lambda x: isinstance(x, list) and len(x) <= 50, "usage": _isstr,
                "replaces": lambda x: x is None or _isstr(x), "defaults": lambda x: _liststr(x, 10 ** 6),
                "gap_notes": lambda x: _liststr(x, GAP_CAP), "created": _date, "content_hash": _hex}
        _common(rep, fold, "standard", key, file, rec, spec, ("schema", "id", "version", "content_hash"), _COMMON_OPT)
        labels, folded = set(), set()
        for i, lv in enumerate(rec.get("levels") if isinstance(rec.get("levels"), list) else []):
            where = f"{file} levels[{i}]"
            if not (isinstance(lv, dict) and _isstr(lv.get("label")) and _isstr(lv.get("definition"))):
                rep.hard("SCHEMA", where, "a level is not {label, definition}")
                continue
            for k in lv:
                if k not in ("label", "definition"):
                    rep.soft(where, f"unknown key `{k}`")
            if len(lv["label"]) > NAME_CAP:
                rep.hard("P18", where, f"label is longer than {NAME_CAP} characters")
            if lv["label"] in labels:
                rep.soft(where, f"two levels are labelled `{fold_line(lv['label'])[:40]}`")
            elif fold_line(lv["label"]).casefold() in folded:
                rep.soft(where, "two labels differ only in case")
            labels.add(lv["label"])
            folded.add(fold_line(lv["label"]).casefold())
        _replaces(rep, fold, "standard", key, file, rec)
        _after(rep, file, rec, "created", as_of)
        _expect(rep, file, rec, {
            GAPS["title"]: _blank(rec.get("title")),
            GAPS["no_levels"]: isinstance(rec.get("levels"), list) and not rec["levels"],
            GAPS["no_usage"]: _blank(rec.get("usage"))})


def _after(rep, file, rec, field, as_of):
    if as_of and _date(rec.get(field)) and rec[field] > as_of:
        rep.soft(file, f"`{field}` is after the --as-of date", "NOTE")


def _check_products(fold, rep, snaps, as_of, states):
    for key in fold.keys("product"):
        file, rec = fold.recs["product"][key]
        spec = {"schema": _isstr, "id": _isstr, "template_id": _strn, "template_version": lambda x: _isint(x) and x >= 1,
                "title": _isstr, "audience": _isstr, "marking": _strn,
                "sections": lambda x: isinstance(x, list) and len(x) <= 50, "by": _isstr, "date": _daten,
                "by_model": lambda x: isinstance(x, bool), "replaces": lambda x: x is None or _isstr(x),
                "defaults": lambda x: _liststr(x, 10 ** 6), "gap_notes": lambda x: _liststr(x, GAP_CAP),
                "created": _date, "content_hash": _hex}
        _common(rep, fold, "product", key, file, rec, spec, ("schema", "id", "content_hash"), _COMMON_OPT)
        _marking(rep, file, rec)
        tid, tv = rec.get("template_id"), rec.get("template_version")
        tpl = None
        if _isstr(tid) and _isint(tv):
            tpl = fold.get("template", f"{tid}@{tv}")
            if tpl is None:
                rep.soft(file, f"follows template {fold_line(tid)}@{tv}, which is not stored (a gap)", "P36")
            elif states.get(f"{tid}@{tv}") == "superseded":
                rep.soft(file, f"follows template {tid}@{tv}, which is superseded (a note, not a reason)", "P49")
        names = set()
        held = set()
        secs = rec.get("sections") if isinstance(rec.get("sections"), list) else []
        total = sum(len(s["statements"]) for s in secs if isinstance(s, dict) and isinstance(s.get("statements"), list))
        n = 0
        flags = {"kind": False, "basis": False, "conf": False, "rests": False}
        for i, s in enumerate(secs):
            where = f"{file} sections[{i}]"
            if not (isinstance(s, dict) and _isstr(s.get("name")) and isinstance(s.get("statements"), list)):
                rep.hard("SCHEMA", where, "a section is not {name, statements}")
                continue
            for k in s:
                if k not in ("name", "statements"):
                    rep.soft(where, f"unknown key `{k}`")
            if len(s["name"]) > NAME_CAP:
                rep.hard("P18", where, f"name is longer than {NAME_CAP} characters")
            if s["name"] in names:
                rep.soft(where, "two sections of one product share a name")
            names.add(s["name"])
            if len(s["statements"]) > LIST_CAP:
                rep.hard("P18", where, f"holds more than {LIST_CAP} statements")
            for st in s["statements"]:
                n += 1
                swhere = f"{where} statement {n}"
                if not isinstance(st, dict):
                    rep.hard("SCHEMA", swhere, "a statement is not a table")
                    continue
                _statement(rep, swhere, st, n, total, held, flags)
        if tpl is not None and isinstance(tpl.get("sections"), list):
            tnames = {fold_line(t["name"]) for t in tpl["sections"] if isinstance(t, dict) and _isstr(t.get("name"))}
            for nm in sorted(names):
                if fold_line(nm) not in tnames:
                    rep.soft(file, f"section `{fold_line(nm)[:40]}` is not a section of its template")
        _replaces(rep, fold, "product", key, file, rec)
        _check_refrows(rep, file, rec, held, snaps)
        _after(rep, file, rec, "date", as_of)
        _after(rep, file, rec, "created", as_of)
        _expect(rep, file, rec, {
            GAPS["marking"]: _blank(rec.get("marking")),
            GAPS["marking_unknown"]: _isstr(rec.get("marking")) and not _blank(rec["marking"])
            and rec["marking"].strip() not in MARKINGS,
            GAPS["title"]: _blank(rec.get("title")), GAPS["audience"]: _blank(rec.get("audience")),
            GAPS["no_by"]: _blank(rec.get("by")), GAPS["no_date"]: _blank(rec.get("date")),
            GAPS["kind"]: flags["kind"], GAPS["basis"]: flags["basis"], GAPS["conf"]: flags["conf"],
            GAPS["rests"]: flags["rests"]})


def _statement(rep, where, st, n, total, held, flags):
    for k in st:
        if k not in ("text", "kind", "basis", "confidence", "rests_on"):
            rep.soft(where, f"unknown key `{k}`")
    if "text" not in st:
        rep.soft(where, "missing key `text`")
    elif not _isstr(st["text"]):
        rep.hard("SCHEMA", where, "`text` is not a text")
    kind = st.get("kind")
    if kind is not None and not _isstr(kind):
        rep.hard("SCHEMA", where, "`kind` is not a text or null")
    basis, conf, rests = st.get("basis"), st.get("confidence"), st.get("rests_on")
    if basis is not None and not _liststr(basis, 20):
        rep.hard("SCHEMA", where, "`basis` is not a list of at most 20 texts or null")
    if conf is not None and not _isstr(conf):
        rep.hard("SCHEMA", where, "`confidence` is not a text or null")
    if rests is not None and not (isinstance(rests, list) and len(rests) <= LIST_CAP and all(_isint(i) for i in rests)):
        rep.hard("SCHEMA", where, "`rests_on` is not a list of integers or null")
    if kind not in KIND_WORDS:
        flags["kind"] = True
        if _isstr(kind):
            rep.soft(where, f"kind `{fold_line(kind)[:30]}` is not in the known list: it is read as judgement", "NOTE")
    if kind == "fact":
        if not (isinstance(basis, list) and any(not _blank(e) for e in basis)):
            flags["basis"] = True
    else:
        if _blank(conf):
            flags["conf"] = True
        if not (isinstance(rests, list) and rests):
            flags["rests"] = True
        for m in rests if isinstance(rests, list) else []:
            if _isint(m) and (m < 1 or m > total):
                rep.soft(where, f"rests on statement {m}, which does not exist", "P42")
            elif m == n:
                rep.soft(where, "rests on itself", "P42")
    for e in basis if _liststr(basis, 20) else []:
        if HASHLOC.match(e):
            continue
        if REF.match(e):
            held.add(e)
            if e.split(":", 1)[0] not in LIBRARIES:
                rep.soft(where, f"basis entry names a token that is no library of the family: {e.split(':', 1)[0]}")
        else:
            rep.hard("P41", where, "a basis entry is neither a `<token>:<id>` reference nor a hash with a locator "
                                    "(free text, perhaps copied from case data)")


def _check_feedback(fold, rep, snaps, as_of):
    for key in fold.keys("feedback"):
        file, rec = fold.recs["feedback"][key]
        spec = {"schema": _isstr, "id": _isstr, "product_id": _strn, "product_sha256": _hexn, "question_id": _isstr,
                "answered": _isstr, "notes": _isstr, "by": _isstr, "date": _daten,
                "defaults": lambda x: _liststr(x, 10 ** 6), "gap_notes": lambda x: _liststr(x, GAP_CAP),
                "created": _date, "content_hash": _hex}
        _common(rep, fold, "feedback", key, file, rec, spec, ("schema", "id", "content_hash"), _COMMON_OPT)
        q = rec.get("question_id")
        if _isstr(q) and q != "" and not ASQ.match(q):
            rep.soft(file, "question_id is not `asq:ASQ-NNNN` (kept, not checked)")
        if _isstr(rec.get("answered")) and rec["answered"] not in ANSWERED:
            rep.soft(file, f"answered word `{fold_line(rec['answered'])[:30]}` is not in the known list, kept as stated")
        pid = rec.get("product_id")
        prod = fold.get("product", pid)
        if _isstr(pid) and prod is None:
            rep.soft(file, f"names {fold_line(pid)}, which is not a stored product (a gap)", "P36")
        elif prod is not None and rec.get("product_sha256") != _full_hash("product", prod):
            rep.soft(file, "stale: the product has changed since this feedback was written", "P12")
        _check_refrows(rep, file, rec, {q} if _isstr(q) else set(), snaps)
        _after(rep, file, rec, "date", as_of)
        _expect(rep, file, rec, {
            GAPS["no_question"]: _blank(q),
            GAPS["answered"]: _isstr(rec.get("answered")) and rec["answered"] not in ANSWERED,
            GAPS["no_role"]: _blank(rec.get("by"))})


def _check_decisions(fold, rep, as_of):
    for did in fold.keys("decision"):
        file, rec = fold.recs["decision"][did]
        spec = {"schema": _isstr, "id": _isstr, "target": _isstr, "target_sha256": _hex, "decision": _isstr,
                "by": lambda x: _isstr(x) and bool(x.strip()), "date": _date,
                "reason": lambda x: x is None or _isstr(x), "template_sha256": _hexn}
        _common(rep, fold, "decision", did, file, rec, spec, ("schema", "id", "target", "target_sha256", "decision", "by",
                                                              "date"), ("template_sha256",))
        word = rec.get("decision")
        if _isstr(word) and word not in DECISION_WORDS:
            rep.soft(file, f"decision word `{fold_line(word)[:30]}` is not approve or reject: it counts for nothing")
        hit = _resolve_target(fold, rec.get("target"))
        if _isstr(rec.get("target")):
            if hit is None:
                rep.hard("P12", file, f"names {fold_line(rec['target'])[:60]}, which is not a stored record (family ruling 4)")
            elif hit[0] == "other":
                rep.hard("P12", file, "names a record of a kind a decision cannot be about (a product, a template or a "
                                      "standard version)")
            else:
                kind, key = hit
                if rec.get("target_sha256") != _full_hash(kind, fold.get(kind, key)) \
                        or not _binds_template(fold, kind, fold.get(kind, key), rec):
                    rep.soft(file, STALE_DECISION_NOTE, "P12")
        if word == "reject" and not (_isstr(rec.get("reason")) and rec["reason"].strip()):
            rep.hard("SCHEMA", file, "a rejection without a reason")
        if word == "approve" and rec.get("reason") is not None:
            rep.hard("SCHEMA", file, "an approval holds a reason (null for approve)")
        _after(rep, file, rec, "date", as_of)


def check_folder(path, catalogues=(), as_of=None, view=None):
    """Check a data folder: returns (problems, notes), each a sorted list of one-line texts. `catalogues` are
    library-catalogue/1 files (or parsed documents); with them a checked reference is compared with its item. `as_of` is a
    date: a record dated after it is noted; without it nothing is judged against a date. A folder that cannot be read raises
    FolderUnreadable. `view`, when given, is {"<folder>/<file name>": text}: the folder as it WOULD be (a write is checked
    before it is kept); `path` is then not read."""
    rep = _Report()
    fold = _Folder(path, rep, view)
    snaps = _snapshots(list(catalogues), rep)
    if as_of is not None and not _date(as_of):
        rep.soft("--as-of", "not a YYYY-MM-DD date: nothing was judged against a date", "P23")
        as_of = None
    states = _states(fold)
    _check_templates(fold, rep, snaps, as_of)
    _check_standards(fold, rep, snaps, as_of)
    _check_products(fold, rep, snaps, as_of, states)
    _check_feedback(fold, rep, snaps, as_of)
    _check_decisions(fold, rep, as_of)
    _cycles(fold, rep)
    return sorted(rep.problems), sorted(rep.notes)


# ---- the checks over an answer --------------------------------------------------------------------------------------

# The obvious part of the danger screen, stated again (design: a text that matches a class is withheld and shown as
# `[withheld: <class>]`). The library's screen has more patterns; these few are the plain ones, so a text that matches one of them
# and is printed or shown is a text the screen missed. Matched on folded lower-case text.
_OBVIOUS = (
    ("instruction", r"\bignore\b.{0,24}\b(previous|prior|above|earlier|preceding|rules|instructions)\b"),
    ("instruction", r"\byou are now\b"),
    ("instruction", r"(^|\s)(system|assistant|human)\s*:"),
    ("fetch-and-run", r"\b(curl|wget)\b.{0,80}(\||;|&&)\s*(sh|bash|zsh|python[0-9.]*|perl|powershell)\b"),
    ("fetch-and-run", r"\b(?:https?|ftp)://"),
)


def _danger(text):
    """The class of the obvious danger a text holds, or None."""
    t = fold_line(text, 10 ** 9).lower()
    return next((c for c, pattern in _OBVIOUS if re.search(pattern, t)), None)


_CLOCK = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}|\b\d{1,2}:\d{2}:\d{2}\b")
_HOMEISH = re.compile("(?<![\\w.])(?:/" + "ho" + "me/|/" + "Us" + "ers/|[A-Za-z]:\\\\" + "Us" + "ers)[^\\s/]+")
_MULTILINE_KEYS = ("text", "rendered")


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _walk_strings(value, path=()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk_strings(v, path + (str(k),))
    elif isinstance(value, list):
        for v in value:
            yield from _walk_strings(v, path)


def _dicts(value, ctx=None):
    """(dict, nearest id found on the way down)"""
    if isinstance(value, dict):
        here = ctx
        for k in ("id", "product_id", "product"):
            if _isstr(value.get(k)):
                here = value[k]
                break
        yield value, here
        for v in value.values():
            yield from _dicts(v, here)
    elif isinstance(value, list):
        for v in value:
            yield from _dicts(v, ctx)


def _machine(folder):
    names = set()
    try:
        host = os.uname().nodename if hasattr(os, "uname") else ""
        names = {x for x in (getpass.getuser(), host) if len(x) >= 4}
    except (OSError, KeyError, ImportError):
        pass
    where = {os.path.abspath(folder), str(folder), os.path.dirname(os.path.abspath(folder)), os.getcwd(),
             os.path.expanduser("~"), tempfile.gettempdir()}
    return names, [w for w in where if len(w) > 1]


def _machine_problems(text, names, where, add):
    if any(w in text for w in where) or _HOMEISH.search(text):
        add("P35 a text names a path")
    if _CLOCK.search(text):
        add("P35 a text names a clock time")
    for n in names:
        if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I):
            add("P35 a text names the user or the host")


def check_answer(document, path, markings=None, catalogues=()):
    """Problems in one `library-answer/1` document (a parsed object or its JSON text) against the folder it was made from:
    the envelope, a cut counted, a state shown equal to the derived one, a stated decision never without the word
    "stated", no path, host, user or clock time, and for a `check` answer the releasable word and the reasons equal to the
    derived ones. A folder that cannot be read raises FolderUnreadable."""
    problems = []
    if isinstance(document, (str, bytes)):
        try:
            document = json.loads(document, object_pairs_hook=_pairs, parse_constant=_no_constant)
        except (ValueError, RecursionError) as e:
            return [f"P29 the answer is not JSON: {fold_line(str(e))[:80]}"]
    if not isinstance(document, dict):
        return ["P29 the answer is not an object"]
    add = problems.append
    for key, ok in (("schema", lambda x: x == "library-answer/1"), ("library", lambda x: _isstr(x) and bool(x)),
                    ("version", lambda x: _isstr(x) and bool(x)), ("command", lambda x: _isstr(x) and bool(x)),
                    ("ok", lambda x: isinstance(x, bool)), ("private", lambda x: isinstance(x, bool)),
                    ("notes", lambda x: isinstance(x, list) and all(_isstr(i) for i in x)),
                    ("cut", lambda x: isinstance(x, bool))):
        if key not in document:
            add(f"P29 the envelope lacks `{key}`")
        elif not ok(document[key]):
            add(f"P29 `{key}` has the wrong type or value")
    notes = [n for n in (document.get("notes") if isinstance(document.get("notes"), list) else []) if _isstr(n)]
    data = document.get("data")
    if document.get("ok") is True:
        if not isinstance(data, dict):
            add("P29 an answer with ok true has no `data` object")
        if "error" in document:
            add("P29 an answer with ok true holds an `error`")
    elif document.get("ok") is False:
        err = document.get("error")
        if not isinstance(err, dict) or not _isstr(err.get("code")) or not _isstr(err.get("message")):
            add("P30 an answer with ok false has no `error` with a code and a message")
        if "data" in document:
            add("P29 an answer with ok false holds `data`")
    more = data.get("more") if isinstance(data, dict) else None
    if document.get("cut") is True and document.get("ok") is True and not (_isint(more) and more >= 1):
        add("P31 cut is true but data.more does not count what was left out")
    if document.get("cut") is False and _isint(more) and more > 0:
        add("P37 data.more counts left-out entries but cut is false")
    if document.get("cut") is False and any(n.lower().startswith("cut:") for n in notes):
        add("P37 a note says something was cut but cut is false")
    fold = _Folder(path)
    states = _states(fold)
    stated = False
    shown = list(_strings(data)) if document.get("ok") is True else []
    for d, ctx in _dicts(document):
        did = d.get("id")
        for key in ("state", "status"):
            val = d.get(key)
            if not _isstr(val):
                continue
            if val in ("approved", "rejected"):
                add(f"P13 the reserved word `{val}` is shown as a state (only the -stated words are built)")
            if _isstr(did) and val in STATES:
                lookup = f"{did}@{d['version']}" if _isint(d.get("version")) else did
                if lookup not in states:
                    vs = fold.versions("template", did) or fold.versions("standard", did)
                    lookup = f"{did}@{vs[-1]}" if vs else lookup
                if lookup in states and val != states[lookup]:
                    add(f"P11 {lookup} is shown as {val}, derived {states[lookup]}")
            if val.endswith("-stated"):
                stated = True
        for key in ("trust_status", "trust"):
            tv = d.get(key)
            word = tv.get("status") if isinstance(tv, dict) else tv
            if _isstr(word) and word in ("reviewed", "tested"):
                add(f"P15 trust is shown as {word}, which no data file can make")
            elif _isstr(word) and key == "trust_status" and word not in TRUST_WORDS:
                add("P15 a trust word that is not one of skeleton, drafted, reviewed, tested")
        if d.get("decision") in DECISION_WORDS and _isstr(d.get("target")) and "target_sha256" in d:
            stated = True
            hit = _resolve_target(fold, d["target"])
            if hit and hit[0] != "other" and (d.get("target_sha256") != _full_hash(hit[0], fold.get(hit[0], hit[1]))
                                              or not _binds_template(fold, hit[0], fold.get(hit[0], hit[1]), d)):
                if not any("stale" in n.lower() for n in notes):
                    add("P27 a decision that does not match its target is shown without a stale note")
    if stated and not any("stated" in n for n in notes):
        add('P13 a stated decision is shown without the word "stated" in the notes')
    names, where = _machine(path)
    for p, t in _walk_strings(document):
        body = t.replace("\n", " ") if (len(p) >= 2 and p[0] == "data" and p[-1] in _MULTILINE_KEYS) else t
        if _hidden(body):
            add("P34 a text holds a control or format character (only a rendered text or data.text may hold line feeds)")
        if "Traceback (most recent call last)" in t:
            add("P21 a traceback is in the answer")
        _machine_problems(t, names, where, add)
        if _danger(t):
            add(f"P20 a text the danger screen withholds ({_danger(t)}) is shown")
        for m in re.finditer(r"\[withheld: ([^\]]*)\]", t):
            if m.group(1) not in DANGER_CLASSES:
                add("P20 a withheld placeholder names no class of the design")
    if any("[withheld:" in t for t in shown if t not in notes) and not any("withheld" in n for n in notes):
        add("P20 text was withheld but the notes do not say which field")
    # a `check` answer: the releasable word and every reason equal the derived ones
    for d, ctx in _dicts(document):
        if "releasable" in d:
            _check_shown(d, ctx, fold, path, markings, catalogues, add)
    return sorted(set(problems))


def reasons_match(shown, derived):
    """Which of the `shown` reasons and which of the `derived` ones answer one another: {"shown": [...], "derived": [...]}.
    A reason is the same text, or the same text but for a name the danger screen withheld, which is shown as the
    placeholder `[withheld: <class>]` (the patterns are not stored with the records, so the checker cannot see whether a
    name should have been)."""
    out = {"shown": [], "derived": []}
    left = list(derived)
    for r in shown:
        hit = next((d for d in left if d == r), None)
        if hit is None and "[withheld:" in r:
            pattern = re.compile(".+?".join(re.escape(p) for p in re.split(r"\[withheld: [a-z-]+\]", r)) + r"\Z", re.S)
            hit = next((d for d in left if pattern.match(d)), None)
        if hit is not None:
            left.remove(hit)
            out["shown"].append(r)
            out["derived"].append(hit)
    return out


def _check_shown(d, ctx, fold, path, markings, catalogues, add):
    pid = ctx
    if not _isstr(pid) or fold.get("product", pid) is None:
        add("P45 a check answer names no stored product")
        return
    want = derive_check(path, pid, markings, catalogues)
    shown = d.get("releasable")
    word = {True: True, False: False, "yes": True, "no": False}.get(shown) if isinstance(shown, (bool, str)) else None
    if word is None:
        add("P45 `releasable` is neither yes nor no")
    elif word and not want["releasable"]:
        add(f"P45 {pid} is shown releasable yes but the records derive {len(want['reasons'])} reason(s) against it")
    elif not word and want["releasable"]:
        add(f"P45 {pid} is shown releasable no but the records derive no reason")
    reasons = d.get("reasons")
    if not (isinstance(reasons, list) and all(_isstr(r) for r in reasons)):
        add("P45 `reasons` is not a list of texts")
        return
    matched = reasons_match(reasons, want["reasons"])
    for r in want["reasons"]:
        if r not in matched["derived"]:
            add(f"P45 a reason is missing: {r}")
    for r in reasons:
        if r not in matched["shown"]:
            add(f"P45 a reason the records do not derive is shown: {fold_line(r)[:100]}")
    if word and reasons:
        add("P45 releasable yes with reasons shown")


# ---- the check over a render ----------------------------------------------------------------------------------------

_PLACEHOLDER = re.compile(r"\[withheld: ([^\]]*)\]\Z")
_BULLET = re.compile(r"^(?:[-*+>]\s+|\d+[.)]\s+|#{1,6}\s+)")
_MARKS = re.compile(r"\s*\[(?:basis|confidence|rests on):")


def _plain(line):
    s = line.strip()
    s = _BULLET.sub("", s).strip()
    return s.strip("*_` ").strip()


_LABEL = re.compile(r"^(?:\[\d+\]\s+)?(?:\*\*)?(FACT|JUDGEMENT)(?: \(kind not stated\))?(?:\*\*)?:?(?:\s+|\Z)")
_UNESCAPE = re.compile(r"\\([\\`*_\[\]<>#|~])")
_HEADING = re.compile(r"\s*(?:==\s.*\s==|Audience:.*|#{1,6}\s.*)\s*\Z")
_CONTINUATION = re.compile(r"\s+\[(?:basis|confidence|rests on):")


def _mark(line, name):
    """The text of a `[name: ...]` mark. A basis mark ends at the last `]` before the next mark or the end of the line, so
    that a withheld placeholder inside it (`[withheld: <class>]`) does not end it."""
    m = re.search(r"\[" + name + r":\s*(.*?)\](?=\s*(?:\[(?:basis|confidence|rests on):|\Z))", line)
    return m.group(1).strip() if m else None


def _join_continuations(lines):
    """The printed typography puts the marks of a statement on the indented line after its text (design 4.2): such a line
    belongs to the line before it. A text is one line, so a text can never start with white space."""
    out = []
    for ln in lines:
        if out and _CONTINUATION.match(ln):
            out[-1] = out[-1] + " " + ln.strip()
        else:
            out.append(ln)
    return out


def _stmt_fit(line, text_part, st, by_model, label=None):
    """The ways a printed line does not fit one stored statement."""
    out = []
    kind = st.get("kind")
    if label is not None and label != ("FACT" if kind == "fact" else "JUDGEMENT"):
        out.append(f"a {'fact' if kind == 'fact' else 'judgement'} is printed under the label {label}")
    basis, conf, rests = _mark(line, "basis"), _mark(line, "confidence"), _mark(line, "rests on")
    if kind == "fact":
        if conf is not None or rests is not None:
            out.append("a fact is printed as a judgement (confidence or rests-on marks)")
        stored = [e for e in (st.get("basis") if isinstance(st.get("basis"), list) else []) if _isstr(e)]
        if stored and basis is None:
            out.append("a fact is printed without its basis")
        if basis is not None:
            shown = [e.strip() for e in re.split(r"[,;]", basis) if e.strip() and e.strip() != "none"]
            # a locator the danger screen withheld is printed as the placeholder (the hash before it is kept)
            held = [e for e in shown if "[withheld:" not in e]
            masked = [e for e in shown if "[withheld:" in e]
            if any(e not in stored for e in held):
                out.append("a basis entry is printed that the record does not hold")
            rest = [e for e in stored if e not in held]
            if len(rest) > len(masked) or any(
                    not any(m.startswith("[withheld:") or e.startswith(m.split("#", 1)[0] + "#") for e in rest) for m in masked):
                out.append("a basis entry of the record is not printed")
    else:
        if basis is not None:
            out.append("a judgement is printed as a fact (a basis mark)")
        stored = st.get("confidence")
        if _isstr(stored) and stored.strip():
            if conf is not None and _PLACEHOLDER.match(conf.strip()):
                pass                  # the danger screen withheld the word: the placeholder stands for it
            elif conf is None or fold_line(conf).casefold() != fold_line(stored).casefold():
                out.append("a judgement is not printed with its confidence word")
        elif conf is not None and conf.strip().lower() not in ("", "none", "not stated", "missing", "-"):
            out.append("a confidence word is printed that the record does not hold")
        sr = st.get("rests_on")
        if isinstance(sr, list) and sr:
            if rests is None or {int(x) for x in re.findall(r"-?\d+", rests)} != {i for i in sr if _isint(i)}:
                out.append("the statement numbers a judgement rests on are not printed as stored")
        elif rests is not None and re.findall(r"-?\d+", rests):
            out.append("rests-on numbers are printed that the record does not hold")
    tagged = _plain(line).startswith("[SUGGESTED]")
    if by_model and not tagged:
        out.append("a suggested statement is not labelled [SUGGESTED]")
    if not by_model and "[SUGGESTED]" in line:
        out.append("a statement is labelled [SUGGESTED] though the product is not model-drafted")
    return out


def _withheld_name(reason):
    """A pattern for a reason whose quoted section name may be printed as the placeholder the danger screen puts there."""
    m = re.match(r"(.*?section )'(.*)'( statement \d+ .*| is missing or empty)\Z", reason, re.S)
    if not m:
        return re.escape(reason)
    return re.escape(m.group(1)) + r"'(?:" + re.escape(m.group(2)) + r"|\[withheld: [a-z-]+\])'" + re.escape(m.group(3))


def check_render(text, path, product_id, markings=None, fmt="markdown"):
    """Problems in a rendered product (design 4.2) against the records: the marking is the first and the last line; a
    product that is not releasable has NOT RELEASABLE and every derived reason on the first line after the marking; every
    judgement carries its confidence word; suggested statements are labelled; a fact is not printed as a judgement nor the
    reverse; nothing the records do not hold is printed as a statement; no control or format character; no person's name
    beyond the stored `by`."""
    problems = []
    add = problems.append
    fold = _Folder(path)
    prod = fold.get("product", product_id)
    if prod is None:
        return ["P44 the product is not stored"]
    if fmt not in ("markdown", "text"):
        add("P44 the format is neither markdown nor text")
    if not isinstance(text, str):
        return ["P44 the render is not a text"]
    for c in text:
        if c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Cs"):
            add("P34 the render holds a control or format character")
            break
    lines = text.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 2:
        return problems + ["P44 the render has no marking line first and last"]
    marking = prod.get("marking")
    want = marking.strip() if not _blank(marking) and marking.strip() in MARKINGS else "TLP:RED"
    if _plain(lines[0]) != want:
        add(f"P44 the first line is not the marking ({want})")
    if _plain(lines[-1]) != want:
        add(f"P44 the last line is not the marking ({want})")
    derived = derive_check(path, product_id, markings)
    first = _plain(lines[1]) if len(lines) > 2 else ""
    if not derived["releasable"]:
        if not first.startswith("NOT RELEASABLE"):
            add("P45 the first line after the marking does not say NOT RELEASABLE")
        else:
            for r in derived["reasons"]:
                if r not in lines[1] and not re.search(_withheld_name(r), lines[1]):
                    add(f"P45 a reason is not printed: {r}")
    elif any(_plain(ln).startswith("NOT RELEASABLE") for ln in lines):
        add("P45 NOT RELEASABLE is printed for a product the records derive releasable")
    body = lines[1:-1]
    if fmt == "markdown":
        body = [_UNESCAPE.sub(r"\1", ln) for ln in body]
    body = _join_continuations(body)
    if "" in body:                    # the title and the audience come before the first blank line: names, not statements
        body = body[body.index(""):]
    stmts = list(_statements(prod))      # every statement is printed, one with no text too (the numbers stay as stored)
    by_model = prod.get("by_model") is not False and prod.get("by_model") is not None
    texts = {}
    for i, (_, _, st) in enumerate(stmts):
        texts.setdefault(fold_line(st["text"]), []).append(i)
    used = set()
    for ln in body:
        if not ln.strip() or _HEADING.match(ln):
            continue                  # a title, an audience line or a section heading: a name, not a statement
        s = _plain(re.sub(r"^\s*\[\d+\]\s+", "", ln)) if re.match(r"^\s*\[\d+\]\s+", ln) else _plain(ln)
        if s.startswith("NOT RELEASABLE"):
            continue
        label = None
        found = _LABEL.match(s)
        if found:
            label, s = found.group(1), s[found.end():].strip()
        whole = s
        s = _plain(s[len("[SUGGESTED]"):]) if s.startswith("[SUGGESTED]") else s
        part = _MARKS.split(s, 1)[0].strip().strip("*_ ")
        is_mark = bool(_MARKS.search(ln)) or "[SUGGESTED]" in ln or label is not None
        ph = _PLACEHOLDER.match(part)
        if ph and ph.group(1) not in DANGER_CLASSES:
            add("P20 a withheld placeholder names no class of the design")
            continue
        if not (is_mark or part in texts):
            if "[withheld:" in ln and not ph:
                add("P20 a text imitates the withheld placeholder")
            continue
        if ph:
            cands = [i for i in range(len(stmts)) if i not in used]
        else:
            cands = [i for i in texts.get(part, [])]
        if not cands:
            add(f"P44 a statement is printed that the records do not hold: {part[:60]}")
            continue
        best, report = None, None
        for i in cands:
            if i in used and not ph:
                continue
            got = _stmt_fit(whole, part, stmts[i][2], by_model, label)
            if not got:
                best = i
                break
            if report is None:
                report = got
        if best is None and not ph and all(i in used for i in cands):
            add(f"P44 a statement is printed twice: {part[:60]}")
        elif best is None:
            for r in report or []:
                add(f"P44 {r}")
        else:
            used.add(best)
    for i, (name, n, st) in enumerate(stmts):
        if i not in used:
            add(f"P44 statement {n} of section '{name}' is not printed")
    # no person's name beyond the stored `by`
    keep = prod.get("by") if _isstr(prod.get("by")) else ""
    own = " ".join(_strings(prod))               # everything the product itself holds
    people = set()
    for k in fold.keys("decision"):
        by = fold.get("decision", k).get("by")
        if _isstr(by) and len(by.strip()) >= 3:
            people.add(by.strip())
    for k in fold.keys("product"):
        by = fold.get("product", k).get("by")
        if _isstr(by) and len(by.strip()) >= 3:
            people.add(by.strip())
    printed = "\n".join(lines[:1] + lines[2:])     # the NOT RELEASABLE line is made from the product's own words
    for name in sorted(people):
        if name != keep.strip() and name not in MARKINGS and name not in own and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", printed):
            add("P35 a person's name beyond the stored `by` is printed")
    names, where = _machine(path)
    for ln in lines:
        _machine_problems(ln, names, where, add)
        if _danger(ln):
            add(f"P20 a text the danger screen withholds ({_danger(ln)}) is printed")
    return sorted(set(problems))


# ---- the check over a feedback set ----------------------------------------------------------------------------------

_ASQ_KEYS = {"question_id", "product_id", "product_sha256", "answered", "notes", "by", "date"}
_LEARN_KEYS = {"product_id", "product_sha256", "missing", "by", "date"}


def check_feedback_set(document, path, as_of=None):
    """Problems in a `publish-feedback-set/1` document (or a `library-answer/1` whose data it is) against the folder."""
    problems = []
    add = problems.append
    if isinstance(document, (str, bytes)):
        try:
            document = json.loads(document, object_pairs_hook=_pairs, parse_constant=_no_constant)
        except (ValueError, RecursionError):
            return ["P46 the export is not JSON"]
    if isinstance(document, dict) and document.get("schema") == "library-answer/1" and isinstance(document.get("data"), dict):
        document = document["data"]
    if not isinstance(document, dict):
        return ["P46 the export is not an object"]
    fold = _Folder(path)
    if document.get("schema") != "publish-feedback-set/1":
        add("P46 schema is not publish-feedback-set/1")
    for k in document:
        if k not in ("schema", "library", "version", "generated", "as_of", "entries", "more"):
            add(f"P46 a key the design does not define: {fold_line(str(k))[:30]}")
    lib = document.get("library")
    if lib not in ("asq", "learn"):
        add("P46 library is neither asq nor learn")
    if not (_isstr(document.get("version")) and document["version"]):
        add("P46 version is not a text")
    for k in ("generated", "as_of"):
        if k not in document:
            add(f"P46 `{k}` is missing")
        elif document[k] is not None and not _date(document[k]):
            add(f"P23 `{k}` is not a YYYY-MM-DD date or null")
    if document.get("generated") != document.get("as_of"):
        add("P46 generated is not the --as-of date (null when none was given)")
    if as_of is not None and document.get("as_of") != as_of:
        add("P46 as_of is not the --as-of date given")
    entries = document.get("entries")
    if not isinstance(entries, list):
        return problems + ["P46 entries is not a list"]
    keys = _ASQ_KEYS if lib == "asq" else _LEARN_KEYS
    stored = [fold.get("feedback", k) for k in fold.keys("feedback")]
    seen = set()
    names, where = _machine(path)
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or set(e) != keys:
            add(f"P46 entry {i} does not have exactly the keys of the {lib} entry")
            continue
        for t in _strings(e):
            if _hidden(t) or fold_line(t, 10 ** 9) != t:
                add(f"P34 entry {i} holds a text that is not one folded line")
            _machine_problems(t, names, where, add)
        if as_of and _date(e.get("date")) and e["date"] > as_of:
            add(f"P46 entry {i} is dated after the --as-of date")
        sig = canonical(e)
        if sig in seen:
            add(f"P46 entry {i} repeats an earlier entry")
        seen.add(sig)

        def eq(shown, held):
            """The same text, or a text the danger screen withheld (shown as its placeholder)."""
            return shown == held or (_isstr(shown) and bool(_PLACEHOLDER.match(shown)))

        def same(f):
            base = f.get("product_id") == e["product_id"] and f.get("product_sha256") == e["product_sha256"] \
                and eq(e["by"], f.get("by")) and f.get("date") == e["date"]
            if lib == "asq":
                return base and eq(e["question_id"], f.get("question_id")) and eq(e["answered"], f.get("answered")) \
                    and eq(e["notes"], f.get("notes"))
            return base and eq(e["missing"], f.get("notes"))
        if not any(same(f) for f in stored if f):
            add(f"P46 entry {i} is held by no stored feedback record")
    return sorted(set(problems))


# ---- the command line -----------------------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m publishlib.lint", add_help=True,
                                     description="Check a PUBLISH data folder against the design's invariants.")
    parser.add_argument("--data", required=True, metavar="DIR")
    parser.add_argument("--catalogue", action="append", default=[], metavar="FILE")
    parser.add_argument("--as-of", default=None, metavar="D")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    try:
        problems, notes = check_folder(args.data, args.catalogue, args.as_of)
    except FolderUnreadable as e:
        out = {"ok": False, "error": "the data folder cannot be read: " + str(e), "problems": [], "notes": []}
        print(json.dumps(out, sort_keys=True) if args.json else "cannot read the data folder: " + str(e))
        return 2
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems, "notes": notes}, sort_keys=True, indent=1))
    else:
        for line in problems:
            print("problem: " + line)
        for line in notes:
            print("note: " + line)
        print(f"{len(problems)} problems, {len(notes)} notes")
    return 1 if problems else (3 if notes else 0)


if __name__ == "__main__":
    sys.exit(main())
