# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""The minaki command: global flags and the subcommand only.

Everything after ``minaki <command>`` is handed to that plugin unchanged.
"""

import sys

from . import __version__
from .plugin import discover, load

EXIT_USAGE = 2

USAGE = "usage: minaki [--version] [--help] COMMAND [ARGS...]"


def _help(out):
    out.write(USAGE + "\n\n")
    out.write("MinakiLabs command-line tools. No network, no background service, no account.\n\n")
    plugins = discover()
    out.write("commands:\n")
    if not plugins:
        out.write("  (none installed)\n")
    width = max([len(p.name) for p in plugins] + [8])
    for p in plugins:
        try:
            summary = load(p).summary
        except Exception as e:  # a broken third-party plugin must not break --help
            summary = "(cannot load %s: %s: %s)" % (p.value, type(e).__name__, e)
        if p.dist != "minaki":
            summary += "  [from %s]" % p.dist
        out.write("  %-*s  %s\n" % (width, p.name, summary))
        if p.conflict:
            out.write("  %-*s  (also registered by %s; not used)\n" % (width, "", p.conflict))
    out.write("\nRun 'minaki COMMAND --help' for a command's options.\n")


def _usage_error(msg):
    sys.stderr.write("minaki: %s\n%s\n" % (msg, USAGE))
    return EXIT_USAGE


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        _help(sys.stderr)
        return EXIT_USAGE
    first = argv[0]
    if first in ("-h", "--help", "help"):
        _help(sys.stdout)
        return 0
    if first in ("-V", "--version"):
        sys.stdout.write("minaki %s\n" % __version__)
        return 0
    if first.startswith("-"):
        return _usage_error("unknown option %s" % first)

    match = [p for p in discover() if p.name == first]
    if not match:
        return _usage_error("unknown command %r (see 'minaki --help')" % first)
    try:
        plugin = load(match[0])
    except Exception as e:
        sys.stderr.write("minaki: cannot load %r from %s: %s: %s\n" % (first, match[0].dist, type(e).__name__, e))
        return EXIT_USAGE
    try:
        code = plugin.run(argv[1:])
    except SystemExit as e:  # argparse inside a plugin
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else EXIT_USAGE)
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        sys.stderr.write("minaki %s: internal error: %s: %s\n" % (first, type(e).__name__, e))
        return EXIT_USAGE
    return code if isinstance(code, int) else EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
