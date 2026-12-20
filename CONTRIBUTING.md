# Contributing to ptmweave

Thanks for helping. Please read the [Code of Conduct](CODE_OF_CONDUCT.md) first.

## The one rule without exceptions: no real data
Never put data from a source in a commit, an issue, a pull request or a comment: no rows, not even a few, and no built
network. Test fixtures in `tests/fixtures/` are **invented**: they copy a source's file *format* (columns, separators,
comment lines), never its content. Use made-up accessions and genes that are clearly invented where you can. Everything
in a public repository stays in its history.

## What is welcome
- Documentation, tests and bug fixes: open a pull request.
- A new connector: open an issue first. It needs the source's licence, the URL where you read it and the date, recorded
  in `src/ptmweave/sources.toml`. A source whose terms cannot be confirmed is added disabled, with the reason.
- Changes to the network format (`schema/network-v1.schema.json`) are reviewed by the owner: the format is shared with
  other tools.

## Workflow
1. Fork, then branch from `main`: `git switch -c short-description`.
2. Set up: `uv sync --locked --extra dev` and `uvx pre-commit install`.
3. Make focused commits with clear messages (what and why). Add a test for any behaviour change.
4. Run `uv run pytest -q`, `uvx ruff check` and `python3 tools/check_public_safe.py`.
5. Open a pull request with the template. The checks must pass. Pull requests are squashed on merge.

Network calls belong in connectors only, and the test suite runs offline. Tests that need the real sources are marked
`live` and run only with `uv run pytest -m live`.

One person maintains this project, so a review can take a while.

## Security
Not here: see [SECURITY.md](SECURITY.md).
