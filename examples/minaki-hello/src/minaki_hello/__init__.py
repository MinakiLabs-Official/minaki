"""Example minaki plugin: `minaki hello [NAME] [--json]`."""

from minaki import sdk


class Hello(sdk.Plugin):
    name = "hello"                      # the subcommand; same as the entry-point name
    summary = "Example plugin: say hello"
    api_version = 1                     # the SDK version this was written for

    def run(self, argv):
        p = sdk.argument_parser(self)
        p.add_argument("who", nargs="?", default="world")
        sdk.add_json_flag(p)
        args = p.parse_args(argv)       # bad usage exits 2, like every minaki command

        result = {"greeting": "hello, %s" % args.who}
        if args.json:
            sdk.print_json(result)
        else:
            print(result["greeting"])
        return sdk.EXIT_OK


plugin = Hello()
