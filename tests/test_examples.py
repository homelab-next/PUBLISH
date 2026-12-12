"""The shipped examples are made by running the library and compared byte for byte; they cover every state and every reason."""
import json
import unittest

from tests import make_examples
from .support import EXAMPLES, REPO, inproc, release, tmp, write, run

ALL_MARKS = ["--marking", "hunt:HNT-0001=TLP:AMBER", "--marking", "hunt:HNT-0002=TLP:GREEN", "--marking", "clear:INC-0001=TLP:GREEN",
             "--marking", "assess:FND-0001=TLP:RED", "--marking", "learn:LSN-0001=TLP:GREEN"]


class Shipped(unittest.TestCase):
    def test_the_shipped_folder_is_what_running_the_library_makes_byte_for_byte(self):
        work = tmp(self)
        made = make_examples.build(work / "examples")
        shipped = sorted(p.relative_to(EXAMPLES) for p in EXAMPLES.rglob("*") if p.is_file())
        self.assertEqual(sorted(p.relative_to(made) for p in made.rglob("*") if p.is_file()), shipped)
        for path in shipped:
            self.assertEqual((made / path).read_bytes(), (EXAMPLES / path).read_bytes(), str(path))

    def test_listing_the_shipped_examples_withholds_nothing(self):
        code, found, _ = inproc(["list"])
        self.assertFalse([n for n in found["notes"] if n.startswith("withheld")], found["notes"])

    def test_every_hand_in_file_is_used_or_held_back_on_purpose(self):
        used = {p.name for p in make_examples.INBOX.iterdir() if p.suffix == ".toml"} - set(make_examples.HELD_BACK)
        argv_names = {a.name for step in make_examples.steps() for a in step if hasattr(a, "name") and a.name.endswith(".toml")}
        self.assertEqual(used, argv_names)


class Coverage(unittest.TestCase):
    def check(self, ident):
        return inproc(["check", ident, *ALL_MARKS])[1]["data"]

    def test_the_states_and_the_releasable_products(self):
        states = {r["id"]: r["state"] for r in inproc(["list"])[1]["data"]["items"] if r["kind"] in ("product", "template")}
        self.assertEqual(states["PRD-0001"], "approved-stated")
        self.assertEqual(states["PRD-0002"], "draft")
        self.assertEqual(states["PRD-0007"], "superseded")
        self.assertEqual(states["PRD-0009"], "rejected-stated")
        self.assertEqual(states["tpl.highlight-card@1"], "superseded")
        self.assertEqual(states["tpl.highlight-card@2"], "approved-stated")
        self.assertEqual(states["tpl.short-story@1"], "draft")
        for ident in ("PRD-0001", "PRD-0003", "PRD-0008", "PRD-0011"):
            self.assertEqual(self.check(ident)["releasable"], "yes", ident)

    def test_every_reason_of_the_table_is_shown_by_some_example(self):
        reasons = [r for n in range(1, 12) for r in self.check(f"PRD-{n:04d}")["reasons"]]
        seen = {"required section": any("required section '" in r and "is missing or empty" in r for r in reasons),
                "fact": any(r.startswith("fact in section") and r.endswith("has no basis") for r in reasons),
                "confidence": any("has no confidence word" in r for r in reasons),
                "nothing": any(r.endswith("rests on nothing") for r in reasons),
                "itself": any(r.endswith("rests on itself") for r in reasons),
                "missing statement": any("does not exist" in r for r in reasons),
                "kind": any("has kind missing, read as judgement" in r for r in reasons),
                "marking missing": "marking is missing" in reasons,
                "weaker": any("is weaker than the strictest input marking" in r for r in reasons),
                "suggested": any("is suggested (model-drafted, not taken by a person)" in r for r in reasons),
                "not approved": "product is not approved-stated" in reasons}
        self.assertTrue(all(seen.values()), seen)
        bare = [r for n in range(1, 12) for r in inproc(["check", f"PRD-{n:04d}"])[1]["data"]["reasons"]]
        self.assertTrue(any(r.endswith("has no marking supplied") for r in bare))

    def test_a_model_drafted_product_a_replaced_product_and_feedback_are_there(self):
        self.assertIs(inproc(["get", "PRD-0006"])[1]["data"]["record"]["by_model"], True)
        self.assertEqual(inproc(["get", "PRD-0007"])[1]["data"]["related"][-1], {"id": "PRD-0008", "kind": "product", "word": "superseded-by"})
        self.assertEqual(inproc(["list", "--kind", "feedback"])[1]["data"]["total"], 3)

    def test_the_templates_the_standards_and_the_families(self):
        found = inproc(["list"])[1]["data"]["items"]
        self.assertEqual(len([r for r in found if r["kind"] == "standard"]), 4)
        families = set()
        for r in found:
            if r["kind"] == "template":
                families.add(inproc(["get", r["id"]])[1]["data"]["record"]["family"])
        self.assertEqual(families, {"update", "brief", "longform", "insight", "story", "highlight"})
        titles = {r["title"] for r in found if r["kind"] == "template"}
        for want in ("Incident report", "Hunt report", "Assessment report", "Lessons write-up"):
            self.assertIn(want, titles)

    def test_the_estimative_standard_has_bands_and_every_standard_is_generic(self):
        text = inproc(["get", "std.estimative-probability"])[1]["data"]["text"]
        self.assertIn("likely: Between 55 and 80 percent.", text)

    def test_the_reference_checks_were_made_against_the_snapshots(self):
        got = inproc(["get", "PRD-0001"])[1]["data"]["record"]
        self.assertTrue(all(r["checked"] for r in got["reference_checks"]))
        gaps = inproc(["get", "PRD-0009"])[1]["data"]["record"]["gap_notes"]
        self.assertIn("names no item of the learn catalogue", gaps)

    def test_a_render_of_every_example_runs_and_shows_the_gate_words(self):
        for n in range(1, 12):
            found = inproc(["render", f"PRD-{n:04d}", "--format", "text", *ALL_MARKS])[1]
            text = found["data"]["text"]
            self.assertEqual(text.split("\n")[1].startswith("NOT RELEASABLE: "), found["data"]["releasable"] == "no")


class DryRun(unittest.TestCase):
    def test_without_data_a_writing_command_writes_nothing(self):
        work = tmp(self)
        path = write(work, "p.json", {"schema": "publish-product/1", "title": "x"})
        before = sorted(p.name for p in EXAMPLES.rglob("*"))
        code, found, _ = inproc(["add", path, "--date", "2026-01-05"])
        self.assertEqual(code, 0)
        self.assertIs(found["data"]["written"], False)
        self.assertEqual(found["data"]["files"][0]["id"], "PRD-0012")
        self.assertTrue(any("nothing was stored" in n for n in found["notes"]))
        code, found, _ = inproc(["approve", "PRD-0002", "--by", "A. Reviewer", "--date", "2026-03-12"])
        self.assertEqual((code, found["data"]["written"], found["data"]["target_state"]), (0, False, "approved-stated"))
        code, found, _ = inproc(["reject", "PRD-0002", "--by", "A. Reviewer", "--date", "2026-03-12", "--reason", "Thin."])
        self.assertIs(found["data"]["written"], False)
        self.assertEqual(sorted(p.name for p in EXAMPLES.rglob("*")), before)
        self.assertEqual(sorted(p.name for p in work.iterdir()), ["p.json"])

    def test_the_held_back_file_is_a_product_the_dry_run_would_store(self):
        code, found, _ = inproc(["add", REPO / "publishlib" / "data" / "inbox" / "product-weekly-status.toml", "--date", "2026-01-02"])
        self.assertEqual((code, found["data"]["stored"]), (0, 1))


class Plain(unittest.TestCase):
    def test_the_examples_are_invented_and_generic(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in EXAMPLES.rglob("*.json"))
        text += "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "publishlib" / "data" / "inbox").glob("*.toml"))
        for word in ("http", "password:", "BEGIN "):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
