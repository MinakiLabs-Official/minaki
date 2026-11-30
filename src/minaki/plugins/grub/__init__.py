# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
"""The grub plugin: minaki grub check | pin.

Read-only. Never writes to /boot, never runs update-grub or grub-mkconfig,
never touches the network.
"""


from ...sdk import Plugin


class GrubPlugin(Plugin):
    name = "grub"
    summary = "Read-only GRUB check: is /boot/grub/grub.cfg bootable? (check, pin)"

    def run(self, argv):
        from .cli import main  # loaded only when the command runs

        return main(argv)


plugin = GrubPlugin()
