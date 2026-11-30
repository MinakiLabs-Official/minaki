# Changelog

## 0.1.0 (unreleased)

- First release. One package, one command: `minaki`.
- Plugin slot: commands are found on the `minaki.plugins` entry-point group.
- Plugin SDK `minaki.sdk` (plugin API 1): base class, exit codes,
  `argument_parser`, `add_json_flag`, `print_json`. Plugins that need a newer
  API are refused with a message to upgrade.
- `minaki --plugins [--json]`: list registered plugins and whether they load.
- `docs/PLUGINS.md` guide and `examples/minaki-hello` template plugin.
- `minaki grub check`: read-only check that `/boot/grub/grub.cfg` exists, is not
  empty, has no NUL bytes, has a `menuentry`, has all its generated sections
  closed, and passes `grub-script-check`. Reports "not applicable" on
  systemd-boot systems and systems without GRUB.
- `minaki grub pin`: saves the checked file to `/var/lib/minaki/grub.cfg.last`.
- `--json` for both.
