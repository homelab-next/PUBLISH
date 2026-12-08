"""The private overlay: only publish/ of the private folder, only caution, and an answer that used it is private."""
import json
import os
import unittest

from publishlib import context
from .records import MARKS, OTHER, REF, Folder, product, template
from .support import run, tmp, write


class Overlay(unittest.TestCase):
    def setUp(self):
        self.f = Folder(self).base()
        self.ctx = tmp(self)

    def ask(self, *argv):
        return self.f.run(*argv, "--context", self.ctx)

    def test_without_a_context_an_answer_is_private_only_because_of_the_data_folder_and_says_nothing_of_an_overlay(self):
        code, found, _ = self.f.run("get", "PRD-0001")
        self.assertEqual(found["notes"].count("context: the private folder cannot be read, so nothing from it is used"), 0)

    def test_a_marking_in_the_overlay_supplies_an_input_and_is_joined_by_the_stricter(self):
        write(self.ctx, "publish/markings.toml", f'[markings]\n"{REF}" = "TLP:RED"\n"{OTHER}" = "TLP:CLEAR"\n')
        code, found, _ = self.ask("check", "PRD-0001")
        self.assertEqual((code, found["private"]), (0, True))
        self.assertEqual(found["data"]["reasons"], ["marking TLP:AMBER is weaker than the strictest input marking TLP:RED"])
        # the command line cannot make it weaker
        code, found, _ = self.ask("check", "PRD-0001", "--marking", f"{REF}=TLP:CLEAR", "--marking", f"{OTHER}=TLP:CLEAR")
        self.assertEqual(found["data"]["strictest_input_marking"], "TLP:RED")
        self.assertEqual(found["data"]["releasable"], "no")

    def test_an_overlay_marking_never_lowers_what_the_command_line_says(self):
        write(self.ctx, "publish/markings.toml", f'[markings]\n"{REF}" = "TLP:CLEAR"\n')
        code, found, _ = self.ask("check", "PRD-0001", "--marking", f"{REF}=TLP:AMBER+STRICT", "--marking", f"{OTHER}=TLP:CLEAR")
        self.assertEqual(found["data"]["strictest_input_marking"], "TLP:AMBER+STRICT")

    def test_an_unknown_overlay_marking_word_is_red_with_a_note(self):
        write(self.ctx, "publish/markings.toml", f'[markings]\n"{REF}" = "classified"\n"not a ref" = "TLP:RED"\n')
        code, found, _ = self.ask("check", "PRD-0001", "--marking", f"{OTHER}=TLP:CLEAR")
        self.assertEqual(code, 3)
        self.assertEqual(found["data"]["strictest_input_marking"], "TLP:RED")
        self.assertTrue(any("not a marking" in n for n in found["notes"]))
        self.assertTrue(any("not <token>:<id>" in n for n in found["notes"]))

    def test_roles_are_shown_beside_a_product_and_nothing_more(self):
        write(self.ctx, "publish/roles.toml", '[roles]\n"role.operations-lead" = ["Pat Example", "Sam Example"]\n')
        code, found, _ = self.ask("get", "PRD-0001")
        self.assertTrue(found["private"])
        self.assertIn("audience_held_by: Pat Example, Sam Example", found["data"]["text"])
        self.assertEqual(found["data"]["state"], "approved-stated")

    def test_a_private_template_is_a_draft_never_replaces_a_stored_one_and_serves_a_product(self):
        write(self.ctx, "publish/templates/tpl.status-update@1.json", template(title="Shadow", id="tpl.status-update"))
        write(self.ctx, "publish/templates/tpl.private-brief@1.json", {**template(id="tpl.private-brief", replaces="tpl.status-update@1"),
                                                                     "content_hash": "0" * 64})
        code, found, _ = self.ask("get", "tpl.status-update")
        self.assertEqual(found["data"]["title"], "Status update")
        self.assertTrue(any("data folder holds" in n for n in found["notes"]))
        code, found, _ = self.ask("get", "tpl.private-brief")
        self.assertEqual((found["data"]["state"], found["private"]), ("draft", True))
        code, found, _ = self.ask("get", "tpl.status-update@1")
        self.assertEqual(found["data"]["state"], "draft")      # the private one superseded nothing
        self.assertEqual(self.f.run("get", "tpl.private-brief")[0], 2)

    def test_a_private_template_cannot_be_decided(self):
        write(self.ctx, "publish/templates/tpl.private-brief@1.json", template(id="tpl.private-brief"))
        code, found, _ = self.f.run("approve", "tpl.private-brief", "--by", "x", "--date", "2026-01-07")
        self.assertEqual(code, 2)

    def test_the_environment_names_the_private_folder_and_a_bad_one_is_a_note(self):
        write(self.ctx, "publish/markings.toml", f'[markings]\n"{REF}" = "TLP:RED"\n')
        code, out, err = run(["check", "PRD-0001", "--json", "--data", self.f.data], env={"FAMILY_PRIVATE_DIR": str(self.ctx)})
        self.assertTrue(json.loads(out)["private"])
        for argv in (["--context", self.ctx / "nothing"], ):
            code, found, _ = self.f.run("get", "PRD-0001", *argv)
            self.assertEqual(code, 3)
            self.assertTrue(any(n.startswith("context: ") for n in found["notes"]))

    def test_nothing_outside_publish_is_read_and_a_link_is_not_followed(self):
        write(self.ctx, "loadout/markings.toml", f'[markings]\n"{REF}" = "TLP:RED"\n')
        code, found, _ = self.ask("check", "PRD-0001", *MARKS)
        self.assertEqual(found["data"]["releasable"], "yes")
        self.assertTrue(any("no publish/ folder" in n for n in found["notes"]))
        other = tmp(self)
        write(other, "markings.toml", f'[markings]\n"{REF}" = "TLP:RED"\n')
        os.makedirs(self.ctx / "publish", exist_ok=True)
        os.symlink(other / "markings.toml", self.ctx / "publish" / "markings.toml")
        code, found, _ = self.ask("check", "PRD-0001", *MARKS)
        self.assertEqual(found["data"]["releasable"], "yes")

    def test_a_bad_toml_file_is_a_note_and_changes_nothing(self):
        write(self.ctx, "publish/markings.toml", "[[[ not toml")
        write(self.ctx, "publish/roles.toml", "x = 1\n")
        code, found, _ = self.ask("check", "PRD-0001", *MARKS)
        self.assertEqual((code, found["data"]["releasable"]), (3, "yes"))

    def test_overlay_catalogues_are_used_when_the_command_line_names_none(self):
        from publishlib.canon import sha256
        doc = {"schema": "library-catalogue/1", "library": "hunt", "version": "1", "vocab": {},
               "items": [{"id": "HNT-0001", "sha256": "a" * 64}]}
        doc["content_sha256"] = sha256(doc)
        write(self.ctx, "publish/catalogues/hunt.json", doc)
        code, found, _ = self.ask("get", "PRD-0001")
        self.assertEqual(found["data"]["staleness"], "not-applicable")
        self.assertIsInstance(context.resolve(None, {"FAMILY_PRIVATE_DIR": "x"}), str)


if __name__ == "__main__":
    unittest.main()
