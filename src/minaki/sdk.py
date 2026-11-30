# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""The minaki plugin SDK: the small, stable surface plugins build on.

Everything a plugin needs is here; nothing else in ``minaki`` is public API.

    from minaki import sdk

    class Hello(sdk.Plugin):
        name = "hello"
        summary = "Say hello"

        def run(self, argv):
            p = sdk.argument_parser(self, description="Say hello.")
            sdk.add_json_flag(p)
            args = p.parse_args(argv)
            result = {"greeting": "hello"}
            if args.json:
                sdk.print_json(result)
            else:
                print(result["greeting"])
            return sdk.EXIT_OK

    plugin = Hello()

Register it in your package's pyproject.toml:

    [project.entry-points."minaki.plugins"]
    hello = "minaki_hello:plugin"

Contract (API version 1):
  - ``name``: the subcommand, the same as the entry-point name.
  - ``summary``: one line for ``minaki --help``.
  - ``run(argv) -> int``: argv is everything after ``minaki <name>``.
  - optional ``api_version``: the SDK version the plugin was written for
    (default 1). minaki refuses a plugin that needs a newer API than it has.
  - exit codes: 0 ok, 1 the thing checked is bad, 2 could not check (bad
    usage, a missing tool, not applicable).
"""

import argparse
import json
import sys
from typing import List

API_VERSION = 1
"""The plugin API this minaki provides. Raised only for changes that break plugins."""

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CANNOT_CHECK = 2

ENTRY_POINT_GROUP = "minaki.plugins"


class Plugin:
    """Optional base class. Any object with name, summary and run() works."""

    name = ""
    summary = ""
    api_version = API_VERSION

    def run(self, argv: List[str]) -> int:
        raise NotImplementedError


def argument_parser(plugin, **kwargs):
    """An argparse parser named ``minaki <name>``; usage errors exit 2."""
    kwargs.setdefault("prog", "minaki " + plugin.name)
    kwargs.setdefault("description", plugin.summary)
    return argparse.ArgumentParser(**kwargs)


def add_json_flag(parser):
    """The standard --json flag: print one JSON object instead of text."""
    parser.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    return parser


def print_json(obj, out=None):
    """Print one JSON object the way every minaki command does (sorted, indented)."""
    out = out or sys.stdout
    out.write(json.dumps(obj, indent=2, sort_keys=True) + "\n")
