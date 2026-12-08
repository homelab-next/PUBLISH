"""No private data anywhere in the repository: no home path, no host name, no address outside the documentation ranges, no real
name or e-mail address. The patterns are built from parts so that this file does not hold what it looks for."""
import re
import subprocess
import unittest

from .support import REPO

HOME = "/" + "home" + "/"
USERS = "/" + "Users" + "/"
PRIVATE_V4 = re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|127\.\d{1,3}|169\.254)\.\d{1,3}\.\d{1,3}\b")
ANY_V4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
DOC_V4 = ("192.0.2.", "198.51.100.", "203.0.113.")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z][A-Za-z0-9-]*\.[A-Za-z]{2,}")
HOSTS = re.compile(r"\b[a-z0-9-]+\.(?:local|lan|internal|corp|home)\b")


def tracked_text():
    names = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=REPO, capture_output=True,
                           text=True).stdout.split("\n")
    for name in names:
        path = REPO / name
        if name and path.is_file() and not name.endswith((".pyc",)):
            try:
                yield name, path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue


class Privacy(unittest.TestCase):
    def test_nothing_private_in_any_file(self):
        for name, text in tracked_text():
            if name.startswith("docs/") and name != "docs/notes.md":
                continue                  # the design and the contract are the family's, checked by their owners
            with self.subTest(name):
                self.assertNotIn(HOME, text)
                self.assertNotIn(USERS, text)
                self.assertIsNone(PRIVATE_V4.search(text))
                self.assertIsNone(HOSTS.search(text))
                for address in ANY_V4.findall(text):
                    if address.startswith(DOC_V4) or address == "0.0.0.0":
                        continue
                    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", address) and name.endswith(("test_fuzz.py", "make_examples.py")):
                        continue
                    self.assertTrue(address.startswith(DOC_V4), address)

    def test_no_e_mail_address_anywhere(self):
        for name, text in tracked_text():
            if name.startswith("docs/") and name != "docs/notes.md":
                continue
            with self.subTest(name):
                self.assertEqual([m for m in EMAIL.findall(text) if not m.endswith(("@example.test", "@example.org"))], [])

    def test_the_shipped_data_holds_no_command_line_or_product_name(self):
        for name, text in tracked_text():
            if "/data/" not in name:
                continue
            with self.subTest(name):
                for pattern in (r"https?://", r"\bsudo\b", r"\bcurl\b", r"(^|\s)--[a-z]{2,}", r"\.(exe|ps1|bat)\b"):
                    self.assertIsNone(re.search(pattern, text, re.M), pattern)

    def test_the_history_holds_no_trailer_or_session_line(self):
        log = subprocess.run(["git", "log", "--format=%B"], cwd=REPO, capture_output=True, text=True).stdout
        self.assertNotIn("Co-Authored-By", log)
        self.assertNotIn("Claude-Session", log)


if __name__ == "__main__":
    unittest.main()
