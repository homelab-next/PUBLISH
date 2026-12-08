"""The checker (publishlib/lint.py) against a hand-built clean folder and one-break mutations of it, one per invariant; then
the checks over an answer, a render and a feedback set."""
import contextlib
import copy
import io
import json
import os
import unittest

from publishlib import lint
from . import lintdata as L


class Base(unittest.TestCase):
    def setUp(self):
        self.work = L.tmp(self)
        self.count = 0

    def folder(self, recs):
        self.count += 1
        path = os.path.join(self.work, f"f{self.count}")
        L.write(path, recs)
        return path

    def lint(self, recs, cats=(), as_of=None):
        return lint.check_folder(self.folder(recs), cats, as_of)

    def snap(self, doc=None):
        self.count += 1
        path = os.path.join(self.work, f"s{self.count}.json")
        L.write_snapshot(path, doc)
        return path


def codes(lines):
    return {x.split(" ", 1)[0] for x in lines}


def edit(sub, key, fn, rehash=True):
    return lambda recs: L.mutated(recs, sub, key, fn, rehash)


def setkey(key, value):
    return lambda r: r.__setitem__(key, value)


def delkey(key):
    return lambda r: r.pop(key)


P1, T2, S1 = "PRD-0001", "tpl.status-update@2", "std.analytic-confidence@1"


class Clean(Base):
    def test_the_clean_folder_is_clean(self):
        self.assertEqual(self.lint(L.records()), ([], []))

    def test_the_clean_folder_is_clean_with_a_snapshot_and_a_date(self):
        self.assertEqual(self.lint(L.records(), [self.snap()], "2026-12-31"), ([], []))

    def test_states_of_the_clean_folder(self):
        got = lint.derive_states(self.folder(L.records()))
        self.assertEqual(got[P1], "approved-stated")
        self.assertEqual(got["PRD-0002"], "rejected-stated")
        self.assertEqual(got["PRD-0006"], "superseded")
        self.assertEqual(got["PRD-0007"], "approved-stated")
        self.assertEqual(got["PRD-0010"], "draft")
        self.assertEqual(got["tpl.status-update@1"], "superseded")
        self.assertEqual(got[T2], "approved-stated")
        self.assertEqual(got["tpl.story@1"], "draft")
        self.assertEqual(got[S1], "approved-stated")
        self.assertEqual(set(got.values()), set(lint.STATES))

    def test_a_folder_that_is_not_there_cannot_be_read(self):
        with self.assertRaises(lint.FolderUnreadable):
            lint.check_folder(os.path.join(self.work, "nothing"))
        with self.assertRaises(lint.FolderUnreadable):
            lint.derive_states(os.path.join(self.work, "nothing"))

    def test_an_empty_folder_is_noted_not_refused(self):
        os.makedirs(os.path.join(self.work, "empty"))
        problems, notes = lint.check_folder(os.path.join(self.work, "empty"))
        self.assertEqual((problems, len(notes)), ([], 1))

    def test_the_winning_decision_is_the_later_date_then_the_higher_number(self):
        recs = L.records()
        p = recs["products"][P1]
        L.put(recs, "decisions", L.decision(20, "products", p, "reject", date="2026-12-09", reason="later"))
        self.assertEqual(lint.derive_states(self.folder(recs))[P1], "rejected-stated")
        L.put(recs, "decisions", L.decision(21, "products", p, "approve", date="2026-12-09"))
        self.assertEqual(lint.derive_states(self.folder(recs))[P1], "approved-stated")

    def test_a_stale_decision_does_not_count_and_a_hand_added_key_does_not_raise_a_state(self):
        recs = L.records()
        recs["products"]["PRD-0010"]["state"] = "approved-stated"
        self.assertEqual(lint.derive_states(self.folder(recs))["PRD-0010"], "draft")
        changed = L.mutated(L.records(), "products", P1, setkey("title", "Changed"))
        self.assertEqual(lint.derive_states(self.folder(changed))[P1], "draft")

    def test_an_unknown_key_changes_neither_hash(self):
        recs = L.records()
        recs["products"][P1]["colour"] = "red"
        problems, notes = self.lint(recs)
        self.assertEqual(problems, [])
        self.assertTrue(any("unknown key `colour`" in n for n in notes))
        self.assertEqual(lint.derive_states(self.folder(recs))[P1], "approved-stated")


class Hashes(unittest.TestCase):
    def test_the_order_of_steps(self):
        self.assertEqual(lint.fold_line("a​b\tc\u0000d  e"), "ab cd e")
        self.assertEqual(lint.fold_line("ﬁ"), "fi")
        self.assertEqual(lint.fold_line("x" * 1500), "x" * 1000)

    def test_canonical_json_and_its_hash(self):
        self.assertEqual(lint.canonical({"b": 1, "a": "é"}), '{"a":"é","b":1}')
        self.assertEqual(lint.sha({"b": 1, "a": "é"}), L.sha({"a": "é", "b": 1}))
        self.assertEqual(lint.sha("abc"), "6cc43f858fbb763301637b5af970e2a46b46f461f27e5a0f41e009c59b827b25")

    def test_the_content_hash_leaves_itself_out_and_the_decision_hash_does_not(self):
        rec = L.records()["products"][P1]
        self.assertEqual(rec["content_hash"], lint._content_hash("product", rec))
        self.assertNotEqual(lint._full_hash("product", rec), rec["content_hash"])
        self.assertEqual(lint._full_hash("product", rec), L.full_hash("products", rec))


def _cases():
    c = []
    add = lambda name, fn, code, kind="hard": c.append((name, fn, code, kind))
    # identity
    add("P01 template id", edit("templates", T2, setkey("id", "tpl.Bad")), "P01")
    add("P01 template id without prefix", edit("templates", T2, setkey("id", "update")), "P01")
    add("P02 standard id", edit("standards", S1, setkey("id", "std_x")), "P02")
    add("P03 product id", edit("products", P1, setkey("id", "PRD-1")), "P03")
    add("P04 feedback id", edit("feedback", "FBK-0001", setkey("id", "F1")), "P04")
    add("P05 decision id", edit("decisions", "DEC-0001", setkey("id", "D1")), "P05")
    add("P01 template version not in name", edit("templates", T2, setkey("version", 3)), "P01")
    add("P38 two files one id", lambda r: _twin(r), "P03")
    # hashes (not made again)
    add("P06 template hash", edit("templates", T2, setkey("title", "Other"), False), "P06")
    add("P07 standard hash", edit("standards", S1, setkey("usage", "Other."), False), "P07")
    add("P08 product hash", edit("products", P1, setkey("title", "Other"), False), "P08")
    add("P09 feedback hash", edit("feedback", "FBK-0001", setkey("notes", "Other."), False), "P09")
    add("P06 a deleted key breaks the hash", edit("templates", T2, delkey("defaults"), False), "P06")
    add("P08 a hash over the content fields only", lambda r: _old_hash(r), "P08")
    add("P08 the hash of a decision's kind is not the content hash", lambda r: _full_as_content(r), "P08")
    # computed fields
    for sub, key in (("templates", T2), ("standards", S1), ("products", P1), ("feedback", "FBK-0001"),
                     ("decisions", "DEC-0001")):
        for word in ("state", "trust_status", "stale", "releasable", "reasons"):
            add(f"P10 {sub} holds {word}", edit(sub, key, setkey(word, "x"), False), "P10")
    add("P10 nested", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("state", 1), False), "P10")
    # decisions and stale
    add("P12 stale decision", edit("products", P1, setkey("title", "Changed")), "P12", "note")
    add("P12 decision on a missing record", edit("decisions", "DEC-0003", setkey("target", "PRD-0099")), "P12")
    add("P12 decision on a feedback record", edit("decisions", "DEC-0003", setkey("target", "FBK-0001")), "P12")
    add("P12 decision on a decision", edit("decisions", "DEC-0003", setkey("target", "DEC-0001")), "P12")
    add("P12 decision on a missing template version", edit("decisions", "DEC-0001", setkey("target", "tpl.status-update@9")), "P12")
    add("P14 decision without by", edit("decisions", "DEC-0003", delkey("by")), "SCHEMA")
    add("P14 decision with a blank by", edit("decisions", "DEC-0003", setkey("by", " ")), "SCHEMA")
    add("P14 decision without date", edit("decisions", "DEC-0003", delkey("date")), "SCHEMA")
    add("P23 decision date shape", edit("decisions", "DEC-0003", setkey("date", "02/12/2026")), "SCHEMA")
    add("P23 impossible date", edit("decisions", "DEC-0003", setkey("date", "2026-02-30")), "SCHEMA")
    add("P23 a time in a date", edit("products", P1, setkey("date", "2026-11-20T10:00:00Z")), "SCHEMA")
    add("decision reject without reason", edit("decisions", "DEC-0004", setkey("reason", None)), "SCHEMA")
    add("decision reject blank reason", edit("decisions", "DEC-0004", setkey("reason", " ")), "SCHEMA")
    add("decision approve with a reason", edit("decisions", "DEC-0003", setkey("reason", "why")), "SCHEMA")
    add("decision unknown word", edit("decisions", "DEC-0003", setkey("decision", "accept")), "NOTE", "note")
    # texts
    add("P34 control character", edit("products", P1, setkey("by", "role:\x07 analyst")), "P34")
    add("P34 format character", edit("products", P1, setkey("title", "Status​ of")), "P34")
    add("P34 tab", edit("templates", T2, setkey("audience", "a\tb")), "P34")
    add("P34 newline", edit("feedback", "FBK-0001", setkey("notes", "a\nb")), "P34")
    add("P34 control in a statement", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("text", "a\u0001b")), "P34")
    add("P18 text over the cap", edit("products", P1, setkey("title", "t" * 1001)), "P18")
    add("P18 section name over its cap", edit("templates", T2, lambda r: r["sections"][0].__setitem__("name", "n" * 201)), "P18")
    add("P18 gap notes over their cap", edit("products", "PRD-0003", setkey("gap_notes", ["fact has no basis"] * 21)), "P18")
    add("P19 not one folded line", edit("products", P1, setkey("title", " a  b ")), "P19", "note")
    add("float", edit("products", P1, setkey("by_model", 1.5)), "FILE")
    # gaps and defaults
    add("P33 default row not the stored value", edit("products", "PRD-0005", setkey("defaults", [L.BY_MODEL_DEFAULT])), "P33")
    add("P33 default row wording", edit("products", P1, setkey("defaults", ["by_model: false"])), "P33", "note")
    add("P33 gap note missing", edit("products", "PRD-0003", setkey("gap_notes", [])), "P33", "note")
    add("P33 gap note for what is not so", edit("products", P1, setkey("gap_notes", [L.GAP_NO_BASIS])), "P33", "note")
    add("P33 odd gap note", edit("products", P1, setkey("gap_notes", ["be afraid"])), "P33", "note")
    add("P33 marking gap missing", edit("products", "PRD-0010", setkey("gap_notes", [])), "P33", "note")
    # replaces
    add("P36 replaces itself", edit("products", "PRD-0007", setkey("replaces", "PRD-0007")), "P36")
    add("P36 a cycle", edit("products", "PRD-0006", setkey("replaces", "PRD-0007")), "P36")
    add("P36 replaces a missing product", edit("products", "PRD-0007", setkey("replaces", "PRD-0099")), "P36", "note")
    add("P36 template replaces itself", edit("templates", T2, setkey("replaces", T2)), "P36")
    add("P36 template cycle", lambda r: _tpl_cycle(r), "P36")
    add("P36 standard replaces itself", edit("standards", S1, setkey("replaces", S1)), "P36")
    add("P36 a product that replaces a template", edit("products", "PRD-0007", setkey("replaces", "tpl.story@1")), "SCHEMA")
    add("P36 a missing template reference", edit("products", P1, setkey("template_version", 9)), "P36", "note")
    add("P36 a feedback record for a missing product", edit("feedback", "FBK-0001", setkey("product_id", "PRD-0099")), "P36", "note")
    add("P36 a template naming a standard not stored", edit("templates", T2, setkey("standards", ["publish:std.nothing"])), "P36", "note")
    add("P49 a product on a superseded template", edit("products", P1, setkey("template_version", 1)), "P49", "note")
    # vocabulary
    add("P50 unknown marking in a product", edit("products", P1, setkey("marking", "TLP:PINK")), "P50", "note")
    add("P50 unknown marking in a template", edit("templates", T2, setkey("marking", "tlp:green")), "P50", "note")
    add("unknown family", edit("templates", T2, setkey("family", "poster")), "NOTE", "note")
    add("unknown kind", edit("products", "PRD-0008", lambda r: r["sections"][0]["statements"][1].__setitem__("kind", "rumour")), "NOTE", "note")
    add("unknown answered word", edit("feedback", "FBK-0001", setkey("answered", "maybe")), "NOTE", "note")
    # statements
    add("P41 free text in a basis", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("basis", ["the thing the user said"])), "P41")
    add("P41 a bare hash is not a locator", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("basis", ["a" * 64])), "P41")
    add("P41 a reference with a space", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("basis", ["clear:CLR 1"])), "P41")
    add("P41 over 20 basis entries", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("basis", [f"clear:C{i}" for i in range(21)])), "SCHEMA")
    add("rests_on not integers", edit("products", P1, lambda r: r["sections"][0]["statements"][2].__setitem__("rests_on", ["1"])), "SCHEMA")
    add("rests_on a bool", edit("products", P1, lambda r: r["sections"][0]["statements"][2].__setitem__("rests_on", [True])), "SCHEMA")
    add("P42 dangling rests_on", edit("products", P1, lambda r: r["sections"][0]["statements"][2].__setitem__("rests_on", [1, 9])), "P42", "note")
    add("statement text not a text", edit("products", P1, lambda r: r["sections"][0]["statements"][0].__setitem__("text", 5)), "SCHEMA")
    add("statements over 100", edit("products", P1, lambda r: r["sections"][1].__setitem__("statements", [L.fact("x", ["clear:C1"])] * 101)), "P18")
    add("by_model not a bool", edit("products", P1, setkey("by_model", "false")), "SCHEMA")
    add("a section not a table", edit("products", P1, lambda r: r["sections"].append("x")), "SCHEMA")
    add("sections over 50", edit("products", P1, setkey("sections", [{"name": f"s{i}", "statements": []} for i in range(51)])), "SCHEMA")
    add("template_version not an int", edit("products", P1, setkey("template_version", "2")), "SCHEMA")
    # templates and standards
    add("template section names unique", edit("templates", T2, lambda r: r["sections"][1].__setitem__("name", "Situation")), "NOTE", "note")
    add("template section required flag", edit("templates", T2, lambda r: r["sections"][0].__setitem__("required", "yes")), "SCHEMA")
    add("template section required flag missing", edit("templates", T2, lambda r: r["sections"][0].pop("required")), "SCHEMA")
    add("template input shape", edit("templates", T2, lambda r: r["sections"][0].__setitem__("inputs", ["no colon"])), "P41", "note")
    add("template standards shape", edit("templates", T2, setkey("standards", ["confidence"])), "P41", "note")
    add("template sections over 50", edit("templates", T2, setkey("sections", [section(i) for i in range(51)])), "SCHEMA")
    add("template version 0", edit("templates", T2, setkey("version", 0)), "P01")
    add("template version a bool", edit("templates", T2, setkey("version", True)), "SCHEMA")
    add("standard level labels unique", edit("standards", S1, lambda r: r["levels"][1].__setitem__("label", "low")), "NOTE", "note")
    add("standard level shape", edit("standards", S1, lambda r: r["levels"][0].pop("definition")), "SCHEMA")
    add("standard level label over cap", edit("standards", S1, lambda r: r["levels"][0].__setitem__("label", "l" * 201)), "P18")
    add("standard levels over 50", edit("standards", S1, setkey("levels", [{"label": str(i), "definition": "d"} for i in range(51)])), "SCHEMA")
    add("standard labels differing in case", edit("standards", S1, lambda r: r["levels"][1].__setitem__("label", "LOW")), "NOTE", "note")
    # feedback
    add("feedback question shape", edit("feedback", "FBK-0001", setkey("question_id", "ASQ-0001")), "NOTE", "note")
    add("feedback question shape 2", edit("feedback", "FBK-0001", setkey("question_id", "asq:ASQ-1")), "NOTE", "note")
    add("feedback stale product hash", edit("feedback", "FBK-0001", setkey("product_sha256", "0" * 64)), "P12", "note")
    add("feedback hash not hex", edit("feedback", "FBK-0001", setkey("product_sha256", "ABC")), "SCHEMA")
    # keys and types
    add("a missing identity key", edit("templates", T2, delkey("version")), "SCHEMA")
    add("a missing content hash", edit("products", P1, delkey("content_hash"), False), "SCHEMA")
    add("a missing key is a note", edit("products", P1, delkey("title")), "NOTE", "note")
    add("a wrong schema", edit("products", P1, setkey("schema", "publish-product/2")), "SCHEMA")
    add("a wrong type", edit("templates", T2, setkey("title", 5)), "SCHEMA")
    # reference rows
    add("rows not a list", edit("products", "PRD-0011", setkey("reference_checks", "x")), "SCHEMA")
    add("row shape", edit("products", "PRD-0011", setkey("reference_checks", [{"ref": "clear:CLR-0001"}])), "SCHEMA")
    add("row checked without hash", edit("products", "PRD-0011", setkey("reference_checks", [dict(L.row(L.INPUT_REF, "1" * 64), item_sha256=None)])), "SCHEMA")
    add("row unchecked with a hash", edit("products", "PRD-0011", setkey("reference_checks", [dict(L.row(L.INPUT_REF), item_sha256="1" * 64)])), "SCHEMA")
    add("row for a reference not held", edit("products", "PRD-0011", setkey("reference_checks", [L.row("hunt:HNT-1", library="hunt")])), "NOTE", "note")
    add("row checked, no snapshot", edit("products", "PRD-0011", setkey("reference_checks", [L.row(L.INPUT_REF, "1" * 64, library="other")])), "P12", "note")
    return c


def section(i):
    return {"name": f"s{i}", "required": False, "description": "d", "inputs": []}


def _twin(recs):
    out = copy.deepcopy(recs)
    out["products"]["PRD-0050"] = dict(out["products"][P1])  # one id inside, another file name
    return out


def _old_hash(recs):
    out = copy.deepcopy(recs)
    r = out["products"][P1]
    keys = ("template_id", "template_version", "title", "audience", "marking", "sections", "by", "date", "by_model", "replaces")
    r["content_hash"] = L.sha({k: r[k] for k in keys})
    return out


def _full_as_content(recs):
    out = copy.deepcopy(recs)
    r = out["products"][P1]
    r["content_hash"] = L.full_hash("products", r)
    return out


def _tpl_cycle(recs):
    out = copy.deepcopy(recs)
    out["templates"]["tpl.status-update@1"]["replaces"] = "tpl.status-update@2"
    out["templates"]["tpl.status-update@1"] = L.rehash("templates", out["templates"]["tpl.status-update@1"])
    return out


class OneBreak(Base):
    def test_every_invariant_fires_on_its_wrong_folder(self):
        for name, fn, code, kind in _cases():
            with self.subTest(name):
                problems, notes = self.lint(fn(L.records()))
                got = problems if kind == "hard" else notes
                self.assertIn(code, codes(got), (problems, notes))
                if kind == "note":
                    self.assertEqual(problems, [], problems)

    def test_a_break_is_reported_once(self):
        problems, _ = self.lint(L.mutated(L.records(), "templates", T2, setkey("title", "Other"), False))
        self.assertEqual(len(problems), 1)

    def test_a_replaced_template_cycle_is_not_a_false_alarm_for_a_plain_chain(self):
        self.assertEqual(self.lint(L.records()), ([], []))

    def test_duplicate_id_wording(self):
        path = self.folder(L.records())
        with open(os.path.join(path, "products", "PRD-0003.json"), "rb") as fh:
            text = fh.read()
        with open(os.path.join(path, "products", "PRD-0030.json"), "wb") as fh:
            fh.write(text)
        problems, _ = lint.check_folder(path)
        self.assertTrue(any("P03" in p and "do not match the file name" in p for p in problems))
        self.assertTrue(any("duplicate id: PRD-0003 appears in two files" in p for p in problems))

    def test_an_unreadable_file_is_a_problem_and_the_rest_is_read(self):
        path = self.folder(L.records())
        for n, body in enumerate(("{not json", "[1]", '{"a": 1, "a": 2}', '{"a": 1.5}', '{"a": NaN}'), 30):
            with open(os.path.join(path, "products", f"PRD-{n:04d}.json"), "w") as fh:
                fh.write(body)
        problems, _ = lint.check_folder(path)
        self.assertEqual(sum(p.startswith("FILE") for p in problems), 5)

    def test_a_symbolic_link_is_not_followed(self):
        path = self.folder(L.records())
        os.symlink(os.path.join(path, "products", "PRD-0001.json"), os.path.join(path, "products", "PRD-0040.json"))
        problems, _ = lint.check_folder(path)
        self.assertTrue(any(p.startswith("FILE") and "regular" in p for p in problems))

    def test_a_stray_file_is_a_note(self):
        path = self.folder(L.records())
        with open(os.path.join(path, "products", "readme.txt"), "w") as fh:
            fh.write("x")
        problems, notes = lint.check_folder(path)
        self.assertEqual((problems, len(notes)), ([], 1))

    def test_a_record_folder_that_is_a_file(self):
        path = self.folder(L.records())
        os.rename(os.path.join(path, "feedback"), os.path.join(path, "fb"))
        with open(os.path.join(path, "feedback"), "w") as fh:
            fh.write("x")
        problems, _ = lint.check_folder(path)
        self.assertTrue(any(p.startswith("FILE feedback") for p in problems))

    def test_a_decision_on_a_bare_id_names_nothing_stored(self):
        """Ruling R10: a decision is about ONE version, `<id>@<version>`; a bare id is a record that is not stored."""
        recs = L.records()
        rec = recs["templates"]["tpl.story@1"]
        recs["decisions"]["DEC-0020"] = dict(L.decision(20, "templates", rec, "approve"), target="tpl.story")
        problems, _ = self.lint(recs)
        self.assertTrue(any(p.startswith("P12") and "not a stored record" in p for p in problems), problems)
        self.assertEqual(lint.derive_states(self.folder(recs))["tpl.story@1"], "draft")

    def test_as_of_notes_a_later_record_and_a_bad_date_is_noted(self):
        _, notes = self.lint(L.records(), as_of="2026-11-15")
        self.assertTrue(any("is after the --as-of date" in n for n in notes))
        problems, notes = self.lint(L.records(), as_of="soon")
        self.assertEqual(problems, [])
        self.assertTrue(any("--as-of" in n for n in notes))


class Catalogues(Base):
    def checked(self, sha):
        return edit("products", "PRD-0011", setkey("reference_checks", [L.row(L.INPUT_REF, sha)]))

    def test_a_checked_row_is_fine_against_its_snapshot(self):
        recs = self.checked(L.sha("item " + L.INPUT_REF))(L.records())
        self.assertEqual(self.lint(recs, [self.snap()]), ([], []))

    def test_a_changed_item_is_a_stale_note(self):
        recs = self.checked("9" * 64)(L.records())
        problems, notes = self.lint(recs, [self.snap()])
        self.assertEqual(problems, [])
        self.assertTrue(any("stale: the item has changed in the clear catalogue" in n for n in notes))

    def test_an_item_gone_from_the_snapshot_is_a_stale_note(self):
        recs = self.checked(L.sha("item " + L.INPUT_REF))(L.records())
        problems, notes = self.lint(recs, [self.snap(L.snapshot(items={"CLR-0002": "1" * 64}))])
        self.assertEqual(problems, [])
        self.assertTrue(any("no longer in the clear catalogue" in n for n in notes))

    def test_staleness_is_not_assumed_fresh_without_a_snapshot(self):
        recs = self.checked(L.sha("item " + L.INPUT_REF))(L.records())
        _, notes = self.lint(recs)
        self.assertTrue(any("staleness against the clear catalogue is not known" in n for n in notes))

    def test_a_snapshot_that_is_not_one_is_noted_and_counts_as_none(self):
        bad = os.path.join(self.work, "bad.json")
        with open(bad, "w") as fh:
            fh.write('{"schema": "other/1"}')
        problems, notes = self.lint(L.records(), [bad, os.path.join(self.work, "missing.json")])
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 2)


# ---- the checks over an answer ---------------------------------------------------------------------------------------

def answer(data, notes=(), cut=False, ok=True, command="get", **over):
    doc = {"schema": "library-answer/1", "library": "publish", "version": "0.1.0", "command": command, "ok": ok,
           "private": False, "data": data, "notes": list(notes), "cut": cut}
    if not ok:
        del doc["data"]
        doc["error"] = {"code": "unknown-id", "message": "no such record"}
    doc.update(over)
    return doc


class Answers(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())

    def check(self, doc, **kw):
        return lint.check_answer(doc, self.path, **kw)

    def test_a_good_answer(self):
        doc = answer({"id": P1, "state": "approved-stated"}, notes=[lint.STATED_NOTE])
        self.assertEqual(self.check(doc), [])
        self.assertEqual(self.check(json.dumps(doc)), [])

    def test_the_envelope(self):
        for key in ("schema", "library", "version", "command", "ok", "private", "notes", "cut"):
            doc = answer({})
            del doc[key]
            with self.subTest(key):
                self.assertTrue(any("P29" in p for p in self.check(doc)))
        self.assertTrue(any("P29" in p for p in self.check(answer({}, schema="x"))))
        self.assertTrue(any("P29" in p for p in self.check("{not json")))
        self.assertTrue(any("P29" in p for p in self.check([1])))
        self.assertTrue(any("P29" in p for p in self.check(answer({}, ok="yes"))))

    def test_an_error_answer(self):
        self.assertEqual(self.check(answer(None, ok=False)), [])
        doc = answer(None, ok=False)
        doc["error"] = {"code": "unknown-id"}
        self.assertTrue(any("P30" in p for p in self.check(doc)))
        self.assertTrue(any("P29" in p for p in self.check(dict(answer(None, ok=False), data={}))))

    def test_a_state_shown_equals_the_derived_state(self):
        for pid, state in ((P1, "draft"), ("PRD-0006", "approved-stated"), ("PRD-0010", "superseded")):
            with self.subTest(pid):
                self.assertTrue(any("P11" in p for p in self.check(answer({"id": pid, "state": state}))))
        self.assertEqual(self.check(answer({"id": "PRD-0006", "state": "superseded"})), [])
        self.assertEqual(self.check(answer({"entries": [{"id": "PRD-0010", "state": "draft"},
                                                        {"id": "PRD-0002", "state": "rejected-stated"}]}, notes=["stated"])), [])

    def test_a_template_state_by_version_and_by_highest_version(self):
        self.assertEqual(self.check(answer({"id": "tpl.status-update", "version": 1, "state": "superseded"})), [])
        self.assertTrue(any("P11" in p for p in self.check(answer({"id": "tpl.status-update", "version": 1, "state": "draft"}))))
        self.assertTrue(any("P11" in p for p in self.check(answer({"id": "tpl.status-update", "version": 2, "state": "draft"}))))

    def test_the_reserved_words(self):
        for word in ("approved", "rejected"):
            self.assertTrue(any("P13" in p for p in self.check(answer({"id": P1, "state": word}))))

    def test_a_stated_decision_never_without_the_word_stated(self):
        dec = dict(L.records()["decisions"]["DEC-0003"])
        self.assertTrue(any("stated" in p for p in self.check(answer(dec, notes=["served"]))))
        self.assertEqual(self.check(answer(dec, notes=[lint.STATED_NOTE])), [])
        self.assertTrue(any("stated" in p for p in self.check(answer({"id": P1, "state": "approved-stated"}))))

    def test_a_stale_decision_is_served_with_a_note(self):
        recs = L.mutated(L.records(), "products", P1, setkey("title", "Changed"))
        path = self.folder(recs)
        dec = recs["decisions"]["DEC-0003"]
        self.assertTrue(any("P27" in p for p in lint.check_answer(answer(dec, notes=[lint.STATED_NOTE]), path)))
        self.assertEqual(lint.check_answer(answer(dec, notes=[lint.STATED_NOTE, lint.STALE_DECISION_NOTE]), path), [])

    def test_trust_words(self):
        self.assertTrue(any("P15" in p for p in self.check(answer({"trust_status": "reviewed"}))))
        self.assertTrue(any("P15" in p for p in self.check(answer({"trust": {"status": "tested"}}))))
        self.assertTrue(any("P15" in p for p in self.check(answer({"trust_status": "trusted"}))))
        self.assertEqual(self.check(answer({"trust_status": "drafted"})), [])

    def test_a_cut_is_counted(self):
        self.assertTrue(any("P31" in p for p in self.check(answer({}, cut=True))))
        self.assertEqual(self.check(answer({"more": 3}, cut=True)), [])
        self.assertTrue(any("P37" in p for p in self.check(answer({"more": 3}))))
        self.assertTrue(any("P37" in p for p in self.check(answer({}, notes=["cut: 3 files not processed"]))))

    def test_no_machine_path_host_user_or_clock_time(self):
        home = "/" + "home/" + "someone/x"
        for text in (home, "2026-12-01T10:00:00Z", "at 10:11:12", self.path, os.getcwd()):
            with self.subTest(text):
                self.assertTrue(any("P35" in p for p in self.check(answer({"note": "see " + text}))))
        self.assertEqual(self.check(answer({"note": "dated 2026-12-01"})), [])

    def test_a_line_feed_only_where_a_rendered_text_goes(self):
        self.assertTrue(any("P34" in p for p in self.check(answer({"title": "a\nb"}))))
        self.assertTrue(any("P34" in p for p in self.check(answer({"title": "a\tb"}))))
        self.assertTrue(any("P34" in p for p in self.check(answer({"title": "a​b"}))))
        self.assertEqual(self.check(answer({"text": "a\nb"})), [])
        self.assertTrue(any("P34" in p for p in self.check(answer({"text": "a\x07b"}))))

    def test_a_withheld_placeholder_is_a_placeholder_not_a_mismatch(self):
        self.assertEqual(self.check(answer({"text": "[withheld: instruction]"}, notes=["withheld: text, instruction"])), [])
        self.assertTrue(any("P20" in p for p in self.check(answer({"text": "[withheld: nonsense]"}, notes=["withheld"]))))
        self.assertTrue(any("P20" in p for p in self.check(answer({"text": "[withheld: wipe]"}))))

    def test_a_traceback_is_refused(self):
        self.assertTrue(any("P21" in p for p in self.check(answer({"x": "Traceback (most recent call last):"}))))

    def test_a_check_answer_equals_the_derived_check(self):
        good = answer({"id": P1, "releasable": "yes", "reasons": []}, command="check")
        self.assertEqual(self.check(good, markings=L.MARKINGS), [])
        self.assertEqual(self.check(answer({"id": P1, "releasable": True, "reasons": []}), markings=L.MARKINGS), [])

    def test_releasable_yes_with_a_derived_reason_is_a_hard_problem(self):
        got = self.check(answer({"id": P1, "releasable": "yes", "reasons": []}, command="check"))  # no markings: one reason
        self.assertTrue(any("P45" in p and "releasable yes" in p for p in got))
        got = self.check(answer({"id": "PRD-0003", "releasable": "yes", "reasons": []}, command="check"), markings=L.MARKINGS)
        self.assertTrue(any("releasable yes" in p for p in got))

    def test_a_missing_reason_and_an_extra_reason(self):
        derived = lint.derive_check(self.path, "PRD-0002", L.MARKINGS)["reasons"]
        self.assertEqual(len(derived), 3)
        full = answer({"id": "PRD-0002", "releasable": "no", "reasons": derived}, command="check")
        self.assertEqual(self.check(full, markings=L.MARKINGS), [])
        short = answer({"id": "PRD-0002", "releasable": "no", "reasons": derived[:2]}, command="check")
        self.assertTrue(any("a reason is missing" in p for p in self.check(short, markings=L.MARKINGS)))
        extra = answer({"id": "PRD-0002", "releasable": "no", "reasons": derived + ["because"]}, command="check")
        self.assertTrue(any("do not derive" in p for p in self.check(extra, markings=L.MARKINGS)))
        wrong = answer({"id": P1, "releasable": "no", "reasons": ["x"]}, command="check")
        self.assertTrue(len(self.check(wrong, markings=L.MARKINGS)) >= 2)

    def test_a_check_answer_that_names_no_product(self):
        self.assertTrue(any("P45" in p for p in self.check(answer({"releasable": "no", "reasons": ["x"]}))))
        self.assertTrue(any("P45" in p for p in self.check(answer({"id": P1, "releasable": "maybe", "reasons": []}), markings=L.MARKINGS)))


# ---- the check over a render -----------------------------------------------------------------------------------------

def render(path, pid, markings, *, reasons=None, marking=None):
    """A render written by hand from design 4.2 (markdown)."""
    fold = lint._Folder(path)
    p = fold.get("product", pid)
    mark = marking or p["marking"]
    out = [mark]
    if reasons:
        out.append("NOT RELEASABLE: " + "; ".join(reasons))
    out += [f"# {p['title']}", f"Audience: {p['audience']}"]
    for sec in p["sections"]:
        out.append(f"## {sec['name']}")
        for st in sec["statements"]:
            line = "- " + ("[SUGGESTED] " if p["by_model"] else "") + st["text"]
            if st["kind"] == "fact":
                line += " [basis: " + ", ".join(st["basis"]) + "]"
            else:
                line += f" [confidence: {st['confidence']}] [rests on: {', '.join(str(i) for i in st['rests_on'])}]"
            out.append(line)
    out.append(mark)
    return "\n".join(out) + "\n"


class Renders(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())
        self.good = render(self.path, P1, L.MARKINGS)

    def check(self, text, pid=P1, **kw):
        kw.setdefault("markings", L.MARKINGS)
        return lint.check_render(text, self.path, pid, **kw)

    def test_a_good_render(self):
        self.assertEqual(self.check(self.good), [])
        self.assertEqual(self.check(self.good, fmt="text"), [])

    def test_the_marking_is_first_and_last(self):
        lines = self.good.splitlines()
        self.assertTrue(any("first line" in p for p in self.check("\n".join(["TLP:GREEN"] + lines[1:]) + "\n")))
        self.assertTrue(any("last line" in p for p in self.check("\n".join(lines[:-1] + ["TLP:GREEN"]) + "\n")))
        self.assertTrue(any("last line" in p for p in self.check("\n".join(lines[:-1]) + "\n")))
        self.assertTrue(any("P44" in p for p in self.check("TLP:AMBER\n")))
        self.assertTrue(any("P44" in p for p in self.check(self.good, fmt="html")))

    def test_markdown_emphasis_on_the_marking_is_fine(self):
        lines = self.good.splitlines()
        lines[0] = lines[-1] = "**TLP:AMBER**"
        self.assertEqual(self.check("\n".join(lines) + "\n"), [])

    def test_a_non_releasable_product_says_so_first_with_every_reason(self):
        reasons = lint.derive_check(self.path, "PRD-0002", L.MARKINGS)["reasons"]
        text = render(self.path, "PRD-0002", L.MARKINGS, reasons=reasons)
        self.assertEqual(self.check(text, "PRD-0002"), [])
        lines = text.splitlines()
        no_line = "\n".join(lines[:1] + lines[2:]) + "\n"
        self.assertTrue(any("NOT RELEASABLE" in p for p in self.check(no_line, "PRD-0002")))
        short = render(self.path, "PRD-0002", L.MARKINGS, reasons=reasons[:2])
        self.assertTrue(any("a reason is not printed" in p for p in self.check(short, "PRD-0002")))
        late = "\n".join(lines[:1] + lines[2:3] + lines[1:2] + lines[3:]) + "\n"
        self.assertTrue(any("NOT RELEASABLE" in p for p in self.check(late, "PRD-0002")))

    def test_not_releasable_printed_for_a_releasable_product(self):
        text = render(self.path, P1, L.MARKINGS, reasons=["x"])
        self.assertTrue(any("derive releasable" in p for p in self.check(text)))

    def test_every_judgement_is_printed_with_its_confidence_word(self):
        self.assertTrue(any("confidence" in p for p in self.check(self.good.replace(" [confidence: moderate]", ""))))
        self.assertTrue(any("confidence" in p for p in self.check(self.good.replace("[confidence: moderate]", "[confidence: high]"))))

    def test_a_fact_is_not_printed_as_a_judgement_nor_a_judgement_as_a_fact(self):
        fact_as_judgement = self.good.replace("[basis: clear:CLR-0001]\n", "[confidence: high]\n", 1)
        self.assertTrue(any("basis" in p for p in self.check(fact_as_judgement)))
        extra = self.good.replace("recur. [confidence", "recur. [basis: clear:CLR-0001] [confidence")
        self.assertTrue(any("printed as a fact" in p for p in self.check(extra)))
        mixed = self.good.replace("segment was out for a short time. [basis: clear:CLR-0001]",
                                  "segment was out for a short time. [basis: clear:CLR-0001] [confidence: high]")
        self.assertTrue(any("printed as a judgement" in p for p in self.check(mixed)))

    def test_the_rests_on_numbers_and_the_basis_are_as_stored(self):
        self.assertTrue(any("rests" in p for p in self.check(self.good.replace("[rests on: 1, 2]", "[rests on: 1]"))))
        self.assertTrue(any("basis entry" in p for p in self.check(self.good.replace("[basis: clear:CLR-0001]", "[basis: clear:CLR-0009]"))))

    def test_a_suggested_statement_is_labelled(self):
        text = render(self.path, "PRD-0005", L.MARKINGS)
        reasons = lint.derive_check(self.path, "PRD-0005", L.MARKINGS)["reasons"]
        text = render(self.path, "PRD-0005", L.MARKINGS, reasons=reasons)
        self.assertEqual(self.check(text, "PRD-0005"), [])
        self.assertTrue(any("SUGGESTED" in p for p in self.check(text.replace("[SUGGESTED] ", ""), "PRD-0005")))
        self.assertTrue(any("SUGGESTED" in p for p in self.check(self.good.replace("- One service", "- [SUGGESTED] One service"))))

    def test_nothing_the_records_do_not_hold_is_printed_as_a_statement(self):
        invented = self.good.replace("TLP:AMBER\n", "TLP:AMBER\n", 1).rstrip("\n").splitlines()
        invented.insert(-1, "- The attacker was a nation state. [basis: clear:CLR-0001]")
        self.assertTrue(any("do not hold" in p for p in self.check("\n".join(invented) + "\n")))
        bare = self.good.splitlines()
        bare.insert(-1, "- A bare claim with no marks of any kind.")
        self.assertEqual(self.check("\n".join(bare) + "\n"), [])  # not a statement line: no mark, no stored text

    def test_a_statement_dropped_or_printed_twice(self):
        lines = self.good.splitlines()
        self.assertTrue(any("is not printed" in p for p in self.check("\n".join(lines[:5] + lines[6:]) + "\n")))
        twice = lines[:5] + [lines[5]] + lines[5:]
        self.assertTrue(any("printed twice" in p for p in self.check("\n".join(twice) + "\n")))

    def test_a_withheld_statement_is_a_placeholder_not_a_mismatch(self):
        text = self.good.replace("The outage is unlikely to recur.", "[withheld: instruction]")
        self.assertEqual(self.check(text), [])
        bad = self.good.replace("The outage is unlikely to recur.", "[withheld: nonsense]")
        self.assertTrue(any("P20" in p for p in self.check(bad)))
        imitation = self.good.replace("The outage is unlikely to recur.", "x [withheld: instruction] y [basis: z]")
        self.assertTrue(self.check(imitation))

    def test_no_control_or_format_character(self):
        for ch in ("\x07", "​", "\t", "\r"):
            with self.subTest(repr(ch)):
                self.assertTrue(any("P34" in p for p in self.check(self.good.replace("segment", "seg" + ch + "ment", 1))))

    def test_no_name_beyond_the_stored_by(self):
        self.assertEqual(self.check(self.good.replace("Audience:", "Written by role: analyst. Audience:")), [])
        self.assertTrue(any("P35" in p for p in self.check(self.good.replace("Audience:", "Approved by role: approver. Audience:"))))

    def test_no_path_or_clock_time(self):
        self.assertTrue(any("P35" in p for p in self.check(self.good.replace("Audience:", "At 10:11:12. Audience:"))))
        self.assertTrue(any("P35" in p for p in self.check(self.good.replace("Audience:", self.path + " Audience:"))))

    def test_a_missing_or_unknown_marking_prints_tlp_red(self):
        reasons = lint.derive_check(self.path, "PRD-0010", L.MARKINGS)["reasons"]
        text = render(self.path, "PRD-0010", L.MARKINGS, reasons=reasons, marking="TLP:RED")
        self.assertEqual(self.check(text, "PRD-0010"), [])
        self.assertTrue(any("first line" in p for p in self.check(text.replace("TLP:RED", "TLP:AMBER", 1), "PRD-0010")))

    def test_a_product_that_is_not_stored(self):
        self.assertTrue(any("not stored" in p for p in self.check(self.good, "PRD-0099")))


# ---- the check over a feedback set -----------------------------------------------------------------------------------

class FeedbackSets(Base):
    def setUp(self):
        super().setUp()
        self.recs = L.records()
        self.path = self.folder(self.recs)
        f = self.recs["feedback"]["FBK-0002"]
        self.asq = {"schema": "publish-feedback-set/1", "library": "asq", "version": "0.1.0", "generated": None,
                    "as_of": None, "entries": [{"question_id": f["question_id"], "product_id": f["product_id"],
                                                "product_sha256": f["product_sha256"], "answered": f["answered"],
                                                "notes": f["notes"], "by": f["by"], "date": f["date"]}]}
        self.learn = dict(self.asq, library="learn", entries=[{"product_id": f["product_id"],
                                                               "product_sha256": f["product_sha256"],
                                                               "missing": f["notes"], "by": f["by"], "date": f["date"]}])

    def check(self, doc, **kw):
        return lint.check_feedback_set(doc, self.path, **kw)

    def test_good_sets(self):
        self.assertEqual(self.check(self.asq), [])
        self.assertEqual(self.check(self.learn), [])
        self.assertEqual(self.check(json.dumps(self.asq)), [])
        self.assertEqual(self.check(answer(self.asq)), [])

    def test_the_date_pair(self):
        doc = dict(self.asq, generated="2026-12-05", as_of="2026-12-05")
        self.assertEqual(self.check(doc, as_of="2026-12-05"), [])
        self.assertTrue(any("as_of" in p for p in self.check(doc, as_of="2026-12-06")))
        self.assertTrue(any("generated" in p for p in self.check(dict(self.asq, generated="2026-12-05"))))
        self.assertTrue(any("P23" in p for p in self.check(dict(self.asq, generated="5 Dec", as_of="5 Dec"))))
        self.assertTrue(any("after" in p for p in self.check(dict(self.asq, generated="2026-11-01", as_of="2026-11-01"), as_of="2026-11-01")))

    def test_shape(self):
        self.assertTrue(self.check(dict(self.asq, schema="x")))
        self.assertTrue(self.check(dict(self.asq, library="hunt")))
        self.assertTrue(self.check(dict(self.asq, version=3)))
        self.assertTrue(self.check(dict(self.asq, extra=1)))
        self.assertTrue(self.check(dict(self.asq, entries="x")))
        self.assertTrue(self.check([1]))
        self.assertTrue(self.check("{x"))

    def test_entries(self):
        bad = copy.deepcopy(self.asq)
        bad["entries"][0].pop("notes")
        self.assertTrue(self.check(bad))
        bad = copy.deepcopy(self.asq)
        bad["entries"][0]["answered"] = "yes"
        self.assertTrue(any("held by no stored feedback" in p for p in self.check(bad)))
        bad = copy.deepcopy(self.asq)
        bad["entries"] = bad["entries"] * 2
        self.assertTrue(any("repeats" in p for p in self.check(bad)))
        bad = copy.deepcopy(self.learn)
        bad["entries"][0]["question_id"] = "asq:ASQ-0002"
        self.assertTrue(self.check(bad))
        bad = copy.deepcopy(self.asq)
        bad["entries"][0]["notes"] = "a\nb"
        self.assertTrue(any("P34" in p for p in self.check(bad)))
        bad = copy.deepcopy(self.asq)
        bad["entries"][0]["notes"] = "at 10:11:12"
        self.assertTrue(any("P35" in p for p in self.check(bad)))


class Main(Base):
    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = lint.main(list(argv))
        return code, out.getvalue()

    def test_exit_codes(self):
        clean = self.folder(L.records())
        self.assertEqual(self.run_main("--data", clean)[0], 0)
        broken = self.folder(L.mutated(L.records(), "products", P1, setkey("title", "x"), False))
        self.assertEqual(self.run_main("--data", broken)[0], 1)
        noted = self.folder(L.mutated(L.records(), "products", P1, setkey("colour", "red")))
        self.assertEqual(self.run_main("--data", noted)[0], 3)
        self.assertEqual(self.run_main("--data", os.path.join(self.work, "nothing"))[0], 2)
        self.assertEqual(self.run_main("--bogus")[0], 2)

    def test_json_output_catalogue_and_as_of(self):
        clean = self.folder(L.records())
        code, out = self.run_main("--data", clean, "--json", "--catalogue", self.snap(), "--as-of", "2026-12-31")
        self.assertEqual((code, json.loads(out)), (0, {"ok": True, "problems": [], "notes": []}))
        code, out = self.run_main("--data", clean, "--as-of", "2026-11-15")
        self.assertEqual(code, 3)
        self.assertIn("is after the --as-of date", out)

    def test_it_runs_as_a_module(self):
        import subprocess
        import sys
        clean = self.folder(L.records())
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        done = subprocess.run([sys.executable, "-B", "-m", "publishlib.lint", "--data", clean], cwd=root, timeout=60,
                              capture_output=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": root})
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
