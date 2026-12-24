# DevGuard

[![CI](https://github.com/nithin999989/devguard/actions/workflows/ci.yml/badge.svg)](https://github.com/nithin999989/devguard/actions/workflows/ci.yml) · [Releases](https://github.com/nithin999989/devguard/releases) · [MIT](LICENSE)

DevGuard checks source code against a project’s dependency and engineering policies. It also makes architecture excerpts and approved packages available to an AI editor through MCP.

For example, the Acme payments team routes Redis through a wrapper that handles authentication and TLS. DevGuard flags `import { RedisClient } from 'redis'`, suggests `@acme/redis-client` and links to the team's documentation. Acme is fictional.

**[How DevGuard helps teams review code at scale](docs/code-review-at-scale.md)**

Follow a payments service change from an AI editor to a CI quality gate, with a reproducible example and a proposed Harness integration.

## Try it in a checkout

Use [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer. The example uses Python 3.12.

```sh
git clone https://github.com/nithin999989/devguard.git
cd devguard
uv sync --locked --python 3.12 --extra ai
uv run devguard check ./examples
uv run devguard fix ./examples --dry-run
uv run devguard index
uv run devguard query "caching checkout sessions"
uv run devguard report ./examples
```

The first check deliberately exits 1 with four errors and one warning. The root index uses the payments docs. Remove `--dry-run` to rewrite the five imports in your checkout. Check the diff and run your tests. A replacement changes the module path and preserves simple Python bindings. It cannot guarantee the new library has a compatible API or install it for you.

For a standalone CLI, download the wheel from [v0.1.0](https://github.com/nithin999989/devguard/releases/tag/v0.1.0) and run `uv tool install ./devguard-0.1.0-py3-none-any.whl`. For AI tools use `uv tool install "devguard[ai] @ https://github.com/nithin999989/devguard/releases/download/v0.1.0/devguard-0.1.0-py3-none-any.whl"`. From a checkout, prefix commands below with `uv run`.

## Set a policy

Run `devguard init --template nodejs` in your own repository. Templates also include `python` and `java`. Edit `devguard.yaml` and replace the sample dependencies and team.

```yaml
company: {name: Acme Corp}
project: {name: payments-service, team: payments-team}
rules:
  packages:
    - external: redis
      internal: '@acme/redis-client'
      languages: [javascript, typescript]
      severity: error
      use_cases: [cache, caching]
      docs: https://internal.acme.com/redis
  security: {no_hardcoded_secrets: error, no_pii_in_logs: error}
  logging: {forbidden: [console.log]}
knowledge_base:
  sources: [{type: local, path: docs}]
```

A scan picks the nearest policy per file. Use `--config path/to/devguard.yaml` to pin one policy. Organization defaults, local rules and project overrides apply in that order. Package rules merge by external name. Other settings merge by field. `exclude` accepts paths relative to each policy. See the [models](packages/core/config.py) and [two-service example](examples/acme-corp).

| Command | Result |
| --- | --- |
| `devguard check src` | Rich console output. Exit 0 for success, 1 for blocking findings, 2 for usage or configuration errors. |
| `devguard check src --format sarif` | Export SARIF 2.1.0. Other formats are `json`, `junit` and `console`. |
| `devguard check . --fail-on warn` | Fail on errors or warnings. Use `never` for a nonblocking report. |
| `devguard check . --coverage 88 --bugfix --changed tests/test_orders.py` | Supply measured coverage and changed paths for project checks. Repeat `--changed` for each file. |
| `devguard report .` | JSON audit with PII and secret counts, findings and project team ownership. |
| `devguard fix src --dry-run` | Preview configured import replacements. Security findings require manual review. |

Python imports use the AST. JavaScript, TypeScript, Java and Go use a tokenizer. Computed imports and unusual syntax can escape detection. Security and logging checks are line-based heuristics. The vulnerable-package check uses `rules.security.vulnerable_packages` as a denylist. It does not consult a CVE feed. TODO aging uses an explicit ISO date in a comment such as `# TODO DG-42 2025-01-01`. Set `rules.docs.require_runbook` or `require_codeowners` for repository checks.

## Use your editor

Install the release VSIX through **Extensions → Install from VSIX**. Set `devguard.executable` to the absolute path of the installed CLI if it is outside PATH. In a trusted workspace open or save a file to see diagnostics. Select a flagged import and use **Quick Fix**.

For an MCP editor, point both paths at the same installation and project. Use `.venv/Scripts/devguard.exe` on Windows or `.venv/bin/devguard` on Unix.

```json
{
  "mcpServers": {
    "devguard": {
      "command": "/absolute/path/to/devguard/.venv/bin/devguard",
      "args": ["mcp-server", "--config", "/absolute/path/to/devguard/examples/acme-corp/payments-service/devguard.yaml"]
    }
  }
}
```

Ask the editor to call `get_approved_packages` with language `javascript` and use case `caching`. Other tools are `list_forbidden_packages`, `validate_code`, `get_company_standards`, `get_project_context`, `get_runbook`, `check_api_exists` and `get_code_owner`. API matches are candidate routes in indexed text. Ownership comes from the service policy.

## Architecture search and administration

`devguard index` reads Markdown, plain text and reStructuredText. LlamaIndex ranks excerpts using local hashed word vectors stored in persistent ChromaDB under `.devguard`. Search works offline and favors matching terms. Use `vector_db.connection` to choose another local directory. Back up the store and share it only with authorized readers.

The sample registry lives above the two service folders. Run the following in a shell where the standalone executable is on PATH. In PowerShell use `$env:DEVGUARD_TEAM = "payments-team"` instead of `export`.

```sh
cd examples/acme-corp
export DEVGUARD_TEAM=payments-team
devguard admin upload --project payments-service --type HLD --file payments-service/docs/HLD.md --version v2.2
devguard admin reindex --project payments-service
devguard admin status
export DEVGUARD_TEAM=developers
devguard query "checkout sessions" --config payments-service/devguard.yaml
```

Uploads retain previous revisions in `.devguard/versions`. An upload refreshes the managed index using the active HLD, LLD and RUNBOOK. Reindex after changing registered files. The status command reports content or age changes. The sample defaults to the developers group. Team selection is a trusted launcher input. Enforce identity and storage permissions outside the CLI because local users can change their environment. Avoid concurrent writers.

## Optional network features

Only use trusted configurations. Keep credentials in environment variables referenced as `"${VARIABLE}"`. Never commit credentials or indexes.

- `devguard check src --ai` runs LangGraph and sends finding messages and relevant document excerpts to Anthropic. Set `ANTHROPIC_API_KEY` and override `llm.model` with an available model. The requested default `claude-3-5-sonnet-20241022` is [retired](https://platform.claude.com/docs/en/about-claude/model-deprecations). Ordinary checks and local search need no API key.
- Knowledge sources accept `type: url` with HTTPS `urls`, `confluence` with a wiki base `url`, bearer `token` and `spaces`, or `notion` with a `token` and `database_ids`. Notion reads top-level rich text. Remote indexing makes network requests and persists the returned text locally.
- `check --notify` sends aggregate counts to `integrations.slack.webhook` and creates a Jira Task when `integrations.jira` has `url`, a bearer `token`, `project_key` and `auto_create_tickets: true`. The Slack webhook chooses the destination. Each invocation can create another ticket.
- This release implements Chroma and Anthropic. Other provider names are reserved configuration values. Use the explicit `fix` command to edit files. GitHub comments and thresholds are controlled by the Action inputs.

## CI and self-hosting

After checkout, add this step to a Linux GitHub Actions job. Grant `contents: read` and `pull-requests: write` for same-repository PR comments. Fork PRs skip comments. A failing job blocks merging only when the repository requires its status check.

```yaml
- uses: nithin999989/devguard/integrations/github-actions@v0.1.0
  with:
    path: ./src
    config: ./devguard.yaml
    fail-on: error
```

See the [workflow](.github/workflows/ci.yml), [Harness step](integrations/harness/plugin.yaml) and [GitLab job](integrations/gitlab-ci/template.yml). Adjust the Harness connector for your organization.

Run `docker compose up --build --wait` at the repository root. The service indexes the sample docs, persists embedded Chroma in a named volume and starts FastMCP at `http://127.0.0.1:8765/mcp`. Override `DEVGUARD_PORT` to change the local port. This endpoint has no authentication. Keep it local. Stop with `docker compose down`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for tests and builds.
