# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""Test helpers: fake installed distributions, so plugin discovery runs for real."""

import os


def make_dist(base, dist_name, entries, group="minaki.plugins"):
    """Create <base>/<dist>/<dist_name>-0.1.dist-info with these entry points. Returns the dir for sys.path."""
    root = os.path.join(base, "site-" + dist_name)
    info = os.path.join(root, "%s-0.1.dist-info" % dist_name.replace("-", "_"))
    os.makedirs(info, exist_ok=True)
    with open(os.path.join(info, "METADATA"), "w") as f:
        f.write("Metadata-Version: 2.1\nName: %s\nVersion: 0.1\n" % dist_name)
    with open(os.path.join(info, "entry_points.txt"), "w") as f:
        f.write("[%s]\n" % group)
        for name, value in entries.items():
            f.write("%s = %s\n" % (name, value))
    return root


def own_dist(base):
    """What `pip install minaki` registers, read from pyproject.toml so the two cannot drift."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "pyproject.toml")) as f:
        text = f.read()
    section = text.split('[project.entry-points."minaki.plugins"]', 1)[1].split("\n[", 1)[0]
    entries = {}
    for line in section.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            entries[k.strip()] = v.strip().strip('"')
    return make_dist(base, "minaki", entries)
