# minaki-hello

A complete example plugin for [minaki](../../README.md). Copy this folder to start
your own: rename the package, the entry-point name, and the class.

```
pip install ./examples/minaki-hello     # after minaki itself
minaki hello                             # hello, world
minaki hello you --json                  # {"greeting": "hello, you"}
minaki --plugins                         # shows hello from minaki-hello
```

Test it: `python3 -m unittest discover -s tests` (with `src` on `PYTHONPATH`).
