# Contributing

Bug reports, tests, documentation and fixes are welcome.

## Set up

```sh
# Python 3.10+, standard library only
cp .env.example .env.local   # only for live runs
```

## Before you send a change

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

- Keep changes small and focused; add or update tests (for a bug, a failing test first).
- Use synthetic data only. Never commit keys, `.env` contents, logs or personal data.
- Keep the README honest: update it when behaviour, defaults or limits change.
- Report what you actually ran.
- Security problems: see [SECURITY.md](SECURITY.md), not a public issue.
