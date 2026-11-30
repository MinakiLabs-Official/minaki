import contextlib
import io
import json
import unittest

from minaki_hello import plugin


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = plugin.run(list(argv))
    return code, out.getvalue()


class HelloTests(unittest.TestCase):
    def test_text(self):
        self.assertEqual(run("there"), (0, "hello, there\n"))

    def test_json(self):
        code, out = run("--json")
        self.assertEqual((code, json.loads(out)), (0, {"greeting": "hello, world"}))


if __name__ == "__main__":
    unittest.main()
