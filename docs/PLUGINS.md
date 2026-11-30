# Writing a minaki plugin

`minaki` is one command with a plugin slot. Every command (`minaki grub`,
`minaki hello`, ...) is a plugin: a Python object registered on the entry-point
group `minaki.plugins`. MinakiLabs ships its own plugins inside the `minaki`
package. Anyone can publish their own package that adds more.

There is no plugin store, downloader, registry or auto-install. People install
your package with pip, and minaki finds it.

## Five-minute version

Start from [`examples/minaki-hello`](../examples/minaki-hello). The parts that
matter:

```toml
# pyproject.toml
[project]
name = "minaki-hello"
dependencies = ["minaki>=0.1,<1"]

[project.entry-points."minaki.plugins"]
hello = "minaki_hello:plugin"
```

```python
# src/minaki_hello/__init__.py
from minaki import sdk

class Hello(sdk.Plugin):
    name = "hello"
    summary = "Example plugin: say hello"
    api_version = 1

    def run(self, argv):
        p = sdk.argument_parser(self)
        p.add_argument("who", nargs="?", default="world")
        sdk.add_json_flag(p)
        args = p.parse_args(argv)
        result = {"greeting": "hello, %s" % args.who}
        sdk.print_json(result) if args.json else print(result["greeting"])
        return sdk.EXIT_OK

plugin = Hello()
```

```
pip install minaki ./minaki-hello
minaki hello you
minaki --plugins          # is my plugin registered, and does it load?
```

## The contract (plugin API 1)

A plugin is any object with:

| Attribute | Meaning |
|---|---|
| `name: str` | The subcommand. Must equal the entry-point name. |
| `summary: str` | One line, shown by `minaki --help`. |
| `run(argv: list[str]) -> int` | Gets everything after `minaki <name>`, unchanged. Returns the exit code. |
| `api_version: int` (optional, default 1) | The plugin API it was written for. minaki refuses a plugin that needs a newer API, and says to upgrade. |

`minaki.sdk.Plugin` is an optional base class; duck typing works too.

The public SDK is `minaki.sdk` and nothing else:

| Name | What |
|---|---|
| `API_VERSION` | The plugin API this minaki provides (1). |
| `EXIT_OK`, `EXIT_FAILED`, `EXIT_CANNOT_CHECK` | 0, 1, 2. |
| `ENTRY_POINT_GROUP` | `"minaki.plugins"` |
| `Plugin` | Optional base class. |
| `argument_parser(plugin, **kw)` | `argparse` parser with `prog="minaki <name>"`. |
| `add_json_flag(parser)` | Adds the standard `--json`. |
| `print_json(obj)` | Prints one JSON object, sorted and indented. |

The plugin API version goes up only for a change that breaks plugins. Adding
things to `minaki.sdk` does not raise it.

## Conventions

- **Exit codes:** 0 ok, 1 the thing you checked is bad, 2 could not check (bad
  usage, a missing tool, not applicable). `argparse` already exits 2 on bad usage.
- **`--json`:** if your command reports something, offer `--json` that prints one
  object with at least `status` and `exit_code`.
- **Standard library first.** Dependencies are allowed in your own package, but
  every dependency becomes one more thing your users have to install.
- **Load fast.** Import heavy modules inside `run()`, not at the top of the
  module, because `minaki --help` loads every plugin to read its summary.
- **Be honest about what you touch.** Say in your `--help` and README what your
  command reads, writes and runs. MinakiLabs' own plugins are read-only unless
  they say otherwise.
- **Name your package `minaki-<something>`** so people can find it. Don't use the
  name of a plugin that ships inside `minaki` (`grub`): if two packages register
  the same name, the one inside `minaki` wins.

## What minaki does for you, and what it doesn't

minaki parses its own flags (`--help`, `--version`, `--plugins`) and the command
name, finds your entry point, checks its shape and API version, and runs it. If
your plugin fails to import, it is listed with its error, and every other
command still works. An exception inside `run()` becomes exit 2 with a one-line
message, not a traceback.

Plugins do not share a config file, a daemon or a network client. If your
plugin needs one, it brings its own.

## Testing

Call `plugin.run([...])` directly in unit tests (see the example's
`tests/test_hello.py`). To test that the entry point is wired up, install your
package in a venv and run `minaki --plugins --json`.

## What stays out of minaki

minaki's own plugins check and report. Anything that removes packages, writes
boot slots, or applies batch changes to a system is
[Minaki Tuner](https://minakilabs.com/tuner) and is not part of this
open-source package.
