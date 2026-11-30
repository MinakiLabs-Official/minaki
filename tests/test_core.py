# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""Tests for the minaki command and the plugin slot."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import minaki  # noqa: E402
from minaki import cli, plugin, sdk  # noqa: E402
from support import make_dist, own_dist  # noqa: E402

THIRD_PARTY = '''
class P:
    name = "hello"
    summary = "says hello"
    def run(self, argv):
        print("hello " + " ".join(argv))
        return 1 if "--fail" in argv else 0
plugin = P()

class Wrong:
    name = "other"
    summary = "registered under the wrong name"
    def run(self, argv):
        return 0
wrong = Wrong()

class NoRun:
    name = "norun"
    summary = "no run method"
norun = NoRun()

class Boom:
    name = "boom"
    summary = "raises"
    def run(self, argv):
        raise RuntimeError("kaboom")
boom = Boom()

class Future:
    name = "future"
    summary = "needs a newer API"
    api_version = 99
    def run(self, argv):
        return 0
future = Future()

class Usage:
    name = "usage"
    summary = "argparse error"
    def run(self, argv):
        import argparse
        argparse.ArgumentParser(prog="minaki usage").parse_args(argv)
        return 0
usage = Usage()
'''


class Slot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="minaki-core-")
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            sys.path.remove(p)
        sys.modules.pop("thirdparty_minaki_hello", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add(self, path):
        sys.path.insert(0, path)
        self.paths.append(path)

    def install_own(self):
        self.add(own_dist(self.tmp))

    def install_third_party(self, entries):
        root = make_dist(self.tmp, "minaki-hello", entries)
        with open(os.path.join(root, "thirdparty_minaki_hello.py"), "w") as f:
            f.write(THIRD_PARTY)
        self.add(root)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class DiscoveryTests(Slot):
    def test_grub_found_through_entry_point(self):
        self.install_own()
        names = {p.name: p for p in plugin.discover()}
        self.assertIn("grub", names)
        self.assertEqual(names["grub"].dist, "minaki")
        obj = plugin.load(names["grub"])
        self.assertEqual(obj.name, "grub")
        self.assertTrue(obj.summary)

    def test_core_never_imports_a_plugin_by_name(self):
        for mod in ("cli.py", "plugin.py", "__init__.py", "__main__.py"):
            with open(os.path.join(HERE, "..", "src", "minaki", mod)) as f:
                src = f.read()
            self.assertNotIn("plugins.grub", src, mod)
            self.assertNotIn("from .plugins", src, mod)

    def test_nothing_installed(self):
        code, out, _ = self.run_cli("--help")
        if not [p for p in plugin.discover() if p.name == "grub"]:
            self.assertIn("(none installed)", out)
        self.assertEqual(code, 0)

    def test_third_party_plugin_runs(self):
        self.install_own()
        self.install_third_party({"hello": "thirdparty_minaki_hello:plugin"})
        code, out, _ = self.run_cli("hello", "a", "--b")
        self.assertEqual((code, out), (0, "hello a --b\n"))
        code, _, _ = self.run_cli("hello", "--fail")
        self.assertEqual(code, 1)
        code, out, _ = self.run_cli("--help")
        self.assertIn("hello", out)
        self.assertIn("[from minaki-hello]", out)
        self.assertIn("grub", out)

    def test_own_plugin_wins_a_name_clash(self):
        self.install_third_party({"grub": "thirdparty_minaki_hello:plugin"})
        self.install_own()
        grub = [p for p in plugin.discover() if p.name == "grub"][0]
        self.assertEqual(grub.dist, "minaki")
        self.assertIn("minaki-hello", grub.conflict)

    def test_broken_plugins_do_not_break_help(self):
        self.install_own()
        self.install_third_party({"misnamed": "thirdparty_minaki_hello:wrong",
                                  "norun": "thirdparty_minaki_hello:norun",
                                  "missing": "no_such_module_xyz:plugin"})
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("grub", out)
        self.assertEqual(out.count("(cannot load"), 3)
        for name in ("misnamed", "norun", "missing"):
            code, _, err = self.run_cli(name)
            self.assertEqual(code, 2, name)
            self.assertIn("cannot load", err)


class CommandTests(Slot):
    def test_version(self):
        code, out, _ = self.run_cli("--version")
        self.assertEqual((code, out), (0, "minaki %s\n" % minaki.__version__))

    def test_help_lists_grub(self):
        self.install_own()
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("usage: minaki", out)
        self.assertRegex(out, r"\n  grub +Read-only GRUB check")

    def test_bad_usage_is_2(self):
        self.install_own()
        self.assertEqual(self.run_cli()[0], 2)
        self.assertEqual(self.run_cli("--bogus")[0], 2)
        code, _, err = self.run_cli("nope")
        self.assertEqual(code, 2)
        self.assertIn("unknown command", err)

    def test_everything_after_the_command_goes_to_the_plugin(self):
        self.install_own()
        self.install_third_party({"hello": "thirdparty_minaki_hello:plugin"})
        code, out, _ = self.run_cli("hello", "--help", "--version", "x")
        self.assertEqual(out, "hello --help --version x\n")

    def test_plugin_usage_error_and_crash_are_2(self):
        self.install_third_party({"usage": "thirdparty_minaki_hello:usage",
                                  "boom": "thirdparty_minaki_hello:boom"})
        self.assertEqual(self.run_cli("usage", "--nope")[0], 2)
        code, _, err = self.run_cli("boom")
        self.assertEqual(code, 2)
        self.assertIn("internal error", err)

    def test_grub_usage_errors_are_2(self):
        self.install_own()
        self.assertEqual(self.run_cli("grub")[0], 2)
        self.assertEqual(self.run_cli("grub", "frobnicate")[0], 2)
        self.assertEqual(self.run_cli("grub", "check", "--bogus")[0], 2)
        self.assertEqual(self.run_cli("grub", "--help")[0], 0)


EXAMPLE = os.path.join(HERE, "..", "examples", "minaki-hello")


class SdkTests(Slot):
    def install_example(self):
        """The template plugin, registered from its own pyproject.toml."""
        with open(os.path.join(EXAMPLE, "pyproject.toml")) as f:
            line = [l for l in f.read().splitlines() if l.startswith("hello = ")][0]
        self.add(make_dist(self.tmp, "minaki-hello", {"hello": line.split("=", 1)[1].strip().strip('"')}))
        self.add(os.path.join(EXAMPLE, "src"))

    def tearDown(self):
        sys.modules.pop("minaki_hello", None)
        super().tearDown()

    def test_constants(self):
        self.assertEqual((sdk.EXIT_OK, sdk.EXIT_FAILED, sdk.EXIT_CANNOT_CHECK), (0, 1, 2))
        self.assertEqual(sdk.ENTRY_POINT_GROUP, plugin.GROUP)
        self.assertEqual(sdk.API_VERSION, 1)

    def test_example_plugin_through_minaki(self):
        self.install_own()
        self.install_example()
        self.assertEqual(self.run_cli("hello", "you"), (0, "hello, you\n", ""))
        code, out, _ = self.run_cli("hello", "--json")
        self.assertEqual(json.loads(out), {"greeting": "hello, world"})
        self.assertEqual(self.run_cli("hello", "--bogus")[0], 2)
        code, out, _ = self.run_cli("hello", "--help")
        self.assertEqual(code, 0)
        self.assertIn("usage: minaki hello", out)

    def test_example_own_tests(self):
        self.add(os.path.join(EXAMPLE, "src"))
        tests = os.path.join(EXAMPLE, "tests")
        suite = unittest.defaultTestLoader.discover(tests, top_level_dir=tests)
        if tests in sys.path:
            sys.path.remove(tests)
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertTrue(result.wasSuccessful() and result.testsRun == 2, result.errors + result.failures)

    def test_newer_api_refused(self):
        self.install_third_party({"future": "thirdparty_minaki_hello:future"})
        code, _, err = self.run_cli("future")
        self.assertEqual(code, 2)
        self.assertIn("upgrade minaki", err)

    def test_plugins_listing(self):
        self.install_own()
        self.install_example()
        code, out, _ = self.run_cli("--plugins", "--json")
        self.assertEqual(code, 0)
        d = json.loads(out)
        names = {p["name"]: p for p in d["plugins"]}
        self.assertEqual(names["grub"]["status"], "ok")
        self.assertEqual(names["hello"]["distribution"], "minaki-hello")
        self.assertEqual(d["api_version"], 1)
        self.install_third_party({"future": "thirdparty_minaki_hello:future"})
        code, out, _ = self.run_cli("--plugins")
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)
        self.assertEqual(self.run_cli("--plugins", "--nope")[0], 2)

    def test_grub_uses_sdk_base(self):
        self.install_own()
        grub = plugin.load([p for p in plugin.discover() if p.name == "grub"][0])
        self.assertIsInstance(grub, sdk.Plugin)
        self.assertEqual(grub.api_version, sdk.API_VERSION)


if __name__ == "__main__":
    unittest.main()
