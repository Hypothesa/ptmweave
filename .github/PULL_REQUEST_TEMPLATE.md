## What and why
<!-- one paragraph; link the issue: Fixes #123 -->

## How it was checked
<!-- commands you ran and what they showed; tests on invented fixtures say nothing about the real sources -->

## Checklist
- [ ] Tests pass locally (`uv run pytest -q`), and behaviour changes have a test
- [ ] No data from a source and no built network, in files or in this text; fixtures are invented
- [ ] A new or changed connector records its licence, URL and date in `src/ptmweave/sources.toml`
- [ ] Network calls only in connectors; the test suite still runs offline
- [ ] Docs and changelog updated
- [ ] No secrets, tokens or personal data
