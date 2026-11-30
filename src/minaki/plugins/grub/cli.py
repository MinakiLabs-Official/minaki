# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""minaki grub check | pin [--json]."""

import argparse
import json
import sys

from . import checks as core

_LABEL = {core.PASS: "PASS", core.FAIL: "FAIL", core.SKIP: "SKIP", core.ERROR: "ERROR"}


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    common.add_argument("--config", metavar="PATH",
                        help="GRUB config to check (default %s)" % core.DEFAULT_CONFIG)
    common.add_argument("--min-size", metavar="BYTES", type=int, default=core.DEFAULT_MIN_SIZE,
                        help="smallest size that passes (default %d)" % core.DEFAULT_MIN_SIZE)
    common.add_argument("--state-dir", metavar="DIR",
                        help="where the last-good copy lives (default %s)" % core.DEFAULT_STATE_DIR)
    common.add_argument("--grub-script-check", metavar="PATH", dest="script_check",
                        help="grub-script-check to use (default: found on PATH)")
    common.add_argument("--root", metavar="DIR", default="/",
                        help="check a mounted system image under DIR instead of this system")

    p = argparse.ArgumentParser(
        prog="minaki grub",
        description="Read-only GRUB config check. Never modifies /boot, never runs update-grub.")
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True
    sub.add_parser("check", parents=[common], help="check grub.cfg (exit 0 ok, 1 failed, 2 tool error "
                   "or not applicable)")
    sub.add_parser("pin", parents=[common], help="save grub.cfg as the last-good copy, only if check passes")
    return p


def _human(r, out):
    w = out.write
    w("minaki %s grub %s: %s\n" % (r["version"], r["command"], r["config"]["path"]))
    width = max([len(c["name"]) for c in r["checks"]] + [10])
    for c in r["checks"]:
        w("  %-5s  %-*s  %s\n" % (_LABEL[c["status"]], width, c["name"], c["detail"]))
    for warning in r["warnings"]:
        w("  WARN   %s\n" % warning)

    status = r["status"]
    if status == core.OK:
        w("Result: OK (exit 0)\n")
    elif status == core.NOT_APPLICABLE:
        w("Result: NOT APPLICABLE: %s (exit 2)\n" % r["detail"].split(": ", 1)[-1])
    elif status == core.FAILED:
        w("Result: FAILED: %s (exit 1)\n" % ", ".join(r["failed"]))
    else:
        w("Result: ERROR: %s (exit 2)\n" % (", ".join(r["errors"]) or r.get("pin_detail", "")))

    if r["command"] == "pin":
        w("Pin: %s\n" % r["pin_detail"])

    lg = r.get("last_good")
    if status != core.OK and status != core.NOT_APPLICABLE:
        if lg:
            extra = []
            if lg.get("pinned_at"):
                extra.append("pinned " + lg["pinned_at"])
            if "size" in lg:
                extra.append("%d bytes" % lg["size"])
            if lg.get("sha256"):
                extra.append("sha256 " + lg["sha256"][:16])
            w("Last good copy: %s%s\n" % (lg["path"], " (%s)" % ", ".join(extra) if extra else ""))
        else:
            w("Last good copy: none (run 'minaki grub pin' after a passing check)\n")


def main(argv=None):
    args = _parser().parse_args(argv)
    fn = core.pin if args.command == "pin" else core.check
    try:
        r = fn(config=args.config, min_size=args.min_size, root=args.root,
               state_dir=args.state_dir, script_check=args.script_check)
    except Exception as e:  # never a traceback for a health check; still exit 2
        r = {"tool": "minaki", "plugin": "grub", "version": core.__version__, "command": args.command,
             "status": core.TOOL_ERROR, "exit_code": core.EXIT_ERROR,
             "detail": "internal error: %s: %s" % (type(e).__name__, e)}
        if args.json:
            print(json.dumps(r, indent=2, sort_keys=True))
        else:
            sys.stderr.write("minaki grub: %s\n" % r["detail"])
        return core.EXIT_ERROR
    if args.json:
        print(json.dumps(r, indent=2, sort_keys=True))
    else:
        _human(r, sys.stdout)
    return r["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
