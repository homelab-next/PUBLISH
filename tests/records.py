"""Builders of the invented hand-in documents the tests give to `add`, and a helper that stores them in a temporary data folder."""
import copy

from .support import inproc, tmp, write

REF = "hunt:HNT-0001"
OTHER = "clear:INC-0002"
MARKS = ["--marking", f"{REF}=TLP:AMBER", "--marking", f"{OTHER}=TLP:GREEN"]


def template(**over):
    base = {"schema": "publish-template/1", "id": "tpl.status-update", "version": 1, "family": "update",
            "title": "Status update", "audience": "role.operations-lead", "marking": "TLP:GREEN",
            "standards": ["publish:std.analytic-confidence"],
            "sections": [{"name": "Summary", "required": True, "description": "What happened.", "inputs": ["hunt:finding"]},
                         {"name": "Detail", "required": True, "description": "", "inputs": []},
                         {"name": "Next steps", "required": False, "description": "", "inputs": []}]}
    base.update(over)
    return base


def standard(**over):
    base = {"schema": "publish-standard/1", "id": "std.analytic-confidence", "version": 1, "title": "Analytic confidence",
            "usage": "Say how sure the judgement is.",
            "levels": [{"label": "low", "definition": "Thin or conflicting evidence."},
                       {"label": "moderate", "definition": "Credible, but not enough."},
                       {"label": "high", "definition": "Strong and consistent."}]}
    base.update(over)
    return base


def statement(kind="fact", text="A statement.", **rest):
    out = {"kind": kind, "text": text}
    if kind == "fact":
        out["basis"] = [REF]
    else:
        out.update(confidence="moderate", rests_on=[1])
    out.update(rest)
    return out


def product(**over):
    base = {"schema": "publish-product/1", "template_id": "tpl.status-update", "template_version": 1, "title": "Weekly status",
            "audience": "role.operations-lead", "marking": "TLP:AMBER", "by": "A. Author", "date": "2026-01-05",
            "sections": [{"name": "Summary", "statements": [statement("fact", "Three hosts were checked."),
                                                              statement("judgement", "Nothing alarming.")]},
                         {"name": "Detail", "statements": [statement("fact", "One host was slow.", basis=[OTHER])]}]}
    base.update(over)
    return base


def feedback(**over):
    base = {"schema": "publish-feedback/1", "product_id": "PRD-0001", "question_id": "asq:ASQ-0001", "answered": "partly",
            "notes": "The timeline was missing.", "by": "role.operations-lead", "date": "2026-01-09"}
    base.update(over)
    return base


def without(document, *keys):
    out = copy.deepcopy(document)
    for key in keys:
        out.pop(key, None)
    return out


class Folder:
    """A temporary data folder and a temporary hand-in folder, both removed when the test ends."""

    def __init__(self, test):
        self.test, self.data, self.inbox, self.count = test, tmp(test), tmp(test), 0

    def file(self, document, name=None):
        self.count += 1
        return write(self.inbox, name or f"{self.count:03d}.json", document)

    def run(self, *argv):
        return inproc([*argv, "--data", self.data])

    def add(self, *documents, date="2026-01-05", expect=(0,)):
        files = [self.file(d) for d in documents]
        code, found, err = self.run("add", *files, "--date", date)
        self.test.assertIn(code, expect, (found.get("notes"), found.get("error"), err))
        return found

    def approve(self, ident, by="A. Lead", date="2026-01-06"):
        code, found, _ = self.run("approve", ident, "--by", by, "--date", date)
        self.test.assertEqual(code, 0, found)
        return found

    def base(self, approve=True):
        """A template, the standard and one product (PRD-0001), approved unless said."""
        self.add(template(), standard(), product())
        if approve:
            self.approve("PRD-0001")
        return self
