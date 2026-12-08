"""The deliberate breaks of the scenarios, each of which the independent checker (publishlib/lint.py) must refuse.

A STORED break is one change made by hand to a COPY of a scenario's data folder (a record edited, a field added, a file copied):
the library never makes one, a person with an editor can. `stored(root, name)` makes it and returns the codes of the problems the
checker is expected to give (any one of them), or None when the folder has nothing the break needs (it is not counted).

An ANSWER break is one change made to the printed `check` answer of a product (a reason taken away, `releasable: yes` with a
reason pending, a weaker marking accepted): `answer(document, name)` makes it in place and returns the codes expected, or None.
A RENDER break is one change made to the printed text of a product (the marking line taken from the top or the bottom, NOT
RELEASABLE taken away, a judgement without its confidence): `render(text, name, root)` returns (the text, the codes), or None.

The checker is another author's work; this file only makes the breaks. Nothing here reads a clock or the environment.
"""

import json
import os
import re

from . import lint

# the stored breaks, in the order they are made
STORED = (
    "a hash that does not recompute", "a stored state", "a stored releasable", "stored reasons", "a stored trust status",
    "a state hidden in a section", "a decision naming a missing record", "a decision about a feedback record",
    "a decision without a reason to reject", "a decision without who decided", "a replaces cycle", "a record replacing itself",
    "a basis of free text copied in", "a float", "a control character in a text", "a wrong schema", "an id that is not the file's",
    "a file that is not JSON", "a content hash taken away", "a text over its cap", "a date that is not a date",
    "a reference row checked with no hash", "a bare id as the target of a decision",
)
ANSWER = (
    "releasable yes with a reason pending", "a reason removed", "a weaker marking accepted", "an input without a marking ignored",
    "a suggested statement not flagged", "an unapproved product passed", "a reason the records do not derive", "a wrong state",
    "no reasons at all", "a traceback in the answer", "a key of the envelope removed", "a stated decision without its words",
    "a required section forgotten", "a fact without basis forgotten",
)
RENDER = (
    "the marking removed from the top", "the marking removed from the bottom", "NOT RELEASABLE removed", "a reason removed",
    "a judgement printed without its confidence", "a judgement printed as a fact", "a suggested label removed",
    "a statement added the records do not hold", "withheld text printed", "a fact printed without its basis",
    "NOT RELEASABLE put before the marking", "the marking changed", "a statement left out",
)


def _files(root, folder):
    base = os.path.join(root, folder)
    if not os.path.isdir(base):
        return []
    return [os.path.join(base, n) for n in sorted(os.listdir(base)) if n.endswith(".json")]


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save(path, rec):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rec, handle, indent=1, sort_keys=True, ensure_ascii=False)


def _seal(kind, rec):
    rec.pop("content_hash", None)
    rec["content_hash"] = lint.content_hash(kind, rec)


_FOLDERS = (("product", "products"), ("template", "templates"), ("standard", "standards"), ("feedback", "feedback"))
_HASH_CODE = ("P06", "P07", "P08", "P09")


def _records(root, kinds=None):
    """[(kind, path, record)] of the stored records: products first, then templates, standards and feedback."""
    return [(kind, path, _load(path)) for kind, sub in _FOLDERS if kinds is None or kind in kinds for path in _files(root, sub)]


def _products(root):
    return [(p, r) for _, p, r in _records(root, ("product",))]


def _decision(root, number, **over):
    """Write a decision file DEC-<number> by hand (the library writes one only through `approve` and `reject`)."""
    rec = {"schema": "publish-decision/1", "id": f"DEC-{number}", "target": "PRD-9999", "target_sha256": "a" * 64,
           "decision": "approve", "by": "A. Lead", "date": "2026-01-06", "reason": None}
    rec.update(over)
    os.makedirs(os.path.join(root, "decisions"), exist_ok=True)
    _save(os.path.join(root, "decisions", f"DEC-{number}.json"), rec)


def _edit(root, change, codes, reseal=True, kinds=None):
    """Apply `change(record)` to the first record it can be applied to (it returns False when it cannot); the codes, or None."""
    for kind, path, rec in _records(root, kinds):
        if change(rec) is False:
            continue
        if reseal and "content_hash" in rec:
            _seal(kind, rec)
        _save(path, rec)
        return codes
    return None


def _key(rec):
    """How another record names this one in `replaces`: a template or a standard by `<id>@<version>`, any other by its id."""
    return f"{rec['id']}@{rec['version']}" if "version" in rec else rec["id"]


def _statement(rec, kind):
    for section in rec.get("sections", []):
        for st in section.get("statements", []) if isinstance(section, dict) else []:
            if st.get("kind") == kind:
                return st
    return None


def stored(root, name):
    """Make the stored break `name` in the folder `root` (a copy); the problem codes expected (any one), or None."""
    any_record = _records(root, ("product", "template", "standard"))
    if name == "a hash that does not recompute":
        return _edit(root, lambda r: r.__setitem__("title", (r.get("title") or "") + " changed by hand"), _HASH_CODE, reseal=False)
    if name == "a stored state":
        return _edit(root, lambda r: r.__setitem__("state", "approved-stated"), ("P10",))
    if name == "a stored releasable":
        return _edit(root, lambda r: r.__setitem__("releasable", "yes"), ("P10",))
    if name == "stored reasons":
        return _edit(root, lambda r: r.__setitem__("reasons", []), ("P10",))
    if name == "a stored trust status":
        return _edit(root, lambda r: r.__setitem__("trust_status", "reviewed"), ("P10",))
    if name == "a state hidden in a section":
        return _edit(root, lambda r: r["sections"][0].__setitem__("stale", True)
                     if isinstance(r.get("sections"), list) and r["sections"] and isinstance(r["sections"][0], dict) else False,
                     ("P10",))
    if name == "a decision naming a missing record":
        if not any_record:
            return None
        _decision(root, "9001")
        return ("P12",)
    if name == "a decision about a feedback record":
        found = _records(root, ("feedback",))
        if not found:
            return None
        _decision(root, "9002", target=found[0][2]["id"])
        return ("P12",)
    if name == "a decision without a reason to reject":
        if not any_record:
            return None
        kind, _, rec = any_record[0]
        _decision(root, "9003", target=_key(rec), target_sha256=lint.full_hash(kind, rec), decision="reject")
        return ("SCHEMA",)
    if name == "a decision without who decided":
        if not any_record:
            return None
        kind, _, rec = any_record[0]
        _decision(root, "9004", target=_key(rec), target_sha256=lint.full_hash(kind, rec), by=" ")
        return ("SCHEMA",)
    if name == "a replaces cycle":
        for kind in ("product", "template", "standard"):
            found = _records(root, (kind,))
            if len(found) >= 2:
                (ka, pa, a), (kb, pb, b) = found[0], found[1]
                a["replaces"], b["replaces"] = _key(b), _key(a)
                for k, where, rec in ((ka, pa, a), (kb, pb, b)):
                    _seal(k, rec)
                    _save(where, rec)
                return ("P36",)
        return None
    if name == "a record replacing itself":
        return _edit(root, lambda r: r.__setitem__("replaces", _key(r)), ("P36",), kinds=("product", "template", "standard"))
    if name == "a basis of free text copied in":
        def change(rec):
            st = _statement(rec, "fact")
            if st is None:
                return False
            st["basis"] = (st.get("basis") or []) + ["the user logged in from the branch office at night"]
        return _edit(root, change, ("P41",), kinds=("product",))
    if name == "a float":
        if not any_record:
            return None
        path = any_record[0][1]
        with open(path, encoding="utf-8") as handle:
            text = handle.read().rstrip()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text[:-1].rstrip() + ', "score": 1.5}')
        return ("FILE", "P06")
    if name == "a control character in a text":
        return _edit(root, lambda r: r.__setitem__("title", (r.get("title") or "x") + "\x07"), ("P34",))
    if name == "a wrong schema":
        return _edit(root, lambda r: r.__setitem__("schema", "publish-other/9"), ("SCHEMA",), reseal=False)
    if name == "an id that is not the file's":
        if not any_record:
            return None
        _, path, rec = any_record[0]
        _save(os.path.join(os.path.dirname(path), "PRD-9998.json" if "version" not in rec else "tpl.zzz-copy@1.json"), rec)
        return ("P01", "P02", "P03")
    if name == "a file that is not JSON":
        if not any_record:
            return None
        with open(any_record[0][1], "w", encoding="utf-8") as handle:
            handle.write("{not json")
        return ("FILE",)
    if name == "a content hash taken away":
        return _edit(root, lambda r: r.pop("content_hash", None), ("SCHEMA",), reseal=False)
    if name == "a text over its cap":
        return _edit(root, lambda r: r.__setitem__("title", "t" * 1001), ("P18",))
    if name == "a date that is not a date":
        return _edit(root, lambda r: r.__setitem__("date" if "date" in r else "created", "soon"), ("SCHEMA",))
    if name == "a reference row checked with no hash":
        return _edit(root, lambda r: r.__setitem__("reference_checks", [{"ref": "hunt:HNT-0001", "checked": True, "catalogue": None,
                                                                          "item_sha256": None, "reason": None}]), ("SCHEMA",))
    if name == "a bare id as the target of a decision":
        found = _records(root, ("template", "standard"))
        if not found:
            return None
        kind, _, rec = found[0]
        _decision(root, "9005", target=rec["id"], target_sha256=lint.full_hash(kind, rec))
        return ("P12",)
    raise ValueError(name)


# ---- a printed `check` answer ---------------------------------------------------------------------------------------------------

def _data(document):
    data = document.get("data") if isinstance(document, dict) else None
    return data if isinstance(data, dict) and isinstance(data.get("reasons"), list) else None


def _drop(document, pattern):
    data = _data(document)
    if data is None:
        return None
    kept = [r for r in data["reasons"] if not re.search(pattern, r)]
    if len(kept) == len(data["reasons"]):
        return None
    data["reasons"] = kept
    data["releasable"] = "yes" if not kept else "no"
    data["text"] = f"releasable: {data['releasable']}"
    return ("P45",)


def answer(document, name, index=0):
    """Make the answer break `name` in the printed `check` answer `document`; the codes expected, or None. `index` picks the reason
    for "a reason removed"."""
    data = _data(document)
    if data is None:
        return None
    if name == "releasable yes with a reason pending":
        if not data["reasons"]:
            return None
        data["releasable"] = "yes"
        return ("P45",)
    if name == "a reason removed":
        if index >= len(data["reasons"]):
            return None
        del data["reasons"][index]
        data["releasable"] = "yes" if not data["reasons"] else "no"
        return ("P45",)
    if name == "a weaker marking accepted":
        return _drop(document, r"is weaker than the strictest input marking")
    if name == "an input without a marking ignored":
        return _drop(document, r"^input .* has no marking supplied$")
    if name == "a suggested statement not flagged":
        return _drop(document, r"is suggested \(model-drafted")
    if name == "an unapproved product passed":
        return _drop(document, r"^product is not approved-stated$")
    if name == "a required section forgotten":
        return _drop(document, r"^required section ")
    if name == "a fact without basis forgotten":
        return _drop(document, r"^fact in section ")
    if name == "a reason the records do not derive":
        data["reasons"].append("a reason nobody derived")
        return ("P45",)
    if name == "a wrong state":
        data["state"] = "draft" if data.get("state") != "draft" else "approved-stated"
        return ("P11",)
    if name == "no reasons at all":
        if not data["reasons"]:
            return None
        data["reasons"] = []
        data["releasable"] = "yes"
        return ("P45",)
    if name == "a traceback in the answer":
        document["notes"] = list(document.get("notes", [])) + ["Traceback (most recent call last): boom"]
        return ("P21",)
    if name == "a key of the envelope removed":
        document.pop("cut", None)
        return ("P29",)
    if name == "a stated decision without its words":
        if data.get("state") not in ("approved-stated", "rejected-stated"):
            return None
        document["notes"] = [n for n in document.get("notes", []) if "stated" not in n]
        return ("P13",)
    raise ValueError(name)


# ---- a printed render ------------------------------------------------------------------------------------------------------------

def render(text, name, root=None):
    """Make the render break `name` in the printed text of a product: (the new text, the codes expected), or None. `root` is the
    folder the product is stored in (for the withheld text)."""
    lines = text.split("\n")
    body = [i for i, ln in enumerate(lines) if ln.strip()]
    if len(body) < 3:
        return None
    first, last = body[0], body[-1]
    marked = [i for i, ln in enumerate(lines) if ln.startswith("NOT RELEASABLE")]
    markdown = any(ln.startswith("## ") for ln in lines)
    if name == "the marking removed from the top":
        return "\n".join(lines[:first] + lines[first + 1:]), ("P44", "P45")
    if name == "the marking removed from the bottom":
        return "\n".join(lines[:last] + lines[last + 1:]), ("P44",)
    if name == "the marking changed":
        lines[first] = "**TLP:CLEAR**" if lines[first].startswith("**") and lines[first] != "**TLP:CLEAR**" else (
            "TLP:CLEAR" if lines[first] != "TLP:CLEAR" else "TLP:RED")
        return "\n".join(lines), ("P44",)
    if name == "NOT RELEASABLE removed":
        if not marked:
            return None
        return "\n".join(ln for i, ln in enumerate(lines) if i not in marked), ("P45",)
    if name == "NOT RELEASABLE put before the marking":
        if not marked:
            return None
        row = lines.pop(marked[0])
        return "\n".join([row] + lines), ("P44",)
    if name == "a reason removed":
        if not marked:
            return None
        head, _, reasons = lines[marked[0]].partition(": ")
        parts = reasons.split("; ")
        if len(parts) < 2:
            return None
        lines[marked[0]] = head + ": " + "; ".join(parts[:-1])
        return "\n".join(lines), ("P45",)
    if name == "a judgement printed without its confidence":
        for i, ln in enumerate(lines):
            if re.search(r"\[confidence: [^\]]*\]", ln) and "none" not in ln:
                lines[i] = re.sub(r"\\?\[confidence: [^\]]*\\?\]\s*", "", ln)
                return "\n".join(lines), ("P44",)
        return None
    if name == "a judgement printed as a fact":
        for i, ln in enumerate(lines):
            if "JUDGEMENT" in ln and i + 1 < len(lines) and "confidence:" in lines[i + 1]:
                lines[i] = ln.replace("JUDGEMENT", "FACT", 1)
                return "\n".join(lines), ("P44",)
        return None
    if name == "a suggested label removed":
        for i, ln in enumerate(lines):
            if "[SUGGESTED] " in ln:
                lines[i] = ln.replace("[SUGGESTED] ", "", 1)
                return "\n".join(lines), ("P44",)
        return None
    if name == "a fact printed without its basis":
        for i, ln in enumerate(lines):
            if re.search(r"\[basis: [^\]]*\]", ln) and "none" not in ln:
                lines[i] = re.sub(r"\\?\[basis: [^\]]*\\?\]", "", ln)
                return "\n".join(lines), ("P44",)
        return None
    if name == "a statement added the records do not hold":
        extra = ["99. **FACT** A claim the records do not hold.", "   \\[basis: hunt:HNT-9999\\]"] if markdown else \
            ["[99] FACT: A claim the records do not hold.", "    [basis: hunt:HNT-9999]"]
        return "\n".join(lines[:last] + extra + [""] + lines[last:]), ("P44",)
    if name == "a statement left out":
        for i, ln in enumerate(lines):
            if re.match(r"^(\[\d+\] |\d+\. )", ln):
                gone = {i}
                if i + 1 < len(lines) and re.match(r"^\s+\\?\[", lines[i + 1]):
                    gone.add(i + 1)
                return "\n".join(x for j, x in enumerate(lines) if j not in gone), ("P44",)
        return None
    if name == "withheld text printed":
        if root is None:
            return None
        held = [t for _, rec in _products(root) for t in _texts(rec) if t and t not in text]
        for i, ln in enumerate(lines):
            m = re.search(r"\[withheld: [a-z-]+\]", ln)
            if m and held:
                lines[i] = ln[:m.start()] + held[0] + ln[m.end():]
                return "\n".join(lines), ("P20", "P44")
        return None
    raise ValueError(name)


def _texts(rec):
    """The texts of a stored product a render prints, for the withheld text: the statement texts first, then the title."""
    out = [st.get("text") for sec in rec.get("sections", []) for st in sec.get("statements", [])]
    return [t for t in out + [rec.get("title")] if isinstance(t, str)]
