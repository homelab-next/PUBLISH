"""The checker shares nothing with the library: it imports the standard library only, no publishlib module, no network or
process library (P32), and nothing is imported out of sight."""
import ast
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINT = os.path.join(ROOT, "publishlib", "lint.py")
NETWORK_OR_PROCESS = ("socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
                      "socketserver", "subprocess", "multiprocessing", "asyncio", "select", "selectors", "ctypes",
                      "webbrowser", "requests")


def imported_roots(tree):
    roots = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots += [(a.name.split(".")[0], 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            roots.append(((node.module or "").split(".")[0], node.level))
    return roots


class Independent(unittest.TestCase):
    def setUp(self):
        with open(LINT, encoding="utf-8") as fh:
            self.tree = ast.parse(fh.read())

    def test_only_the_standard_library_is_imported(self):
        names = imported_roots(self.tree)
        self.assertTrue(names)
        for name, level in names:
            with self.subTest(name):
                self.assertEqual(level, 0, "a relative import")
                self.assertIn(name, sys.stdlib_module_names)
                self.assertNotEqual(name, "publishlib")

    def test_no_network_or_process_library(self):
        for name, _ in imported_roots(self.tree):
            self.assertNotIn(name, NETWORK_OR_PROCESS)

    def test_no_import_is_hidden_in_a_call(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name):
                    self.assertNotIn(fn.id, ("__import__", "exec", "eval", "compile"))
                else:
                    self.assertNotIn(getattr(fn, "attr", ""), ("import_module", "system", "popen", "__import__"))

    def test_it_names_no_other_module_of_the_package(self):
        doc = ast.get_docstring(self.tree, clean=False)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value != doc:
                self.assertNotRegex(node.value, r"\bpublishlib\.(?!lint\b)[a-z_]+")

    def test_it_reads_no_clock(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
                self.assertNotIn((node.value.attr, node.attr), (("datetime", "now"), ("datetime", "utcnow"),
                                                                ("date", "today")))
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "time":
                self.fail("the checker reads the time")

    def test_the_package_init_holds_a_docstring_only(self):
        with open(os.path.join(ROOT, "publishlib", "__init__.py"), encoding="utf-8") as fh:
            body = ast.parse(fh.read()).body
        self.assertTrue(all(isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) for n in body))

    def test_importing_the_checker_pulls_in_no_other_module_of_the_package(self):
        code = ("import sys; import publishlib.lint; "
                "print(sorted(m for m in sys.modules if m.startswith('publishlib') and m != 'publishlib.lint'"
                " and m != 'publishlib'))")
        done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, timeout=60,
                              env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ROOT})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.decode().strip(), "[]", "importing the checker pulled in the library")


if __name__ == "__main__":
    unittest.main()
