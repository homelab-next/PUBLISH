"""The read-only MCP server: seven tools, none records anything or takes a person's name; no input makes it crash."""
import io
import json
import os
import subprocess
import sys
import unittest

from publishlib import mcp
from .records import MARKS, Folder
from .support import REPO

NAMES = ["publish_check", "publish_describe", "publish_find", "publish_gaps", "publish_get", "publish_list", "publish_render"]


def call(server, name, arguments=None, number=3):
    line = json.dumps({"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}})
    return server.answer(line.encode())["result"]


class Tools(unittest.TestCase):
    def setUp(self):
        self.folder = Folder(self).base()
        self.server = mcp.Server(str(self.folder.data))

    def test_the_tools_are_the_seven_and_all_read_only(self):
        reply = self.server.answer(b'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}')
        tools = reply["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], NAMES)
        for tool in tools:
            self.assertEqual(tool["annotations"], {"readOnlyHint": True, "openWorldHint": False})
            for forbidden in ("by", "name", "person", "reason", "date", "data", "context", "approve", "decision"):
                self.assertNotIn(forbidden, tool["inputSchema"]["properties"])
        self.assertFalse(any(word in t["name"] for t in tools for word in ("add", "approve", "reject", "record", "decide")))

    def test_get_list_find_gaps_check_render(self):
        got = call(self.server, "publish_get", {"id": "PRD-0001"})
        self.assertIs(got["isError"], False)
        self.assertEqual(got["structuredContent"]["data"]["state"], "approved-stated")
        self.assertEqual(call(self.server, "publish_list", {"kind": "product"})["structuredContent"]["data"]["total"], 1)
        self.assertEqual(call(self.server, "publish_find", {"query": "weekly"})["structuredContent"]["data"]["total"], 1)
        self.assertIn("items", call(self.server, "publish_gaps")["structuredContent"]["data"])
        found = call(self.server, "publish_check", {"id": "PRD-0001", "markings": MARKS[1::2]})
        self.assertEqual(found["structuredContent"]["data"]["releasable"], "yes")
        self.assertEqual(found["structuredContent"]["command"], "check")
        found = call(self.server, "publish_render", {"id": "PRD-0001", "format": "text", "markings": MARKS[1::2]})
        self.assertTrue(found["content"][0]["text"].startswith("TLP:AMBER\n"))
        found = call(self.server, "publish_render", {"id": "PRD-0001"})
        self.assertEqual(found["content"][0]["text"].split("\n")[1][:16], "NOT RELEASABLE: ")

    def test_bad_arguments_are_errors_not_crashes(self):
        for name, args in (("publish_get", {}), ("publish_get", {"id": 5}), ("publish_get", {"id": "x", "by": "me"}),
                           ("publish_check", {"id": "PRD-0001", "markings": "a"}), ("publish_check", {"id": "PRD-0001", "markings": ["x"]}),
                           ("publish_render", {"id": "PRD-0001", "format": "pdf"}), ("publish_list", {"limit": 0}),
                           ("publish_check", {"id": "PRD-9999"}), ("publish_get", {"id": "PRD-0001", "section": "no"})):
            with self.subTest(name=name, args=args):
                result = call(self.server, name, args)
                self.assertIs(result["isError"], True)
                self.assertFalse(result["structuredContent"]["ok"])

    def test_protocol_errors_and_hostile_lines(self):
        for line in (b"not json", b"[]", b'{"jsonrpc":"1.0"}', b'{"jsonrpc":"2.0","id":1,"method":5}',
                     b'{"jsonrpc":"2.0","id":1,"method":"nope"}', b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[]}',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"x"}}', b"\xff\xfe"):
            reply = self.server.answer(line)
            self.assertIn("error", reply)
        self.assertIsNone(self.server.answer(b'{"jsonrpc":"2.0","method":"notifications/initialized"}'))

    def test_the_server_never_writes_the_folder(self):
        before = sorted((str(p), p.stat().st_mtime_ns) for p in self.folder.data.rglob("*"))
        for name in NAMES:
            call(self.server, name, {"id": "PRD-0001"} if name in ("publish_get", "publish_check", "publish_render") else
                 {"query": "x"} if name == "publish_find" else {})
        self.assertEqual(sorted((str(p), p.stat().st_mtime_ns) for p in self.folder.data.rglob("*")), before)

    def test_a_rate_over_600_a_minute_is_refused(self):
        now = [0.0]
        server = mcp.Server(str(self.folder.data), clock=lambda: now[0])
        for _ in range(600):
            self.assertIs(call(server, "publish_describe")["isError"], False)
        self.assertIs(call(server, "publish_describe")["isError"], True)
        now[0] = 61.0
        self.assertIs(call(server, "publish_describe")["isError"], False)

    def test_the_process_speaks_protocol_only(self):
        sent = (json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n").encode()
        done = subprocess.run([sys.executable, "-B", "-m", "publishlib.mcp", "--data", str(self.folder.data)], input=sent,
                              capture_output=True, timeout=120, cwd=REPO,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(len(done.stdout.decode().splitlines()), 1)
        self.assertEqual(json.loads(done.stdout)["id"], 1)


if __name__ == "__main__":
    unittest.main()
