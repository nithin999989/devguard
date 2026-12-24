# Scaling code review with DevGuard

Imagine a payments team reviewing dozens of pull requests. Every reviewer has to remember the same rule about Redis. Meanwhile, someone needs to ask a harder question. **Could the new cache serve one customer's payment status to another customer?**

DevGuard automates the repeatable part of that review. A team records its approved Redis client once. An AI assistant can look it up before writing code, and a CI runner can check the submitted code independently. Reviewers can spend their time on cache keys, authorization and failure behavior.

**[Try the example](#reproduce-the-check)** · [Connect an AI editor](#connect-an-ai-editor) · [Use Harness](#proposed-harness-workflow)

## One policy, two ways to use it

In the fictional Acme payments service, the team maintains a Redis wrapper that handles authentication and TLS. A direct import of the public package bypasses that wrapper. The dependency could be current and free of known vulnerabilities and still violate the team's design.

The [payments policy](../examples/acme-corp/payments-service/devguard.yaml) records the decision. This excerpt shows the fields used for discovery and validation.

```yaml
rules:
  packages:
    - external: redis
      internal: '@acme/redis-client'
      languages: [javascript, typescript]
      version: "^2.1.0"
      use_cases: [cache, caching, sessions]
```

| When | Question | How DevGuard answers |
|---|---|---|
| Before writing code | Which client should I use for caching? | An editor calls the MCP server and receives the approved package, version range, docs and example. |
| During review | Did anyone import Redis directly? | The CLI scans the checkout and reports the file, line, severity and replacement. |
| Before merging | Can this change proceed? | The CI job reports its result. The repository's merge rules decide whether a failed check blocks the change. |

## Reproduce the check

From a DevGuard checkout with Git, Python 3.12 and [uv](https://docs.astral.sh/uv/), run the following commands. The sample contains intentional violations.

```sh
uv sync --locked --python 3.12 --extra ai
uv run devguard check examples/acme-corp/payments-service/src --format json
```

The [sample source](../examples/acme-corp/payments-service/src/index.js) produces these three findings.

| Line | Direct import | Suggested replacement | Severity |
|---|---|---|---|
| 2 | `redis` | `@acme/redis-client` | Error |
| 3 | `axios` | `@acme/http-client` | Error |
| 4 | `moment` | `@acme/date-utils` | Warning |

**Expected exit code: `1`.** Fixing only Redis leaves the HTTP client error. Fixing both errors leaves one warning, which passes with `--fail-on error` and fails with `--fail-on warn`.

Preview the suggested edits without modifying the sample.

```sh
uv run devguard fix examples/acme-corp/payments-service/src --dry-run
```

An import replacement cannot establish that two libraries behave identically. Check the wrapper's API and run the application tests before accepting a change.

## Where DevGuard fits in CI

DevGuard is a standalone tool. Jenkins, GitLab CI, GitHub Actions or Harness can run it as a step in an existing job or give it a dedicated stage. The key is to preserve the command's exit code.

| Check | Question it answers |
|---|---|
| Secret scanning | Did a credential enter the repository? |
| Software composition analysis (SCA) | Do dependencies have known vulnerabilities? |
| PMD or a SonarQube quality gate | Does the code meet the configured analysis and quality rules? |
| Coverage gate | Did tests exercise enough of the code? |
| **DevGuard** | Does this service follow its declared engineering policies? |
| Human review | Is the design correct for the business case and its failure modes? |

### Proposed Harness workflow

This is an integration design. The repository demonstrates the CLI and MCP behavior locally. An end-to-end Harness merge gate still needs to be configured and tested.

1. Trigger a Harness pipeline on pull requests targeting the protected branch.
2. Check out the proposed change. Use a runner with a pinned DevGuard installation and a trusted copy of the team's policy. Keep changes to the policy and pipeline subject to owner review.
3. Add a Run step like the one below. This example assumes application code in `src` and a policy mounted by the runner.

```sh
devguard check src --config /policies/payments/devguard.yaml --fail-on error
```

4. Publish the result against the reviewed commit. Require that check in the branch rules and rerun it after each push. A failing pipeline alone does not guarantee a blocked merge.
5. Test the gate with two pull requests. Verify that a direct Redis import blocks merging and that the approved wrapper clears this check. Keep the normal reviewer approval requirement in place.

| CLI exit | Interpretation | Action |
|---|---|---|
| `0` | No blocking findings | Continue to the remaining checks and review. |
| `1` | Policy violation | Show the developer the location and suggested correction. |
| `2` | Usage or configuration error | Investigate the job configuration before accepting the result. |

For GitLab CI, the same command can run in a job like this one, assuming the same runner setup and a declared `test` stage.

```yaml
devguard:
  stage: test
  script:
    - devguard check src --config /policies/payments/devguard.yaml --fail-on error
```

## Connect an AI editor

The **Model Context Protocol (MCP)** gives an AI editor a standard way to discover and call tools. DevGuard's server exposes read-only tools scoped to one project. The editor chooses when to call them. The CI check runs independently, including for developers who never use AI.

For example, ask the assistant to check the approved caching library before implementing session storage. It can call `get_approved_packages` with this input.

```json
{"language": "javascript", "use_case": "caching"}
```

The sample policy returns `@acme/redis-client` with version range `^2.1.0`. The assistant can then propose the following import and call `validate_code` on its draft.

```js
import { RedisClient } from '@acme/redis-client'
```

### Setup

After installing the optional AI dependencies above, index the example's architecture documents if you want document search.

```sh
uv run devguard index --config examples/acme-corp/payments-service/devguard.yaml
```

For editors that accept `mcpServers` JSON, replace both absolute paths below with paths to the same checkout. On Windows, use `.venv/Scripts/devguard.exe` for the executable. The editor launches the local process and communicates over standard input and output.

```json
{
  "mcpServers": {
    "devguard": {
      "command": "/path/to/devguard/.venv/bin/devguard",
      "args": ["mcp-server", "--config", "/path/to/devguard/examples/acme-corp/payments-service/devguard.yaml"]
    }
  }
}
```

To verify tool discovery and the caching lookup independently of an editor, run the [MCP smoke test](../tests/fixtures/mcp_smoke.py) from the repository root.

```sh
uv run python tests/fixtures/mcp_smoke.py
```

### What the assistant can ask

| Task | [Available tools](../packages/mcp-server/server.py) |
|---|---|
| Choose a library | `get_approved_packages`, `list_forbidden_packages` |
| Check a draft against the rules | `validate_code`, `get_company_standards` |
| Find design guidance or candidate routes | `get_project_context`, `check_api_exists` |
| Find the configured service team or incident guidance | `get_code_owner`, `get_runbook` |

Package lookup reads structured policy directly. Document search retrieves relevant excerpts from an index for the assistant to use as context, a technique called retrieval-augmented generation (RAG). MCP carries the request and response. A route found in a design document is a lead to verify against the running service.

## What remains for reviewers?

The approved client check catches a specific mistake. Dynamic imports can evade static checks, and even an approved client can cache the wrong data. For this pull request, reviewers should still ask how the cache separates customers, when payment status expires and what happens if Redis is unavailable.

To evaluate the rollout, track repeat policy comments per pull request, time to first human review and findings that reviewers overturn. Compare similar changes before and after enabling the gate. Those measurements can show whether the rule saves review time or needs refinement.
