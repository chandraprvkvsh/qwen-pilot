# qwen-pilot

**Checks a local Qwen model's coding and research answers with plain code, inside [OpenCode](https://opencode.ai).**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Platforms: macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
![Status: early, 0.1.0](https://img.shields.io/badge/status-early%200.1.0-orange)

- `qh research "question"` returns a cited report where every number and quote was verified against the live page.
- `qh code "task" --test "your test command"` runs the model, runs your tests, feeds real failures back for repair, and undoes edits to files you protect.

## Contents

- [Why](#why)
- [Features](#features)
- [Security](#security)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
- [Design notes](#design-notes-from-measurements)
- [How verification works](#how-verification-works-and-what-it-cannot-do)
- [Folder map](#folder-map)
- [Limits](#limits)
- [Privacy](#privacy)
- [Tests](#tests)
- [Contributing](#contributing)
- [Licence](#licence)

## Why

Small open models say "verified" and "done" too easily. qwen-pilot adds the checks around the model:

1. **The model proposes, code disposes.** Facts a research report may state are re-fetched and quote-checked by code, and a coding
   task counts as finished only when *your tests* pass, not when the model says so.
2. **Prompts shaped for the model.** Qwen follows the *last* instruction best, a step cap alone ends a run with no answer, and a cold
   prompt prefix costs about 20 s of prefill. The harness puts the budget at the end of every prompt and keeps prefixes stable.

**Measured on a live Qwen 35B-A3B model:** coding 9/9 hidden-test tasks (single shot: 14/18), grounded research 10/10 on OpenCode 2.0.x
and 9/10 on 2.4.x, security probes 14/14. Small samples on one setup, so treat them as indicative. See [docs/RESULTS.md](docs/RESULTS.md).

## Features

| Command | Pipeline |
|---|---|
| `qh research Q` | `researcher` (web via local SearXNG plus page fetch, read-only, no files) → **code re-fetches every URL and checks the quote is on the page** → model **judge** checks each quote really states its claim → `writer` (no tools) → **report guard** deletes any sentence with an unsupported number, an unknown citation, or no citation. Source list is added by code. |
| `qh code TASK --test CMD` | `coder` → **your test command is the judge** → up to 2 repair rounds fed with the real failure output → **edge-case hardening pass** (the model derives edge cases from the spec and tests them) → **spec-rule audit** → optional `--review`. `--protect GLOB` makes the spec files read-only: edits are undone and reported. |
| `qh verify claims.json` | the quote checker alone, no model |
| `qh doctor`, `qh install`, `qh config` | pre-flight, make-it-default, regenerate configs |

Works on macOS and Linux (offline suite verified on Python 3.10 and 3.13 in Linux containers; CI runs both OSes). OpenCode 2.0.x and 2.4.x are both supported.

Inside OpenCode (after `qh install`): default agent `coder` (no web and no docs lookup; those go through `researcher`), `researcher` (web, no files/shell), `writer`
(no tools), `reviewer` (read-only). Your own agents and commands are kept.

## Security

- **Key isolation.** OpenCode talks to a per-run local proxy (`proxy.py`) with a throw-away token; the real key and real host never enter
  the agent's environment, so `printenv`, `os.environ` or `/proc/*/environ` yield nothing usable.
- **Least privilege.** Web tools only for `researcher`, which has no file, shell or edit access (a poisoned page cannot make it read and leak
  local files). Shell patterns deny the key file, config dirs, env dumps; network from a shell asks first. For untrusted work, run inside a container or VM.
- **Prompt-injection.** Page text never reaches a model during claim verification (only already-verified quotes reach the judge); the writer sees only verified claims; URLs and HTML are stripped from reports.
- **Public-repo hygiene.** A test fails if a tracked file contains a home path, a private LAN address, an e-mail or a key.

Report vulnerabilities privately, not in a public issue. See [SECURITY.md](SECURITY.md).

## Quick start

**You need:**

- Python 3.10+ (standard library only)
- [OpenCode](https://opencode.ai) 2.0.x or 2.4.x
- Node.js with `npx` (the search and docs tools run as MCP servers)
- an OpenAI-compatible endpoint serving a Qwen model
- for research, a local SearXNG instance

From this checkout:

```bash
mkdir -p ~/.config/qwen-pilot
cp .env.example ~/.config/qwen-pilot/env
chmod 600 ~/.config/qwen-pilot/env   # then edit it: set your endpoint URL, key and model
bin/qh doctor                       # opencode, endpoint, model, search
bin/qh install                      # make this the default OpenCode setup (backs up first; --dry-run to preview)
bin/qh research "Who created Python and when was 1.0 released?"
bin/qh code "Fix pagination off-by-one" --dir ~/proj --test "python -m unittest" --protect "tests/*"
```

`bin/qh install` changes your OpenCode configuration (after a backup). Preview it with `--dry-run`.

### Why `qh install` is safe

It backs up `opencode.json` (unique name each run), keeps every setting and agent it does not manage (your commands, other agents, MCP
servers, `experimental`), links the rules file and the coder/researcher/writer/judge prompts from this repo (so `git pull` updates them). The `reviewer` agent entry in `opencode.json` is replaced by the managed one; your own `reviewer.md` prompt file is left alone, and the backup lets you restore the old entry.
It writes through a symlinked config. `--dry-run` writes nothing. It needs Linux or macOS (it uses symlinks and `ps`).

## Configuration

The API key is **never stored in this repo or in the OpenCode config**: configs hold `{env:QH_LLM_API_KEY}` references. `qh` finds the
key (environment, `$QH_ENV_FILE`, `./.env.local`, `~/.config/qwen-pilot/env`, first complete source wins; `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` work as aliases where the `QH_LLM_*` name is unset) and keeps it in its own process.

**Optional environment variables:** `QH_OPENCODE` (full path to the `opencode` binary if it is not on `PATH`), `SEARXNG_URL` (default
`http://127.0.0.1:8888`), `QH_ISOLATE_KEY=0` (turn off the per-run key proxy; not recommended), `QH_ALLOW_PRIVATE_FETCH=1` (lets the
fact checker fetch private addresses: this **loosens the SSRF guard**, only for local testing). To try the verifier with no model at
all: `bin/qh verify claims.json`.

### Bring your own model

No server or key is bundled. Set `QH_LLM_BASE_URL` and `QH_LLM_API_KEY` to your own OpenAI-compatible endpoint, and
`QH_LLM_MODEL` to the model ID it serves (if unset it is `qwen4-35b`). The harness is tuned and measured for Qwen;
other models may work poorly.

## Usage

qwen-pilot runs from the command line (its only listener is a short-lived local key proxy for its own use).
Another program can use it by running `bin/qh research "question"` or
`bin/qh code "task" --test "command"` and reading the output.

## Design notes from measurements

- Cold prefix ≈ 20 s, warm ≈ 1.6 s: keep one config per role and one rules file, do not churn the system prompt.
- `reasoning_effort: "none"` is the only true thinking-off; the `#low` variant is used for research and judging; `#high` exists for you to use but no built-in agent does.
- A step cap disables tools and ends the run with no text. The budget instruction at the END of the prompt is what makes it answer.
- The model fixes what the visible tests check and stops. Hardening plus a spec-rule audit took held-out-test success from 78% (single shot) to 100% on nine tasks (see `docs/RESULTS.md`).
- Process hygiene: output goes to files (an MCP grandchild kept a pipe open past the timeout in the first live run), and on timeout
  the whole process tree is killed.
- OpenCode reads `PWD`, not just the process cwd; the runner sets it.

## How verification works (and what it cannot do)

`facts.py` accepts a claim only if (a) the URL resolves to a public address (pinned: the connection goes to the vetted IP, every
redirect hop is re-vetted, 2 MB / 30 s caps, text types only), (b) the normalised quote occurs on the page text (scripts and styles
excluded) **on token boundaries** (so `1,5` does not match inside `1,500`), (c) no negation word sits just before the match unless it is in the quote,
(d) every number *with its unit* (`5 million` ≠ `5 billion`) and every spelled-out number in the claim occurs in a verified quote, and
(e) two distinct domains are needed to call a claim `corroborated`.

Residual limits (stated, not hidden): a quote that is on the page can still be read the wrong way, so a model judge adds a semantic
check, but that is the same family of model; the quote check proves the text exists, not that the *source* is right; a very large
claim set is capped at 20 claims.

## Folder map

| Path | What is in it |
| --- | --- |
| `bin/qh` | entry point |
| `src/qh/` | command line, research, code gate, fact checker, installer, key proxy |
| `opencode/` | OpenCode configs, agent prompts, rules |
| `evals/` | live test suites |
| `tests/` | offline tests |
| `docs/` | measured results |

## Limits

- Version 0.1.0, early software.
- The measured numbers are small single-setup runs, and one research scenario is known to be flaky.
- The harness is tuned and measured for Qwen; other models are untested.
- Runs on Linux and macOS.


## Privacy

Your prompts, code and fetched page text go to the model endpoint you configure. `qh research` sends queries to your
SearXNG instance (which forwards them to public search engines) and fetches the cited pages. The tools run via `npx`
are downloaded from the npm registry. OpenCode has its own network behaviour.

## Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The offline tests need no model. The live suites use your endpoint; run them one at a time, the model server is serial:
`python3 evals/run.py all`.

## Contributing

Bug reports, tests, documentation and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT. See [LICENSE](LICENSE).
