# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""The plugin slot.

A plugin is an object registered on the entry-point group ``minaki.plugins``.
The entry-point name is the subcommand (``minaki grub ...``). The object has:

    name: str        the subcommand, same as the entry-point name
    summary: str     one line for ``minaki --help``
    run(argv) -> int everything after ``minaki <name>``; returns the exit code

Exit codes: 0 ok, 1 the thing checked is bad, 2 could not check (bad usage,
a missing tool, not applicable).

Plugins do not share a config file, a daemon or a network client. Third parties
can publish a package that depends on ``minaki`` and registers on the same
group. Nothing here downloads, installs or updates plugins.
"""

import sys
from typing import List, NamedTuple, Optional

try:  # Python 3.8+
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

if sys.version_info >= (3, 8):
    from importlib import metadata as _metadata
else:  # pragma: no cover
    _metadata = None

from .sdk import API_VERSION, ENTRY_POINT_GROUP

GROUP = ENTRY_POINT_GROUP
OWN_DIST = "minaki"


class Plugin(Protocol):
    name: str
    summary: str

    def run(self, argv: List[str]) -> int:
        ...


class Found(NamedTuple):
    name: str           # entry-point name = subcommand
    value: str          # "module:attr"
    dist: str           # distribution that registered it
    entry_point: object
    conflict: Optional[str]  # another registration of the same name that lost


def _dist_name(dist):
    try:
        return dist.metadata["Name"] or "?"
    except Exception:
        return "?"


def discover():
    """Every plugin registered on GROUP, by name. Loads nothing.

    Walks distributions directly (works the same on Python 3.8 to 3.14). If two
    distributions register the same name, the one in the minaki package wins and
    the other is reported as a conflict.
    """
    found = {}
    for dist in _metadata.distributions():
        try:
            eps = dist.entry_points
        except Exception:
            continue
        dname = _dist_name(dist)
        for ep in eps:
            if ep.group != GROUP:
                continue
            prev = found.get(ep.name)
            if prev is None:
                found[ep.name] = Found(ep.name, ep.value, dname, ep, None)
            elif prev.value == ep.value:
                continue  # the same package seen twice on sys.path
            elif dname == OWN_DIST and prev.dist != OWN_DIST:
                found[ep.name] = Found(ep.name, ep.value, dname, ep, "%s (%s)" % (prev.value, prev.dist))
            else:
                found[ep.name] = prev._replace(conflict="%s (%s)" % (ep.value, dname))
    return [found[k] for k in sorted(found)]


def load(found):
    """Load one plugin and check it has the slot's shape. Raises on anything wrong."""
    obj = found.entry_point.load()
    for attr in ("name", "summary", "run"):
        if not hasattr(obj, attr):
            raise TypeError("%s has no %r" % (found.value, attr))
    if not callable(obj.run):
        raise TypeError("%s.run is not callable" % found.value)
    if obj.name != found.name:
        raise TypeError("%s says its name is %r but is registered as %r" % (found.value, obj.name, found.name))
    wants = getattr(obj, "api_version", 1)
    if not isinstance(wants, int) or wants > API_VERSION:
        raise TypeError("%s needs plugin API %r; this minaki has API %d (upgrade minaki)"
                        % (found.value, wants, API_VERSION))
    return obj
