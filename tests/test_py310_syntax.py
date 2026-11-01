"""The bot runs on Python 3.10 (see Dockerfile); tests may run on newer ones.

Python 3.12 allows f-string expressions with backslashes, comments and the
outer quote character (PEP 701).  3.10 does not, and a single such line stops
the whole bot from starting.  This test finds them.
"""

import ast
import os
import re
import unittest


def python_files():
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(root, name)


class Py310Compatible(unittest.TestCase):
    def test_fstring_expressions_are_3_10_safe(self):
        problems = []
        for path in python_files():
            with open(path, encoding="utf8") as fh:
                src = fh.read()
            for node in ast.walk(ast.parse(src)):
                if not isinstance(node, ast.JoinedStr):
                    continue
                seg = ast.get_source_segment(src, node) or ""
                m = re.match(r'^[rRbBuUfF]*("""|\'\'\'|"|\')', seg)
                quote = m.group(1)[0] if m else '"'
                for part in node.values:
                    if not isinstance(part, ast.FormattedValue):
                        continue
                    expr = ast.get_source_segment(src, part.value) or ""
                    if "\\" in expr or quote in expr or "\n" in expr or "#" in expr:
                        problems.append(f"{path}:{node.lineno}: {expr[:60]!r}")
        self.assertEqual(problems, [], "f-string not valid before Python 3.12")

    def test_no_newer_only_features(self):
        banned = ("asyncio.timeout(", "TaskGroup", "tomllib", "datetime.UTC",
                  "itertools.batched", "ExceptionGroup")
        hits = []
        for path in python_files():
            if path.endswith("test_py310_syntax.py"):
                continue
            with open(path, encoding="utf8") as fh:
                src = fh.read()
            hits += [f"{path}: {b}" for b in banned if b in src]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
