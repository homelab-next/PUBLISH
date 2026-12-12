"""Decisions (design 1.5, 3.4): stated, bound to a hash, derived on every read; and the checks that follow from them."""
import json
import unittest

from publishlib.canon import sha256
from publishlib import store
from .records import Folder, product, template, standard, feedback

STATED = "stated: this decision is a claim written in a file, not an authenticated record"


class Approve(unittest.TestCase):
    def test_an_approval_is_a_stated_claim_and_says_so(self):
        f = Folder(self)
        f.add(template(), product())
        found = f.approve("PRD-0001")
        self.assertIn(STATED, found["notes"])
        self.assertIn("a claim written in a file", found["data"]["text"])
        self.assertEqual(found["data"]["target_state"], "approved-stated")
        code, got, _ = f.run("get", "PRD-0001")
        self.assertEqual(got["data"]["state"], "approved-stated")
        self.assertIn(STATED, got["notes"])
        self.assertNotIn("approved", [got["data"]["state"]])
        decision = json.loads((f.data / "decisions" / "DEC-0001.json").read_text())
        self.assertEqual(sorted(decision), ["by", "date", "decision", "id", "reason", "schema", "target", "target_sha256", "template_sha256"])
        record = json.loads((f.data / "products" / "PRD-0001.json").read_text())
        self.assertEqual(decision["target_sha256"], sha256(record))

    def test_a_reject_needs_a_reason_and_by_and_date_are_required(self):
        f = Folder(self)
        f.add(template(), product())
        self.assertEqual(f.run("reject", "PRD-0001", "--by", "x", "--date", "2026-01-06")[0], 2)
        self.assertEqual(f.run("approve", "PRD-0001", "--date", "2026-01-06")[0], 2)
        self.assertEqual(f.run("approve", "PRD-0001", "--by", "x", "--date", "soon")[0], 2)
        code, found, _ = f.run("reject", "PRD-0001", "--by", "B. Reviewer", "--date", "2026-01-07", "--reason", "Too thin.")
        self.assertEqual(code, 0)
        self.assertIn(STATED, found["notes"])
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "rejected-stated")

    def test_an_unknown_id_and_a_feedback_record_are_not_decided(self):
        f = Folder(self)
        f.add(template(), product(), feedback())
        self.assertEqual(f.run("approve", "PRD-0009", "--by", "x", "--date", "2026-01-06")[0], 2)
        self.assertEqual(f.run("approve", "FBK-0001", "--by", "x", "--date", "2026-01-06")[0], 2)

    def test_approving_twice_is_not_written_twice(self):
        f = Folder(self)
        f.add(template(), product())
        f.approve("PRD-0001")
        code, found, _ = f.run("approve", "PRD-0001", "--by", "A. Lead", "--date", "2026-01-07")
        self.assertEqual(code, 0)
        self.assertIs(found["data"]["written"], False)
        self.assertEqual(sorted(p.name for p in (f.data / "decisions").iterdir()), ["DEC-0001.json"])

    def test_the_later_date_wins_then_the_higher_number(self):
        f = Folder(self)
        f.add(template(), product())
        f.approve("PRD-0001", date="2026-01-06")
        f.run("reject", "PRD-0001", "--by", "B", "--date", "2026-01-10", "--reason", "No.")
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "rejected-stated")
        code, found, _ = f.run("approve", "PRD-0001", "--by", "C", "--date", "2026-01-08")
        self.assertIs(found["data"]["counts"], False)
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "rejected-stated")
        f.run("approve", "PRD-0001", "--by", "D", "--date", "2026-01-10")
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "approved-stated")

    def test_a_decision_is_stale_when_the_record_is_changed_by_hand(self):
        f = Folder(self)
        f.add(template(), product())
        f.approve("PRD-0001")
        path = f.data / "products" / "PRD-0001.json"
        record = json.loads(path.read_text())
        record["title"] = "Changed by hand"
        path.write_text(json.dumps(record), encoding="utf-8")
        code, got, _ = f.run("get", "PRD-0001")
        self.assertEqual(got["data"]["state"], "draft")
        self.assertIn("stale: the decision was written against a different version of the record", got["notes"])
        self.assertEqual(code, 3)
        self.assertEqual(f.run("get", "DEC-0001")[1]["data"]["standing"], "stale")
        found = f.run("check", "PRD-0001", *["--marking", "hunt:HNT-0001=TLP:AMBER"])[1]
        self.assertIn("product is not approved-stated", found["data"]["reasons"])

    def test_a_stored_state_cannot_raise_a_state(self):
        f = Folder(self)
        f.add(template(), product())
        path = f.data / "products" / "PRD-0001.json"
        record = json.loads(path.read_text())
        record.update(state="approved-stated", trust_status="tested", stale=False)
        path.write_text(json.dumps(record), encoding="utf-8")
        code, got, _ = f.run("get", "PRD-0001")
        self.assertEqual((got["data"]["state"], got["trust"]["status"]), ("draft", "drafted"))
        self.assertTrue(any("unknown keys" in n and "ignored" in n for n in got["notes"]))

    def test_a_superseded_product_cannot_be_decided_and_its_decisions_count_for_nothing(self):
        f = Folder(self)
        f.add(template(), product())
        f.approve("PRD-0001")
        f.add(product(replaces="PRD-0001"))
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "superseded")
        self.assertEqual(f.run("get", "DEC-0001")[1]["data"]["standing"], "superseded")
        self.assertEqual(f.run("approve", "PRD-0001", "--by", "x", "--date", "2026-02-01")[0], 1)

    def test_a_changed_template_makes_the_approval_stale_and_an_older_decision_needs_a_new_one(self):
        f = Folder(self)
        f.add(template(), product())
        f.approve("PRD-0001")
        self.assertEqual(f.run("check", "PRD-0001", "--marking", "hunt:HNT-0001=TLP:GREEN")[1]["data"]["state"], "approved-stated")
        path = f.data / "templates" / "tpl.status-update@1.json"
        record = json.loads(path.read_text())
        record["sections"][1]["required"] = False
        path.write_text(json.dumps(record))
        code, got, _ = f.run("get", "PRD-0001")
        self.assertEqual(got["data"]["state"], "draft")
        self.assertTrue(any("stale" in n for n in got["notes"]), got["notes"])
        self.assertEqual(f.run("check", "PRD-0001")[1]["data"]["releasable"], "no")
        f.run("approve", "PRD-0001", "--by", "A. Lead", "--date", "2026-01-07")     # a new decision binds the template as it is now
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "approved-stated")
        # an older decision (no template_sha256) reads as needing a new decision
        g = Folder(self)
        g.add(template(), product())
        g.approve("PRD-0001")
        old = g.data / "decisions" / "DEC-0001.json"
        decision = json.loads(old.read_text())
        del decision["template_sha256"]
        old.write_text(json.dumps(decision))
        self.assertEqual(g.run("get", "PRD-0001")[1]["data"]["state"], "draft")
        self.assertEqual(g.run("get", "DEC-0001")[1]["data"]["standing"], "stale")

    def test_a_template_and_a_standard_version_can_be_decided(self):
        f = Folder(self)
        f.add(template(), standard())
        f.approve("tpl.status-update")
        f.approve("std.analytic-confidence@1")
        self.assertEqual(f.run("get", "tpl.status-update")[1]["data"]["state"], "approved-stated")
        self.assertEqual(f.run("get", "std.analytic-confidence")[1]["data"]["state"], "approved-stated")
        f.add(template(version=2))
        self.assertEqual(f.run("get", "tpl.status-update@1")[1]["data"]["state"], "superseded")
        self.assertEqual(f.run("get", "tpl.status-update")[1]["data"]["state"], "draft")

    def test_a_decision_file_is_stored_only_when_it_names_a_stored_record_and_its_exact_hash(self):
        f = Folder(self)
        f.add(template(), product())
        record = json.loads((f.data / "products" / "PRD-0001.json").read_text())
        digest = sha256(record)
        tpl = sha256(json.loads((f.data / "templates" / "tpl.status-update@1.json").read_text()))
        good = {"schema": "publish-decision/1", "target": "PRD-0001", "target_sha256": digest, "template_sha256": tpl,
                "decision": "approve", "by": "A. Lead", "date": "2026-01-06"}
        bads = [{**good, "target_sha256": "0" * 64}, {**good, "target": "PRD-0007"}, {**good, "decision": "maybe"},
                {**good, "decision": "reject"}, {**good, "by": ""}, {**good, "date": "later"}]
        files = [f.file(b) for b in bads]
        code, found, _ = f.run("add", *files, "--date", "2026-01-07")
        self.assertEqual(code, 2)
        code, found, _ = f.run("add", *files, f.file(good), "--date", "2026-01-07")
        self.assertEqual((code, found["data"]["stored"], found["data"]["unreadable"]), (3, 1, 6))
        self.assertEqual(f.run("get", "PRD-0001")[1]["data"]["state"], "approved-stated")


if __name__ == "__main__":
    unittest.main()
