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
    The `argv` list you are given must not be modified. Do not use argparse, optparse, getopt or click."""
    raise NotImplementedError
