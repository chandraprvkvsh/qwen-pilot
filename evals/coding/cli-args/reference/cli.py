import sys


def _fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(2)


def parse_args(argv):
    """Parse a list of command-line arguments (without the program name) and return
    {"verbose": int, "out": str or None, "files": [str, ...]}.
    - `-v` and `--verbose` each add 1 to "verbose"; short flags may be clustered, so `-vvv` adds 3. Default 0.
    - `--out FILE` and `--out=FILE` set "out" (the next argument is taken as the value even if it starts with '-'). If given more
      than once the last one wins. Default None. `--out` with no value, or `--out=` with an empty value, is an error.
    - Anything else that does not start with '-' is a positional file name, kept in order; options and files may be mixed.
      A single `-` is also a positional (it means stdin).
    - `--` ends option parsing: every later argument is a positional file, even if it starts with '-'.
    - Any other argument starting with '-' (for example `--bogus` or `-x`, or `-vx`) is an unknown option, and so are the
      long forms `--verbose=1`: print a one-line message containing the offending argument to sys.stderr and raise SystemExit(2).
      The same applies to the missing-value errors above. Never print anything to stdout.
    Do not use argparse, optparse, getopt or click."""
    result = {"verbose": 0, "out": None, "files": []}
    args = list(argv)
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            result["files"].extend(args[i:])
            break
        if arg == "--verbose":
            result["verbose"] += 1
        elif arg == "--out":
            if i >= len(args):
                _fail("option --out requires a value")
            result["out"] = args[i]
            i += 1
        elif arg.startswith("--out="):
            value = arg[len("--out="):]
            if not value:
                _fail("option --out requires a non-empty value: %s" % arg)
            result["out"] = value
        elif arg.startswith("--"):
            _fail("unknown option: %s" % arg)
        elif arg.startswith("-") and len(arg) > 1:
            if set(arg[1:]) != {"v"}:
                _fail("unknown option: %s" % arg)
            result["verbose"] += len(arg) - 1
        else:
            result["files"].append(arg)
    return result
