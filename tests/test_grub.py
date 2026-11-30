# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""Tests for the grub plugin. Standard library only: python3 -m unittest discover -s tests -v

A fake grub-script-check is used so these run anywhere. RealScriptCheck runs
the fixtures through the real grub-script-check when it is installed.
"""

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from minaki.plugins.grub import checks as core, cli  # noqa: E402
from support import own_dist  # noqa: E402
import minaki.cli  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def fixture(name):
    return os.path.join(FIX, name)


def slurp(path, mode="rb"):
    with open(path, mode) as f:
        return f.read()


def fake_tool(dirpath, rc=0, msg=""):
    path = os.path.join(dirpath, "fake-grub-script-check")
    with open(path, "w") as f:
        f.write("#!/bin/sh\ncat >/dev/null\n%sexit %d\n" % ("echo '%s' >&2\n" % msg if msg else "", rc))
    os.chmod(path, 0o755)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="minaki-test-")
        self.root = os.path.join(self.tmp, "root")
        os.makedirs(os.path.join(self.root, "boot", "grub"))
        os.makedirs(os.path.join(self.root, "proc"))
        self.state = os.path.join(self.tmp, "state")
        self.ok_tool = fake_tool(self.tmp)
        self.cfg = os.path.join(self.root, "boot", "grub", "grub.cfg")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def use(self, name):
        shutil.copyfile(fixture(name), self.cfg)

    def run_check(self, tool=None, **kw):
        return core.check(root=self.root, state_dir=self.state,
                          script_check=tool or self.ok_tool, **kw)

    def statuses(self, r):
        return {c["name"]: c["status"] for c in r["checks"]}

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(args) + ["--root", self.root, "--state-dir", self.state])
        return code, out.getvalue()


class CheckTests(Base):
    def test_good(self):
        self.use("good-synthetic.cfg")
        r = self.run_check()
        self.assertEqual(r["exit_code"], 0, r)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(set(self.statuses(r).values()), {"pass"})
        self.assertEqual(r["config"]["size"], os.path.getsize(self.cfg))
        self.assertEqual(len(r["config"]["sha256"]), 64)

    def test_hand_written_skips_sections(self):
        self.use("hand-written.cfg")
        r = self.run_check()
        self.assertEqual(r["exit_code"], 0, r)
        self.assertEqual(self.statuses(r)["sections"], "skip")

    def test_empty(self):
        self.use("empty.cfg")
        r = self.run_check(tool=fake_tool(self.tmp, 1, "contains no commands"))
        self.assertEqual(r["exit_code"], 1)
        self.assertIn("size", r["failed"])
        self.assertIn("menuentry", r["failed"])
        self.assertIn("grub-script-check", r["failed"])

    def test_one_byte_passes_size_default(self):
        with open(self.cfg, "w") as f:
            f.write("\n")
        r = self.run_check()
        self.assertEqual(self.statuses(r)["size"], "pass")
        self.assertIn("menuentry", r["failed"])

    def test_below_min_size(self):
        self.use("good-synthetic.cfg")
        r = self.run_check(min_size=10 ** 6)
        self.assertEqual(r["failed"], ["size"])

    def test_no_menuentry(self):
        self.use("no-menuentry.cfg")
        r = self.run_check()
        self.assertEqual(r["exit_code"], 1)
        self.assertIn("menuentry", r["failed"])

    def test_menuentry_in_comment_not_counted(self):
        with open(self.cfg, "w") as f:
            f.write("# menuentry 'x' {\n" + "set a=b\n" * 300)
        self.assertIn("menuentry", self.run_check()["failed"])

    def test_truncated_clean_line_caught_by_sections(self):
        # grub-script-check alone passes this file (see RealScriptCheck)
        self.use("truncated-clean-line.cfg")
        r = self.run_check()
        self.assertEqual(r["exit_code"], 1)
        self.assertEqual(r["failed"], ["sections"])
        detail = [c for c in r["checks"] if c["name"] == "sections"][0]["detail"]
        self.assertIn("10_linux", detail)

    def test_truncated_mid_block(self):
        self.use("truncated-mid-block.cfg")
        r = self.run_check(tool=fake_tool(self.tmp, 1, "Syntax error at line 140"))
        self.assertEqual(r["exit_code"], 1)
        self.assertIn("sections", r["failed"])
        self.assertIn("grub-script-check", r["failed"])

    def test_syntax_error_reported(self):
        self.use("syntax-error.cfg")
        r = self.run_check(tool=fake_tool(self.tmp, 1, "Syntax error at line 151"))
        self.assertEqual(r["failed"], ["grub-script-check"])
        c = [c for c in r["checks"] if c["name"] == "grub-script-check"][0]
        self.assertIn("Syntax error at line 151", c["detail"])

    def test_nul_filled(self):
        self.use("nul-filled.cfg")
        r = self.run_check()
        self.assertIn("no-nul-bytes", r["failed"])
        self.assertIn("menuentry", r["failed"])

    def test_header_only_generated_file_fails_sections(self):
        g = slurp(fixture("good-synthetic.cfg"), "r")
        with open(self.cfg, "w") as f:
            f.write(g[: g.index("### BEGIN")] + "set a=b\n" * 200)
        self.assertIn("sections", self.run_check()["failed"])

    def test_unbalanced_end(self):
        with open(self.cfg, "w") as f:
            f.write(slurp(fixture("good-synthetic.cfg"), "r") + "### END /etc/grub.d/99_x ###\n")
        self.assertEqual(self.run_check()["failed"], ["sections"])

    def test_script_check_gets_exact_bytes_on_stdin(self):
        self.use("good-synthetic.cfg")
        got = os.path.join(self.tmp, "stdin-copy")
        tool = os.path.join(self.tmp, "capture")
        with open(tool, "w") as f:
            f.write("#!/bin/sh\ncat > '%s'\n" % got)
        os.chmod(tool, 0o755)
        self.assertEqual(self.run_check(tool=tool)["exit_code"], 0)
        with open(got, "rb") as a, open(self.cfg, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_script_check_missing_is_tool_error(self):
        self.use("good-synthetic.cfg")
        r = self.run_check(tool=os.path.join(self.tmp, "nope"))
        self.assertEqual(r["exit_code"], 2)
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["errors"], ["grub-script-check"])

    def test_definite_failure_beats_tool_error(self):
        self.use("empty.cfg")
        r = self.run_check(tool=os.path.join(self.tmp, "nope"))
        self.assertEqual(r["exit_code"], 1)

    def test_missing_cfg_with_grub_installed_fails(self):
        r = self.run_check()
        self.assertEqual(r["exit_code"], 1)
        self.assertEqual(r["failed"], ["exists"])

    def test_systemd_boot_not_applicable(self):
        shutil.rmtree(os.path.join(self.root, "boot", "grub"))
        os.makedirs(os.path.join(self.root, "boot", "efi", "loader"))
        open(os.path.join(self.root, "boot", "efi", "loader", "loader.conf"), "w").close()
        r = self.run_check()
        self.assertEqual(r["status"], "not_applicable")
        self.assertEqual(r["exit_code"], 2)
        self.assertIn("systemd-boot", r["detail"])

    def test_systemd_boot_wins_over_leftover_grub_dir(self):
        os.makedirs(os.path.join(self.root, "boot", "efi", "EFI", "systemd"))
        open(os.path.join(self.root, "boot", "efi", "EFI", "systemd", "systemd-bootx64.efi"), "w").close()
        self.assertEqual(self.run_check()["status"], "not_applicable")

    def test_no_grub_at_all_not_applicable(self):
        shutil.rmtree(os.path.join(self.root, "boot", "grub"))
        r = self.run_check()
        self.assertEqual(r["status"], "not_applicable")
        self.assertIn("no GRUB", r["detail"])

    def test_directory_instead_of_file(self):
        os.makedirs(self.cfg)
        r = self.run_check()
        self.assertEqual(r["exit_code"], 1)

    @unittest.skipIf(os.geteuid() == 0, "root can read anything")
    def test_unreadable_is_tool_error(self):
        self.use("good-synthetic.cfg")
        os.chmod(self.cfg, 0)
        r = self.run_check()
        self.assertEqual(r["exit_code"], 2)
        self.assertIn("run as root", r["checks"][0]["detail"])

    def test_dot_new_warning(self):
        self.use("good-synthetic.cfg")
        open(self.cfg + ".new", "w").close()
        r = self.run_check()
        self.assertEqual(r["exit_code"], 0)
        self.assertTrue(any("grub.cfg.new" in w for w in r["warnings"]))

    def test_running_writers_warning(self):
        self.use("good-synthetic.cfg")
        for pid, argv in (("4242", [b"/bin/sh", b"/usr/sbin/grub-mkconfig", b"-o", b"/boot/grub/grub.cfg"]),
                          ("4343", [b"/bin/sh", b"/usr/sbin/update-grub"]),
                          ("4444", [b"/usr/bin/vim", b"notes.txt"])):
            os.makedirs(os.path.join(self.root, "proc", pid))
            with open(os.path.join(self.root, "proc", pid, "cmdline"), "wb") as f:
                f.write(b"\0".join(argv) + b"\0")
        r = self.run_check()
        self.assertEqual([w["pid"] for w in r["writers"]], [4242, 4343])
        self.assertTrue(any("two or more writers" in w for w in r["warnings"]))

    def test_never_writes_outside_state(self):
        self.use("good-synthetic.cfg")
        before = {p: os.stat(os.path.join(dp, p)).st_mtime_ns
                  for dp, _, fs in os.walk(self.root) for p in fs}
        mode = os.stat(self.cfg).st_mode
        core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        after = {p: os.stat(os.path.join(dp, p)).st_mtime_ns
                 for dp, _, fs in os.walk(self.root) for p in fs}
        self.assertEqual(before, after)
        self.assertEqual(mode, os.stat(self.cfg).st_mode)


class PinTests(Base):
    def test_pin_good(self):
        self.use("good-synthetic.cfg")
        r = core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        self.assertTrue(r["pinned"], r)
        last = os.path.join(self.state, core.LAST_NAME)
        with open(last, "rb") as a, open(self.cfg, "rb") as b:
            self.assertEqual(a.read(), b.read())
        self.assertEqual(stat.S_IMODE(os.stat(last).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.state).st_mode), 0o700)
        meta = json.loads(slurp(os.path.join(self.state, core.META_NAME), "r"))
        self.assertEqual(meta["sha256"], r["config"]["sha256"])
        self.assertEqual(r["last_good"]["path"], last)
        self.assertFalse([f for f in os.listdir(self.state) if f.startswith(".")])

    def test_pin_unchanged(self):
        self.use("good-synthetic.cfg")
        core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        r = core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        self.assertEqual(r["exit_code"], 0)
        self.assertFalse(r["pinned"])
        self.assertTrue(r["unchanged"])

    def test_pin_refuses_bad_and_keeps_last_good(self):
        self.use("good-synthetic.cfg")
        core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        good = slurp(os.path.join(self.state, core.LAST_NAME))
        self.use("truncated-clean-line.cfg")
        r = core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        self.assertEqual(r["exit_code"], 1)
        self.assertFalse(r["pinned"])
        self.assertEqual(slurp(os.path.join(self.state, core.LAST_NAME)), good)
        self.assertEqual(r["last_good"]["path"], os.path.join(self.state, core.LAST_NAME))
        self.assertFalse(r["last_good"]["matches_current"])

    def test_pin_refuses_when_tool_missing(self):
        self.use("good-synthetic.cfg")
        r = core.pin(root=self.root, state_dir=self.state, script_check="/nonexistent")
        self.assertEqual(r["exit_code"], 2)
        self.assertFalse(os.path.exists(self.state))

    def test_pin_refuses_state_under_boot(self):
        self.use("good-synthetic.cfg")
        bad = os.path.join(self.root, "boot", "minaki")
        r = core.pin(root=self.root, state_dir=bad, script_check=self.ok_tool)
        self.assertEqual(r["exit_code"], 2)
        self.assertFalse(os.path.exists(bad))

    def test_pin_refuses_symlinked_state(self):
        self.use("good-synthetic.cfg")
        os.symlink(os.path.join(self.root, "boot"), self.state)
        r = core.pin(root=self.root, state_dir=self.state, script_check=self.ok_tool)
        self.assertEqual(r["exit_code"], 2)
        self.assertFalse(os.path.exists(os.path.join(self.root, "boot", core.LAST_NAME)))

    @unittest.skipIf(os.geteuid() == 0, "root can write anything")
    def test_pin_unwritable_state_is_tool_error(self):
        self.use("good-synthetic.cfg")
        ro = os.path.join(self.tmp, "ro")
        os.makedirs(ro)
        os.chmod(ro, 0o500)
        r = core.pin(root=self.root, state_dir=os.path.join(ro, "s"), script_check=self.ok_tool)
        self.assertEqual(r["exit_code"], 2)
        self.assertIn("pin needs root", r["pin_detail"])


class CliTests(Base):
    def test_check_text_ok(self):
        self.use("good-synthetic.cfg")
        code, out = self.cli("check", "--grub-script-check", self.ok_tool)
        self.assertEqual(code, 0)
        self.assertIn("Result: OK (exit 0)", out)

    def test_check_text_failed_shows_last_good(self):
        self.use("good-synthetic.cfg")
        self.cli("pin", "--grub-script-check", self.ok_tool)
        self.use("empty.cfg")
        code, out = self.cli("check", "--grub-script-check", self.ok_tool)
        self.assertEqual(code, 1)
        self.assertIn("Result: FAILED: size, menuentry", out)
        self.assertIn("Last good copy: " + os.path.join(self.state, core.LAST_NAME), out)

    def test_check_text_failed_no_last_good(self):
        self.use("empty.cfg")
        code, out = self.cli("check", "--grub-script-check", self.ok_tool)
        self.assertIn("Last good copy: none", out)

    def test_json_both_commands(self):
        self.use("good-synthetic.cfg")
        for cmd in ("check", "pin"):
            code, out = self.cli(cmd, "--json", "--grub-script-check", self.ok_tool)
            d = json.loads(out)
            self.assertEqual(d["command"], cmd)
            self.assertEqual(d["exit_code"], code)
            for key in ("tool", "version", "status", "config", "checks", "warnings", "failed",
                        "errors", "last_good", "writers"):
                self.assertIn(key, d)
        self.assertTrue(d["pinned"])

    def test_json_not_applicable(self):
        shutil.rmtree(os.path.join(self.root, "boot", "grub"))
        code, out = self.cli("check", "--json", "--grub-script-check", self.ok_tool)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["status"], "not_applicable")

    def test_through_minaki_command(self):
        """minaki grub check, found via the entry point, in a fresh interpreter."""
        self.use("good-synthetic.cfg")
        dist = own_dist(self.tmp)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "src"), dist]))
        p = subprocess.run([sys.executable, "-m", "minaki", "grub", "check", "--json", "--root", self.root,
                            "--state-dir", self.state, "--grub-script-check", self.ok_tool],
                           stdout=subprocess.PIPE, env=env)
        self.assertEqual(p.returncode, 0)
        d = json.loads(p.stdout.decode())
        self.assertEqual((d["tool"], d["plugin"], d["status"]), ("minaki", "grub", "ok"))

    def test_default_state_dir(self):
        self.assertEqual(core.DEFAULT_STATE_DIR, "/var/lib/minaki")
        self.assertEqual(core.LAST_NAME, "grub.cfg.last")


REAL = core.find_script_check()


@unittest.skipUnless(REAL, "grub-script-check not installed")
class RealScriptCheck(Base):
    """The fixtures behave as claimed against the real tool."""

    def real(self, name):
        self.use(name)
        r = core.check(root=self.root, state_dir=self.state, script_check=REAL)
        return r, self.statuses(r)["grub-script-check"]

    def test_good_passes(self):
        r, s = self.real("good-synthetic.cfg")
        self.assertEqual((r["exit_code"], s), (0, "pass"))

    def test_truncated_clean_line_passes_script_check_but_fails_overall(self):
        r, s = self.real("truncated-clean-line.cfg")
        self.assertEqual(s, "pass")
        self.assertEqual(r["failed"], ["sections"])

    def test_broken_fixtures_fail_script_check(self):
        for name in ("syntax-error.cfg", "truncated-mid-block.cfg", "empty.cfg", "nul-filled.cfg"):
            r, s = self.real(name)
            self.assertEqual((r["exit_code"], s), (1, "fail"), name)


if __name__ == "__main__":
    unittest.main()
