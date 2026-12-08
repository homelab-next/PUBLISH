"""The deliberate breaks (publishlib/breaks.py), each made to a copy of a scenario's folder, to a printed `check` answer or to a
printed render, and refused by the independent checker. The shipped examples pass the checker with only the notes they are
meant to hold; every answer the library prints agrees with the checker's derivation (`tests/support.py` `checked`)."""
import copy
import json
import os
import shutil
import unittest

from publishlib import breaks, lint, scenarios, verify
from .records import Folder, feedback, product, statement, template, standard
from .support import CATALOGUES, EXAMPLES, inproc, tmp

EXPECTED_NOTES = (
    "rests on itself",
    "rests on statement 9, which does not exist",
    "which is superseded (a note, not a reason)",
)
SNAPS = [str(CATALOGUES / f"{name}-example.json") for name in ("hunt", "clear", "assess", "learn", "harden")]


def play(test, name):
    """The folder a scenario leaves before its first hand edit: made by the library, undamaged."""
    root = tmp(test)
    data = root / "data"
    data.mkdir()
    _, problems, _ = scenarios.play(name, str(data), until_hand_edit=True)
    test.assertEqual(problems, [], name)
    return data


def copy_of(test, source):
    target = tmp(test) / "copy"
    shutil.copytree(source, target)
    return str(target)


def has(folder, sub):
    base = os.path.join(folder, sub)
    return os.path.isdir(base) and any(n.endswith(".json") for n in os.listdir(base))


def refused(problems, codes):
    return any(line.split(" ", 1)[0] in codes for line in problems)


class Examples(unittest.TestCase):
    def test_the_shipped_examples_pass_the_checker_with_only_the_notes_of_their_deliberate_gaps(self):
        problems, notes = lint.check_folder(EXAMPLES, SNAPS)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 4, notes)
        for note in notes:
            self.assertTrue(any(word in note for word in EXPECTED_NOTES), note)
        code, found, _ = inproc(["lint", *sum((["--catalogue", s] for s in SNAPS), [])])
        self.assertEqual((code, found["data"]["problems"], found["data"]["notes"]), (3, 0, 4))

    def test_without_snapshots_the_only_other_notes_say_staleness_is_not_known(self):
        _, notes = lint.check_folder(EXAMPLES)
        for note in notes:
            self.assertTrue(any(word in note for word in EXPECTED_NOTES) or "staleness against the" in note, note)

    def test_every_check_of_the_examples_equals_the_checker_s_derivation(self):
        for n in range(1, 12):
            pid = f"PRD-{n:04d}"
            for marks in ([], ["--marking", "hunt:HNT-0001=TLP:AMBER", "--marking", "clear:INC-0001=TLP:GREEN"]):
                with self.subTest((pid, marks)):
                    _, found, _ = inproc(["check", pid, *marks])        # inproc gives it to the checker
                    want = lint.derive_check(EXAMPLES, pid, verify.marking_arguments(marks))
                    self.assertEqual(found["data"]["reasons"], want["reasons"])
                    self.assertEqual(found["data"]["releasable"] == "yes", want["releasable"])

    def test_every_state_the_library_shows_equals_the_checker_s_derived_state(self):
        derived = lint.derive_states(EXAMPLES)
        _, listed, _ = inproc(["list"])
        shown = {row["id"]: row["state"] for row in listed["data"]["items"] if row.get("state")}
        self.assertTrue(shown)
        for ident, state in shown.items():
            self.assertEqual(derived[ident], state, ident)


class StoredBreaks(unittest.TestCase):
    def test_every_scenario_with_a_record_is_broken_at_least_ten_ways_and_the_checker_refuses_each(self):
        seen = set()
        for name in scenarios.names():
            data = play(self, name)
            if not (has(str(data), "products") or has(str(data), "templates") or has(str(data), "standards")):
                self.assertEqual(name, "empty-intake")        # nothing stored: nothing to break
                continue
            self.assertEqual(lint.check_folder(str(data))[0], [], name)
            made = 0
            for what in breaks.STORED:
                with self.subTest((name, what)):
                    work = copy_of(self, data)
                    codes = breaks.stored(work, what)
                    if codes is None:
                        continue
                    made += 1
                    seen.add(what)
                    problems, _ = lint.check_folder(work)
                    self.assertTrue(refused(problems, codes), f"{what}: {codes} not in {problems[:3]}")
            self.assertGreaterEqual(made, 10, name)
        self.assertEqual(seen, set(breaks.STORED), "a break no scenario could make")

    def test_a_scenario_without_records_has_nothing_to_break(self):
        data = play(self, "empty-intake")
        self.assertFalse(has(str(data), "products"))

    def test_a_product_changed_after_its_approval_has_a_stale_decision_note_and_is_not_releasable(self):
        done = 0
        for name in scenarios.names():
            data = play(self, name)
            if not has(str(data), "decisions"):
                continue
            work = copy_of(self, data)
            states = lint.derive_states(work)
            approved = [k for k, v in states.items() if v == "approved-stated" and k.startswith("PRD-")]
            if not approved:
                continue
            pid = approved[0]
            path = os.path.join(work, "products", f"{pid}.json")
            with open(path, encoding="utf-8") as handle:
                rec = json.load(handle)
            rec["title"] += " (changed after approval)"
            rec.pop("content_hash")
            rec["content_hash"] = lint.content_hash("product", rec)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rec, handle, sort_keys=True)
            problems, notes = lint.check_folder(work)
            self.assertEqual(problems, [], name)
            self.assertTrue(any("stale: the decision was written against a different version" in n for n in notes), name)
            self.assertEqual(lint.derive_states(work)[pid], "draft")
            self.assertIn("product is not approved-stated", lint.derive_check(work, pid)["reasons"])
            _, found, _ = inproc(["check", pid, "--data", work])
            self.assertEqual(found["data"]["releasable"], "no")
            done += 1
        self.assertGreaterEqual(done, 2)


def check_answer_of(test, data, pid, marks):
    code, found, _ = inproc(["check", pid, *marks, "--data", data])
    test.assertEqual(code in (0, 3), True)
    return found


def inputs_of(folder, pid):
    with open(os.path.join(folder, "products", f"{pid}.json"), encoding="utf-8") as handle:
        rec = json.load(handle)
    found = []
    for sec in rec["sections"]:
        for st in sec["statements"]:
            for b in st.get("basis") or []:
                if ":" in b and not b[:64].isalnum() and b not in found:
                    found.append(b)
    return found


class AnswerBreaks(unittest.TestCase):
    def test_every_answer_break_is_refused_on_every_scenario_product(self):
        applied, per_scenario = set(), {}
        for name in scenarios.names():
            data = play(self, name)
            if not has(str(data), "products"):
                continue
            for pid in sorted(n[:-5] for n in os.listdir(data / "products") if n.endswith(".json")):
                refs = inputs_of(str(data), pid)
                for marks in ([], [x for r in refs for x in ("--marking", f"{r}=TLP:GREEN")],
                              [x for r in refs for x in ("--marking", f"{r}=TLP:RED")]):
                    shown = check_answer_of(self, str(data), pid, marks)
                    given = verify.marking_arguments(marks)
                    names = [n for n in breaks.ANSWER if n != "a reason removed"]
                    todo = [(n, 0) for n in names] + [("a reason removed", i) for i in range(len(shown["data"]["reasons"]))]
                    for what, index in todo:
                        document = copy.deepcopy(shown)
                        codes = breaks.answer(document, what, index)
                        if codes is None:
                            continue
                        applied.add(what)
                        per_scenario[name] = per_scenario.get(name, 0) + 1
                        found = lint.check_answer(document, str(data), given)
                        self.assertTrue(refused(found, codes), f"{name} {pid} {what}: {codes} not in {found[:3]}")
        self.assertEqual(applied, set(breaks.ANSWER), "an answer break no product could take")
        for name, count in per_scenario.items():
            self.assertGreaterEqual(count, 10, name)

    def test_one_reason_removed_for_each_reason_of_the_table_in_turn(self):
        """One product made to have EVERY reason of the table; each is taken out of the answer, in turn, and refused."""
        f = Folder(self)
        f.add(template(sections=[{"name": "Summary", "required": True, "description": "", "inputs": []},
                                 {"name": "Detail", "required": True, "description": "", "inputs": []}]), standard())
        basis = ["hunt:HNT-0001", "clear:INC-0001"]
        f.add(product(marking=None, by_model=True, sections=[{"name": "Summary", "statements": [
            statement("fact", "A fact with nothing under it.", basis=[]),
            statement("judgement", "A view with nothing under it.", confidence="certain", rests_on=[]),
            {"text": "No kind.", "basis": basis}]}]))
        f.add(product(marking="TLP:CLEAR", sections=[{"name": "Summary", "statements": [
            statement("fact", "A fact.", basis=basis), statement("judgement", "A view.", confidence="low", rests_on=[1, 2, 9])]},
            {"name": "Detail", "statements": [statement("fact", "More.", basis=["hunt:HNT-0001"])]}]))
        wanted = ("required section", "fact in section", "judgement in section", "rests on nothing", "has kind missing",
                  "marking is missing", "has no marking supplied", "is suggested", "product is not approved-stated",
                  "rests on itself", "does not exist", "is weaker than")
        seen = set()
        for pid, marks in (("PRD-0001", []), ("PRD-0002", ["--marking", "hunt:HNT-0001=TLP:AMBER", "--marking",
                                                           "clear:INC-0001=TLP:AMBER"]), ("PRD-0002", [])):
            shown = check_answer_of(self, str(f.data), pid, marks)
            given = verify.marking_arguments(marks)
            for i, reason in enumerate(shown["data"]["reasons"]):
                document = copy.deepcopy(shown)
                self.assertEqual(breaks.answer(document, "a reason removed", i), ("P45",))
                self.assertTrue(refused(lint.check_answer(document, str(f.data), given), ("P45",)), reason)
                seen.update(w for w in wanted if w in reason)
        self.assertEqual(seen, set(wanted))


class RenderBreaks(unittest.TestCase):
    def test_every_render_break_is_refused_on_every_scenario_product(self):
        applied, per_scenario = set(), {}
        for name in scenarios.names():
            data = play(self, name)
            if not has(str(data), "products"):
                continue
            for pid in sorted(n[:-5] for n in os.listdir(data / "products") if n.endswith(".json")):
                refs = inputs_of(str(data), pid)
                for marks in ([], [x for r in refs for x in ("--marking", f"{r}=TLP:GREEN")]):
                    for fmt in ("text", "markdown"):
                        code, shown, _ = inproc(["render", pid, "--format", fmt, *marks, "--data", str(data)])
                        text = shown["data"]["text"]
                        given = verify.marking_arguments(marks)
                        for what in breaks.RENDER:
                            made = breaks.render(text, what, str(data))
                            if made is None:
                                continue
                            broken, codes = made
                            applied.add(what)
                            per_scenario[name] = per_scenario.get(name, 0) + 1
                            found = lint.check_render(broken, str(data), pid, given, fmt)
                            self.assertTrue(refused(found, codes), f"{name} {pid} {fmt} {what}: {codes} not in {found[:3]}")
        self.assertEqual(applied, set(breaks.RENDER), "a render break no product could take")
        for name, count in per_scenario.items():
            self.assertGreaterEqual(count, 10, name)

    def test_the_unbroken_render_passes(self):
        for name in scenarios.names():
            data = play(self, name)
            if not has(str(data), "products"):
                continue
            for pid in sorted(n[:-5] for n in os.listdir(data / "products") if n.endswith(".json")):
                for fmt in ("text", "markdown"):
                    code, shown, _ = inproc(["render", pid, "--format", fmt, "--data", str(data)])
                    self.assertEqual(lint.check_render(shown["data"]["text"], str(data), pid, {}, fmt), [], (name, pid))


class FeedbackSets(unittest.TestCase):
    def test_an_export_passes_and_each_break_of_it_is_refused(self):
        data = play(self, "feedback-export")
        _, shown, _ = inproc(["export", "--for", "asq", "--data", str(data)])
        document = shown["data"]
        self.assertEqual(lint.check_feedback_set(document, str(data)), [])
        for what, change in (("an entry nobody wrote", lambda d: d["entries"].append(dict(d["entries"][0], notes="invented"))),
                             ("a wrong hash", lambda d: d["entries"][0].__setitem__("product_sha256", "0" * 64)),
                             ("a key added", lambda d: d.__setitem__("extra", 1)),
                             ("a wrong library", lambda d: d.__setitem__("library", "case")),
                             ("an answered word changed", lambda d: d["entries"][0].__setitem__("answered", "no" if d["entries"][0]["answered"] != "no" else "yes"))):
            with self.subTest(what):
                broken = copy.deepcopy(document)
                change(broken)
                self.assertTrue(lint.check_feedback_set(broken, str(data)), what)


if __name__ == "__main__":
    unittest.main()
