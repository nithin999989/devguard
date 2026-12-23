# Contributing to DevGuard

Use Python 3.11+ with uv. The CI environment uses 3.12. From the repository root run the following before committing.

```sh
uv sync --locked --extra ai --python 3.12
uv run ruff format --check packages tests
uv run ruff check packages tests
uv run mypy packages tests
uv run mypy packages/mcp-server/server.py
uv run pytest --cov=packages --cov-fail-under=85
uv run python tests/fixtures/mcp_smoke.py
uv run devguard check packages
```

The separate mypy command covers the hyphenated MCP directory. The smoke test starts the installed executable and makes an MCP call. No hosted model key is needed. Keep the intentionally invalid example imports intact. Test fixes on copies.

For the VS Code extension, use Node 22 with npm in `packages/vscode-extension`. Run `npm ci`, `npm run compile`, then `npm run package`. Load the VSIX into a test profile or use the extension development host. The test in `tests/fixtures/editor.cjs` expects a writable `.test-work` directory in the repo and the DevGuard executable on PATH.

Keep changes focused. Add a failing test for a bug, include successful and rejected cases for new rules, and give every function type annotations and a docstring. Use Rich or logging for output. Keep network calls bounded and mock them in tests. Never include credentials, real company documents, or populated vector stores.

Use conventional commit subjects such as `feat: add Kotlin imports` or `fix: preserve Python aliases`. Explain how to reproduce the behavior in the pull request. Do not open a public issue with sensitive security details.
