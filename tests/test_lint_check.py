"""derive_check: every reason of the design's table in its exact words, each alone and several together; the marking order for
every pair; an input with no marking supplied; a releasable product. Written before the checker."""
import itertools
import os
import unittest

from publishlib import lint
from . import lintdata as L

ORDER = ["TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED"]
REF = L.INPUT_REF


def r_section(name):
    return f"required section '{name}' is missing or empty"


def r_basis(name, n):
    return f"fact in section '{name}' statement {n} has no basis"


def r_conf(name, n):
    return f"judgement in section '{name}' statement {n} has no confidence word"


def r_rests(name, n):
    return f"judgement in section '{name}' statement {n} rests on nothing"


def r_kind(name, n):
    return f"statement in section '{name}' statement {n} has kind missing, read as judgement"


def r_weaker(a, b):
    return f"marking {a} is weaker than the strictest input marking {b}"


def r_suggested(name, n):
    return f"statement in section '{name}' statement {n} is suggested (model-drafted, not taken by a person)"


def r_input(ref):
    return f"input {ref} has no marking supplied"


class Scene(unittest.TestCase):
    """A small folder: the confidence standard, one template (Situation required, Notes optional), one product, and a
    decision on it. `check(...)` builds it, runs derive_check and returns the answer."""

    def check(self, sections=None, *, decision="approve", markings=None, tpl_version=1, extra_templates=(), **kw):
        recs = {k: {} for k in L.KEYS}
        L.put(recs, "standards", L.standard("confidence", 1, L.CONF))
        tpl = L.put(recs, "templates", L.template("status-update", 1, "update",
                                                  [L.section("Situation"), L.section("Notes", False)]))
        for t in extra_templates:
            L.put(recs, "templates", t)
        if sections is None:
            sections = [("Situation", [L.fact("A fact.", [REF])])]
        kw.setdefault("marking", "TLP:AMBER")
        kw.setdefault("defaults", [L.BY_MODEL_DEFAULT])
        prod = L.product(1, dict(tpl, version=tpl_version), sections, **kw)
        L.put(recs, "products", prod)
        if decision:
            L.put(recs, "decisions", L.decision(1, "products", prod, decision, reason="no" if decision == "reject" else None))
        self.recs = recs
        path = L.tmp(self)
        L.write(path, recs)
        self.path = path
        return lint.derive_check(path, "PRD-0001", L.MARKINGS if markings is None else markings)

    def reasons(self, *a, **k):
        return self.check(*a, **k)["reasons"]


class Each(Scene):
    def test_a_releasable_product(self):
        got = self.check()
        self.assertEqual(got, {"releasable": True, "reasons": []})

    def test_the_result_has_exactly_two_keys(self):
        self.assertEqual(sorted(self.check()), ["reasons", "releasable"])

    def test_required_section_missing(self):
        self.assertEqual(self.reasons([("Notes", [L.fact("x", [REF])])]), [r_section("Situation")])

    def test_required_section_empty(self):
        self.assertEqual(self.reasons([("Situation", [])]), [r_section("Situation")])

    def test_required_section_with_only_blank_text_is_empty(self):
        self.assertEqual(self.reasons([("Situation", [L.fact("  ", [REF])])]), [r_section("Situation")])

    def test_an_optional_section_may_be_missing_or_empty(self):
        self.assertEqual(self.reasons([("Situation", [L.fact("a", [REF])]), ("Notes", [])]), [])

    def test_fact_with_no_basis(self):
        self.assertEqual(self.reasons([("Situation", [L.fact("a", [])])]), [r_basis("Situation", 1)])

    def test_fact_with_basis_null_or_blank_entries(self):
        for basis in (None, [""], ["  "]):
            with self.subTest(basis=basis):
                st = dict(L.fact("a", []), basis=basis)
                self.assertEqual(self.reasons([("Situation", [st])]), [r_basis("Situation", 1)])

    def test_judgement_with_no_confidence_word(self):
        sections = [("Situation", [L.fact("a", [REF]), L.judge("b", None, [1])])]
        self.assertEqual(self.reasons(sections), [r_conf("Situation", 2)])

    def test_judgement_with_a_word_the_standard_does_not_hold(self):
        sections = [("Situation", [L.fact("a", [REF]), L.judge("b", "certain", [1])])]
        self.assertEqual(self.reasons(sections), [r_conf("Situation", 2)])

    def test_every_word_of_the_standard_is_held(self):
        for word, _ in L.CONF:
            with self.subTest(word):
                sections = [("Situation", [L.fact("a", [REF]), L.judge("b", word, [1])])]
                self.assertEqual(self.reasons(sections), [])

    def test_judgement_rests_on_nothing(self):
        for rests in ([], None):
            with self.subTest(rests=rests):
                st = dict(L.judge("b", "high", []), rests_on=rests)
                self.assertEqual(self.reasons([("Situation", [L.fact("a", [REF]), st])]), [r_rests("Situation", 2)])

    def test_judgement_rests_on_a_number_that_does_not_exist(self):
        sections = [("Situation", [L.fact("a", [REF]), L.judge("b", "high", [1, 7])])]
        self.assertEqual(self.reasons(sections),
                         ["judgement in section 'Situation' statement 2 rests on statement 7, which does not exist"])

    def test_judgement_rests_on_zero_or_a_non_number(self):
        for bad in (0, -1, "1", True):
            with self.subTest(bad=bad):
                sections = [("Situation", [L.fact("a", [REF]), L.judge("b", "high", [1, bad])])]
                got = self.reasons(sections)
                self.assertEqual(len(got), 1)
                self.assertIn("which does not exist", got[0])

    def test_judgement_rests_on_itself(self):
        sections = [("Situation", [L.fact("a", [REF]), L.judge("b", "high", [1, 2])])]
        self.assertEqual(self.reasons(sections), ["judgement in section 'Situation' statement 2 rests on itself"])

    def test_numbers_run_across_sections(self):
        sections = [("Situation", [L.fact("a", [REF])]), ("Notes", [L.judge("b", "high", [1])])]
        self.assertEqual(self.reasons(sections), [])
        sections = [("Situation", [L.fact("a", [REF])]), ("Notes", [L.judge("b", "high", [2])])]
        self.assertEqual(self.reasons(sections), ["judgement in section 'Notes' statement 2 rests on itself"])

    def test_kind_missing_is_read_as_a_judgement_with_the_gap_wording(self):
        base = L.fact("a", [REF])
        st = {"text": "b", "kind": None, "basis": None, "confidence": "low", "rests_on": [1]}
        self.assertEqual(self.reasons([("Situation", [base, st])]), [r_kind("Situation", 2)])
        st = {"text": "b", "confidence": "low", "rests_on": [1]}  # the key not there at all
        self.assertEqual(self.reasons([("Situation", [base, st])]), [r_kind("Situation", 2)])

    def test_kind_missing_is_still_held_to_a_judgement(self):
        st = {"text": "b", "kind": None, "basis": None, "confidence": None, "rests_on": []}
        self.assertEqual(self.reasons([("Situation", [st])]),
                         [r_kind("Situation", 1), r_conf("Situation", 1), r_rests("Situation", 1)])

    def test_an_unknown_kind_word_is_read_the_same_way(self):
        base = L.fact("a", [REF])
        st = {"text": "b", "kind": "rumour", "basis": None, "confidence": "low", "rests_on": [1]}
        self.assertEqual(self.reasons([("Situation", [base, st])]), [r_kind("Situation", 2)])

    def test_marking_missing(self):
        for m in ("", None, "  "):
            with self.subTest(m=m):
                self.assertEqual(self.reasons(marking=m), ["marking is missing"])

    def test_any_statement_suggested(self):
        sections = [("Situation", [L.fact("a", [REF]), L.fact("b", [REF])]), ("Notes", [L.fact("c", [REF])])]
        self.assertEqual(self.reasons(sections, by_model=True),
                         [r_suggested("Situation", 1), r_suggested("Situation", 2), r_suggested("Notes", 3)])

    def test_a_by_model_that_is_not_false_is_read_as_suggested(self):
        self.assertEqual(self.reasons(by_model="yes"), [r_suggested("Situation", 1)])

    def test_not_approved_draft(self):
        self.assertEqual(self.reasons(decision=None), [L.NOT_APPROVED])

    def test_not_approved_rejected(self):
        self.assertEqual(self.reasons(decision="reject"), [L.NOT_APPROVED])

    def test_a_stale_decision_counts_for_nothing(self):
        self.check()
        self.recs["products"]["PRD-0001"]["title"] = "Changed after approval"
        path = L.tmp(self)
        L.write(path, self.recs)
        self.assertEqual(lint.derive_check(path, "PRD-0001", L.MARKINGS)["reasons"], [L.NOT_APPROVED])

    def test_a_replaced_product_is_not_approved(self):
        self.check()
        two = L.product(2, self.recs["templates"]["tpl.status-update@1"], [("Situation", [L.fact("a", [REF])])],
                        replaces="PRD-0001")
        L.put(self.recs, "products", two)
        path = L.tmp(self)
        L.write(path, self.recs)
        self.assertEqual(lint.derive_check(path, "PRD-0001", L.MARKINGS)["reasons"], [L.NOT_APPROVED])
        self.assertEqual(lint.derive_check(path, "PRD-0002", L.MARKINGS)["reasons"], [L.NOT_APPROVED])

    def test_the_later_decision_wins(self):
        self.check()
        prod = self.recs["products"]["PRD-0001"]
        L.put(self.recs, "decisions", L.decision(2, "products", prod, "reject", date="2026-12-09", reason="no"))
        path = L.tmp(self)
        L.write(path, self.recs)
        self.assertEqual(lint.derive_check(path, "PRD-0001", L.MARKINGS)["reasons"], [L.NOT_APPROVED])
        L.put(self.recs, "decisions", L.decision(3, "products", prod, "approve", date="2026-12-09"))
        path = L.tmp(self)
        L.write(path, self.recs)
        self.assertEqual(lint.derive_check(path, "PRD-0001", L.MARKINGS)["reasons"], [])  # same day: the higher number

    def test_the_template_it_names_is_not_stored(self):
        self.assertEqual(self.reasons(tpl_version=9), ["template 'tpl.status-update@9' is not stored"])

    def test_a_superseded_template_version_is_a_note_not_a_reason(self):
        v2 = L.template("status-update", 2, "update", [L.section("Situation")], replaces="tpl.status-update@1")
        got = self.check(extra_templates=[v2])
        self.assertEqual(got, {"releasable": True, "reasons": []})
        self.assertEqual(lint.derive_states(self.path)["tpl.status-update@1"], "superseded")

    def test_a_product_that_is_not_stored(self):
        self.check()
        got = lint.derive_check(self.path, "PRD-0099", {})
        self.assertFalse(got["releasable"])
        self.assertEqual(len(got["reasons"]), 1)

    def test_a_hash_with_a_locator_is_not_an_input(self):
        st = L.fact("a", [REF, L.HASHLOC])
        self.assertEqual(self.reasons([("Situation", [st])]), [])


class Markings(Scene):
    def test_the_marking_order_for_every_pair(self):
        for product, inp in itertools.product(ORDER, ORDER):
            with self.subTest(product=product, input=inp):
                got = self.check(marking=product, markings={REF: inp})
                if ORDER.index(product) >= ORDER.index(inp):
                    self.assertEqual(got, {"releasable": True, "reasons": []})
                else:
                    self.assertEqual(got, {"releasable": False, "reasons": [r_weaker(product, inp)]})

    def test_an_unknown_input_marking_is_read_as_red(self):
        for product in ORDER:
            with self.subTest(product=product):
                got = self.check(marking=product, markings={REF: "TLP:PINK"})
                if product == "TLP:RED":
                    self.assertEqual(got["reasons"], [])
                else:
                    self.assertEqual(got["reasons"], [r_weaker(product, "TLP:RED")])

    def test_an_unknown_product_marking_is_read_as_red_and_is_never_weaker(self):
        for inp in ORDER:
            with self.subTest(input=inp):
                self.assertEqual(self.check(marking="TLP:PINK", markings={REF: inp})["reasons"], [])

    def test_the_strictest_of_several_inputs_counts(self):
        a, b, c = "clear:CLR-0001", "hunt:HNT-0002", "harden:HRD-0003"
        sections = [("Situation", [L.fact("x", [a, b]), L.fact("y", [c])])]
        got = self.check(sections, marking="TLP:AMBER", markings={a: "TLP:CLEAR", b: "TLP:RED", c: "TLP:GREEN"})
        self.assertEqual(got["reasons"], [r_weaker("TLP:AMBER", "TLP:RED")])
        got = self.check(sections, marking="TLP:RED", markings={a: "TLP:CLEAR", b: "TLP:RED", c: "TLP:GREEN"})
        self.assertEqual(got["reasons"], [])

    def test_an_input_with_no_marking_supplied(self):
        got = self.check(markings={})
        self.assertEqual(got, {"releasable": False, "reasons": [r_input(REF)]})

    def test_an_input_marking_that_is_blank_is_not_supplied(self):
        for word in ("", None, "  "):
            with self.subTest(word=word):
                self.assertEqual(self.check(markings={REF: word})["reasons"], [r_input(REF)])

    def test_each_input_without_a_marking_is_named_once_in_order(self):
        a, b = "hunt:HNT-0002", "clear:CLR-0001"
        sections = [("Situation", [L.fact("x", [a, b]), L.fact("y", [b])])]
        got = self.check(sections, markings={})
        self.assertEqual(got["reasons"], [r_input(b), r_input(a)])

    def test_an_input_with_no_marking_is_never_read_as_weak(self):
        # the other input is CLEAR; the unmarked one must still hold the product back, and the weak product is not blamed
        a, b = "clear:CLR-0001", "hunt:HNT-0002"
        sections = [("Situation", [L.fact("x", [a, b])])]
        got = self.check(sections, marking="TLP:CLEAR", markings={a: "TLP:CLEAR"})
        self.assertEqual(got["reasons"], [r_input(b)])

    def test_markings_for_other_references_are_ignored(self):
        self.assertEqual(self.check(markings={REF: "TLP:GREEN", "hunt:HNT-0009": "TLP:RED"})["reasons"], [])

    def test_no_markings_argument_at_all(self):
        self.check()
        self.assertEqual(lint.derive_check(self.path, "PRD-0001")["reasons"], [r_input(REF)])


class Together(Scene):
    def test_several_reasons_at_once(self):
        sections = [("Notes", [L.fact("a", []), {"text": "b", "kind": None, "basis": None, "confidence": None,
                                                 "rests_on": []}])]
        got = self.check(sections, marking="TLP:CLEAR", markings={REF: "TLP:RED", "x:Y": ""}, decision=None, by_model=True)
        # no input reference in a basis list here, so the marks are not read; the other reasons all stand
        self.assertFalse(got["releasable"])
        self.assertEqual(got["reasons"], [
            r_section("Situation"), r_basis("Notes", 1), r_suggested("Notes", 1), r_kind("Notes", 2),
            r_conf("Notes", 2), r_rests("Notes", 2), r_suggested("Notes", 2), L.NOT_APPROVED])

    def test_marking_and_inputs_and_state_together(self):
        a, b = "clear:CLR-0001", "hunt:HNT-0002"
        sections = [("Situation", [L.fact("x", [a, b])])]
        got = self.check(sections, marking="TLP:GREEN", markings={a: "TLP:AMBER"}, decision=None)
        self.assertEqual(got["reasons"], [r_weaker("TLP:GREEN", "TLP:AMBER"), r_input(b), L.NOT_APPROVED])

    def test_a_missing_template_with_a_missing_marking(self):
        got = self.check(tpl_version=3, marking="", decision=None)
        self.assertEqual(got["reasons"], ["template 'tpl.status-update@3' is not stored", "marking is missing",
                                          L.NOT_APPROVED])


class Folder(unittest.TestCase):
    """The hand-built clean folder: every product's derived answer."""

    def setUp(self):
        self.path = L.tmp(self)
        L.clean(self.path)

    def derive(self, n, markings=None):
        return lint.derive_check(self.path, f"PRD-{n:04d}", L.MARKINGS if markings is None else markings)

    def test_prd1_is_releasable(self):
        self.assertEqual(self.derive(1), {"releasable": True, "reasons": []})

    def test_prd2_missing_section_and_rejected(self):
        self.assertEqual(self.derive(2)["reasons"], [r_section("Timeline"), r_section("Impact"), L.NOT_APPROVED])

    def test_prd3_prd4_prd8(self):
        self.assertEqual(self.derive(3)["reasons"], [r_basis("Situation", 1)])
        self.assertEqual(self.derive(4)["reasons"], [r_conf("Situation", 1), r_rests("Situation", 1)])
        self.assertEqual(self.derive(8)["reasons"], [r_kind("Situation", 2)])

    def test_prd5_model_draft(self):
        self.assertEqual(self.derive(5)["reasons"], [r_suggested("Situation", 1), L.NOT_APPROVED])

    def test_prd6_replaced_prd7_releasable(self):
        self.assertEqual(self.derive(6)["reasons"], [L.NOT_APPROVED])
        self.assertEqual(self.derive(7), {"releasable": True, "reasons": []})

    def test_prd9_weak_prd10_unmarked_prd11_odd(self):
        self.assertEqual(self.derive(9)["reasons"], [r_weaker("TLP:CLEAR", "TLP:GREEN")])
        self.assertEqual(self.derive(10)["reasons"], ["marking is missing", L.NOT_APPROVED])
        self.assertEqual(self.derive(11)["reasons"], [
            "judgement in section 'Situation' statement 2 rests on itself",
            "judgement in section 'Situation' statement 2 rests on statement 9, which does not exist", L.NOT_APPROVED])

    def test_without_markings_every_product_with_an_input_names_it(self):
        self.assertEqual(self.derive(1, {})["reasons"], [r_input(REF)])


if __name__ == "__main__":
    unittest.main()
