"""An independent restatement of THE CHECK and of the state, written again from the raw stored files of a data folder: it imports
nothing of the package (only the standard library). The fuzz holds the library's answer to it: `releasable: yes` must never be
printed when any reason of the design's table applies."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ORDER = ["TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED"]
REF = re.compile(r"([a-z][a-z0-9]{1,15}):([A-Za-z0-9][A-Za-z0-9._:@-]{0,99})")
HASHED = re.compile(r"(?:sha256:)?[0-9a-f]{64}#\S.*")


def rank(word):
    return ORDER.index(word) if isinstance(word, str) and word in ORDER else 4


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def bind(record):
    return hashlib.sha256(canon(record)).hexdigest()


def folded(value):
    value = unicodedata.normalize("NFKC", value)
    value = "".join(c for c in value if unicodedata.category(c) != "Cf")
    return " ".join("".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cs")).split()).casefold()


def load(root, folder):
    out = {}
    base = Path(root) / folder
    if base.is_dir():
        for path in sorted(base.glob("*.json")):
            out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return out


class World:
    def __init__(self, root):
        self.templates, self.standards = load(root, "templates"), load(root, "standards")
        self.products, self.decisions = load(root, "products"), load(root, "decisions")

    def state(self, pid):
        mine = self.products[pid]
        if any(o["replaces"] == pid and oid != pid for oid, o in self.products.items()):
            return "superseded"
        valid = [d for d in self.decisions.values() if d["target"] == pid and d["target_sha256"] == bind(mine)
                 and d["decision"] in ("approve", "reject")]
        if not valid:
            return "draft"
        best = max(valid, key=lambda d: (d["date"], int(d["id"][4:])))
        return "approved-stated" if best["decision"] == "approve" else "rejected-stated"

    def words(self):
        found = [(r["version"], r) for k, r in self.standards.items() if r["id"] == "std.analytic-confidence"]
        if not found:
            return ["low", "moderate", "high"]
        return [lv["label"] for lv in max(found, key=lambda x: x[0])[1]["levels"] if lv["label"]]

    def reasons(self, pid, marks):
        """The reasons the table gives for a product, given `marks` ({ref: [words]}); as a sorted list."""
        f, out = self.products[pid], []
        tpl = self.templates.get(f"{f['template_id']}@{f['template_version']}") if f["template_id"] else None
        numbered, n = [], 0
        for sec in f["sections"]:
            for st in sec["statements"]:
                n += 1
                numbered.append((n, sec["name"], st))
        refs = []
        for _, _, st in numbered:
            for b in st["basis"] or []:
                m = REF.fullmatch(b) if isinstance(b, str) else None
                if m and not HASHED.fullmatch(b) and b not in refs:
                    refs.append(b)
        floor = None
        for ref in refs:
            given = marks.get(ref)
            if not given:
                out.append(f"input {ref} has no marking supplied")
            else:
                r = max(rank(w) for w in given)
                floor = r if floor is None else max(floor, r)
        mark = f["marking"]
        if not isinstance(mark, str) or not mark.strip():
            out.append("marking is missing")
        elif floor is not None and rank(mark.strip()) < floor:
            out.append("weaker")
        if tpl is None:
            out.append("template")
        else:
            for s in tpl["sections"]:
                if s["required"] and not any(folded(p["name"]) == folded(s["name"]) and any(x["text"] for x in p["statements"])
                                             for p in f["sections"]):
                    out.append(f"required {s['name']}")
        words = {folded(w) for w in self.words()}
        for number, name, st in numbered:
            kind = st["kind"] if st["kind"] in ("fact", "judgement") else None
            if kind is None:
                out.append(f"kind {number}")
            if kind == "fact":
                if not any(isinstance(b, str) and (HASHED.fullmatch(b) or REF.fullmatch(b)) for b in st["basis"] or []):
                    out.append(f"basis {number}")
            else:
                if not (isinstance(st["confidence"], str) and folded(st["confidence"]) in words):
                    out.append(f"confidence {number}")
                rests = [x for x in st["rests_on"] or [] if type(x) is int]
                if not rests:
                    out.append(f"rests {number}")
                for x in set(rests):
                    if x == number:
                        out.append(f"itself {number}")
                    elif not 1 <= x <= n:
                        out.append(f"missing {number} {x}")
            if f["by_model"]:
                out.append(f"suggested {number}")
        if self.state(pid) != "approved-stated":
            out.append("approved")
        return sorted(set(out))

    def releasable(self, pid, marks):
        return not self.reasons(pid, marks)
