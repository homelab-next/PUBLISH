"""The caps of the design, held in time and in size. At each cap the work is done and nothing is lost silently; one past it, the cut
is counted. Each time budget is generous (a slow machine does not fail it; a loop that grew too long does)."""
import io
import json
import time
import unittest

from publishlib import mcp, snapshot
from publishlib.canon import sha256
from .records import Folder, product, statement, template
from .support import inproc, tmp, write


class Caps(unittest.TestCase):
    def stored(self, f, name="PRD-0001"):
        return json.loads((f.data / "products" / f"{name}.json").read_text(encoding="utf-8"))

    def test_a_text_of_1000_characters_is_whole_and_1001_is_cut_and_counted(self):
        f = Folder(self)
        found = f.add(product(title="a" * 1000))
        self.assertEqual((len(self.stored(f)["title"]), found["cut"]), (1000, False))
        g = Folder(self)
        found = g.add(product(title="a" * 1001), expect=(3,))
        self.assertEqual((len(self.stored(g)["title"]), found["cut"], found["data"]["more"]), (1000, True, 1))
        self.assertIn("cut: title is longer than 1000 characters", found["notes"])
        h = Folder(self)
        h.add(product(title="a" * 10 ** 6), expect=(3,))
        self.assertEqual(len(self.stored(h)["title"]), 1000)

    def test_a_statement_text_a_section_name_and_a_basis_entry_are_held_to_their_caps(self):
        f = Folder(self)
        f.add(product(sections=[{"name": "n" * 500, "statements": [statement("fact", "t" * 3000, basis=["a" * 64 + "#" + "x" * 3000])]}]),
              expect=(3,))
        got = self.stored(f)
        self.assertEqual(len(got["sections"][0]["name"]), 200)
        self.assertEqual(len(got["sections"][0]["statements"][0]["text"]), 1000)
        self.assertEqual(len(got["sections"][0]["statements"][0]["basis"][0]), 1000)

    def test_a_fact_with_more_sources_than_the_cap_is_refused_and_never_judged_on_the_kept_ones(self):
        many = [statement("fact", "t", basis=[f"hunt:H-{k}" for k in range(30)])]
        found = Folder(self).add(product(sections=[{"name": "S", "statements": many}]), expect=(1,))
        self.assertIn("30 basis entries in a statement where 20 are read", " ".join(found["error"]["problems"]))
        # a stored file edited by hand to hold more: the check withholds, whatever markings are given
        f = Folder(self)
        f.base()
        path = f.data / "products" / "PRD-0001.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["sections"][0]["statements"][0]["kind"] = "fact"
        record["sections"][0]["statements"][0]["basis"] = [f"hunt:H-{k}" for k in range(30)]
        path.write_text(json.dumps(record), encoding="utf-8")
        marks = [x for k in range(20) for x in ("--marking", f"hunt:H-{k}=TLP:GREEN")]
        code, found, _ = f.run("check", "PRD-0001", *marks)
        self.assertEqual(found["data"]["releasable"], "no")
        self.assertTrue(any("cannot be judged" in r for r in found["data"]["reasons"]), found["data"]["reasons"])

    def test_the_counted_caps(self):
        f = Folder(self)
        f.add(product(sections=[{"name": "S", "statements": [statement("fact", "t")] * 100}] * 50))
        got = self.stored(f)
        self.assertEqual((len(got["sections"]), len(got["sections"][0]["statements"])), (50, 100))
        found = Folder(self).add(product(sections=[{"name": "S", "statements": [statement("fact", "t")] * 101}] * 51), expect=(1,))
        self.assertIn("101 statements in a section where 100 are read", " ".join(found["error"]["problems"]))

    def test_gap_notes_are_at_most_20(self):
        f = Folder(self)
        f.add({"schema": "publish-product/1", "sections": [{"statements": [{} for _ in range(60)]}]}, expect=(0, 3))
        self.assertLessEqual(len(self.stored(f)["gap_notes"]), 20)

    def test_a_file_over_a_mebibyte_is_left_out_and_named(self):
        f = Folder(self)
        big = write(f.inbox, "big.json", b'{"schema": "publish-product/1", "title": "' + b"a" * (1 << 20) + b'"}')
        code, found, _ = f.run("add", big, f.file(template()), "--date", "2026-01-05")
        self.assertEqual((code, found["data"]["stored"], found["data"]["unreadable"]), (3, 1, 1))
        self.assertTrue(any("larger than" in n for n in found["notes"]))

    def test_a_snapshot_of_more_than_20000_items_is_cut_and_counted(self):
        f = Folder(self)
        items = [{"id": f"HNT-{i:05d}", "sha256": "a" * 64} for i in range(20_001)]
        doc = {"schema": "library-catalogue/1", "library": "hunt", "version": "1", "items": items, "vocab": {}}
        doc["content_sha256"] = sha256(doc)
        path = write(f.inbox, "hunt.json", doc)
        f.add(template(), product())
        code, found, _ = f.run("get", "PRD-0001", "--catalogue", path)
        self.assertEqual(code, 3)
        self.assertTrue(any(n.startswith("cut: ") and "item IDs were not read" in n for n in found["notes"]))
        self.assertEqual(snapshot.read(str(path)).cut, 1)

    def test_the_time_of_the_widest_cases(self):
        f = Folder(self)
        wide = product(sections=[{"name": f"S{i}", "statements": [statement("fact", f"t{i}-{j}", basis=["hunt:H-%d" % k for k in range(20)])
                                                                  for j in range(20)]} for i in range(50)])
        start = time.monotonic()
        f.add(template(), wide)
        f.approve("PRD-0001")
        f.run("check", "PRD-0001")
        f.run("render", "PRD-0001")
        f.run("get", "PRD-0001")
        self.assertLess(time.monotonic() - start, 30)


class McpCaps(unittest.TestCase):
    def test_the_text_of_a_tool_is_cut_at_60000_and_the_message_at_a_million_bytes(self):
        f = Folder(self)
        f.add(template(), product(sections=[{"name": "S", "statements": [statement("fact", "t" * 900, basis=["hunt:H-%d" % k for k in range(10)])
                                                                         for _ in range(100)]}] * 4))
        server = mcp.Server(str(f.data))
        line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "publish_render", "arguments": {"id": "PRD-0001"}}})
        result = server.answer(line.encode())["result"]
        self.assertLessEqual(len(result["content"][0]["text"]), mcp.TEXT_CAP)
        source = io.BytesIO(b"x" * (mcp.MESSAGE_CAP + 10) + b"\n" + (json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n").encode())
        sink = io.BytesIO()
        mcp.serve_loop(server, source, sink)
        replies = [json.loads(x) for x in sink.getvalue().decode().splitlines()]
        self.assertEqual(replies[0]["error"]["code"], mcp.INVALID_REQUEST)
        self.assertIn("tools", replies[1]["result"])


if __name__ == "__main__":
    unittest.main()
